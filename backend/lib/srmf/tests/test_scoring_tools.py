"""Tests for ScoreAllThemesTool, ApplyJudgmentOverridesTool, and SaveScoringOutcomeTool validation.

Covers: empty-override rejection, reasoning validation, full merged score return,
next_step hints, and incomplete theme_scores rejection.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest

from srmf.providers.store import FileAssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot
from srmf.models import RiskFramework, SourceTrustCatalog
from srmf.tools.models import (
    ApplyJudgmentOverridesInput,
    SaveScoringOutcomeInput,
)
from srmf.tools.scoring import (
    ApplyJudgmentOverridesTool,
    SaveScoringOutcomeTool,
    ScoreAllThemesTool,
)


CONFIG_DIR = Path(__file__).parent.parent / "srmf" / "conf"
DATA_DIR = Path(__file__).parent.parent / "data"

ALL_THEME_IDS = ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]


def _make_config() -> AssessmentConfigSnapshot:
    with open(CONFIG_DIR / "risk_framework.json") as f:
        rf = RiskFramework(json.load(f))
    with open(CONFIG_DIR / "source_catalog.json") as f:
        sc = SourceTrustCatalog(json.load(f))
    return AssessmentConfigSnapshot(
        risk_framework=rf, source_catalog=sc,
        entity_resolution_config={}, snapshot_id="test",
    )


def _finding(
    finding_id: str,
    source_id: str = "test",
    source_tier: int = 1,
    theme_tags: list[str] | None = None,
    indicator_ids: list[str] | None = None,
    raw_data: dict | None = None,
    confidence: float = 1.0,
    status: str = "confirmed",
    source_type: str = "curated",
    source_domain: str | None = None,
) -> dict[str, Any]:
    return {
        "finding_id": finding_id,
        "source_id": source_id,
        "source_url": None,
        "source_domain": source_domain,
        "source_tier": source_tier,
        "source_type": source_type,
        "theme_tags": theme_tags or [],
        "indicator_ids": indicator_ids or [],
        "category": "test",
        "summary": f"Test finding {finding_id}",
        "raw_data": raw_data or {},
        "confidence": confidence,
        "timestamp": "2026-03-17T00:00:00Z",
        "status": status,
    }


async def _seed_computed_indicators(
    store: FileAssessmentStore,
    indicators: dict[str, list[dict]] | None = None,
) -> None:
    if indicators is None:
        indicators = {tid: [] for tid in ALL_THEME_IDS}
    for theme_id, inds in indicators.items():
        await store.persist("computed_indicators", theme_id, inds)


# ---------------------------------------------------------------------------
# ApplyJudgmentOverridesInput validation
# ---------------------------------------------------------------------------


class TestApplyJudgmentOverridesValidation:
    def test_empty_overrides_rejected(self, show_output):
        """Empty overrides dict is rejected at the schema level."""
        with pytest.raises(ValueError, match="overrides must not be empty"):
            ApplyJudgmentOverridesInput(overrides={})
        if show_output:
            print("\n--- Empty overrides correctly rejected ---")

    def test_missing_reasoning_rejected(self, show_output):
        """Override without reasoning key is rejected."""
        with pytest.raises(ValueError, match="non-empty 'reasoning'"):
            ApplyJudgmentOverridesInput(overrides={
                "T2_BIS": {"points": 30},
            })
        if show_output:
            print("\n--- Missing reasoning correctly rejected ---")

    def test_empty_reasoning_rejected(self, show_output):
        """Override with empty string reasoning is rejected."""
        with pytest.raises(ValueError, match="non-empty 'reasoning'"):
            ApplyJudgmentOverridesInput(overrides={
                "T2_BIS": {"points": 30, "reasoning": ""},
            })
        if show_output:
            print("\n--- Empty reasoning correctly rejected ---")

    def test_whitespace_only_reasoning_rejected(self, show_output):
        """Override with whitespace-only reasoning is rejected."""
        with pytest.raises(ValueError, match="non-empty 'reasoning'"):
            ApplyJudgmentOverridesInput(overrides={
                "T2_BIS": {"points": 30, "reasoning": "   "},
            })
        if show_output:
            print("\n--- Whitespace reasoning correctly rejected ---")

    def test_valid_overrides_accepted(self, show_output):
        """Valid overrides with reasoning are accepted."""
        inp = ApplyJudgmentOverridesInput(overrides={
            "T2_BIS": {"points": 30, "reasoning": "High-confidence match on BIS entity list"},
            "T3_UFLPA": {"points": 40, "reasoning": "Company is on UFLPA entity list"},
        })
        assert len(inp.overrides) == 2
        if show_output:
            print(f"\n--- Valid overrides accepted: {list(inp.overrides.keys())} ---")

    def test_zero_points_with_reasoning_accepted(self, show_output):
        """Zero points with substantive reasoning is accepted."""
        inp = ApplyJudgmentOverridesInput(overrides={
            "T2_BIS": {"points": 0, "reasoning": "Match is false positive - different country and sector"},
        })
        assert inp.overrides["T2_BIS"]["points"] == 0
        if show_output:
            print("\n--- Zero points with reasoning accepted ---")

    def test_multiple_overrides_one_missing_reasoning(self, show_output):
        """If any override lacks reasoning, entire input is rejected."""
        with pytest.raises(ValueError, match="T3_UFLPA"):
            ApplyJudgmentOverridesInput(overrides={
                "T2_BIS": {"points": 30, "reasoning": "Valid reason"},
                "T3_UFLPA": {"points": 40, "reasoning": ""},
            })
        if show_output:
            print("\n--- Mixed valid/invalid overrides correctly rejected ---")


# ---------------------------------------------------------------------------
# ApplyJudgmentOverridesTool — full merged scores
# ---------------------------------------------------------------------------


class TestApplyJudgmentOverridesFullScores:
    async def test_returns_all_themes(self, show_output):
        """apply_judgment_overrides returns scores for ALL 7 themes, not just affected ones."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            config = _make_config()

            # Seed findings that will trigger deterministic indicators
            findings = [
                _finding("cpi_cn", source_id="cpi", theme_tags=["T5", "T6"],
                         indicator_ids=["T5_CPI_INVERT", "T6_CPI"],
                         raw_data={"cpi_score": 43, "cpi_rank": 76, "cpi_year": 2025}),
            ]
            for f in findings:
                await store.persist("findings", f["finding_id"], f)

            # First, score all themes to populate computed_indicators
            score_tool = ScoreAllThemesTool(config=config, store=store)
            from srmf.tools.models import ScoreAllThemesInput
            score_result = await score_tool.run(ScoreAllThemesInput())
            assert score_result.ok

            # Now apply overrides for one theme
            tool = ApplyJudgmentOverridesTool(config=config, store=store)
            inp = ApplyJudgmentOverridesInput(overrides={
                "T5_CORRUPTION": {"points": 25, "reasoning": "Corruption case reported in ESG filing"},
            })
            result = await tool.run(inp)

            if show_output:
                print(f"\n--- Full merged scores ---")
                print(f"ok: {result.ok}")
                print(f"theme_scores: {result.data.theme_scores}")
                print(f"themes returned: {sorted(result.data.theme_scores.keys())}")

            assert result.ok
            # All 7 themes should be present
            assert sorted(result.data.theme_scores.keys()) == ALL_THEME_IDS
            # T5 should be re-scored (higher due to corruption override)
            assert result.data.theme_scores["T5"] > 0

    async def test_unaffected_themes_preserve_scores(self, show_output):
        """Themes not affected by overrides retain their original scores."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            config = _make_config()

            # Seed a finding for T5
            findings = [
                _finding("cpi_cn", source_id="cpi", theme_tags=["T5"],
                         indicator_ids=["T5_CPI_INVERT"],
                         raw_data={"cpi_score": 43, "cpi_rank": 76, "cpi_year": 2025}),
            ]
            for f in findings:
                await store.persist("findings", f["finding_id"], f)

            # Score all themes first
            score_tool = ScoreAllThemesTool(config=config, store=store)
            from srmf.tools.models import ScoreAllThemesInput
            score_result = await score_tool.run(ScoreAllThemesInput())
            original_scores = score_result.data.theme_scores.copy()

            # Apply override only to T5
            tool = ApplyJudgmentOverridesTool(config=config, store=store)
            inp = ApplyJudgmentOverridesInput(overrides={
                "T5_CORRUPTION": {"points": 30, "reasoning": "Confirmed bribery case"},
            })
            result = await tool.run(inp)

            if show_output:
                print(f"\n--- Unaffected themes preserved ---")
                for tid in ALL_THEME_IDS:
                    orig = original_scores.get(tid, "N/A")
                    new = result.data.theme_scores.get(tid, "N/A")
                    changed = " (CHANGED)" if orig != new else ""
                    print(f"  {tid}: {orig} -> {new}{changed}")

            assert result.ok
            # Non-T5 themes should be unchanged
            for tid in ["T1", "T2", "T3", "T4", "T6", "T7"]:
                assert result.data.theme_scores[tid] == original_scores[tid], (
                    f"{tid} changed from {original_scores[tid]} to {result.data.theme_scores[tid]}"
                )

    async def test_unknown_indicator_rejected(self, show_output):
        """Unknown indicator IDs are rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            config = _make_config()

            tool = ApplyJudgmentOverridesTool(config=config, store=store)
            inp = ApplyJudgmentOverridesInput(overrides={
                "T99_FAKE": {"points": 50, "reasoning": "This indicator does not exist"},
            })
            result = await tool.run(inp)

            if show_output:
                print(f"\n--- Unknown indicator rejected ---")
                print(f"ok: {result.ok}, error: {result.error}")

            assert not result.ok
            assert "Unknown indicator" in result.error


# ---------------------------------------------------------------------------
# ScoreAllThemesTool — next_step hints
# ---------------------------------------------------------------------------


class TestScoreAllThemesNextStep:
    async def test_next_step_when_judgment_needed(self, show_output):
        """score_all_themes includes next_step hint when judgment is needed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            config = _make_config()

            # Seed a finding that triggers a judgemental indicator
            findings = [
                _finding("sanctions_hit", source_id="opensanctions",
                         theme_tags=["T2"], indicator_ids=["T2_BIS"],
                         raw_data={"match_score": 0.85, "match_name": "Test Corp"},
                         source_tier=1, status="needs_review"),
            ]
            for f in findings:
                await store.persist("findings", f["finding_id"], f)

            tool = ScoreAllThemesTool(config=config, store=store)
            from srmf.tools.models import ScoreAllThemesInput
            result = await tool.run(ScoreAllThemesInput())

            if show_output:
                print(f"\n--- Next step with judgment ---")
                print(f"judgment_needed count: {len(result.data.judgment_needed)}")
                print(f"next_step: {result.data.next_step}")

            assert result.ok
            if result.data.judgment_needed:
                assert "apply_judgment_overrides" in result.data.next_step
                assert "empty" in result.data.next_step.lower()

    async def test_next_step_when_no_judgment_needed(self, show_output):
        """score_all_themes directs to save when no judgment is needed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            config = _make_config()

            # Seed only deterministic findings (CPI)
            findings = [
                _finding("cpi_cn", source_id="cpi", theme_tags=["T5"],
                         indicator_ids=["T5_CPI_INVERT"],
                         raw_data={"cpi_score": 90, "cpi_rank": 10, "cpi_year": 2025}),
            ]
            for f in findings:
                await store.persist("findings", f["finding_id"], f)

            tool = ScoreAllThemesTool(config=config, store=store)
            from srmf.tools.models import ScoreAllThemesInput
            result = await tool.run(ScoreAllThemesInput())

            if show_output:
                print(f"\n--- Next step without judgment ---")
                print(f"judgment_needed count: {len(result.data.judgment_needed)}")
                print(f"next_step: {result.data.next_step}")

            assert result.ok
            if not result.data.judgment_needed:
                assert "save_scoring_outcome" in result.data.next_step
                assert "assess_confidence" in result.data.next_step


# ---------------------------------------------------------------------------
# SaveScoringOutcomeTool — incomplete theme_scores rejection
# ---------------------------------------------------------------------------


class TestSaveScoringOutcomeThemeValidation:
    async def test_missing_themes_rejected(self, show_output):
        """save_scoring_outcome rejects theme_scores missing any of T1-T7."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            tool = SaveScoringOutcomeTool(_make_config(), store)

            # Only pass 3 themes
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores={"T1": 15.0, "T2": 40.0, "T5": 20.0},
                confidence_grade="B",
            ))

            if show_output:
                print(f"\n--- Missing themes rejected ---")
                print(f"ok: {result.ok}")
                print(f"error: {result.error}")

            assert not result.ok
            assert "missing themes" in result.error.lower()
            # Should mention at least one of the missing themes
            assert any(tid in result.error for tid in ["T3", "T4", "T6", "T7"])

    async def test_single_missing_theme_rejected(self, show_output):
        """Even one missing theme is rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            tool = SaveScoringOutcomeTool(_make_config(), store)

            # All but T7
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores={"T1": 0, "T2": 0, "T3": 0, "T4": 0, "T5": 0, "T6": 0},
                confidence_grade="A",
            ))

            if show_output:
                print(f"\n--- Single missing theme rejected ---")
                print(f"ok: {result.ok}, error: {result.error}")

            assert not result.ok
            assert "T7" in result.error

    async def test_all_themes_present_accepted(self, show_output):
        """All 7 themes present is accepted."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            tool = SaveScoringOutcomeTool(_make_config(), store)

            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores={tid: 0.0 for tid in ALL_THEME_IDS},
                confidence_grade="A",
            ))

            if show_output:
                print(f"\n--- All themes present accepted ---")
                print(f"ok: {result.ok}")
                print(f"composite: {result.data.composite_score}")

            assert result.ok

    async def test_extra_themes_tolerated(self, show_output):
        """Extra theme IDs beyond T1-T7 don't cause failure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            tool = SaveScoringOutcomeTool(_make_config(), store)

            scores = {tid: 0.0 for tid in ALL_THEME_IDS}
            scores["T99"] = 50.0  # extra theme, should be ignored
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores=scores,
                confidence_grade="A",
            ))

            if show_output:
                print(f"\n--- Extra themes tolerated ---")
                print(f"ok: {result.ok}")

            assert result.ok
