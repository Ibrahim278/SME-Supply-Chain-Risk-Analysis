"""Unit tests for SRMF config validators — no DB required."""
import json
from pathlib import Path

import pytest

from app.schemas.srmf_config.risk_framework import RiskFrameworkPatch
from app.schemas.srmf_config.entity_resolution import EntityResolutionPatch
from app.schemas.srmf_config.source_catalog import SourceCatalogPatch
from app.schemas.srmf_config.prompts import PromptsPatch
from app.services.config_validators import (
    validate_risk_framework_patch,
    validate_entity_resolution_patch,
    validate_source_catalog_patch,
    validate_prompts_patch,
)

_CONF_DIR = Path(__file__).resolve().parents[1] / "lib" / "srmf" / "srmf" / "conf"


@pytest.fixture(scope="module")
def rf_config():
    return json.loads((_CONF_DIR / "risk_framework.json").read_text())


@pytest.fixture(scope="module")
def er_config():
    return json.loads((_CONF_DIR / "entity_resolution.json").read_text())


@pytest.fixture(scope="module")
def sc_config():
    return json.loads((_CONF_DIR / "source_catalog.json").read_text())


@pytest.fixture(scope="module")
def prompts_config():
    return json.loads((_CONF_DIR / "prompts.json").read_text())


# ── Risk Framework ──


class TestRiskFrameworkValidator:
    def test_valid_weight_change(self, rf_config):
        """Changing a weight while keeping sum = 1.0 passes."""
        patch = RiskFrameworkPatch(
            themes={"T1": {"weight": 0.15}, "T3": {"weight": 0.15}}
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert errors == []

    def test_weights_must_sum_to_one(self, rf_config):
        patch = RiskFrameworkPatch(themes={"T1": {"weight": 0.50}})
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("sum to 1.0" in e for e in errors)

    def test_unknown_theme_id(self, rf_config):
        patch = RiskFrameworkPatch(themes={"T99": {"name": "Fake"}})
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("T99" in e for e in errors)

    def test_unknown_indicator_id(self, rf_config):
        patch = RiskFrameworkPatch(
            themes={"T1": {"indicators": {"FAKE_IND": {"description": "x"}}}}
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("FAKE_IND" in e for e in errors)

    def test_valid_indicator_description_change(self, rf_config):
        patch = RiskFrameworkPatch(
            themes={"T1": {"indicators": {"T1_NO_BO": {"description": "New desc"}}}}
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert errors == []

    def test_valid_points_change(self, rf_config):
        patch = RiskFrameworkPatch(
            themes={"T1": {"indicators": {"T1_NO_BO": {"scoring": {"points": 40}}}}}
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert errors == []

    def test_points_range_inverted(self, rf_config):
        patch = RiskFrameworkPatch(
            themes={
                "T1": {
                    "indicators": {
                        "T1_CLEAR": {"scoring": {"points_range": [20, 5]}}
                    }
                }
            }
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("points_range min" in e for e in errors)

    def test_valid_traffic_light(self, rf_config):
        patch = RiskFrameworkPatch(
            traffic_light={
                "green": {"min": 0, "max": 30},
                "amber": {"min": 31, "max": 70},
                "red": {"min": 71, "max": 100},
            }
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert errors == []

    def test_traffic_light_gap(self, rf_config):
        patch = RiskFrameworkPatch(
            traffic_light={
                "green": {"min": 0, "max": 30},
                "amber": {"min": 35, "max": 70},
                "red": {"min": 71, "max": 100},
            }
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("gap/overlap" in e for e in errors)

    def test_traffic_light_not_start_at_zero(self, rf_config):
        patch = RiskFrameworkPatch(
            traffic_light={
                "green": {"min": 5, "max": 30},
                "amber": {"min": 31, "max": 70},
                "red": {"min": 71, "max": 100},
            }
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("start at 0" in e for e in errors)

    def test_traffic_light_not_end_at_100(self, rf_config):
        patch = RiskFrameworkPatch(
            traffic_light={
                "green": {"min": 0, "max": 30},
                "amber": {"min": 31, "max": 70},
                "red": {"min": 71, "max": 90},
            }
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("end at 100" in e for e in errors)

    def test_unknown_interpretation_rule(self, rf_config):
        patch = RiskFrameworkPatch(
            interpretation_rules={"fake_rule": {"scale": [0, 100]}}
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("fake_rule" in e for e in errors)

    def test_valid_interpretation_scale(self, rf_config):
        patch = RiskFrameworkPatch(
            interpretation_rules={"cpi": {"scale": [0, 50]}}
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert errors == []

    def test_interpretation_scale_inverted(self, rf_config):
        patch = RiskFrameworkPatch(
            interpretation_rules={"cpi": {"scale": [100, 0]}}
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("scale min" in e for e in errors)

    def test_unknown_red_flag_trigger(self, rf_config):
        patch = RiskFrameworkPatch(red_flag_triggers={99: {"trigger": "Fake"}})
        errors = validate_risk_framework_patch(rf_config, patch)
        assert any("99" in e for e in errors)

    def test_valid_red_flag_text_change(self, rf_config):
        patch = RiskFrameworkPatch(
            red_flag_triggers={1: {"trigger": "Updated description"}}
        )
        errors = validate_risk_framework_patch(rf_config, patch)
        assert errors == []

    def test_name_only_change_no_weight_issue(self, rf_config):
        """Changing only a name should not trigger weight validation."""
        patch = RiskFrameworkPatch(themes={"T1": {"name": "Renamed Theme"}})
        errors = validate_risk_framework_patch(rf_config, patch)
        assert errors == []

    def test_empty_patch(self, rf_config):
        patch = RiskFrameworkPatch()
        errors = validate_risk_framework_patch(rf_config, patch)
        assert errors == []


# ── Entity Resolution ──


class TestEntityResolutionValidator:
    def test_valid_threshold_change(self, er_config):
        patch = EntityResolutionPatch(
            thresholds={"confirmed": 98, "discard_below": 85}
        )
        errors = validate_entity_resolution_patch(er_config, patch)
        assert errors == []

    def test_discard_above_confirmed(self, er_config):
        patch = EntityResolutionPatch(
            thresholds={"confirmed": 85, "discard_below": 90}
        )
        errors = validate_entity_resolution_patch(er_config, patch)
        assert any("discard_below" in e for e in errors)

    def test_discard_equals_confirmed(self, er_config):
        patch = EntityResolutionPatch(
            thresholds={"confirmed": 90, "discard_below": 90}
        )
        errors = validate_entity_resolution_patch(er_config, patch)
        assert any("discard_below" in e for e in errors)

    def test_partial_threshold_uses_existing(self, er_config):
        """Changing only confirmed still validates against existing discard_below."""
        patch = EntityResolutionPatch(thresholds={"confirmed": 85})
        errors = validate_entity_resolution_patch(er_config, patch)
        # existing discard_below is 90, which is >= 85
        assert any("discard_below" in e for e in errors)

    def test_pep_discard_above_confirmed(self, er_config):
        patch = EntityResolutionPatch(
            screening={"pep_thresholds": {"confirmed": 80, "discard_below": 95}}
        )
        errors = validate_entity_resolution_patch(er_config, patch)
        assert any("PEP discard_below" in e for e in errors)

    def test_valid_max_candidates(self, er_config):
        patch = EntityResolutionPatch(max_candidates_per_source=10)
        errors = validate_entity_resolution_patch(er_config, patch)
        assert errors == []

    def test_valid_scrape_cap(self, er_config):
        patch = EntityResolutionPatch(web_fallback={"scrape_cap": 5})
        errors = validate_entity_resolution_patch(er_config, patch)
        assert errors == []

    def test_empty_patch(self, er_config):
        patch = EntityResolutionPatch()
        errors = validate_entity_resolution_patch(er_config, patch)
        assert errors == []


# ── Source Catalog ──


class TestSourceCatalogValidator:
    def test_valid_tier_change(self, sc_config):
        patch = SourceCatalogPatch(
            domain_trust_domains={"reuters.com": {"tier": 2}}
        )
        errors = validate_source_catalog_patch(sc_config, patch)
        assert errors == []

    def test_unknown_trust_tier(self, sc_config):
        patch = SourceCatalogPatch(
            trust_tier_multipliers={"5": {"entity_multiplier": 0.5}}
        )
        errors = validate_source_catalog_patch(sc_config, patch)
        assert any("5" in e for e in errors)

    def test_valid_multiplier_change(self, sc_config):
        patch = SourceCatalogPatch(
            trust_tier_multipliers={"4": {"entity_multiplier": 0.75}}
        )
        errors = validate_source_catalog_patch(sc_config, patch)
        assert errors == []

    def test_empty_patch(self, sc_config):
        patch = SourceCatalogPatch()
        errors = validate_source_catalog_patch(sc_config, patch)
        assert errors == []


# ── Prompts ──


class TestPromptsValidator:
    def test_valid_prompt_change(self, prompts_config):
        """Changing text while keeping all placeholders passes."""
        original = prompts_config["scoring"]["system"]
        patch = PromptsPatch(prompts={"scoring": original + "\nExtra instruction."})
        errors = validate_prompts_patch(prompts_config, patch)
        assert errors == []

    def test_missing_placeholder(self, prompts_config):
        patch = PromptsPatch(prompts={"scoring": "Score the supplier."})
        errors = validate_prompts_patch(prompts_config, patch)
        assert any("supplier_name" in e for e in errors)

    def test_unknown_agent(self, prompts_config):
        patch = PromptsPatch(prompts={"fake_agent": "hello"})
        errors = validate_prompts_patch(prompts_config, patch)
        assert any("fake_agent" in e for e in errors)

    def test_multiple_agents(self, prompts_config):
        """Patching multiple agents at once, one valid one invalid."""
        original_scoring = prompts_config["scoring"]["system"]
        patch = PromptsPatch(
            prompts={
                "scoring": original_scoring,
                "fake_agent": "hello",
            }
        )
        errors = validate_prompts_patch(prompts_config, patch)
        assert len(errors) == 1
        assert "fake_agent" in errors[0]

    def test_narrative_has_no_required_placeholders(self, prompts_config):
        """Narrative prompt has no runtime placeholders — any text is valid."""
        patch = PromptsPatch(prompts={"narrative": "Write a report."})
        errors = validate_prompts_patch(prompts_config, patch)
        assert errors == []
