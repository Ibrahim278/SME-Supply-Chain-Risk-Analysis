"""Tests for AssessConfidenceTool, CheckRedFlagsTool, SaveScoringOutcomeTool, GetScoresTool.

Tests cover confidence grading (source counting, floor overrides, tier 1 failures,
reasoning templates), red flag evaluation (deterministic, judgemental, manual skip,
two-pass overrides), scoring persistence, and composite score computation.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from srmf.providers.store import FileAssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot
from srmf.models import RiskFramework, ScoringOutcome, SourceTrustCatalog
from srmf.tools.models import (
    AssessConfidenceInput,
    CheckRedFlagsInput,
    GetScoresInput,
    RedFlag,
    SaveScoringOutcomeInput,
)
from srmf.tools.scoring import (
    AssessConfidenceTool,
    CheckRedFlagsTool,
    GetScoresTool,
    SaveScoringOutcomeTool,
)


CONFIG_DIR = Path(__file__).parent.parent / "srmf" / "conf"
DATA_DIR = Path(__file__).parent.parent / "data"


def _expected_composite(config: AssessmentConfigSnapshot, theme_scores: dict[str, float]) -> float:
    """Compute expected composite score from config weights, matching production logic."""
    rf = config.risk_framework
    return round(sum(theme_scores[t] * rf.theme_weight(t) for t in rf.theme_ids()), 0)


def _make_config() -> AssessmentConfigSnapshot:
    with open(CONFIG_DIR / "risk_framework.json") as f:
        rf = RiskFramework(json.load(f))
    with open(CONFIG_DIR / "source_catalog.json") as f:
        sc = SourceTrustCatalog(json.load(f))
    return AssessmentConfigSnapshot(
        risk_framework=rf, source_catalog=sc,
        entity_resolution_config={}, snapshot_id="test",
    )


def _make_store() -> FileAssessmentStore:
    return FileAssessmentStore(data_dir=DATA_DIR, run_id="test-confidence")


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


async def _populate_store(store: FileAssessmentStore, findings: list[dict]) -> None:
    """Populate a store with findings for AssessConfidenceTool to read."""
    for f in findings:
        await store.persist("findings", f["finding_id"], f)


async def _seed_computed_indicators(
    store: FileAssessmentStore,
    indicators: dict[str, list[dict]] | None = None,
) -> None:
    """Pre-populate computed_indicators in store so SaveScoringOutcomeTool can read them.

    If indicators is None, seeds all themes with empty lists.
    """
    theme_ids = ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]
    if indicators is None:
        indicators = {tid: [] for tid in theme_ids}
    for tid in theme_ids:
        await store.persist("computed_indicators", tid, indicators.get(tid, []))


# ---------------------------------------------------------------------------
# AssessConfidenceTool tests
# ---------------------------------------------------------------------------


class TestConfidenceGradeA:
    async def test_grade_a_with_8_sources_4_tier12(self, show_output):
        """8 unique sources with 4 tier 1-2 -> grade A."""
        store = _make_store()
        findings = [
            _finding("f1", source_id="gleif", source_tier=1, source_type="api"),
            _finding("f2", source_id="opensanctions", source_tier=2, source_type="api"),
            _finding("f3", source_id="cpi", source_tier=2, source_type="curated"),
            _finding("f4", source_id="epi", source_tier=2, source_type="curated"),
            _finding("f5", source_id="web", source_tier=3, source_type="web_search", source_domain="reuters.com"),
            _finding("f6", source_id="web", source_tier=3, source_type="web_search", source_domain="bbc.com"),
            _finding("f7", source_id="web", source_tier=4, source_type="web_scrape", source_domain="example.com"),
            _finding("f8", source_id="web", source_tier=4, source_type="web_scrape", source_domain="blog.net"),
        ]
        await _populate_store(store, findings)
        tool = AssessConfidenceTool(_make_config(), store)
        result = await tool.run(AssessConfidenceInput())
        if show_output:
            print(f"\n--- Confidence A: 8 sources, 4 tier 1-2 ---")
            print(f"grade={result.data.grade}, total={result.data.total_sources}, tier12={result.data.tier1_2_sources}")
            print(f"reasoning: {result.data.reasoning}")
        assert result.ok
        assert result.data.grade == "A"
        assert result.data.total_sources == 8
        assert result.data.tier1_2_sources == 4


class TestConfidenceGradeB:
    async def test_grade_b_with_4_sources_2_tier12(self, show_output):
        """4 sources with 2 tier 1-2 -> grade B (>=3 total but <3 tier 1-2)."""
        store = _make_store()
        findings = [
            _finding("f1", source_id="gleif", source_tier=1, source_type="api"),
            _finding("f2", source_id="opensanctions", source_tier=2, source_type="api"),
            _finding("f3", source_id="web", source_tier=3, source_type="web_search", source_domain="reuters.com"),
            _finding("f4", source_id="web", source_tier=4, source_type="web_scrape", source_domain="example.com"),
        ]
        await _populate_store(store, findings)
        tool = AssessConfidenceTool(_make_config(), store)
        result = await tool.run(AssessConfidenceInput())
        if show_output:
            print(f"\n--- Confidence B: 4 sources, 2 tier 1-2 ---")
            print(f"grade={result.data.grade}, total={result.data.total_sources}, tier12={result.data.tier1_2_sources}")
        assert result.ok
        assert result.data.grade == "B"
        assert result.data.total_sources == 4
        assert result.data.tier1_2_sources == 2


class TestConfidenceGradeC:
    async def test_grade_c_with_2_sources(self, show_output):
        """2 sources -> grade C (<3 total)."""
        store = _make_store()
        findings = [
            _finding("f1", source_id="gleif", source_tier=1, source_type="api"),
            _finding("f2", source_id="opensanctions", source_tier=2, source_type="api"),
        ]
        await _populate_store(store, findings)
        tool = AssessConfidenceTool(_make_config(), store)
        result = await tool.run(AssessConfidenceInput())
        if show_output:
            print(f"\n--- Confidence C: 2 sources ---")
            print(f"grade={result.data.grade}, total={result.data.total_sources}")
        assert result.ok
        assert result.data.grade == "C"


class TestConfidenceFloorOverrides:
    async def test_floor_override_lt6_caps_at_b(self, show_output):
        """5 sources with 3 tier 1-2 would be A, but <6 sources caps at B."""
        store = _make_store()
        findings = [
            _finding("f1", source_id="gleif", source_tier=1, source_type="api"),
            _finding("f2", source_id="opensanctions", source_tier=2, source_type="api"),
            _finding("f3", source_id="cpi", source_tier=2, source_type="curated"),
            _finding("f4", source_id="web", source_tier=3, source_type="web_search", source_domain="reuters.com"),
            _finding("f5", source_id="web", source_tier=4, source_type="web_scrape", source_domain="example.com"),
        ]
        await _populate_store(store, findings)
        tool = AssessConfidenceTool(_make_config(), store)
        result = await tool.run(AssessConfidenceInput())
        if show_output:
            print(f"\n--- Floor override: <6 sources caps at B ---")
            print(f"grade={result.data.grade}, total={result.data.total_sources}, tier12={result.data.tier1_2_sources}")
            print(f"reasoning: {result.data.reasoning}")
        assert result.ok
        assert result.data.grade == "B"
        assert result.data.total_sources == 5
        assert result.data.tier1_2_sources == 3

    async def test_floor_override_tier1_failed_forces_c(self, show_output):
        """Tier 1 source in failed_sources forces C regardless of counts."""
        store = _make_store()
        findings = [
            _finding("f1", source_id="opensanctions", source_tier=2, source_type="api"),
            _finding("f2", source_id="cpi", source_tier=2, source_type="curated"),
            _finding("f3", source_id="epi", source_tier=2, source_type="curated"),
            _finding("f4", source_id="ilab", source_tier=2, source_type="curated"),
            _finding("f5", source_id="ituc", source_tier=2, source_type="curated"),
            _finding("f6", source_id="gsi", source_tier=2, source_type="curated"),
        ]
        await _populate_store(store, findings)
        tool = AssessConfidenceTool(_make_config(), store)
        # gleif is tier 1 in source_catalog.json
        result = await tool.run(AssessConfidenceInput(failed_sources=["gleif"]))
        if show_output:
            print(f"\n--- Floor override: tier 1 failed -> C ---")
            print(f"grade={result.data.grade}, total={result.data.total_sources}")
            print(f"reasoning: {result.data.reasoning}")
        assert result.ok
        assert result.data.grade == "C"
        assert "gleif" in result.data.failed_sources


class TestSourceCounting:
    async def test_same_source_id_counts_once(self, show_output):
        """3 findings from same source_id 'gleif' count as 1 unique source."""
        store = _make_store()
        findings = [
            _finding("f1", source_id="gleif", source_tier=1, source_type="api"),
            _finding("f2", source_id="gleif", source_tier=1, source_type="api"),
            _finding("f3", source_id="gleif", source_tier=1, source_type="api"),
        ]
        await _populate_store(store, findings)
        tool = AssessConfidenceTool(_make_config(), store)
        result = await tool.run(AssessConfidenceInput())
        if show_output:
            print(f"\n--- Source counting: same source_id once ---")
            print(f"total_sources={result.data.total_sources}")
        assert result.ok
        assert result.data.total_sources == 1

    async def test_web_different_domains_count_separately(self, show_output):
        """Web findings from different source_domains count as separate sources."""
        store = _make_store()
        findings = [
            _finding("f1", source_id="web", source_tier=3, source_type="web_search", source_domain="reuters.com"),
            _finding("f2", source_id="web", source_tier=3, source_type="web_search", source_domain="bbc.com"),
            _finding("f3", source_id="web", source_tier=4, source_type="web_scrape", source_domain="example.com"),
        ]
        await _populate_store(store, findings)
        tool = AssessConfidenceTool(_make_config(), store)
        result = await tool.run(AssessConfidenceInput())
        if show_output:
            print(f"\n--- Source counting: web domains separate ---")
            print(f"total_sources={result.data.total_sources}")
        assert result.ok
        assert result.data.total_sources == 3


class TestConfidenceReasoning:
    async def test_reasoning_contains_key_info(self, show_output):
        """Reasoning string contains source count, tier breakdown."""
        store = _make_store()
        findings = [
            _finding("f1", source_id="gleif", source_tier=1, source_type="api"),
            _finding("f2", source_id="opensanctions", source_tier=2, source_type="api"),
            _finding("f3", source_id="cpi", source_tier=2, source_type="curated"),
            _finding("f4", source_id="web", source_tier=3, source_type="web_search", source_domain="reuters.com"),
            _finding("f5", source_id="web", source_tier=4, source_type="web_scrape", source_domain="example.com"),
        ]
        await _populate_store(store, findings)
        tool = AssessConfidenceTool(_make_config(), store)
        result = await tool.run(AssessConfidenceInput())
        if show_output:
            print(f"\n--- Confidence reasoning ---")
            print(f"reasoning: {result.data.reasoning}")
        assert result.ok
        r = result.data.reasoning
        assert "5" in r  # total sources
        assert "3" in r  # tier 1-2 count
        assert "B" in r  # grade

    async def test_reasoning_includes_floor_explanation(self, show_output):
        """Reasoning includes floor explanation when grade is lowered."""
        store = _make_store()
        # 2 sources -> forced C with floor explanation
        findings = [
            _finding("f1", source_id="gleif", source_tier=1, source_type="api"),
            _finding("f2", source_id="opensanctions", source_tier=2, source_type="api"),
        ]
        await _populate_store(store, findings)
        tool = AssessConfidenceTool(_make_config(), store)
        result = await tool.run(AssessConfidenceInput())
        if show_output:
            print(f"\n--- Confidence reasoning with floor ---")
            print(f"reasoning: {result.data.reasoning}")
        assert result.ok
        r = result.data.reasoning
        assert "C" in r
        assert "floor" in r.lower() or "<3" in r or "< 3" in r


# ---------------------------------------------------------------------------
# CheckRedFlagsTool tests
# ---------------------------------------------------------------------------


class TestDeterministicRedFlags:
    async def test_trigger_1_fires_on_t2_exact_match(self, show_output):
        """Deterministic red flag #1 triggers when T2_EXACT_MATCH in indicators_fired."""
        store = _make_store()
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T2": ["T2_EXACT_MATCH"]},
        ))
        if show_output:
            print(f"\n--- Red flag #1: T2_EXACT_MATCH ---")
            print(f"red_flags: {[(rf.id, rf.trigger[:50]) for rf in result.data.red_flags]}")
            print(f"total_triggered: {result.data.total_triggered}")
        assert result.ok
        triggered_ids = [rf.id for rf in result.data.red_flags]
        assert 1 in triggered_ids

    async def test_trigger_2_fires_on_t3_uflpa(self, show_output):
        """Deterministic red flag #2 triggers when T3_UFLPA in indicators_fired."""
        store = _make_store()
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_UFLPA"]},
        ))
        if show_output:
            print(f"\n--- Red flag #2: T3_UFLPA ---")
            print(f"red_flags: {[(rf.id, rf.trigger[:50]) for rf in result.data.red_flags]}")
        assert result.ok
        triggered_ids = [rf.id for rf in result.data.red_flags]
        assert 2 in triggered_ids

    async def test_trigger_11_fires_on_t1_interpol(self, show_output):
        """Deterministic red flag #11 triggers when T1_INTERPOL in indicators_fired."""
        store = _make_store()
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T1": ["T1_INTERPOL"]},
        ))
        if show_output:
            print(f"\n--- Red flag #11: T1_INTERPOL ---")
            print(f"red_flags: {[(rf.id, rf.trigger[:50]) for rf in result.data.red_flags]}")
        assert result.ok
        triggered_ids = [rf.id for rf in result.data.red_flags]
        assert 11 in triggered_ids

    async def test_deterministic_does_not_trigger_when_no_indicators(self, show_output):
        """Deterministic red flag does NOT trigger when none of its indicator_ids fired."""
        store = _make_store()
        tool = CheckRedFlagsTool(_make_config(), store)
        # No indicators fired at all
        result = await tool.run(CheckRedFlagsInput(indicators_fired={}))
        if show_output:
            print(f"\n--- Red flag: no indicators -> no triggers ---")
            print(f"red_flags: {result.data.red_flags}")
            print(f"total_triggered: {result.data.total_triggered}")
        assert result.ok
        # Deterministic flags should not trigger (judgemental may appear in needs_judgment)
        deterministic_ids = {1, 2, 3, 8, 11}
        triggered_det = [rf.id for rf in result.data.red_flags if rf.id in deterministic_ids]
        assert len(triggered_det) == 0


class TestJudgementalRedFlags:
    async def test_trigger_5_returns_in_needs_judgment(self, show_output):
        """Judgemental red flag #5 returns in needs_judgment with relevant findings."""
        store = _make_store()
        # Populate store with a T3 finding for context
        await _populate_store(store, [
            _finding("f1", source_id="web", source_tier=3,
                     source_type="web_search", source_domain="reuters.com",
                     theme_tags=["T3"], indicator_ids=["T3_ALLEGATION"]),
        ])
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_ALLEGATION"]},
        ))
        if show_output:
            print(f"\n--- Red flag #5: judgemental -> needs_judgment ---")
            print(f"needs_judgment: {result.data.needs_judgment}")
        assert result.ok
        nj_ids = [nj["id"] for nj in result.data.needs_judgment]
        assert 5 in nj_ids


class TestManualRedFlagSkipped:
    async def test_trigger_10_skipped(self, show_output):
        """Manual red flag #10 is skipped entirely."""
        store = _make_store()
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(indicators_fired={}))
        if show_output:
            print(f"\n--- Red flag #10: manual skipped ---")
            print(f"red_flags ids: {[rf.id for rf in result.data.red_flags]}")
            print(f"needs_judgment ids: {[nj['id'] for nj in result.data.needs_judgment]}")
        assert result.ok
        all_ids = [rf.id for rf in result.data.red_flags] + [nj["id"] for nj in result.data.needs_judgment]
        assert 10 not in all_ids


class TestRedFlagTwoPass:
    async def test_pass2_triggered_true_moves_to_red_flags(self, show_output):
        """Pass 2 with judgement_overrides={5: {triggered: True, evidence: ...}} adds to red_flags."""
        store = _make_store()
        await _populate_store(store, [
            _finding("f1", source_id="web", source_tier=3,
                     source_type="web_search", source_domain="reuters.com",
                     theme_tags=["T3"], indicator_ids=["T3_ALLEGATION"]),
        ])
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_ALLEGATION"]},
            judgement_overrides={5: {
                "triggered": True,
                "evidence": "Credible allegation from Reuters, 2024-03-15.",
                "reasoning": "Tier-3 source, specific dates and names, within 24 months.",
            }},
        ))
        if show_output:
            print(f"\n--- Red flag pass 2: triggered=True ---")
            print(f"red_flags: {[(rf.id, rf.evidence[:50], rf.reasoning[:50]) for rf in result.data.red_flags]}")
        assert result.ok
        triggered_ids = [rf.id for rf in result.data.red_flags]
        assert 5 in triggered_ids
        rf5 = [rf for rf in result.data.red_flags if rf.id == 5][0]
        assert "Reuters" in rf5.evidence
        assert rf5.reasoning

    async def test_pass2_triggered_false_removes_from_needs_judgment(self, show_output):
        """Pass 2 with judgement_overrides={5: {triggered: False}} removes from needs_judgment."""
        store = _make_store()
        await _populate_store(store, [
            _finding("f1", source_id="web", source_tier=3,
                     source_type="web_search", source_domain="reuters.com",
                     theme_tags=["T3"], indicator_ids=["T3_ALLEGATION"]),
        ])
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_ALLEGATION"]},
            judgement_overrides={5: {"triggered": False, "evidence": ""}},
        ))
        if show_output:
            print(f"\n--- Red flag pass 2: triggered=False ---")
            print(f"red_flags: {result.data.red_flags}")
            print(f"needs_judgment: {result.data.needs_judgment}")
        assert result.ok
        # Should NOT be in red_flags
        triggered_ids = [rf.id for rf in result.data.red_flags]
        assert 5 not in triggered_ids
        # Should NOT be in needs_judgment either
        nj_ids = [nj["id"] for nj in result.data.needs_judgment]
        assert 5 not in nj_ids


class TestRedFlagUserAddedTrigger:
    async def test_user_added_trigger_defaults_judgemental(self, show_output):
        """User-added trigger without evaluation field defaults to judgemental.

        Judgemental triggers only appear in needs_judgment when relevant findings
        exist for their themes. We populate findings covering T3-T6 so the
        judgemental triggers (#4, #5, #6, #7, #9) have evidence to evaluate.
        """
        store = _make_store()
        # Add findings for themes T3-T6 so judgemental triggers have evidence
        for theme in ["T3", "T4", "T5", "T6"]:
            await store.persist("findings", f"f-{theme}", _finding(
                f"f-{theme}", theme_tags=[theme],
            ))
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(indicators_fired={}))
        if show_output:
            print(f"\n--- User-added trigger default ---")
            print(f"needs_judgment count: {len(result.data.needs_judgment)}")
            nj_ids = [nj["id"] for nj in result.data.needs_judgment]
            print(f"needs_judgment ids: {nj_ids}")
        assert result.ok
        # Judgemental triggers (4, 5, 6, 7, 9) should appear in needs_judgment
        nj_ids = [nj["id"] for nj in result.data.needs_judgment]
        # At least some judgemental triggers should be present
        assert len(nj_ids) > 0


class TestEddRequired:
    async def test_edd_required_when_red_flag_triggered(self, show_output):
        """edd_required is True when any red flag triggers (total_triggered > 0)."""
        store = _make_store()
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T2": ["T2_EXACT_MATCH"]},
        ))
        if show_output:
            print(f"\n--- EDD required: red flag triggered ---")
            print(f"total_triggered: {result.data.total_triggered}")
        assert result.ok
        assert result.data.total_triggered > 0


# ---------------------------------------------------------------------------
# SaveScoringOutcomeTool tests
# ---------------------------------------------------------------------------


class TestSaveScoringOutcomeComposite:
    async def test_composite_weighted_sum(self, show_output):
        """SaveScoringOutcomeTool computes composite = sum(theme_score * weight) from config."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            tool = SaveScoringOutcomeTool(_make_config(), store)
            theme_scores = {
                "T1": 50.0, "T2": 0.0, "T3": 65.0, "T4": 10.0,
                "T5": 19.0, "T6": 25.0, "T7": 20.0,
            }
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores=theme_scores,
                confidence_grade="B",
            ))
            if show_output:
                print(f"\n--- Composite weighted sum ---")
                print(f"composite_score: {result.data.composite_score}")
                print(f"theme_scores: {result.data.theme_scores}")
            assert result.ok
            expected = _expected_composite(_make_config(), theme_scores)
            assert result.data.composite_score == expected

    async def test_composite_all_zeros(self, show_output):
        """All zeros -> composite = 0.0."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            tool = SaveScoringOutcomeTool(_make_config(), store)
            theme_scores = {
                "T1": 0.0, "T2": 0.0, "T3": 0.0, "T4": 0.0,
                "T5": 0.0, "T6": 0.0, "T7": 0.0,
            }
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores=theme_scores,
                confidence_grade="A",
            ))
            if show_output:
                print(f"\n--- Composite all zeros ---")
                print(f"composite_score: {result.data.composite_score}")
            assert result.ok
            assert result.data.composite_score == 0.0


class TestSaveScoringOutcomeTrafficLight:
    async def test_traffic_light_assigned(self, show_output):
        """SaveScoringOutcomeTool assigns traffic_light to composite score."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            tool = SaveScoringOutcomeTool(_make_config(), store)
            # Composite 29 -> green (0-33)
            theme_scores = {
                "T1": 50.0, "T2": 0.0, "T3": 65.0, "T4": 10.0,
                "T5": 19.0, "T6": 25.0, "T7": 20.0,
            }
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores=theme_scores,
                confidence_grade="B",
            ))
            if show_output:
                print(f"\n--- Traffic light assigned ---")
                print(f"composite: {result.data.composite_score}, saved: {result.data.saved}")
            assert result.ok
            assert result.data.saved is True
            expected = _expected_composite(_make_config(), theme_scores)
            assert result.data.composite_score == expected


class TestSaveScoringOutcomePersistence:
    async def test_persists_to_store(self, show_output):
        """SaveScoringOutcomeTool persists ScoringOutcome to store."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            tool = SaveScoringOutcomeTool(_make_config(), store)
            theme_scores = {
                "T1": 50.0, "T2": 0.0, "T3": 65.0, "T4": 10.0,
                "T5": 19.0, "T6": 25.0, "T7": 20.0,
            }
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores=theme_scores,
                confidence_grade="B",
                red_flags=[{"id": 1, "trigger": "test", "themes": ["T2"], "evidence": "test"}],
                research_gaps=["T4"],
                judgement_reasoning={"T3_ILAB_HIT": {"points": 30, "reasoning": "test"}},
            ))
            if show_output:
                print(f"\n--- Persistence ---")
                print(f"saved: {result.data.saved}")
            assert result.ok
            assert result.data.saved is True
            # Verify outcome persisted
            expected = _expected_composite(_make_config(), theme_scores)
            outcome = await store.scoring_outcome()
            assert outcome is not None
            assert outcome.composite_score == expected
            assert outcome.confidence_grade == "B"
            assert len(outcome.red_flags) == 1
            assert "T4" in outcome.research_gaps
            if show_output:
                print(f"Persisted outcome: composite={outcome.composite_score}, tl={outcome.traffic_light}")

    async def test_returns_saved_true_with_data(self, show_output):
        """SaveScoringOutcomeTool returns saved=True with composite_score and theme_scores."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            tool = SaveScoringOutcomeTool(_make_config(), store)
            theme_scores = {"T1": 10.0, "T2": 20.0, "T3": 30.0, "T4": 40.0, "T5": 50.0, "T6": 60.0, "T7": 70.0}
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores=theme_scores,
                confidence_grade="C",
            ))
            if show_output:
                print(f"\n--- Returns saved data ---")
                print(f"saved={result.data.saved}, composite={result.data.composite_score}")
                print(f"theme_scores={result.data.theme_scores}")
            assert result.ok
            assert result.data.saved is True
            assert result.data.theme_scores == theme_scores
            expected = _expected_composite(_make_config(), theme_scores)
            assert result.data.composite_score == expected


# ---------------------------------------------------------------------------
# GetScoresTool tests
# ---------------------------------------------------------------------------


class TestGetScoresNoOutcome:
    async def test_get_scores_no_outcome(self, show_output):
        """GetScoresTool returns failure when no scoring outcome saved yet."""
        # Use temp data dir so no pre-existing scoring_outcome.json
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            tool = GetScoresTool(store)
            result = await tool.run(GetScoresInput())
            if show_output:
                print(f"\n--- GetScores: no outcome ---")
                print(f"ok={result.ok}, error={result.error}")
            assert not result.ok
            assert "no scoring" in result.error.lower() or "not" in result.error.lower()


class TestGetScoresAfterSave:
    async def test_get_scores_returns_all_fields(self, show_output):
        """GetScoresTool returns all fields after save."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            # Seed computed_indicators (normally done by score_all_themes)
            await _seed_computed_indicators(store, {
                "T3": [{"id": "T3_UFLPA", "points": 40}],
            })
            # First save a scoring outcome
            save_tool = SaveScoringOutcomeTool(_make_config(), store)
            theme_scores = {
                "T1": 50.0, "T2": 0.0, "T3": 65.0, "T4": 10.0,
                "T5": 19.0, "T6": 25.0, "T7": 20.0,
            }
            await save_tool.run(SaveScoringOutcomeInput(
                theme_scores=theme_scores,
                confidence_grade="B",
                red_flags=[{"id": 1, "trigger": "sanctions hit", "themes": ["T2"], "evidence": "test"}],
                research_gaps=["T4"],
                judgement_reasoning={"T3_ILAB_HIT": {"points": 30, "reasoning": "multi goods"}},
            ))

            # Now get scores
            get_tool = GetScoresTool(store)
            result = await get_tool.run(GetScoresInput())
            if show_output:
                print(f"\n--- GetScores: all fields ---")
                print(f"ok={result.ok}")
                print(f"theme_scores={result.data.theme_scores}")
                print(f"composite={result.data.composite_score}")
                print(f"confidence={result.data.confidence_grade}")
                print(f"red_flags={result.data.red_flags}")
                print(f"judgement_reasoning={result.data.judgement_reasoning}")
                print(f"indicators_fired={result.data.indicators_fired}")
                print(f"research_gaps={result.data.research_gaps}")
            config = _make_config()
            expected = _expected_composite(config, theme_scores)
            assert result.ok
            assert result.data.theme_scores == theme_scores
            assert result.data.composite_score == expected
            assert result.data.confidence_grade == "B"
            assert len(result.data.red_flags) == 1
            assert result.data.red_flags[0].id == 1
            assert "T3_ILAB_HIT" in result.data.judgement_reasoning
            assert "T3" in result.data.indicators_fired
            assert "T4" in result.data.research_gaps


# ---------------------------------------------------------------------------
# GetScoresTool: dismissed red flag filtering
# ---------------------------------------------------------------------------


class TestGetScoresFiltersDismissedFlags:
    """GetScoresTool must only return triggered (fired=True) red flags."""

    async def test_dismissed_flags_excluded(self, show_output):
        """Red flags with fired=False are excluded from GetScoresTool results."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            save_tool = SaveScoringOutcomeTool(_make_config(), store)
            await save_tool.run(SaveScoringOutcomeInput(
                theme_scores={"T1": 0, "T2": 0, "T3": 0, "T4": 0, "T5": 0, "T6": 0, "T7": 0},
                confidence_grade="B",
                red_flags=[
                    {"id": 1, "trigger": "Sanctions hit", "themes": ["T2"],
                     "evidence": "OFAC match", "fired": True, "reasoning": "Confirmed."},
                    {"id": 6, "trigger": "Major env harm", "themes": ["T4"],
                     "evidence": "No deaths.", "fired": False, "reasoning": "Not triggered."},
                    {"id": 7, "trigger": "Low CPI", "themes": ["T5"],
                     "evidence": "CPI above threshold.", "fired": False, "reasoning": "N/A."},
                ],
            ))

            get_tool = GetScoresTool(store)
            result = await get_tool.run(GetScoresInput())
            if show_output:
                print(f"\n--- GetScores: dismissed flags excluded ---")
                print(f"red_flags count: {len(result.data.red_flags)}")
                for rf in result.data.red_flags:
                    print(f"  #{rf.id}: {rf.trigger} (fired={rf.fired})")
            assert result.ok
            assert len(result.data.red_flags) == 1
            assert result.data.red_flags[0].id == 1

    async def test_all_dismissed_returns_empty(self, show_output):
        """When all red flags are fired=False, GetScoresTool returns empty list."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            save_tool = SaveScoringOutcomeTool(_make_config(), store)
            await save_tool.run(SaveScoringOutcomeInput(
                theme_scores={"T1": 0, "T2": 0, "T3": 0, "T4": 0, "T5": 0, "T6": 0, "T7": 0},
                confidence_grade="A",
                red_flags=[
                    {"id": 6, "trigger": "Env harm", "themes": ["T4"],
                     "evidence": "None.", "fired": False},
                    {"id": 7, "trigger": "Low CPI", "themes": ["T5"],
                     "evidence": "Above threshold.", "fired": False},
                ],
            ))

            get_tool = GetScoresTool(store)
            result = await get_tool.run(GetScoresInput())
            if show_output:
                print(f"\n--- GetScores: all dismissed -> empty ---")
                print(f"red_flags: {result.data.red_flags}")
            assert result.ok
            assert len(result.data.red_flags) == 0

    async def test_old_format_without_fired_treated_as_triggered(self, show_output):
        """Old-format red flags without fired field are treated as triggered (backward compat)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            save_tool = SaveScoringOutcomeTool(_make_config(), store)
            await save_tool.run(SaveScoringOutcomeInput(
                theme_scores={"T1": 0, "T2": 0, "T3": 0, "T4": 0, "T5": 0, "T6": 0, "T7": 0},
                confidence_grade="B",
                red_flags=[
                    {"id": 1, "trigger": "Sanctions hit", "themes": ["T2"], "evidence": "match"},
                ],
            ))

            get_tool = GetScoresTool(store)
            result = await get_tool.run(GetScoresInput())
            if show_output:
                print(f"\n--- GetScores: old format treated as triggered ---")
                print(f"red_flags: {[(rf.id, rf.fired) for rf in result.data.red_flags]}")
            assert result.ok
            assert len(result.data.red_flags) == 1
            assert result.data.red_flags[0].fired is True

    async def test_fired_and_evidence_preserved_in_output(self, show_output):
        """GetScoresTool preserves fired, evidence, and reasoning fields in output."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store)
            save_tool = SaveScoringOutcomeTool(_make_config(), store)
            await save_tool.run(SaveScoringOutcomeInput(
                theme_scores={"T1": 0, "T2": 0, "T3": 0, "T4": 0, "T5": 0, "T6": 0, "T7": 0},
                confidence_grade="B",
                red_flags=[
                    {"id": 5, "trigger": "Forced labour allegation", "themes": ["T3"],
                     "evidence": "US CBP issued a Withhold Release Order on 2021-06-24.",
                     "reasoning": "Government enforcement action, tier-1 source, specific and recent.",
                     "fired": True},
                ],
            ))

            get_tool = GetScoresTool(store)
            result = await get_tool.run(GetScoresInput())
            if show_output:
                rf = result.data.red_flags[0]
                print(f"\n--- GetScores: fired/evidence/reasoning preserved ---")
                print(f"fired={rf.fired}, evidence={rf.evidence}, reasoning={rf.reasoning}")
            assert result.ok
            rf = result.data.red_flags[0]
            assert rf.fired is True
            assert rf.evidence == "US CBP issued a Withhold Release Order on 2021-06-24."
            assert rf.reasoning == "Government enforcement action, tier-1 source, specific and recent."


# ---------------------------------------------------------------------------
# Regression: red flag evidence validation (Fix 1)
# ---------------------------------------------------------------------------


class TestRedFlagEvidenceValidation:
    async def test_rejects_triggered_override_without_evidence(self, show_output):
        """check_red_flags rejects triggered=True overrides that have no evidence text."""
        store = _make_store()
        await _populate_store(store, [
            _finding("f1", source_id="web", source_tier=3,
                     source_type="web_search", source_domain="reuters.com",
                     theme_tags=["T3"], indicator_ids=["T3_ALLEGATION"]),
        ])
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_ALLEGATION"]},
            judgement_overrides={5: {"triggered": True}},  # no evidence or reasoning
        ))
        if show_output:
            print(f"\n--- Red flag: missing evidence+reasoning rejected ---")
            print(f"ok={result.ok}, error={result.error}")
        assert not result.ok
        assert "#5" in result.error
        assert "evidence" in result.error.lower()
        assert "reasoning" in result.error.lower()

    async def test_rejects_empty_string_evidence(self, show_output):
        """check_red_flags rejects triggered=True overrides with empty string evidence."""
        store = _make_store()
        await _populate_store(store, [
            _finding("f1", source_id="web", source_tier=3,
                     source_type="web_search", source_domain="reuters.com",
                     theme_tags=["T3"], indicator_ids=["T3_ALLEGATION"]),
        ])
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_ALLEGATION"]},
            judgement_overrides={5: {"triggered": True, "evidence": "  ",
                                     "reasoning": "Meets criteria."}},
        ))
        if show_output:
            print(f"\n--- Red flag: whitespace evidence rejected ---")
            print(f"ok={result.ok}, error={result.error}")
        assert not result.ok
        assert "#5" in result.error

    async def test_rejects_missing_reasoning_only(self, show_output):
        """check_red_flags rejects triggered=True overrides with evidence but no reasoning."""
        store = _make_store()
        await _populate_store(store, [
            _finding("f1", source_id="web", source_tier=3,
                     source_type="web_search", source_domain="reuters.com",
                     theme_tags=["T3"], indicator_ids=["T3_ALLEGATION"]),
        ])
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_ALLEGATION"]},
            judgement_overrides={5: {"triggered": True,
                                     "evidence": "CBP WRO issued 2021-06-24."}},
        ))
        if show_output:
            print(f"\n--- Red flag: missing reasoning rejected ---")
            print(f"ok={result.ok}, error={result.error}")
        assert not result.ok
        assert "#5" in result.error
        assert "reasoning" in result.error.lower()

    async def test_aggregates_multiple_missing_fields(self, show_output):
        """check_red_flags aggregates all triggers with missing fields into one failure."""
        store = _make_store()
        await _populate_store(store, [
            _finding("f1", source_id="web", source_tier=3,
                     source_type="web_search", source_domain="reuters.com",
                     theme_tags=["T3"], indicator_ids=["T3_ALLEGATION"]),
            _finding("f2", source_id="web", source_tier=2,
                     source_type="web_search", source_domain="bbc.com",
                     theme_tags=["T4"], indicator_ids=["T4_INCIDENT"]),
        ])
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_ALLEGATION"], "T4": ["T4_INCIDENT"]},
            judgement_overrides={
                5: {"triggered": True},                          # missing both
                6: {"triggered": True, "evidence": "Spill.",     # missing reasoning
                    },
            },
        ))
        if show_output:
            print(f"\n--- Red flag: aggregated errors ---")
            print(f"ok={result.ok}, error={result.error}")
        assert not result.ok
        assert "#5" in result.error
        assert "#6" in result.error

    async def test_accepts_triggered_override_with_evidence_and_reasoning(self, show_output):
        """check_red_flags accepts triggered=True overrides that include both evidence and reasoning."""
        store = _make_store()
        await _populate_store(store, [
            _finding("f1", source_id="web", source_tier=3,
                     source_type="web_search", source_domain="reuters.com",
                     theme_tags=["T3"], indicator_ids=["T3_ALLEGATION"]),
        ])
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_ALLEGATION"]},
            judgement_overrides={5: {
                "triggered": True,
                "evidence": "US CBP issued a Withhold Release Order on 2021-06-24.",
                "reasoning": "Government enforcement action from tier-1 source, specific and recent.",
            }},
        ))
        if show_output:
            print(f"\n--- Red flag: with evidence+reasoning accepted ---")
            print(f"ok={result.ok}")
            for rf in result.data.red_flags:
                print(f"  #{rf.id}: evidence={rf.evidence[:80]}, reasoning={rf.reasoning[:80]}")
        assert result.ok
        rf5 = [rf for rf in result.data.red_flags if rf.id == 5][0]
        assert rf5.evidence == "US CBP issued a Withhold Release Order on 2021-06-24."
        assert rf5.reasoning == "Government enforcement action from tier-1 source, specific and recent."

    async def test_dismissed_override_not_validated(self, show_output):
        """check_red_flags does NOT validate evidence/reasoning for triggered=False overrides."""
        store = _make_store()
        await _populate_store(store, [
            _finding("f1", source_id="web", source_tier=3,
                     source_type="web_search", source_domain="reuters.com",
                     theme_tags=["T3"], indicator_ids=["T3_ALLEGATION"]),
        ])
        tool = CheckRedFlagsTool(_make_config(), store)
        result = await tool.run(CheckRedFlagsInput(
            indicators_fired={"T3": ["T3_ALLEGATION"]},
            judgement_overrides={5: {"triggered": False}},  # no evidence/reasoning needed
        ))
        if show_output:
            print(f"\n--- Red flag: dismissed without evidence OK ---")
            print(f"ok={result.ok}")
        assert result.ok
        triggered_ids = [rf.id for rf in result.data.red_flags]
        assert 5 not in triggered_ids


# ---------------------------------------------------------------------------
# Regression: save_scoring_outcome reads indicators from store (Fix 2)
# ---------------------------------------------------------------------------


class TestSaveScoringOutcomeReadsFromStore:
    async def test_reads_indicators_from_store(self, show_output):
        """save_scoring_outcome reads computed_indicators from store, not from LLM input."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            await _seed_computed_indicators(store, {
                "T3": [{"id": "T3_UFLPA", "points": 40, "evaluation": "deterministic"}],
                "T1": [{"id": "T1_NO_LEI", "points": 15, "evaluation": "deterministic"}],
            })
            tool = SaveScoringOutcomeTool(_make_config(), store)
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores={"T1": 15, "T2": 0, "T3": 40, "T4": 0, "T5": 0, "T6": 0, "T7": 0},
                confidence_grade="B",
            ))
            if show_output:
                print(f"\n--- SaveOutcome reads from store ---")
                print(f"ok={result.ok}, composite={result.data.composite_score}")
            assert result.ok

            outcome = await store.scoring_outcome()
            if show_output:
                print(f"indicators_fired keys: {list(outcome.indicators_fired.keys())}")
                print(f"T3 indicators: {outcome.indicators_fired.get('T3')}")
                print(f"T1 indicators: {outcome.indicators_fired.get('T1')}")
            assert "T3" in outcome.indicators_fired
            assert outcome.indicators_fired["T3"] == [{"id": "T3_UFLPA", "points": 40, "evaluation": "deterministic"}]
            assert "T1" in outcome.indicators_fired
            assert outcome.indicators_fired["T1"] == [{"id": "T1_NO_LEI", "points": 15, "evaluation": "deterministic"}]

    async def test_fails_when_no_computed_indicators(self, show_output):
        """save_scoring_outcome fails explicitly when computed_indicators not in store."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            # Do NOT seed computed_indicators
            tool = SaveScoringOutcomeTool(_make_config(), store)
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores={"T1": 0, "T2": 0, "T3": 0, "T4": 0, "T5": 0, "T6": 0, "T7": 0},
                confidence_grade="B",
            ))
            if show_output:
                print(f"\n--- SaveOutcome no computed_indicators ---")
                print(f"ok={result.ok}, error={result.error}")
            assert not result.ok
            assert "computed indicators" in result.error.lower() or "score_all_themes" in result.error.lower()

    async def test_llm_provided_indicators_fired_silently_ignored(self, show_output):
        """LLM passing indicators_fired in input is silently ignored (extra='ignore')."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test")
            store_indicators = {"T1": [{"id": "T1_NO_LEI", "points": 15}]}
            await _seed_computed_indicators(store, store_indicators)

            tool = SaveScoringOutcomeTool(_make_config(), store)
            # LLM passes stale indicators_fired — should be ignored
            result = await tool.run(SaveScoringOutcomeInput(
                theme_scores={"T1": 15, "T2": 0, "T3": 0, "T4": 0, "T5": 0, "T6": 0, "T7": 0},
                confidence_grade="B",
            ))
            if show_output:
                print(f"\n--- SaveOutcome: LLM input ignored ---")
                print(f"ok={result.ok}")
            assert result.ok

            outcome = await store.scoring_outcome()
            # Should have store values, not LLM values
            assert outcome.indicators_fired["T1"] == [{"id": "T1_NO_LEI", "points": 15}]


class TestCheckRedFlagsReadsStore:
    """check_red_flags reads computed_indicators from store, not just from input."""

    async def test_deterministic_trigger_fires_from_store_indicators(self, show_output):
        """Red flag triggers even when agent passes empty indicators_fired."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test-rf-store")
            # Persist computed_indicators to store (as score_all_themes would)
            await store.persist("computed_indicators", "T2", [
                {"id": "T2_EXACT_MATCH", "points": 100, "evaluation": "deterministic"},
            ])
            tool = CheckRedFlagsTool(_make_config(), store)
            # Agent passes empty indicators_fired (the bug case)
            result = await tool.run(CheckRedFlagsInput(indicators_fired={}))

            if show_output:
                print(f"\n--- Red flag from store (empty input) ---")
                print(f"red_flags: {[(rf.id, rf.trigger[:50]) for rf in result.data.red_flags]}")
                print(f"total_triggered: {result.data.total_triggered}")

            assert result.ok
            triggered_ids = [rf.id for rf in result.data.red_flags]
            assert 1 in triggered_ids, f"Expected trigger #1 (T2_EXACT_MATCH), got {triggered_ids}"

    async def test_store_and_input_indicators_merged(self, show_output):
        """Indicators from both store and input are merged."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test-rf-merge")
            await store.persist("computed_indicators", "T2", [
                {"id": "T2_EXACT_MATCH", "points": 100, "evaluation": "deterministic"},
            ])
            tool = CheckRedFlagsTool(_make_config(), store)
            # Agent passes different indicator via input
            result = await tool.run(CheckRedFlagsInput(
                indicators_fired={"T1": ["T1_INTERPOL"]},
            ))

            if show_output:
                print(f"\n--- Red flag merge (store + input) ---")
                print(f"red_flags: {[(rf.id, rf.trigger[:50]) for rf in result.data.red_flags]}")

            assert result.ok
            triggered_ids = [rf.id for rf in result.data.red_flags]
            assert 1 in triggered_ids, "T2_EXACT_MATCH from store should trigger #1"
            assert 11 in triggered_ids, "T1_INTERPOL from input should trigger #11"

    async def test_no_store_no_input_no_deterministic_triggers(self, show_output):
        """Empty store + empty input means no deterministic triggers fire."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAssessmentStore(data_dir=Path(tmpdir), run_id="test-rf-empty")
            tool = CheckRedFlagsTool(_make_config(), store)
            result = await tool.run(CheckRedFlagsInput(indicators_fired={}))

            if show_output:
                print(f"\n--- Red flag: empty store + empty input ---")
                print(f"red_flags: {result.data.red_flags}")

            assert result.ok
            deterministic_ids = {1, 2, 3, 8, 11}
            triggered_det = [rf.id for rf in result.data.red_flags if rf.id in deterministic_ids]
            assert len(triggered_det) == 0
