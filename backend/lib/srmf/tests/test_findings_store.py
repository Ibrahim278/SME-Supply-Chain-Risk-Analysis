"""Tests for findings tools, store layer additions, config migration, and model updates."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from srmf.providers.store import FileAssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot
from srmf.interfaces import AssessmentStore
from srmf.models import (
    PipelineInput,
    RiskFramework,
    ScoringOutcome,
    SourceTrustCatalog,
)
from srmf.tools.findings import (
    GetFindingsTool,
    SaveEntityProfileTool,
    SaveFindingTool,
    SaveIdentifiedPersonTool,
    _strip_raw_data,
)
from srmf.tools.models import (
    CalculateThemeScoreInput,
    CheckRedFlagsData,
    CheckRedFlagsInput,
    AssessConfidenceInput,
    GetFindingsInput,
    GetScoresData,
    SaveEntityProfileInput,
    SaveFindingInput,
    SaveIdentifiedPersonInput,
    SaveScoringOutcomeInput,
)


CONFIG_DIR = Path(__file__).parent.parent / "srmf" / "conf"
DATA_DIR = Path(__file__).parent.parent / "data"

SAMPLE_FINDING = {
    "finding_id": "f_test_001",
    "source_id": "cpi",
    "source_url": None,
    "source_domain": None,
    "source_tier": 2,
    "source_type": "curated",
    "theme_tags": ["T5", "T6"],
    "indicator_ids": ["T5_CPI_INVERT", "T6_CPI"],
    "category": "governance",
    "summary": "CPI score 24 for Bangladesh",
    "raw_data": {"cpi_score": 24},
    "confidence": 1.0,
    "timestamp": "2026-03-17T00:00:00Z",
    "status": "confirmed",
}

SAMPLE_FINDING_2 = {
    "finding_id": "f_test_002",
    "source_id": "ilab",
    "source_url": None,
    "source_domain": None,
    "source_tier": 2,
    "source_type": "curated",
    "theme_tags": ["T3"],
    "indicator_ids": ["T3_ILAB_HIT"],
    "category": "labour",
    "summary": "ILAB match: garments in Bangladesh",
    "raw_data": {"goods": ["garments"]},
    "confidence": 1.0,
    "timestamp": "2026-03-17T00:00:00Z",
    "status": "confirmed",
}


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


def _make_assessment_store() -> FileAssessmentStore:
    """Create a FileAssessmentStore for mutable state tests."""
    return FileAssessmentStore(data_dir=DATA_DIR, run_id="test-findings")


# --- Strip raw data unit tests ---


class TestStripRawData:
    def test_strips_raw_data(self, show_output):
        """raw_data and non-summary keys are removed."""
        result = _strip_raw_data(SAMPLE_FINDING)
        if show_output:
            print(f"\n--- _strip_raw_data ---")
            print(f"input keys: {sorted(SAMPLE_FINDING.keys())}")
            print(f"output keys: {sorted(result.keys())}")
        assert "raw_data" not in result
        assert "source_url" not in result
        assert "source_domain" not in result
        assert result["finding_id"] == "f_test_001"
        assert result["summary"] == "CPI score 24 for Bangladesh"
        assert result["theme_tags"] == ["T5", "T6"]

    def test_preserves_all_summary_keys(self, show_output):
        """All summary-level keys are preserved when present."""
        result = _strip_raw_data(SAMPLE_FINDING)
        expected_keys = {
            "finding_id", "source_id", "source_tier", "source_type",
            "theme_tags", "indicator_ids", "category", "summary",
            "confidence", "timestamp", "status",
        }
        if show_output:
            print(f"\n--- _strip_raw_data (summary keys) ---")
            print(f"expected: {sorted(expected_keys)}")
            print(f"actual: {sorted(result.keys())}")
        assert set(result.keys()) == expected_keys

    def test_does_not_mutate_original(self, show_output):
        """Original finding dict is not modified."""
        original_keys = set(SAMPLE_FINDING.keys())
        _strip_raw_data(SAMPLE_FINDING)
        assert set(SAMPLE_FINDING.keys()) == original_keys
        assert "raw_data" in SAMPLE_FINDING

    def test_handles_extra_unknown_keys(self, show_output):
        """Extra keys not in the summary set are stripped."""
        finding = {**SAMPLE_FINDING, "extra_field": "should_be_stripped"}
        result = _strip_raw_data(finding)
        if show_output:
            print(f"\n--- _strip_raw_data (extra keys) ---")
            print(f"output keys: {sorted(result.keys())}")
        assert "extra_field" not in result
        assert "raw_data" not in result

    def test_handles_empty_dict(self, show_output):
        """Empty dict returns empty dict."""
        result = _strip_raw_data({})
        if show_output:
            print(f"\n--- _strip_raw_data (empty) ---")
            print(f"result: {result}")
        assert result == {}


# --- Config migration tests ---


class TestConfigMigration:
    @pytest.fixture(autouse=True)
    def load_config(self):
        with open(CONFIG_DIR / "risk_framework.json") as f:
            self.config = json.load(f)
        self.rf = RiskFramework(self.config)

    def test_t5_cpi_invert_has_interpretation_key(self, show_output):
        ind = self.rf.indicator("T5_CPI_INVERT")
        if show_output:
            print(f"\n--- T5_CPI_INVERT ---")
            print(f"interpretation_key: {ind.get('interpretation_key')}")
            print(f"raw_data_key: {ind.get('raw_data_key')}")
        assert ind.get("interpretation_key") == "cpi"
        assert ind.get("raw_data_key") == "cpi_score"

    def test_t6_child_labor_has_raw_data_key(self, show_output):
        ind = self.rf.indicator("T6_CHILD_LABOR")
        if show_output:
            print(f"\n--- T6_CHILD_LABOR ---")
            print(f"raw_data_key: {ind.get('raw_data_key')}")
            print(f"scale: {ind['scoring'].get('scale')}")
        assert ind.get("raw_data_key") == "child_labor_rate"
        assert ind["scoring"].get("scale") == [0, 100]

    def test_t3_tip_has_raw_data_key(self, show_output):
        ind = self.rf.indicator("T3_TIP")
        if show_output:
            print(f"\n--- T3_TIP ---")
            print(f"raw_data_key: {ind.get('raw_data_key')}")
        assert ind.get("raw_data_key") == "tip_tier"

    def test_t6_gsi_has_interpretation_key(self, show_output):
        ind = self.rf.indicator("T6_GSI")
        if show_output:
            print(f"\n--- T6_GSI ---")
            print(f"interpretation_key: {ind.get('interpretation_key')}")
            print(f"raw_data_key: {ind.get('raw_data_key')}")
        assert ind.get("interpretation_key") == "gsi"
        assert ind.get("raw_data_key") == "gsi_prevalence"

    def test_t5_wgi_low_has_interpretation_key(self, show_output):
        ind = self.rf.indicator("T5_WGI_LOW")
        if show_output:
            print(f"\n--- T5_WGI_LOW ---")
            print(f"interpretation_key: {ind.get('interpretation_key')}")
            print(f"raw_data_key: {ind.get('raw_data_key')}")
        assert ind.get("interpretation_key") == "wgi"
        assert ind.get("raw_data_key") == "wgi_avg"

    def test_t4_low_epi_has_interpretation_key(self, show_output):
        ind = self.rf.indicator("T4_LOW_EPI")
        if show_output:
            print(f"\n--- T4_LOW_EPI ---")
            print(f"interpretation_key: {ind.get('interpretation_key')}")
            print(f"raw_data_key: {ind.get('raw_data_key')}")
        assert ind.get("interpretation_key") == "epi"
        assert ind.get("raw_data_key") == "epi_score"

    def test_t6_cpi_has_interpretation_key(self, show_output):
        ind = self.rf.indicator("T6_CPI")
        if show_output:
            print(f"\n--- T6_CPI ---")
            print(f"interpretation_key: {ind.get('interpretation_key')}")
            print(f"raw_data_key: {ind.get('raw_data_key')}")
        assert ind.get("interpretation_key") == "cpi"
        assert ind.get("raw_data_key") == "cpi_score"

    def test_t3_ilab_hit_has_scoring_guidance(self, show_output):
        ind = self.rf.indicator("T3_ILAB_HIT")
        if show_output:
            print(f"\n--- T3_ILAB_HIT ---")
            print(f"scoring_guidance: {ind.get('scoring_guidance')}")
        assert isinstance(ind.get("scoring_guidance"), str)
        assert len(ind["scoring_guidance"]) > 10

    def test_t3_allegation_has_scoring_guidance(self, show_output):
        ind = self.rf.indicator("T3_ALLEGATION")
        if show_output:
            print(f"\n--- T3_ALLEGATION ---")
            print(f"scoring_guidance: {ind.get('scoring_guidance')}")
        assert isinstance(ind.get("scoring_guidance"), str)
        assert len(ind["scoring_guidance"]) > 10

    def test_red_flag_1_deterministic(self, show_output):
        trigger = self.rf.red_flag(1)
        if show_output:
            print(f"\n--- Red flag #1 ---")
            print(f"evaluation: {trigger.get('evaluation')}")
            print(f"indicator_ids: {trigger.get('indicator_ids')}")
        assert trigger["evaluation"] == "deterministic"
        assert set(trigger["indicator_ids"]) == {
            "T2_EXACT_MATCH", "T2_FUZZY_HIGH", "T1_PEP_HIT", "T1_INTERPOL"
        }

    def test_red_flag_2_deterministic(self, show_output):
        trigger = self.rf.red_flag(2)
        if show_output:
            print(f"\n--- Red flag #2 ---")
            print(f"evaluation: {trigger.get('evaluation')}")
            print(f"indicator_ids: {trigger.get('indicator_ids')}")
        assert trigger["evaluation"] == "deterministic"
        assert trigger["indicator_ids"] == ["T3_UFLPA"]

    def test_red_flag_3_deterministic(self, show_output):
        trigger = self.rf.red_flag(3)
        if show_output:
            print(f"\n--- Red flag #3 ---")
            print(f"evaluation: {trigger.get('evaluation')}")
            print(f"indicator_ids: {trigger.get('indicator_ids')}")
        assert trigger["evaluation"] == "deterministic"
        assert trigger["indicator_ids"] == ["T2_MDB"]

    def test_red_flag_8_deterministic(self, show_output):
        trigger = self.rf.red_flag(8)
        if show_output:
            print(f"\n--- Red flag #8 ---")
            print(f"evaluation: {trigger.get('evaluation')}")
            print(f"indicator_ids: {trigger.get('indicator_ids')}")
        assert trigger["evaluation"] == "deterministic"
        assert trigger["indicator_ids"] == ["T1_NO_BO"]

    def test_red_flag_11_deterministic(self, show_output):
        trigger = self.rf.red_flag(11)
        if show_output:
            print(f"\n--- Red flag #11 ---")
            print(f"evaluation: {trigger.get('evaluation')}")
            print(f"indicator_ids: {trigger.get('indicator_ids')}")
        assert trigger["evaluation"] == "deterministic"
        assert trigger["indicator_ids"] == ["T1_INTERPOL"]

    def test_red_flags_4567_9_judgemental(self, show_output):
        for tid in [4, 5, 6, 7, 9]:
            trigger = self.rf.red_flag(tid)
            if show_output:
                print(f"\n--- Red flag #{tid} ---")
                print(f"evaluation: {trigger.get('evaluation')}")
            assert trigger["evaluation"] == "judgemental", f"Trigger #{tid}"

    def test_red_flag_10_manual(self, show_output):
        trigger = self.rf.red_flag(10)
        if show_output:
            print(f"\n--- Red flag #10 ---")
            print(f"evaluation: {trigger.get('evaluation')}")
        assert trigger["evaluation"] == "manual"

    def test_interpretation_rules_have_scale(self, show_output):
        for key in ["cpi", "wgi", "epi", "gsi", "child_labor_wb"]:
            interp = self.rf.interpretation(key)
            if show_output:
                print(f"\n--- interpretation_rules.{key} ---")
                print(f"scale: {interp.get('scale')}")
            assert "scale" in interp, f"Missing scale on {key}"
            assert len(interp["scale"]) == 2, f"Scale on {key} should be [min, max]"


# --- Model update tests ---


class TestModelUpdates:
    def test_calculate_theme_score_input_has_judgement_overrides(self, show_output):
        inp = CalculateThemeScoreInput(
            theme_id="T1",
            findings=[],
            judgement_overrides={"T1_SHELL": {"points": 25, "reasoning": "test"}},
        )
        if show_output:
            print(f"\n--- CalculateThemeScoreInput ---")
            print(f"judgement_overrides: {inp.judgement_overrides}")
        assert inp.judgement_overrides == {"T1_SHELL": {"points": 25, "reasoning": "test"}}

    def test_check_red_flags_input_has_indicators_fired(self, show_output):
        inp = CheckRedFlagsInput(
            indicators_fired={"T1": ["T1_NO_BO", "T1_PEP_HIT"]},
        )
        if show_output:
            print(f"\n--- CheckRedFlagsInput ---")
            print(f"indicators_fired: {inp.indicators_fired}")
        assert "T1" in inp.indicators_fired

    def test_assess_confidence_input_has_failed_sources(self, show_output):
        inp = AssessConfidenceInput(failed_sources=["opensanctions"])
        if show_output:
            print(f"\n--- AssessConfidenceInput ---")
            print(f"failed_sources: {inp.failed_sources}")
        assert inp.failed_sources == ["opensanctions"]

    def test_check_red_flags_data_has_needs_judgment(self, show_output):
        data = CheckRedFlagsData(needs_judgment=[{"id": 4, "trigger": "test"}])
        if show_output:
            print(f"\n--- CheckRedFlagsData ---")
            print(f"needs_judgment: {data.needs_judgment}")
        assert len(data.needs_judgment) == 1

    def test_save_scoring_outcome_input_has_new_fields(self, show_output):
        inp = SaveScoringOutcomeInput(
            theme_scores={"T1": 10.0},
            confidence_grade="B",
            judgement_reasoning={"T1_SHELL": {"points": 25, "reasoning": "test"}},
        )
        if show_output:
            print(f"\n--- SaveScoringOutcomeInput ---")
            print(f"judgement_reasoning: {inp.judgement_reasoning}")
        assert "T1_SHELL" in inp.judgement_reasoning

    def test_save_scoring_outcome_input_ignores_indicators_fired(self, show_output):
        """indicators_fired removed from input model; extra fields are silently ignored."""
        inp = SaveScoringOutcomeInput(
            theme_scores={"T1": 10.0},
            confidence_grade="B",
            indicators_fired={"T1": [{"id": "T1_NO_LEI", "points": 15}]},
        )
        if show_output:
            print(f"\n--- SaveScoringOutcomeInput ignores indicators_fired ---")
            print(f"has indicators_fired attr: {hasattr(inp, 'indicators_fired')}")
        # Field should be silently ignored (extra="ignore")
        assert not hasattr(inp, "indicators_fired") or "indicators_fired" not in inp.model_fields

    def test_get_scores_data_has_new_fields(self, show_output):
        data = GetScoresData(
            theme_scores={"T1": 10.0},
            composite_score=10.0,
            confidence_grade="B",
            judgement_reasoning={"T1_SHELL": {"points": 25}},
            indicators_fired={"T1": [{"id": "T1_NO_LEI"}]},
            research_gaps=["T3"],
        )
        if show_output:
            print(f"\n--- GetScoresData ---")
            print(f"judgement_reasoning: {data.judgement_reasoning}")
            print(f"indicators_fired: {data.indicators_fired}")
            print(f"research_gaps: {data.research_gaps}")
        assert data.research_gaps == ["T3"]


# --- Store layer tests ---


class TestStoreLayerAdditions:
    def test_scoring_outcome_model_validates(self, show_output):
        outcome = ScoringOutcome(
            theme_scores={"T1": 15.0, "T2": 30.0},
            composite_score=22.5,
            traffic_light="green",
            confidence_grade="B",
        )
        if show_output:
            print(f"\n--- ScoringOutcome ---")
            print(f"theme_scores: {outcome.theme_scores}")
            print(f"composite_score: {outcome.composite_score}")
        assert outcome.composite_score == 22.5
        assert outcome.traffic_light == "green"

    def test_pipeline_input_model_validates(self, show_output):
        inp = PipelineInput(
            supplier_name="Test Corp",
            country="BD",
            sector="textiles",
        )
        if show_output:
            print(f"\n--- PipelineInput ---")
            print(f"supplier_name: {inp.supplier_name}")
            print(f"country: {inp.country}")
        assert inp.supplier_name == "Test Corp"
        assert inp.country == "BD"

    def test_assessment_store_has_fetch_all_method(self, show_output):
        assert hasattr(AssessmentStore, "fetch_all")
        if show_output:
            print(f"\n--- AssessmentStore.fetch_all ---")
            print("Method exists on Protocol")

    async def test_assessment_store_fetch_all_returns_collection(self, tmp_path, show_output):
        store = FileAssessmentStore(data_dir=tmp_path, run_id="test-run")
        await store.persist("test_coll", "id1", {"value": 1})
        await store.persist("test_coll", "id2", {"value": 2})
        result = await store.fetch_all("test_coll")
        if show_output:
            print(f"\n--- FileAssessmentStore.fetch_all ---")
            print(f"all items: {result}")
        assert len(result) == 2
        assert result["id1"]["value"] == 1
        assert result["id2"]["value"] == 2

    async def test_assessment_store_fetch_all_empty_collection(self, tmp_path, show_output):
        store = FileAssessmentStore(data_dir=tmp_path, run_id="test-run")
        result = await store.fetch_all("nonexistent")
        if show_output:
            print(f"\n--- FileAssessmentStore.fetch_all empty ---")
            print(f"result: {result}")
        assert result == {}


# --- Findings tools tests ---


class TestFindingsTools:
    @pytest.fixture
    def assessment_store(self, tmp_path):
        return FileAssessmentStore(data_dir=tmp_path, run_id="test-findings")

    @pytest.fixture
    def config(self):
        return _make_config()

    async def test_save_finding(self, config, assessment_store, show_output):
        tool = SaveFindingTool(config, assessment_store)
        result = await tool.run(SaveFindingInput(finding=SAMPLE_FINDING))
        if show_output:
            print(f"\n--- SaveFindingTool ---")
            print(f"ok: {result.ok}, saved: {result.data.saved}")
            print(f"finding_id: {result.data.finding_id}")
        assert result.ok
        assert result.data.saved is True
        assert result.data.finding_id == "f_test_001"

    async def test_get_findings_no_filter(self, config, assessment_store, show_output):
        save_tool = SaveFindingTool(config, assessment_store)
        await save_tool.run(SaveFindingInput(finding=SAMPLE_FINDING))
        await save_tool.run(SaveFindingInput(finding=SAMPLE_FINDING_2))

        tool = GetFindingsTool(assessment_store)
        result = await tool.run(GetFindingsInput())
        if show_output:
            print(f"\n--- GetFindingsTool (no filter) ---")
            print(f"ok: {result.ok}, count: {len(result.data.findings)}")
        assert result.ok
        assert len(result.data.findings) == 2

    async def test_get_findings_filter_by_theme(self, config, assessment_store, show_output):
        save_tool = SaveFindingTool(config, assessment_store)
        await save_tool.run(SaveFindingInput(finding=SAMPLE_FINDING))
        await save_tool.run(SaveFindingInput(finding=SAMPLE_FINDING_2))

        tool = GetFindingsTool(assessment_store)
        result = await tool.run(GetFindingsInput(theme="T3"))
        if show_output:
            print(f"\n--- GetFindingsTool (theme=T3) ---")
            print(f"ok: {result.ok}, count: {len(result.data.findings)}")
            for f in result.data.findings:
                print(f"  {f['finding_id']}: {f['theme_tags']}")
        assert result.ok
        assert len(result.data.findings) == 1
        assert result.data.findings[0]["finding_id"] == "f_test_002"

    async def test_get_findings_summary_only(self, config, assessment_store, show_output):
        """summary_only=true strips raw_data and non-summary keys from findings."""
        save_tool = SaveFindingTool(config, assessment_store)
        await save_tool.run(SaveFindingInput(finding=SAMPLE_FINDING))
        await save_tool.run(SaveFindingInput(finding=SAMPLE_FINDING_2))

        tool = GetFindingsTool(assessment_store)
        result = await tool.run(GetFindingsInput(summary_only=True))
        if show_output:
            print(f"\n--- GetFindingsTool (summary_only=True) ---")
            print(f"ok: {result.ok}, count: {len(result.data.findings)}")
            for f in result.data.findings:
                print(f"  keys: {sorted(f.keys())}")
        assert result.ok
        assert len(result.data.findings) == 2

        for f in result.data.findings:
            # raw_data must be stripped
            assert "raw_data" not in f
            # source_url and source_domain should also be stripped
            assert "source_url" not in f
            assert "source_domain" not in f
            # essential keys must be preserved
            assert "finding_id" in f
            assert "source_id" in f
            assert "summary" in f
            assert "theme_tags" in f
            assert "indicator_ids" in f
            assert "status" in f

    async def test_get_findings_summary_only_with_filter(self, config, assessment_store, show_output):
        """summary_only works together with theme filter."""
        save_tool = SaveFindingTool(config, assessment_store)
        await save_tool.run(SaveFindingInput(finding=SAMPLE_FINDING))
        await save_tool.run(SaveFindingInput(finding=SAMPLE_FINDING_2))

        tool = GetFindingsTool(assessment_store)
        result = await tool.run(GetFindingsInput(theme="T3", summary_only=True))
        if show_output:
            print(f"\n--- GetFindingsTool (theme=T3, summary_only=True) ---")
            print(f"ok: {result.ok}, count: {len(result.data.findings)}")
            for f in result.data.findings:
                print(f"  {f['finding_id']}: keys={sorted(f.keys())}")
        assert result.ok
        assert len(result.data.findings) == 1
        assert result.data.findings[0]["finding_id"] == "f_test_002"
        assert "raw_data" not in result.data.findings[0]

    async def test_get_findings_full_mode_preserves_raw_data(self, config, assessment_store, show_output):
        """Default (summary_only=false) still returns raw_data."""
        save_tool = SaveFindingTool(config, assessment_store)
        await save_tool.run(SaveFindingInput(finding=SAMPLE_FINDING))

        tool = GetFindingsTool(assessment_store)
        result = await tool.run(GetFindingsInput())
        if show_output:
            print(f"\n--- GetFindingsTool (full mode) ---")
            print(f"ok: {result.ok}, keys: {sorted(result.data.findings[0].keys())}")
        assert result.ok
        f = result.data.findings[0]
        assert "raw_data" in f
        assert f["raw_data"] == {"cpi_score": 24}

    async def test_save_entity_profile(self, assessment_store, show_output):
        tool = SaveEntityProfileTool(assessment_store)
        result = await tool.run(SaveEntityProfileInput(
            profile={"legal_name": "Test Corp", "registered_country": "BD"}
        ))
        if show_output:
            print(f"\n--- SaveEntityProfileTool ---")
            print(f"ok: {result.ok}, saved: {result.data.saved}")
        assert result.ok
        assert result.data.saved is True
        # Verify stored via entity_profile() -- same path report tool uses
        stored = await assessment_store.entity_profile()
        if show_output:
            print(f"round-trip read: {stored}")
        assert stored["legal_name"] == "Test Corp"

    async def test_save_identified_person(self, assessment_store, show_output):
        tool = SaveIdentifiedPersonTool(assessment_store)
        result = await tool.run(SaveIdentifiedPersonInput(
            person={"name": "John Doe", "role": "director"}
        ))
        if show_output:
            print(f"\n--- SaveIdentifiedPersonTool ---")
            print(f"ok: {result.ok}, saved: {result.data.saved}")
            print(f"key: {result.data.key}")
        assert result.ok
        assert result.data.saved is True
        assert result.data.key == "john_doe_director"
