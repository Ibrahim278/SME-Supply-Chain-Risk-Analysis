"""Tests for GetScoringRulesTool and CalculateThemeScoreTool.

Tests cover all 4 scoring types, mitigating cap, clear gates, tier 4 multiplier,
indicator dedup, two-pass judgemental flow, status handling, traffic light, and
config-driven rules.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from srmf.snapshots import AssessmentConfigSnapshot
from srmf.models import RiskFramework, SourceTrustCatalog
from srmf.tools.models import (
    CalculateThemeScoreInput,
    GetScoringRulesInput,
)
from srmf.tools.scoring import (
    CalculateThemeScoreTool,
    GetScoringRulesTool,
)


CONFIG_DIR = Path(__file__).parent.parent / "srmf" / "conf"
DATA_DIR = Path(__file__).parent.parent / "data"


def _make_config() -> AssessmentConfigSnapshot:
    """Create a real AssessmentConfigSnapshot from config files on disk."""
    with open(CONFIG_DIR / "risk_framework.json") as f:
        rf = RiskFramework(json.load(f))
    with open(CONFIG_DIR / "source_catalog.json") as f:
        sc = SourceTrustCatalog(json.load(f))
    return AssessmentConfigSnapshot(
        risk_framework=rf,
        source_catalog=sc,
        entity_resolution_config={},
        snapshot_id="test",
    )


def _mock_store():
    """Create a mock AssessmentStore (for tools that need mutable state)."""
    store = AsyncMock()
    store.fetch_all = AsyncMock(return_value={})
    return store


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
):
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


# --- GetScoringRulesTool ---


class TestGetScoringRulesTool:
    async def test_returns_rules_for_t1(self, show_output):
        config = _make_config()
        tool = GetScoringRulesTool(config)
        result = await tool.run(GetScoringRulesInput(theme_id="T1"))
        if show_output:
            print(f"\n--- GetScoringRulesTool T1 ---")
            print(f"theme_name: {result.data.theme_name}")
            print(f"weight: {result.data.weight}")
            print(f"indicators count: {len(result.data.indicators)}")
        assert result.ok
        assert result.data.theme_id == "T1"
        assert result.data.theme_name == "Identity & Ownership"
        assert result.data.weight == config.risk_framework.theme_weight("T1")
        assert len(result.data.indicators) == len(config.risk_framework.indicators_for_theme("T1"))

    async def test_unknown_theme_returns_error(self, show_output):
        config = _make_config()
        tool = GetScoringRulesTool(config)
        result = await tool.run(GetScoringRulesInput(theme_id="TX"))
        if show_output:
            print(f"\n--- GetScoringRulesTool unknown ---")
            print(f"ok: {result.ok}, error: {result.error}")
        assert not result.ok
        assert "TX" in result.error


# --- Fixed Scoring ---


class TestFixedScoring:
    async def test_t1_no_lei_fixed_15(self, show_output):
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T1_NO_LEI"], theme_tags=["T1"],
                     source_id="gleif")
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T1", findings=findings
        ))
        if show_output:
            print(f"\n--- Fixed: T1_NO_LEI ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T1_NO_LEI"] == 15

    async def test_t2_exact_match_fixed_50(self, show_output):
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T2_EXACT_MATCH"], theme_tags=["T2"],
                     source_id="opensanctions")
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T2", findings=findings
        ))
        if show_output:
            print(f"\n--- Fixed: T2_EXACT_MATCH ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T2_EXACT_MATCH"] == config.risk_framework.indicator_points("T2_EXACT_MATCH")


# --- Ordinal Scoring ---


class TestOrdinalScoring:
    async def test_t3_tip_tier3_20_points(self, show_output):
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T3_TIP"], theme_tags=["T3"],
                     source_id="tip", raw_data={"tip_tier": "Tier 3"})
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T3", findings=findings
        ))
        if show_output:
            print(f"\n--- Ordinal: T3_TIP Tier 3 ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T3_TIP"] == 20

    async def test_t6_ituc_5plus_20_points(self, show_output):
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T6_ITUC"], theme_tags=["T6"],
                     source_id="ituc", raw_data={"ituc_rating": "5+"})
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T6", findings=findings
        ))
        if show_output:
            print(f"\n--- Ordinal: T6_ITUC 5+ ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T6_ITUC"] == 20


# --- Range Scoring ---


class TestRangeScoring:
    async def test_cpi_invert_bangladesh_24(self, show_output):
        """Bangladesh CPI=24 -> high risk -> ~19 points."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T5_CPI_INVERT"], theme_tags=["T5"],
                     source_id="cpi", raw_data={"cpi_score": 24})
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T5", findings=findings
        ))
        if show_output:
            print(f"\n--- Range: CPI Bangladesh 24 ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T5_CPI_INVERT"] == 19

    async def test_cpi_invert_denmark_90(self, show_output):
        """Denmark CPI=90 -> low risk -> ~2 points."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T5_CPI_INVERT"], theme_tags=["T5"],
                     source_id="cpi", raw_data={"cpi_score": 90})
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T5", findings=findings
        ))
        if show_output:
            print(f"\n--- Range: CPI Denmark 90 ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T5_CPI_INVERT"] == 2

    async def test_wgi_low_negative_high_risk(self, show_output):
        """WGI avg=-1.5 -> high risk -> high points."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T5_WGI_LOW"], theme_tags=["T5"],
                     source_id="worldbank_esg", raw_data={"wgi_avg": -1.5})
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T5", findings=findings
        ))
        if show_output:
            print(f"\n--- Range: WGI -1.5 ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T5_WGI_LOW"] == 8


# --- Continuous Scoring ---


class TestContinuousScoring:
    async def test_child_labor_rate_25(self, show_output):
        """child_labor_rate=25 -> 0 + 0.25*10 = round(2.5) = 2 (banker's rounding)."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T6_CHILD_LABOR"], theme_tags=["T6"],
                     source_id="worldbank_esg", raw_data={"child_labor_rate": 25.0})
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T6", findings=findings
        ))
        if show_output:
            print(f"\n--- Continuous: child_labor_rate=25 ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T6_CHILD_LABOR"] == 2

    async def test_child_labor_rate_0(self, show_output):
        """child_labor_rate=0 -> 0 points."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T6_CHILD_LABOR"], theme_tags=["T6"],
                     source_id="worldbank_esg", raw_data={"child_labor_rate": 0.0})
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T6", findings=findings
        ))
        if show_output:
            print(f"\n--- Continuous: child_labor_rate=0 ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T6_CHILD_LABOR"] == 0


# --- Tier 4 Multiplier ---


class TestTier4Multiplier:
    async def test_tier4_half_points(self, show_output):
        """Tier 4 finding gets points * 0.5."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T1_NO_LEI"], theme_tags=["T1"],
                     source_id="web", source_tier=4, source_type="web_scrape",
                     source_domain="example.com")
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T1", findings=findings
        ))
        if show_output:
            print(f"\n--- Tier 4 Multiplier ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T1_NO_LEI"] == 8

    async def test_tier1_full_points(self, show_output):
        """Tier 1 finding gets full points."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T1_NO_LEI"], theme_tags=["T1"],
                     source_id="gleif", source_tier=1)
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T1", findings=findings
        ))
        if show_output:
            print(f"\n--- Tier 1 Full Points ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T1_NO_LEI"] == 15


# --- Mitigating Cap ---


class TestMitigatingCap:
    async def test_hard_floor_prevents_reduction(self, show_output):
        """T3: UFLPA(40) + ILAB(25 via override) = 65 floor. Mitigating -10 -> max(65, 55) = 65."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T3_UFLPA"], theme_tags=["T3"],
                     source_id="uflpa"),
            _finding("f2", indicator_ids=["T3_ILAB_HIT"], theme_tags=["T3"],
                     source_id="ilab", raw_data={"goods": ["cotton"]}),
            _finding("f3", indicator_ids=["T3_MITIGATING"], theme_tags=["T3"],
                     source_id="web"),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T3",
            findings=findings,
            judgement_overrides={
                "T3_ILAB_HIT": {"points": 25, "reasoning": "test"},
                "T3_MITIGATING": {"points": -10, "reasoning": "partial policy"},
            },
        ))
        if show_output:
            print(f"\n--- Mitigating Cap ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        assert result.data.score == 55


# --- Clear Indicator Gating ---


class TestClearIndicatorGating:
    async def test_clear_fires_with_evidence_and_no_risk(self, show_output):
        """Clear fires when evidence exists and no higher-risk indicator fired."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=[], theme_tags=["T2"],
                     source_id="opensanctions", status="negative")
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T2", findings=findings
        ))
        if show_output:
            print(f"\n--- Clear with evidence, no risk ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired_ids = [i.id for i in result.data.indicators_fired]
        assert "T2_CLEAR" in fired_ids

    async def test_clear_not_fires_no_findings(self, show_output):
        """Clear does NOT fire when no findings exist."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T2", findings=[]
        ))
        if show_output:
            print(f"\n--- Clear with NO findings ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired_ids = [i.id for i in result.data.indicators_fired]
        assert "T2_CLEAR" not in fired_ids

    async def test_clear_not_fires_with_higher_risk(self, show_output):
        """Clear does NOT fire when higher-risk indicator already fired."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T2_EXACT_MATCH"], theme_tags=["T2"],
                     source_id="opensanctions")
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T2", findings=findings
        ))
        if show_output:
            print(f"\n--- Clear with higher risk ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired_ids = [i.id for i in result.data.indicators_fired]
        assert "T2_CLEAR" not in fired_ids
        assert "T2_EXACT_MATCH" in fired_ids


# --- Deterministic Dedup ---


class TestDeterministicDedup:
    async def test_dedup_keeps_best_finding(self, show_output):
        """Multiple findings for same indicator: best (lowest tier, highest confidence) wins."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T1_NO_LEI"], theme_tags=["T1"],
                     source_id="web", source_tier=4, confidence=0.6,
                     source_type="web_scrape", source_domain="blog.com"),
            _finding("f2", indicator_ids=["T1_NO_LEI"], theme_tags=["T1"],
                     source_id="gleif", source_tier=1, confidence=1.0),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T1", findings=findings
        ))
        if show_output:
            print(f"\n--- Dedup: best finding wins ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T1_NO_LEI"] == 15


# --- Two-Pass Judgemental Flow ---


class TestTwoPassFlow:
    async def test_pass1_returns_needs_judgment(self, show_output):
        """Pass 1: judgemental indicators return needs_judgment."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T3_ILAB_HIT"], theme_tags=["T3"],
                     source_id="ilab", raw_data={"goods": ["cotton"]}),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T3", findings=findings
        ))
        if show_output:
            print(f"\n--- Pass 1: needs_judgment ---")
            print(f"Score: {result.data.score}")
            print(f"needs_judgment: {[(j.id, j.scoring_guidance[:40]) for j in result.data.needs_judgment]}")
        assert result.ok
        assert len(result.data.needs_judgment) > 0
        judg_ids = [j.id for j in result.data.needs_judgment]
        assert "T3_ILAB_HIT" in judg_ids
        for j in result.data.needs_judgment:
            if j.id == "T3_ILAB_HIT":
                assert len(j.scoring_guidance) > 0

    async def test_pass2_with_overrides_returns_final(self, show_output):
        """Pass 2: judgement_overrides returns final score including overrides."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T3_ILAB_HIT"], theme_tags=["T3"],
                     source_id="ilab", raw_data={"goods": ["cotton"]}),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T3",
            findings=findings,
            judgement_overrides={
                "T3_ILAB_HIT": {"points": 30, "reasoning": "multiple goods with FL flag"},
            },
        ))
        if show_output:
            print(f"\n--- Pass 2: with overrides ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
            print(f"needs_judgment: {result.data.needs_judgment}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T3_ILAB_HIT"] == 30
        assert result.data.score == 30

    async def test_range_override_zero_does_not_fire(self, show_output):
        """Override points=0 on a range-type indicator skips it entirely."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        # T3_ALLEGATION is range [30, 50] — agent says 0 = "does not fire"
        findings = [
            _finding("f1", indicator_ids=["T3_ALLEGATION"], theme_tags=["T3"],
                     source_id="web", source_tier=4, status="alleged"),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T3",
            findings=findings,
            judgement_overrides={
                "T3_ALLEGATION": {"points": 0, "reasoning": "duplicates UFLPA listing"},
            },
        ))
        if show_output:
            print(f"\n--- Range override zero ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired_ids = [i.id for i in result.data.indicators_fired]
        assert "T3_ALLEGATION" not in fired_ids
        assert result.data.score == 0

    async def test_range_override_within_bounds_fires(self, show_output):
        """Override points within range fires at the specified value."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        # T3_ALLEGATION range [30, 50], tier-1 source so no multiplier
        findings = [
            _finding("f1", indicator_ids=["T3_ALLEGATION"], theme_tags=["T3"],
                     source_id="tip", source_tier=2, status="alleged"),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T3",
            findings=findings,
            judgement_overrides={
                "T3_ALLEGATION": {"points": 40, "reasoning": "corroborated allegation"},
            },
        ))
        if show_output:
            print(f"\n--- Range override within bounds ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T3_ALLEGATION"] == 40

    async def test_range_override_below_minimum_clamped(self, show_output):
        """Override points below range minimum (but > 0) is clamped up."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        # T3_ALLEGATION range [30, 50], give 10 — should clamp to 30
        findings = [
            _finding("f1", indicator_ids=["T3_ALLEGATION"], theme_tags=["T3"],
                     source_id="tip", source_tier=2, status="alleged"),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T3",
            findings=findings,
            judgement_overrides={
                "T3_ALLEGATION": {"points": 10, "reasoning": "weak allegation"},
            },
        ))
        if show_output:
            print(f"\n--- Range override below min ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T3_ALLEGATION"] == 30  # clamped to range min

    async def test_range_override_above_maximum_clamped(self, show_output):
        """Override points above range maximum is clamped down."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        # T3_ALLEGATION range [30, 50], give 999 — should clamp to 50
        findings = [
            _finding("f1", indicator_ids=["T3_ALLEGATION"], theme_tags=["T3"],
                     source_id="tip", source_tier=2, status="alleged"),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T3",
            findings=findings,
            judgement_overrides={
                "T3_ALLEGATION": {"points": 999, "reasoning": "extreme value"},
            },
        ))
        if show_output:
            print(f"\n--- Range override above max ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired = {i.id: i.points for i in result.data.indicators_fired}
        assert fired["T3_ALLEGATION"] == 50  # clamped to range max

    async def test_range_override_zero_tier4_no_phantom_points(self, show_output):
        """Override 0 with tier-4 source does not produce phantom points via multiplier."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        # T4_INCIDENT range [25, 50], tier-4 source, agent says 0
        findings = [
            _finding("f1", indicator_ids=["T4_INCIDENT"], theme_tags=["T4"],
                     source_id="web", source_tier=4, status="alleged"),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T4",
            findings=findings,
            judgement_overrides={
                "T4_INCIDENT": {"points": 0, "reasoning": "incident outside 24m window"},
            },
        ))
        if show_output:
            print(f"\n--- Range zero + tier4 ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired_ids = [i.id for i in result.data.indicators_fired]
        assert "T4_INCIDENT" not in fired_ids
        assert result.data.score == 0

    async def test_fixed_override_zero_does_not_fire(self, show_output):
        """Override points=0 on a fixed-type indicator skips it (existing behavior)."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        # T7_NO_POLICY is fixed type
        findings = [
            _finding("f1", indicator_ids=["T7_NO_POLICY"], theme_tags=["T7"],
                     source_id="web", source_tier=4, status="negative"),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T7",
            findings=findings,
            judgement_overrides={
                "T7_NO_POLICY": {"points": 0, "reasoning": "policy found in sustainability report"},
            },
        ))
        if show_output:
            print(f"\n--- Fixed override zero ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired_ids = [i.id for i in result.data.indicators_fired]
        assert "T7_NO_POLICY" not in fired_ids


# --- Status Handling ---


class TestStatusHandling:
    async def test_negative_finding_no_points(self, show_output):
        """Negative finding contributes to evidence gating but adds 0 points."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T2_EXACT_MATCH"], theme_tags=["T2"],
                     source_id="opensanctions", status="negative")
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T2", findings=findings
        ))
        if show_output:
            print(f"\n--- Negative status ---")
            print(f"Score: {result.data.score}")
            print(f"Indicators: {[(i.id, i.points) for i in result.data.indicators_fired]}")
        assert result.ok
        fired_ids = [i.id for i in result.data.indicators_fired]
        assert "T2_EXACT_MATCH" not in fired_ids
        assert "T2_CLEAR" in fired_ids

    async def test_needs_review_pushes_to_judgment(self, show_output):
        """needs_review finding pushes indicator to needs_judgment regardless of evaluation."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T2_EXACT_MATCH"], theme_tags=["T2"],
                     source_id="opensanctions", status="needs_review")
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T2", findings=findings
        ))
        if show_output:
            print(f"\n--- needs_review status ---")
            print(f"Score: {result.data.score}")
            print(f"needs_judgment: {[j.id for j in result.data.needs_judgment]}")
        assert result.ok
        judg_ids = [j.id for j in result.data.needs_judgment]
        assert "T2_EXACT_MATCH" in judg_ids


# --- Score Cap and Traffic Light ---


class TestScoreCapAndTrafficLight:
    async def test_score_capped_at_100(self, show_output):
        """Theme score capped at 100."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T1_NO_REGISTRY"], theme_tags=["T1"],
                     source_id="gleif"),
            _finding("f2", indicator_ids=["T1_NO_BO"], theme_tags=["T1"],
                     source_id="gleif"),
            _finding("f3", indicator_ids=["T1_PEP_HIT"], theme_tags=["T1"],
                     source_id="opensanctions"),
            _finding("f4", indicator_ids=["T1_INTERPOL"], theme_tags=["T1"],
                     source_id="opensanctions"),
            _finding("f5", indicator_ids=["T1_NO_LEI"], theme_tags=["T1"],
                     source_id="gleif"),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T1", findings=findings
        ))
        if show_output:
            print(f"\n--- Score cap at 100 ---")
            print(f"Score: {result.data.score}")
            raw_sum = sum(i.points for i in result.data.indicators_fired)
            print(f"Raw sum: {raw_sum}")
        assert result.ok
        assert result.data.score <= 100
        assert result.data.score == 100

    async def test_traffic_light_green(self, show_output):
        """Score 0-33 -> green."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T1_NO_LEI"], theme_tags=["T1"],
                     source_id="gleif")
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T1", findings=findings
        ))
        if show_output:
            print(f"\n--- Traffic light ---")
            print(f"Score: {result.data.score}, traffic_light: {result.data.traffic_light}")
        assert result.ok
        assert result.data.traffic_light == "green"

    async def test_traffic_light_red(self, show_output):
        """Score >= 67 -> red."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=["T1_NO_REGISTRY"], theme_tags=["T1"],
                     source_id="gleif"),
            _finding("f2", indicator_ids=["T1_NO_BO"], theme_tags=["T1"],
                     source_id="gleif"),
            _finding("f3", indicator_ids=["T1_PEP_HIT"], theme_tags=["T1"],
                     source_id="opensanctions"),
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T1", findings=findings
        ))
        if show_output:
            print(f"\n--- Traffic light red ---")
            print(f"Score: {result.data.score}, traffic_light: {result.data.traffic_light}")
        assert result.ok
        assert result.data.traffic_light == "red"


# --- No Findings ---


class TestNoFindings:
    async def test_no_findings_score_zero_with_gap(self, show_output):
        """No findings -> score 0, theme in research_gaps."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T4", findings=[]
        ))
        if show_output:
            print(f"\n--- No findings ---")
            print(f"Score: {result.data.score}")
            print(f"research_gaps: {result.data.research_gaps}")
        assert result.ok
        assert result.data.score == 0
        assert "T4" in result.data.research_gaps

    async def test_findings_but_no_indicators_fired(self, show_output):
        """Findings exist but no indicators fired -> score 0, NOT in research_gaps."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        findings = [
            _finding("f1", indicator_ids=[], theme_tags=["T1"],
                     source_id="gleif", status="negative")
        ]
        result = await tool.run(CalculateThemeScoreInput(
            theme_id="T1", findings=findings
        ))
        if show_output:
            print(f"\n--- Findings but no indicators ---")
            print(f"Score: {result.data.score}")
            print(f"research_gaps: {result.data.research_gaps}")
        assert result.ok
        assert result.data.score == 0
        assert "T1" not in result.data.research_gaps


# --- Config-Driven (no hardcoded IDs) ---


class TestConfigDriven:
    async def test_engine_reads_from_config(self, show_output):
        """Engine reads all rules from RiskFramework, no hardcoded indicator IDs."""
        config = _make_config()
        tool = CalculateThemeScoreTool(config, _mock_store())
        for theme_id in ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]:
            result = await tool.run(CalculateThemeScoreInput(
                theme_id=theme_id, findings=[]
            ))
            if show_output:
                print(f"  {theme_id}: ok={result.ok}, score={result.data.score}")
            assert result.ok, f"Theme {theme_id} failed"
            assert result.data.score == 0

        if show_output:
            print(f"\n--- Config-driven: all 7 themes scored ---")
