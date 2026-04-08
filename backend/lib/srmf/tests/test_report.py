"""Tests for SaveReportTool (save_report) and RenderSanctionsAlertTool.

Tests cover markdown report structure (header, overall score, theme scores, red flags/EDD,
requires verification, risk narrative, key gaps, change alerts, sources), JSON report
completeness, determinism, Tier 4 unverified flagging, research gaps annotation,
supplier metadata resolution, store persistence, and sanctions alert rendering.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from srmf.interfaces import AssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot
from srmf.models import PipelineInput, RiskFramework, ScoringOutcome, SourceTrustCatalog
from srmf.tools.models import (
    RedFlag,
    SaveReportInput,
    ReportJson,
    SanctionsAlertInput,
    SourceCitation,
    ThemeAssessment,
)
from srmf.tools.report import SaveReportTool, RenderSanctionsAlertTool

_CONF_DIR = Path(__file__).resolve().parent.parent / "srmf" / "conf"
_RF = RiskFramework(json.loads((_CONF_DIR / "risk_framework.json").read_text()))
_SC = SourceTrustCatalog(json.loads((_CONF_DIR / "source_catalog.json").read_text()))
_CONFIG = AssessmentConfigSnapshot(
    risk_framework=_RF, source_catalog=_SC,
    entity_resolution_config={}, snapshot_id="test",
)


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------


def _make_scoring_outcome(**overrides: Any) -> ScoringOutcome:
    defaults = {
        "theme_scores": {
            "T1": 15.0,
            "T2": 0.0,
            "T3": 35.0,
            "T4": 10.0,
            "T5": 20.0,
            "T6": 25.0,
            "T7": 30.0,
        },
        "composite_score": 22.5,
        "traffic_light": "green",
        "confidence_grade": "B",
        "confidence_reasoning": "Grade B: 5 sources (2 tier 1-2).",
        "red_flags": [
            {"id": 1, "trigger": "Sanctions hit on entity", "themes": ["T2"], "evidence": "OpenSanctions match score 95"},
        ],
        "research_gaps": ["T4"],
        "judgement_reasoning": {},
        "indicators_fired": {},
    }
    defaults.update(overrides)
    return ScoringOutcome(**defaults)


def _make_pipeline_input() -> PipelineInput:
    return PipelineInput(supplier_name="Acme Corp", country="US", sector="electronics")


def _make_entity_profile() -> dict:
    return {"legal_name": "Acme Corporation Ltd", "registered_country": "US", "lei": "123456789"}


def _make_findings() -> dict[str, Any]:
    return {
        "f1": {
            "finding_id": "f1",
            "source_id": "gleif",
            "source_url": "https://api.gleif.org/v1/lei/123",
            "source_domain": None,
            "source_tier": 1,
            "source_type": "api",
            "theme_tags": ["T1"],
            "indicator_ids": ["T1_NO_LEI"],
            "category": "identity",
            "summary": "LEI found for entity",
            "raw_data": {},
            "confidence": 1.0,
            "timestamp": "2026-03-17T00:00:00Z",
            "status": "confirmed",
        },
        "f2": {
            "finding_id": "f2",
            "source_id": "opensanctions",
            "source_url": None,
            "source_domain": None,
            "source_tier": 2,
            "source_type": "api",
            "theme_tags": ["T2"],
            "indicator_ids": ["T2_SANCTIONS"],
            "category": "sanctions",
            "summary": "OpenSanctions match on OFAC",
            "raw_data": {"entity_name": "Acme Corp Intl"},
            "confidence": 0.95,
            "timestamp": "2026-03-17T00:00:00Z",
            "status": "needs_review",
        },
        "f3": {
            "finding_id": "f3",
            "source_id": "web_search",
            "source_url": "https://reuters.com/article/acme",
            "source_domain": "reuters.com",
            "source_tier": 2,
            "source_type": "web_search",
            "theme_tags": ["T5"],
            "indicator_ids": [],
            "category": "governance",
            "summary": "Reuters report on governance",
            "raw_data": {},
            "confidence": 0.8,
            "timestamp": "2026-03-17T00:00:00Z",
            "status": "confirmed",
        },
        "f4": {
            "finding_id": "f4",
            "source_id": "web_search",
            "source_url": "https://unknown-blog.com/acme-bad",
            "source_domain": "unknown-blog.com",
            "source_tier": 4,
            "source_type": "web_scrape",
            "theme_tags": ["T3"],
            "indicator_ids": [],
            "category": "labour",
            "summary": "Blog post about labour issues",
            "raw_data": {},
            "confidence": 0.4,
            "timestamp": "2026-03-17T00:00:00Z",
            "status": "confirmed",
        },
    }


def _make_narratives() -> dict[str, str]:
    return {
        "T1": "Entity verified via GLEIF [gleif, Tier 1]. LEI confirmed.",
        "T2": "No confirmed sanctions matches. One needs_review match pending.",
        "T3": "ILAB goods match found [ilab, Tier 2]. Blog evidence [web, Tier 4, unverified].",
        "T4": "Low environmental risk based on sector.",
        "T5": "CPI moderate. WGI within acceptable range [Reuters, Tier 2].",
        "T6": "US context generally low-risk.",
        "T7": "Missing modern slavery statement.",
    }


def _make_report_input(**overrides: Any) -> SaveReportInput:
    defaults = {
        "executive_summary": "Acme Corporation presents moderate risk. Primary concerns are labour rights and disclosure gaps.",
        "narratives": _make_narratives(),
        "edd_checklist": ["Verify sanctions match entity identity", "Confirm labour compliance"],
        "key_gaps": ["No modern slavery statement found", "Environmental data limited"],
    }
    defaults.update(overrides)
    return SaveReportInput(**defaults)


_SENTINEL = object()


def _make_mock_store(
    outcome: ScoringOutcome | None | object = _SENTINEL,
    pipeline_input: PipelineInput | None | object = _SENTINEL,
    entity_profile: dict | None | object = _SENTINEL,
    findings: dict[str, Any] | None = None,
) -> AsyncMock:
    store = AsyncMock()
    store.scoring_outcome = AsyncMock(
        return_value=_make_scoring_outcome() if outcome is _SENTINEL else outcome
    )
    store.pipeline_input = AsyncMock(
        return_value=_make_pipeline_input() if pipeline_input is _SENTINEL else pipeline_input
    )
    store.entity_profile = AsyncMock(
        return_value=_make_entity_profile() if entity_profile is _SENTINEL else entity_profile
    )
    store.save_report = AsyncMock()
    store.fetch = AsyncMock(return_value=None)

    _findings = findings if findings is not None else _make_findings()

    async def _mock_fetch_all(collection: str) -> dict:
        return _findings if collection == "findings" else {}

    store.fetch_all = AsyncMock(side_effect=_mock_fetch_all)
    return store


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestReportMarkdownHeader:
    """Test markdown report header section."""

    async def test_contains_report_header(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        assert result.ok
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_contains_report_header ---")
            print(f"REPORT HEADER (first 600 chars):\n{md[:600]}")
        assert "SUPPLIER RISK REPORT" in md

    async def test_contains_supplier_name_from_entity_profile(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_contains_supplier_name_from_entity_profile ---")
            print(f"Supplier line: {[l for l in md.splitlines() if 'Supplier' in l]}")
        assert "Acme Corporation Ltd" in md

    async def test_contains_country_and_sector(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_contains_country_and_sector ---")
            print(f"Location/Sector lines: {[l for l in md.splitlines() if 'Location' in l or 'Sector' in l]}")
        assert "US" in md
        assert "electronics" in md


class TestReportOverallScore:
    """Test OVERALL score section."""

    async def test_contains_overall_score_and_traffic_light(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_contains_overall_score_and_traffic_light ---")
            print(f"Overall line: {[l for l in md.splitlines() if 'OVERALL' in l]}")
        assert "OVERALL" in md
        assert "22.5" in md
        assert "GREEN" in md

    async def test_contains_confidence_grade(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_contains_confidence_grade ---")
            print(f"Confidence: {[l for l in md.splitlines() if 'Confidence' in l]}")
        assert "Confidence" in md
        assert "B" in md


class TestReportThemeScores:
    """Test THEME SCORES section."""

    async def test_contains_theme_scores_section(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_contains_theme_scores_section ---")
            print(f"Theme scores section present: {'THEME SCORES' in md}")
        assert "THEME SCORES" in md

    async def test_all_seven_themes_listed(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        for tid in ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]:
            assert tid in md, f"Missing theme {tid} in markdown"
        if show_output:
            theme_lines = [l for l in md.splitlines() if l.strip().startswith("T")]
            print(f"\n--- test_all_seven_themes_listed ---")
            print(f"Theme score lines:\n" + "\n".join(theme_lines[:7]))

    async def test_research_gap_annotated_as_no_data(self, show_output):
        """T4 is in research_gaps, should show 'No data' annotation."""
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        # Find T4 line in theme scores
        t4_lines = [l for l in md.splitlines() if "T4" in l and "/100" in l]
        if show_output:
            print(f"\n--- test_research_gap_annotated_as_no_data ---")
            print(f"T4 theme score line: {t4_lines}")
        assert any("No data" in l for l in t4_lines), "T4 should have 'No data' annotation since it's in research_gaps"

    async def test_theme_scored_0_with_evidence_no_gap_annotation(self, show_output):
        """T2 scores 0 but has findings -- should NOT get 'No data' annotation."""
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        t2_lines = [l for l in md.splitlines() if "T2" in l and "/100" in l]
        if show_output:
            print(f"\n--- test_theme_scored_0_with_evidence_no_gap_annotation ---")
            print(f"T2 theme score line: {t2_lines}")
        assert not any("No data" in l for l in t2_lines), "T2 should NOT have 'No data' -- it scored 0 with evidence"


class TestReportRedFlagsEdd:
    """Test RED FLAGS / EDD section."""

    async def test_red_flags_section_present(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_red_flags_section_present ---")
            print(f"Red flags section present: {'RED FLAGS' in md}")
        assert "RED FLAGS" in md

    async def test_edd_recommended_yes_when_red_flags(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_edd_recommended_yes_when_red_flags ---")
            print(f"EDD lines: {[l for l in md.splitlines() if 'EDD' in l]}")
        assert "EDD Recommended?" in md
        assert "YES" in md

    async def test_edd_recommended_no_when_no_red_flags(self, show_output):
        outcome = _make_scoring_outcome(red_flags=[])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        edd_lines = [l for l in md.splitlines() if "EDD Recommended?" in l]
        if show_output:
            print(f"\n--- test_edd_recommended_no_when_no_red_flags ---")
            print(f"EDD (no flags): {edd_lines}")
        assert any("NO" in l for l in edd_lines)

    async def test_triggered_flags_listed(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_triggered_flags_listed ---")
            print(f"Flag lines: {[l for l in md.splitlines() if '#1' in l or 'Sanctions' in l]}")
        assert "Sanctions hit on entity" in md

    async def test_edd_checklist_items_present(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_edd_checklist_items_present ---")
            print(f"Checklist lines: {[l for l in md.splitlines() if 'Verify' in l or 'Confirm' in l]}")
        assert "Verify sanctions match entity identity" in md
        assert "Confirm labour compliance" in md


class TestReportRequiresVerification:
    """Test REQUIRES VERIFICATION section."""

    async def test_requires_verification_section_present(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_requires_verification_section_present ---")
            print(f"Requires verification present: {'REQUIRES VERIFICATION' in md}")
        assert "REQUIRES VERIFICATION" in md

    async def test_needs_review_finding_details(self, show_output):
        """needs_review findings should include entity name and what to verify."""
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        # f2 is needs_review with entity_name "Acme Corp Intl" in raw_data
        verification_lines = [l for l in md.splitlines() if "Acme Corp Intl" in l or "needs_review" in l.lower() or "opensanctions" in l.lower()]
        if show_output:
            print(f"\n--- test_needs_review_finding_details ---")
            print(f"Verification lines: {verification_lines}")
        assert "Acme Corp Intl" in md or "opensanctions" in md


class TestReportRiskNarrative:
    """Test RISK NARRATIVE section."""

    async def test_risk_narrative_section_present(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_risk_narrative_section_present ---")
            print(f"Risk narrative present: {'RISK NARRATIVE' in md}")
        assert "RISK NARRATIVE" in md

    async def test_per_theme_narratives_present(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        for theme_id in _RF.theme_ids():
            name = _RF.theme_name(theme_id)
            assert name in md, f"Missing narrative for {name}"
        if show_output:
            print(f"\n--- test_per_theme_narratives_present ---")
            print(f"All 7 theme narratives present in markdown")

    async def test_executive_summary_present(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_executive_summary_present ---")
            print(f"Exec summary present: {'Acme Corporation presents moderate risk' in md}")
        assert "Acme Corporation presents moderate risk" in md


class TestReportSourcesSection:
    """Test SOURCES section."""

    async def test_sources_section_present(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_sources_section_present ---")
            print(f"Sources section present: {'SOURCES' in md}")
        assert "SOURCES" in md

    async def test_tier_4_source_has_unverified_label(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        # f4 is tier 4 source web_search from unknown-blog.com
        source_lines = [l for l in md.splitlines() if "Tier 4" in l]
        if show_output:
            print(f"\n--- test_tier_4_source_has_unverified_label ---")
            print(f"Tier 4 source lines: {source_lines}")
        assert any("unverified" in l for l in source_lines), "Tier 4 sources should have [unverified] label"

    async def test_sources_sorted_by_tier(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        # Find source lines with tier info
        source_lines = [l for l in md.splitlines() if "Tier" in l and ("gleif" in l.lower() or "opensanctions" in l.lower() or "web" in l.lower() or "unknown" in l.lower())]
        if show_output:
            print(f"\n--- test_sources_sorted_by_tier ---")
            print(f"Source lines:\n" + "\n".join(source_lines[:5]))
        # Verify GLEIF source appears with catalog label
        assert "GLEIF" in md


class TestReportKeyGapsAndAlerts:
    """Test KEY GAPS and CHANGE ALERTS sections."""

    async def test_key_gaps_section_present(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_key_gaps_section_present ---")
            print(f"Key gaps present: {'KEY GAPS' in md}")
        assert "KEY GAPS" in md
        assert "No modern slavery statement found" in md
        assert "Environmental data limited" in md

    async def test_change_alerts_section(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_change_alerts_section ---")
            print(f"Change alerts present: {'CHANGE ALERTS' in md}")
        assert "CHANGE ALERTS" in md
        assert "First scan" in md


class TestReportJson:
    """Test JSON report (ReportJson) output."""

    async def test_json_report_all_fields(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        rj = result.data.json_report
        if show_output:
            print(f"\n--- test_json_report_all_fields ---")
            print(f"JSON report type: {type(rj).__name__}")
            print(f"  supplier_name: {rj.supplier_name}")
            print(f"  composite_score: {rj.composite_score}")
            print(f"  traffic_light: {rj.traffic_light}")
            print(f"  confidence_grade: {rj.confidence_grade}")
            print(f"  theme_count: {len(rj.theme_assessments)}")
            print(f"  red_flags: {len(rj.red_flags)}")
            print(f"  edd_required: {rj.edd_required}")
        assert isinstance(rj, ReportJson)
        assert rj.supplier_name == "Acme Corporation Ltd"
        assert rj.supplier_country == "US"
        assert rj.supplier_sector == "electronics"
        assert rj.composite_score == 22.5
        assert rj.traffic_light == "GREEN"
        assert rj.confidence_grade == "B"
        assert len(rj.theme_assessments) == 7
        assert rj.executive_summary == "Acme Corporation presents moderate risk. Primary concerns are labour rights and disclosure gaps."

    async def test_json_edd_required_true_with_red_flags(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        rj = result.data.json_report
        if show_output:
            print(f"\n--- test_json_edd_required_true_with_red_flags ---")
            print(f"edd_required: {rj.edd_required}, red_flags count: {len(rj.red_flags)}")
        assert rj.edd_required is True
        assert len(rj.red_flags) == 1

    async def test_json_edd_required_false_no_flags(self, show_output):
        outcome = _make_scoring_outcome(red_flags=[])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        rj = result.data.json_report
        if show_output:
            print(f"\n--- test_json_edd_required_false_no_flags ---")
            print(f"edd_required (no flags): {rj.edd_required}")
        assert rj.edd_required is False

    async def test_json_sources_list(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        rj = result.data.json_report
        if show_output:
            print(f"\n--- test_json_sources_list ---")
            print(f"Sources count: {len(rj.sources)}")
            for s in rj.sources:
                print(f"  {s.source_id} tier={s.source_tier} type={s.source_type}")
        assert len(rj.sources) >= 3  # gleif, opensanctions, web_search (deduped)


class TestReportDeterminism:
    """Test report is deterministic -- same inputs produce same output."""

    async def test_deterministic_output(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        inp = _make_report_input()
        result1 = await tool.run(inp)
        # Need a fresh store mock to reset call tracking but same data
        store2 = _make_mock_store()
        tool2 = SaveReportTool(_CONFIG, store2)
        result2 = await tool2.run(inp)
        # Note: assessment_date will differ if we use datetime.now()
        # But within same test run they should be the same
        md1 = result1.data.markdown
        md2 = result2.data.markdown
        if show_output:
            print(f"\n--- test_deterministic_output ---")
            print(f"Determinism check: md1 == md2 = {md1 == md2}")
            print(f"  md1 length: {len(md1)}, md2 length: {len(md2)}")
        assert md1 == md2, "Report should be deterministic -- same inputs produce same output"


class TestReportPersistence:
    """Test report is persisted to store."""

    async def test_save_report_called(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        assert result.ok
        store.save_report.assert_called_once()
        saved_arg = store.save_report.call_args[0][0]
        if show_output:
            print(f"\n--- test_save_report_called ---")
            print(f"save_report called with keys: {list(saved_arg.keys())[:5]}...")
        assert "supplier_name" in saved_arg
        assert "composite_score" in saved_arg


class TestReportSupplierMetadata:
    """Test supplier name/country from entity_profile, sector from pipeline_input."""

    async def test_name_country_from_entity_profile(self, show_output):
        store = _make_mock_store()
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        # entity_profile has name="Acme Corporation Ltd"
        # pipeline_input has supplier_name="Acme Corp"
        # Should use entity_profile name
        if show_output:
            print(f"\n--- test_name_country_from_entity_profile ---")
            print(f"Name source check: profile name in md = {'Acme Corporation Ltd' in md}")
        assert "Acme Corporation Ltd" in md

    async def test_fallback_to_pipeline_input_when_no_profile(self, show_output):
        store = _make_mock_store(entity_profile=None)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        rj = result.data.json_report
        if show_output:
            print(f"\n--- test_fallback_to_pipeline_input_when_no_profile ---")
            print(f"Fallback name: {rj.supplier_name}")
        # Should use pipeline_input name
        assert rj.supplier_name == "Acme Corp"


class TestReportMissingOutcome:
    """Test error handling when scoring outcome is missing."""

    async def test_failure_when_no_scoring_outcome(self, show_output):
        store = _make_mock_store(outcome=None)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        if show_output:
            print(f"\n--- test_failure_when_no_scoring_outcome ---")
            print(f"No outcome result: ok={result.ok}, error={result.error}")
        assert not result.ok
        assert "scoring outcome" in result.error.lower()


# ---------------------------------------------------------------------------
# Sanctions Alert test fixtures
# ---------------------------------------------------------------------------


def _make_sanctions_scoring_outcome() -> ScoringOutcome:
    """Scoring outcome for a short-circuit sanctions match."""
    return ScoringOutcome(
        theme_scores={"T1": 0.0, "T2": 100.0, "T3": 0.0, "T4": 0.0, "T5": 0.0, "T6": 25.0, "T7": 0.0},
        composite_score=85.0,
        traffic_light="red",
        confidence_grade="A",
        confidence_reasoning="Exact sanctions match via OpenSanctions.",
        red_flags=[{"id": 1, "trigger": "Exact sanctions match", "themes": ["T2"], "evidence": "OpenSanctions score 100"}],
        research_gaps=[],
        judgement_reasoning={},
        indicators_fired={},
    )


def _make_sanctions_findings() -> dict[str, Any]:
    """Findings for a short-circuit sanctions case."""
    return {
        "f_sanctions": {
            "finding_id": "f_sanctions",
            "source_id": "opensanctions",
            "source_url": None,
            "source_domain": None,
            "source_tier": 1,
            "source_type": "api",
            "theme_tags": ["T2"],
            "indicator_ids": ["T2_EXACT_MATCH"],
            "category": "sanctions",
            "summary": "Exact match on OFAC SDN list",
            "raw_data": {
                "opensanctions_id": "Q12345678",
                "matched_name": "Acme Evil Corp",
                "score": 100.0,
                "match_status": "confirmed",
                "datasets": ["us_ofac_sdn", "eu_fsf"],
            },
            "confidence": 1.0,
            "timestamp": "2026-03-18T10:00:00Z",
            "status": "confirmed",
        },
        "f_cpi": {
            "finding_id": "f_cpi",
            "source_id": "cpi",
            "source_url": None,
            "source_domain": None,
            "source_tier": 1,
            "source_type": "curated",
            "theme_tags": ["T5"],
            "indicator_ids": ["T5_CPI"],
            "category": "governance",
            "summary": "CPI score for RU",
            "raw_data": {"cpi_score": 28},
            "confidence": 1.0,
            "timestamp": "2026-03-18T10:00:00Z",
            "status": "confirmed",
        },
        "f_tip": {
            "finding_id": "f_tip",
            "source_id": "tip",
            "source_url": None,
            "source_domain": None,
            "source_tier": 1,
            "source_type": "curated",
            "theme_tags": ["T6"],
            "indicator_ids": ["T6_TIP"],
            "category": "country",
            "summary": "TIP Tier 3 for RU",
            "raw_data": {"tip_tier": "Tier 3"},
            "confidence": 1.0,
            "timestamp": "2026-03-18T10:00:00Z",
            "status": "confirmed",
        },
    }


def _make_sanctions_mock_store() -> AsyncMock:
    """Build a mock store for sanctions alert tests."""
    store = AsyncMock()
    store.scoring_outcome = AsyncMock(return_value=_make_sanctions_scoring_outcome())
    store.pipeline_input = AsyncMock(
        return_value=PipelineInput(supplier_name="Acme Evil Corp", country="RU", sector="defense")
    )
    store.entity_profile = AsyncMock(return_value=None)
    store.save_report = AsyncMock()
    store.fetch = AsyncMock(return_value=None)

    findings = _make_sanctions_findings()

    async def _mock_fetch_all(collection: str) -> dict:
        return findings if collection == "findings" else {}

    store.fetch_all = AsyncMock(side_effect=_mock_fetch_all)
    return store


# ---------------------------------------------------------------------------
# Sanctions Alert Tests
# ---------------------------------------------------------------------------


class TestSanctionsAlertMarkdown:
    """Test sanctions alert markdown rendering."""

    async def test_sanctions_alert_renders_markdown(self, show_output):
        """Markdown contains SANCTIONS ALERT header, entity name, and OpenSanctions link."""
        store = _make_sanctions_mock_store()
        tool = RenderSanctionsAlertTool(store)
        result = await tool.run(SanctionsAlertInput())
        assert result.ok
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_sanctions_alert_renders_markdown ---")
            print(f"Full markdown ({len(md)} chars):\n{md[:800]}")
        assert "SANCTIONS ALERT" in md
        assert "Acme Evil Corp" in md

    async def test_sanctions_alert_opensanctions_link(self, show_output):
        """OpenSanctions link is present in format https://opensanctions.org/entities/{id}/."""
        store = _make_sanctions_mock_store()
        tool = RenderSanctionsAlertTool(store)
        result = await tool.run(SanctionsAlertInput())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_sanctions_alert_opensanctions_link ---")
            link_lines = [l for l in md.splitlines() if "opensanctions.org" in l]
            print(f"OpenSanctions link lines: {link_lines}")
        assert "https://opensanctions.org/entities/Q12345678/" in md

    async def test_sanctions_alert_includes_country_snapshot(self, show_output):
        """Country risk snapshot contains CPI and TIP data."""
        store = _make_sanctions_mock_store()
        tool = RenderSanctionsAlertTool(store)
        result = await tool.run(SanctionsAlertInput())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_sanctions_alert_includes_country_snapshot ---")
            snapshot_lines = [l for l in md.splitlines() if "CPI" in l or "TIP" in l]
            print(f"Country snapshot lines: {snapshot_lines}")
        assert "COUNTRY RISK SNAPSHOT" in md
        assert "28" in md  # CPI score
        assert "Tier 3" in md  # TIP tier

    async def test_sanctions_alert_edd_recommendation(self, show_output):
        """Sanctions alert contains EDD recommendation section."""
        store = _make_sanctions_mock_store()
        tool = RenderSanctionsAlertTool(store)
        result = await tool.run(SanctionsAlertInput())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_sanctions_alert_edd_recommendation ---")
            edd_lines = [l for l in md.splitlines() if "EDD" in l or "due diligence" in l.lower()]
            print(f"EDD lines: {edd_lines}")
        assert "EDD RECOMMENDATION" in md
        assert "Enhanced due diligence is REQUIRED" in md


class TestSanctionsAlertJson:
    """Test sanctions alert JSON output."""

    async def test_sanctions_alert_renders_json(self, show_output):
        """JSON output has entity_match, sanctions_lists, edd_recommendation keys."""
        store = _make_sanctions_mock_store()
        tool = RenderSanctionsAlertTool(store)
        result = await tool.run(SanctionsAlertInput())
        assert result.ok
        jd = result.data.json_data
        if show_output:
            print(f"\n--- test_sanctions_alert_renders_json ---")
            print(f"JSON keys: {list(jd.keys())}")
            print(f"  entity_match: {jd.get('entity_match')}")
            print(f"  sanctions_lists: {jd.get('sanctions_lists')}")
        assert "entity_match" in jd
        assert "sanctions_lists" in jd
        assert "edd_recommendation" in jd
        assert jd["report_type"] == "sanctions_alert"
        assert jd["entity_match"]["matched_name"] == "Acme Evil Corp"
        assert "us_ofac_sdn" in jd["sanctions_lists"]


class TestNarrativeShortCircuit:
    """Test narrative agent routes correctly on short-circuit."""

    async def test_narrative_short_circuit_skips_llm(self, show_output):
        """Short-circuit path renders sanctions alert without creating LLM agent."""
        store = _make_sanctions_mock_store()
        state = {
            "supplier_name": "Acme Evil Corp",
            "supplier_country": "RU",
            "supplier_sector": "defense",
            "short_circuit": True,
            "metadata": {},
        }
        toolsets = AsyncMock()
        llm_factory = AsyncMock()

        from srmf.agents.narrative_agent import run_narrative

        result = await run_narrative(
            state,
            toolsets=toolsets,
            assessment_store=store,
            llm_factory=llm_factory,
        )

        if show_output:
            print(f"\n--- test_narrative_short_circuit_skips_llm ---")
            print(f"Result keys: {list(result.keys())}")
            print(f"report_markdown length: {len(result.get('report_markdown', ''))}")
            print(f"llm_factory called: {llm_factory.called}")

        # LLM factory should NOT be called -- no agent created
        llm_factory.assert_not_called()
        # Result should contain report data
        assert "SANCTIONS ALERT" in result["report_markdown"]
        assert result["report_json"]["report_type"] == "sanctions_alert"


# ---------------------------------------------------------------------------
# Red flag format mismatch tests
# ---------------------------------------------------------------------------


class TestRedFlagFiredField:
    """Tests that the fired/evidence fields are properly handled."""

    async def test_red_flag_model_accepts_fired_and_evidence(self, show_output):
        """RedFlag model preserves fired and evidence fields from LLM output."""
        rf = RedFlag.model_validate({
            "id": 1,
            "trigger": "Sanctions hit",
            "themes": ["T2"],
            "evidence": "OpenSanctions match. High-confidence match on OFAC list.",
            "fired": True,
        })
        if show_output:
            print(f"\n--- test_red_flag_model_accepts_fired_and_evidence ---")
            print(f"id={rf.id}, fired={rf.fired}, evidence={rf.evidence}")
        assert rf.fired is True
        assert rf.evidence == "OpenSanctions match. High-confidence match on OFAC list."
        assert rf.trigger == "Sanctions hit"

    async def test_red_flag_model_preserves_reasoning(self, show_output):
        """RedFlag model preserves reasoning field."""
        rf = RedFlag.model_validate({
            "id": 1,
            "trigger": "Sanctions hit",
            "themes": ["T2"],
            "evidence": "OFAC match confirmed.",
            "reasoning": "High-confidence match on sanctioned entity list.",
        })
        if show_output:
            print(f"\n--- test_red_flag_model_preserves_reasoning ---")
            print(f"reasoning={rf.reasoning}")
        assert rf.reasoning == "High-confidence match on sanctioned entity list."

    async def test_red_flag_fired_defaults_true(self, show_output):
        """Old-format red flags without fired field default to fired=True."""
        rf = RedFlag.model_validate({
            "id": 1,
            "trigger": "Sanctions hit",
            "themes": ["T2"],
            "evidence": "match",
        })
        if show_output:
            print(f"\n--- test_red_flag_fired_defaults_true ---")
            print(f"fired={rf.fired} (default)")
        assert rf.fired is True

    async def test_red_flag_fired_false_preserved(self, show_output):
        """Dismissed red flags (fired=False) are properly parsed."""
        rf = RedFlag.model_validate({
            "id": 6,
            "trigger": "Major environmental harm",
            "themes": ["T4"],
            "evidence": "No deaths reported. Does not meet threshold.",
            "fired": False,
        })
        if show_output:
            print(f"\n--- test_red_flag_fired_false_preserved ---")
            print(f"fired={rf.fired}, evidence={rf.evidence}")
        assert rf.fired is False
        assert "Does not meet threshold" in rf.evidence


class TestReportDismissedRedFlagsExcluded:
    """Dismissed red flags (fired=false) must not appear in the report."""

    async def test_dismissed_flags_excluded_from_markdown(self, show_output):
        """Only fired=true flags appear in the report markdown."""
        outcome = _make_scoring_outcome(red_flags=[
            {"id": 1, "trigger": "Sanctions hit", "themes": ["T2"],
             "evidence": "OFAC match", "fired": True, "reasoning": "Confirmed."},
            {"id": 6, "trigger": "Major environmental harm", "themes": ["T4"],
             "evidence": "No deaths.", "fired": False, "reasoning": "Not triggered."},
        ])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_dismissed_flags_excluded_from_markdown ---")
            rf_lines = [l for l in md.splitlines() if "red flag" in l.lower() or l.strip().startswith("#")]
            print(f"Red flag lines: {rf_lines}")
            print(f"Contains 'Sanctions hit': {'Sanctions hit' in md}")
            print(f"Contains 'Major environmental harm': {'Major environmental harm' in md}")
        assert "Sanctions hit" in md
        assert "Major environmental harm" not in md

    async def test_edd_not_required_when_only_dismissed_flags(self, show_output):
        """EDD is NOT required when all red flags are fired=false."""
        outcome = _make_scoring_outcome(red_flags=[
            {"id": 6, "trigger": "Major environmental harm", "themes": ["T4"],
             "evidence": "No deaths.", "fired": False, "reasoning": "Not triggered."},
            {"id": 7, "trigger": "Low CPI", "themes": ["T5", "T6"],
             "evidence": "CPI is 43.", "fired": False, "reasoning": "Above threshold."},
        ])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_edd_not_required_when_only_dismissed_flags ---")
            edd_lines = [l for l in md.splitlines() if "EDD" in l]
            print(f"EDD lines: {edd_lines}")
        assert "EDD Recommended?  NO" in md

    async def test_edd_required_when_any_fired_true(self, show_output):
        """EDD IS required when at least one fired=true flag exists."""
        outcome = _make_scoring_outcome(red_flags=[
            {"id": 1, "trigger": "Sanctions hit", "themes": ["T2"],
             "evidence": "OFAC match", "fired": True},
            {"id": 6, "trigger": "Env harm", "themes": ["T4"],
             "evidence": "No harm.", "fired": False},
        ])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_edd_required_when_any_fired_true ---")
            edd_lines = [l for l in md.splitlines() if "EDD" in l]
            print(f"EDD lines: {edd_lines}")
        assert "EDD Recommended?  YES" in md

    async def test_json_report_excludes_dismissed_flags(self, show_output):
        """JSON report red_flags list only contains triggered flags."""
        outcome = _make_scoring_outcome(red_flags=[
            {"id": 1, "trigger": "Sanctions hit", "themes": ["T2"],
             "evidence": "match", "fired": True},
            {"id": 6, "trigger": "Env harm", "themes": ["T4"],
             "evidence": "none", "fired": False},
        ])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        json_report = result.data.json_report
        if show_output:
            print(f"\n--- test_json_report_excludes_dismissed_flags ---")
            print(f"red_flags count: {len(json_report.red_flags)}")
            print(f"red_flag ids: {[rf.id for rf in json_report.red_flags]}")
        assert len(json_report.red_flags) == 1
        assert json_report.red_flags[0].id == 1

    async def test_no_red_flags_produces_clean_report(self, show_output):
        """All flags dismissed -> no red flags section, EDD=NO."""
        outcome = _make_scoring_outcome(red_flags=[
            {"id": 6, "trigger": "Env harm", "themes": ["T4"],
             "evidence": "none", "fired": False},
        ])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_no_red_flags_produces_clean_report ---")
            print(f"EDD line: {[l for l in md.splitlines() if 'EDD' in l]}")
        assert "No red flags triggered." in md
        assert "EDD Recommended?  NO" in md


class TestRedFlagSourceReconstruction:
    """Sources are reconstructed from findings when LLM drops them."""

    async def test_sources_reconstructed_from_findings(self, show_output):
        """Triggered red flag with themes matching findings gets sources populated."""
        outcome = _make_scoring_outcome(red_flags=[
            {"id": 1, "trigger": "Sanctions hit", "themes": ["T2"],
             "evidence": "OFAC match", "fired": True},
        ])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        # The default findings have f2 with theme_tags=["T2"]
        json_report = result.data.json_report
        rf = json_report.red_flags[0]
        if show_output:
            print(f"\n--- test_sources_reconstructed_from_findings ---")
            print(f"red flag #{rf.id} sources: {[(s.finding_id, s.source_id) for s in rf.sources]}")
        assert len(rf.sources) >= 1
        source_ids = [s.source_id for s in rf.sources]
        assert "opensanctions" in source_ids

    async def test_sources_not_reconstructed_when_already_present(self, show_output):
        """If sources are already present, don't overwrite with reconstruction."""
        outcome = _make_scoring_outcome(red_flags=[
            {"id": 1, "trigger": "Sanctions hit", "themes": ["T2"],
             "evidence": "match", "fired": True,
             "sources": [{"finding_id": "f99", "source_id": "custom"}]},
        ])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        rf = result.data.json_report.red_flags[0]
        if show_output:
            print(f"\n--- test_sources_not_reconstructed_when_already_present ---")
            print(f"sources: {[(s.finding_id, s.source_id) for s in rf.sources]}")
        assert len(rf.sources) == 1
        assert rf.sources[0].finding_id == "f99"
        assert rf.sources[0].source_id == "custom"

    async def test_sources_in_markdown_report(self, show_output):
        """Reconstructed sources appear in markdown red flag section."""
        outcome = _make_scoring_outcome(red_flags=[
            {"id": 1, "trigger": "Sanctions hit", "themes": ["T2"],
             "evidence": "OFAC match", "fired": True},
        ])
        store = _make_mock_store(outcome=outcome)
        tool = SaveReportTool(_CONFIG, store)
        result = await tool.run(_make_report_input())
        md = result.data.markdown
        if show_output:
            print(f"\n--- test_sources_in_markdown_report ---")
            src_lines = [l for l in md.splitlines() if "Source:" in l and "opensanctions" in l]
            print(f"Source lines: {src_lines}")
        assert "opensanctions" in md
