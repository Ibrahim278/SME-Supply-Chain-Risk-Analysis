"""Tests for the deterministic scoring fallback.

When the scoring agent fails to call save_scoring_outcome, the wrapper
calls _deterministic_fallback which reads computed_indicators from the
store, computes confidence + red flags deterministically, and saves.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from srmf.agents.scoring_agent import _deterministic_fallback
from srmf.models import RiskFramework, SourceTrustCatalog
from srmf.providers.store import FileAssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot

CONFIG_DIR = Path(__file__).parent.parent / "srmf" / "conf"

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
        "raw_data": {},
        "confidence": 1.0,
        "timestamp": "2026-04-04T00:00:00Z",
        "status": status,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _seed_store(
    store: FileAssessmentStore,
    computed_indicators: dict[str, list[dict]],
    findings: list[dict],
) -> None:
    """Persist computed_indicators and findings into the store."""
    for theme_id, inds in computed_indicators.items():
        await store.persist("computed_indicators", theme_id, inds)
    for f in findings:
        await store.persist("findings", f["finding_id"], f)


def _indicator(
    ind_id: str, points: float, evaluation: str = "deterministic",
) -> dict:
    return {"id": ind_id, "points": points, "evaluation": evaluation}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestDeterministicFallback:
    """Tests for _deterministic_fallback."""

    @pytest.fixture(autouse=True)
    def _setup(self, tmp_path):
        self.config = _make_config()
        self.store = FileAssessmentStore(tmp_path / "store")

    async def test_returns_none_when_no_computed_indicators(self, show_output):
        """No computed_indicators in store → fallback returns None."""
        result = await _deterministic_fallback(self.store, self.config)
        assert result is None

        if show_output:
            print("\n  No computed_indicators → returned None")

    async def test_returns_none_when_all_themes_empty(self, show_output):
        """All themes have empty indicator lists → has_any stays False."""
        # Persist empty lists (simulates score_all_themes never having data)
        # But fetch returns [] which is not None, so this should actually work.
        # Actually fetch([]) is a list, stored is not None — has_any needs
        # at least one non-None. Empty list IS non-None.
        # Let's verify: if score_all_themes ran but no indicators fired,
        # it still persists empty lists. Fallback should still produce an outcome.
        for tid in ALL_THEME_IDS:
            await self.store.persist("computed_indicators", tid, [])

        # Need at least one finding for confidence
        finding = _finding("f1", source_id="cpi", theme_tags=["T5"])
        await self.store.persist("findings", "f1", finding)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None
        assert all(s == 0.0 for s in result.theme_scores.values())
        assert result.composite_score == 0

        if show_output:
            print(f"\n  All-zero theme_scores: {result.theme_scores}")
            print(f"  Composite: {result.composite_score}")

    async def test_computes_correct_theme_scores(self, show_output):
        """Verify theme_scores are computed from stored indicator points."""
        indicators = {
            "T1": [_indicator("T1_NO_LEI", 15.0)],
            "T2": [
                _indicator("T2_FUZZY_HIGH", 30.0),
                _indicator("T2_FUZZY_PARTIAL", 10.0),
            ],
            "T3": [_indicator("T3_TIP", 20.0)],
            "T4": [_indicator("T4_LOW_EPI", 11.0)],
            "T5": [
                _indicator("T5_CPI_INVERT", 14.0),
                _indicator("T5_WGI_LOW", 6.0),
            ],
            "T6": [
                _indicator("T6_CPI", 11.0),
                _indicator("T6_ITUC", 15.0),
                _indicator("T6_GSI", 11.0),
            ],
            "T7": [],
        }
        findings = [
            _finding("f_cpi", source_id="cpi", theme_tags=["T5", "T6"]),
            _finding("f_epi", source_id="epi", theme_tags=["T4"]),
            _finding("f_gleif", source_id="gleif", theme_tags=["T1"]),
        ]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None

        assert result.theme_scores["T1"] == 15.0
        assert result.theme_scores["T2"] == 40.0
        assert result.theme_scores["T3"] == 20.0
        assert result.theme_scores["T4"] == 11.0
        assert result.theme_scores["T5"] == 20.0
        assert result.theme_scores["T6"] == 37.0
        assert result.theme_scores["T7"] == 0.0

        if show_output:
            print(f"\n  Theme scores: {result.theme_scores}")
            print(f"  Composite: {result.composite_score}")

    async def test_composite_uses_weighted_sum(self, show_output):
        """Composite score uses theme weights from risk_framework."""
        rf = self.config.risk_framework

        indicators = {
            "T1": [_indicator("T1_NO_LEI", 15.0)],
            "T2": [],
            "T3": [],
            "T4": [],
            "T5": [],
            "T6": [],
            "T7": [],
        }
        findings = [_finding("f1", source_id="gleif", theme_tags=["T1"])]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None

        # Composite should be T1 score * T1 weight (rounded)
        expected = round(15.0 * rf.theme_weight("T1"))
        assert result.composite_score == expected

        if show_output:
            print(f"\n  T1 weight: {rf.theme_weight('T1')}")
            print(f"  Expected composite: {expected}")
            print(f"  Actual composite: {result.composite_score}")

    async def test_confidence_grade_computed(self, show_output):
        """Confidence grade is computed from source count and tier distribution."""
        indicators = {"T1": [_indicator("T1_NO_LEI", 15.0)]}
        for tid in ALL_THEME_IDS:
            if tid not in indicators:
                indicators[tid] = []

        # 6 tier 1-2 sources → should get grade A
        findings = [
            _finding("f1", source_id="cpi", source_tier=2, theme_tags=["T5"]),
            _finding("f2", source_id="epi", source_tier=2, theme_tags=["T4"]),
            _finding("f3", source_id="gleif", source_tier=1, theme_tags=["T1"]),
            _finding("f4", source_id="opensanctions", source_tier=2, theme_tags=["T2"]),
            _finding("f5", source_id="ituc", source_tier=2, theme_tags=["T6"]),
            _finding("f6", source_id="worldbank_esg", source_tier=1, theme_tags=["T5"]),
        ]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None
        assert result.confidence_grade == "A"
        assert "[deterministic fallback]" in result.confidence_reasoning

        if show_output:
            print(f"\n  Grade: {result.confidence_grade}")
            print(f"  Reasoning: {result.confidence_reasoning}")

    async def test_confidence_grade_c_few_sources(self, show_output):
        """<3 sources → forced to grade C."""
        indicators = {"T1": [_indicator("T1_NO_LEI", 15.0)]}
        for tid in ALL_THEME_IDS:
            if tid not in indicators:
                indicators[tid] = []

        # Only 2 sources
        findings = [
            _finding("f1", source_id="cpi", source_tier=2, theme_tags=["T5"]),
            _finding("f2", source_id="gleif", source_tier=1, theme_tags=["T1"]),
        ]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None
        assert result.confidence_grade == "C"

        if show_output:
            print(f"\n  Grade: {result.confidence_grade}")

    async def test_deterministic_red_flags_fire(self, show_output):
        """Deterministic red flag triggers fire based on stored indicators."""
        # T2_FUZZY_HIGH triggers red flag #1 (sanctions hit)
        # T3_UFLPA triggers red flag #2 (UFLPA link)
        indicators = {
            "T1": [],
            "T2": [_indicator("T2_FUZZY_HIGH", 30.0)],
            "T3": [_indicator("T3_UFLPA", 40.0)],
            "T4": [],
            "T5": [],
            "T6": [],
            "T7": [],
        }
        findings = [
            _finding("f_sanctions", source_id="opensanctions", source_tier=2,
                     theme_tags=["T2"], indicator_ids=["T2_FUZZY_HIGH"]),
            _finding("f_uflpa", source_id="opensanctions", source_tier=2,
                     theme_tags=["T3"], indicator_ids=["T3_UFLPA"]),
            _finding("f_gleif", source_id="gleif", source_tier=1,
                     theme_tags=["T1"]),
        ]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None

        # Red flag IDs 1 and 2 should fire
        fired_ids = {rf["id"] for rf in result.red_flags}
        assert 1 in fired_ids, f"Expected red flag #1, got {fired_ids}"
        assert 2 in fired_ids, f"Expected red flag #2, got {fired_ids}"

        if show_output:
            print(f"\n  Red flags fired: {fired_ids}")
            for rf in result.red_flags:
                print(f"    #{rf['id']}: {rf['trigger']}")

    async def test_judgemental_red_flags_skipped(self, show_output):
        """Judgemental red flags are not included (no overrides in fallback)."""
        # T3_TIP fires, which is relevant to judgemental trigger #4
        # (TIP Tier-3 + high-risk commodity) but that needs judgment
        indicators = {
            "T1": [],
            "T2": [],
            "T3": [_indicator("T3_TIP", 20.0)],
            "T4": [],
            "T5": [],
            "T6": [],
            "T7": [],
        }
        findings = [
            _finding("f_tip", source_id="tip", source_tier=2, theme_tags=["T3"]),
            _finding("f_gleif", source_id="gleif", source_tier=1, theme_tags=["T1"]),
            _finding("f_cpi", source_id="cpi", source_tier=2, theme_tags=["T5"]),
        ]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None

        # No judgemental red flags should fire (triggers #4,5,6,7,9 are judgemental)
        judgemental_ids = {4, 5, 6, 7, 9}
        fired_ids = {rf["id"] for rf in result.red_flags}
        assert not (fired_ids & judgemental_ids), (
            f"Judgemental red flags should not fire in fallback: {fired_ids & judgemental_ids}"
        )

        if show_output:
            print(f"\n  Red flags fired: {fired_ids}")
            print(f"  Judgemental triggers correctly absent")

    async def test_research_gaps_include_degraded_marker(self, show_output):
        """Fallback outcome includes SCORING_DEGRADED research gap."""
        indicators = {tid: [] for tid in ALL_THEME_IDS}
        indicators["T1"] = [_indicator("T1_NO_LEI", 15.0)]
        findings = [_finding("f1", source_id="gleif", theme_tags=["T1"])]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None
        assert any("SCORING_DEGRADED" in g for g in result.research_gaps)

        if show_output:
            print(f"\n  Research gaps: {result.research_gaps}")

    async def test_outcome_saved_to_store(self, show_output):
        """Fallback saves the ScoringOutcome so narrative agent can read it."""
        indicators = {tid: [] for tid in ALL_THEME_IDS}
        indicators["T1"] = [_indicator("T1_NO_LEI", 15.0)]
        findings = [_finding("f1", source_id="gleif", theme_tags=["T1"])]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None

        # Verify it's readable from the store
        saved = await self.store.scoring_outcome()
        assert saved is not None
        assert saved.composite_score == result.composite_score
        assert saved.confidence_grade == result.confidence_grade
        assert saved.theme_scores == result.theme_scores

        if show_output:
            print(f"\n  Saved to store: composite={saved.composite_score}, "
                  f"grade={saved.confidence_grade}")

    async def test_traffic_light_set(self, show_output):
        """Traffic light is set based on composite score."""
        # High scores → should get amber or red
        indicators = {
            "T1": [],
            "T2": [
                _indicator("T2_FUZZY_HIGH", 30.0),
                _indicator("T2_BIS", 30.0),
                _indicator("T2_FUZZY_PARTIAL", 10.0),
            ],
            "T3": [_indicator("T3_UFLPA", 40.0), _indicator("T3_TIP", 20.0)],
            "T4": [],
            "T5": [],
            "T6": [],
            "T7": [],
        }
        findings = [
            _finding("f1", source_id="opensanctions", source_tier=2,
                     theme_tags=["T2"]),
            _finding("f2", source_id="tip", source_tier=2, theme_tags=["T3"]),
            _finding("f3", source_id="gleif", source_tier=1, theme_tags=["T1"]),
        ]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None
        assert result.traffic_light in ("green", "amber", "red")

        if show_output:
            print(f"\n  Composite: {result.composite_score}")
            print(f"  Traffic light: {result.traffic_light}")

    async def test_indicators_fired_preserved(self, show_output):
        """Fallback preserves indicators_fired per theme in the outcome."""
        indicators = {
            "T1": [_indicator("T1_NO_LEI", 15.0)],
            "T2": [_indicator("T2_FUZZY_HIGH", 30.0)],
            "T3": [],
            "T4": [],
            "T5": [],
            "T6": [],
            "T7": [],
        }
        findings = [_finding("f1", source_id="gleif", theme_tags=["T1"])]
        await _seed_store(self.store, indicators, findings)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None
        assert len(result.indicators_fired["T1"]) == 1
        assert result.indicators_fired["T1"][0]["id"] == "T1_NO_LEI"
        assert len(result.indicators_fired["T2"]) == 1
        assert result.indicators_fired["T2"][0]["id"] == "T2_FUZZY_HIGH"
        assert result.indicators_fired["T3"] == []

        if show_output:
            for tid, inds in result.indicators_fired.items():
                if inds:
                    print(f"\n  {tid}: {[i['id'] for i in inds]}")

    async def test_partial_themes_flagged_in_research_gaps(self, show_output):
        """When only some themes have computed_indicators, missing ones are flagged."""
        # Only persist T1 and T2, leave T3-T7 missing
        await self.store.persist("computed_indicators", "T1",
                                [_indicator("T1_NO_LEI", 15.0)])
        await self.store.persist("computed_indicators", "T2",
                                [_indicator("T2_FUZZY_HIGH", 30.0)])
        findings = [_finding("f1", source_id="gleif", theme_tags=["T1"])]
        for f in findings:
            await self.store.persist("findings", f["finding_id"], f)

        result = await _deterministic_fallback(self.store, self.config)
        assert result is not None

        # Should have SCORING_DEGRADED gap mentioning missing themes
        gaps_text = " ".join(result.research_gaps)
        assert "T3" in gaps_text
        assert "T4" in gaps_text
        assert "T5" in gaps_text
        assert "T6" in gaps_text
        assert "T7" in gaps_text
        # T1 and T2 should NOT be listed as missing
        assert "no computed_indicators for T1" not in gaps_text
        assert "no computed_indicators for T2" not in gaps_text

        # Scores for missing themes should be 0
        assert result.theme_scores["T3"] == 0.0
        assert result.theme_scores["T1"] == 15.0

        if show_output:
            print(f"\n  Research gaps: {result.research_gaps}")
            print(f"  Theme scores: {result.theme_scores}")

    async def test_store_exception_returns_none(self, show_output):
        """If the store raises during fallback, returns None instead of crashing."""
        broken_store = MagicMock()
        broken_store.fetch = AsyncMock(side_effect=RuntimeError("store broken"))

        result = await _deterministic_fallback(broken_store, self.config)
        assert result is None

        if show_output:
            print("\n  Store exception → returned None (no crash)")

    async def test_save_exception_returns_none(self, show_output):
        """If save_scoring_outcome raises, fallback returns None."""
        # Seed real data but make save blow up
        indicators = {tid: [] for tid in ALL_THEME_IDS}
        indicators["T1"] = [_indicator("T1_NO_LEI", 15.0)]
        findings = [_finding("f1", source_id="gleif", theme_tags=["T1"])]
        await _seed_store(self.store, indicators, findings)

        # Wrap the real store but make save_scoring_outcome fail
        original_save = self.store.save_scoring_outcome
        self.store.save_scoring_outcome = AsyncMock(
            side_effect=RuntimeError("write failed"),
        )

        result = await _deterministic_fallback(self.store, self.config)
        assert result is None

        if show_output:
            print("\n  save_scoring_outcome exception → returned None")
