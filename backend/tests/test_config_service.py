"""Unit tests for config_service (deep_merge) and config_patch_builder."""
import pytest

from app.services.config_service import deep_merge
from app.schemas.srmf_config.entity_resolution import EntityResolutionPatch
from app.schemas.srmf_config.source_catalog import SourceCatalogPatch
from app.schemas.srmf_config.prompts import PromptsPatch
from app.services.config_patch_builder import (
    build_entity_resolution_patch,
    build_source_catalog_patch,
    build_prompts_patch,
)


class TestDeepMerge:
    def test_flat_overwrite(self):
        result = deep_merge({"a": 1, "b": 2}, {"b": 3})
        assert result == {"a": 1, "b": 3}

    def test_nested_merge(self):
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        patch = {"a": {"y": 9, "z": 10}}
        result = deep_merge(base, patch)
        assert result == {"a": {"x": 1, "y": 9, "z": 10}, "b": 3}

    def test_deep_nested(self):
        base = {"a": {"b": {"c": 1, "d": 2}}}
        patch = {"a": {"b": {"c": 99}}}
        result = deep_merge(base, patch)
        assert result == {"a": {"b": {"c": 99, "d": 2}}}

    def test_does_not_mutate_base(self):
        base = {"a": {"x": 1}}
        patch = {"a": {"x": 2}}
        deep_merge(base, patch)
        assert base["a"]["x"] == 1

    def test_add_new_key(self):
        result = deep_merge({"a": 1}, {"b": 2})
        assert result == {"a": 1, "b": 2}

    def test_overwrite_dict_with_scalar(self):
        result = deep_merge({"a": {"nested": True}}, {"a": "replaced"})
        assert result == {"a": "replaced"}

    def test_overwrite_scalar_with_dict(self):
        result = deep_merge({"a": "string"}, {"a": {"nested": True}})
        assert result == {"a": {"nested": True}}

    def test_empty_patch(self):
        base = {"a": 1, "b": 2}
        result = deep_merge(base, {})
        assert result == base

    def test_empty_base(self):
        result = deep_merge({}, {"a": 1})
        assert result == {"a": 1}


class TestEntityResolutionPatchBuilder:
    def test_thresholds(self):
        patch = EntityResolutionPatch(thresholds={"confirmed": 95})
        result = build_entity_resolution_patch(patch)
        assert result == {"thresholds": {"confirmed": 95}}

    def test_screening_pep(self):
        patch = EntityResolutionPatch(
            screening={"pep_thresholds": {"confirmed": 95}}
        )
        result = build_entity_resolution_patch(patch)
        assert result == {"screening": {"pep_thresholds": {"confirmed": 95}}}

    def test_max_candidates(self):
        patch = EntityResolutionPatch(max_candidates_per_source=10)
        result = build_entity_resolution_patch(patch)
        assert result == {"max_candidates_per_source": 10}

    def test_empty(self):
        patch = EntityResolutionPatch()
        result = build_entity_resolution_patch(patch)
        assert result == {}


class TestSourceCatalogPatchBuilder:
    def test_domain_tier(self):
        patch = SourceCatalogPatch(
            domain_trust_domains={"reuters.com": {"tier": 2}}
        )
        result = build_source_catalog_patch(patch)
        assert result == {
            "domain_trust": {"domains": {"reuters.com": {"tier": 2}}}
        }

    def test_domain_tier_with_label(self):
        patch = SourceCatalogPatch(
            domain_trust_domains={"newsite.gov": {"tier": 1, "label": "New Gov Site"}}
        )
        result = build_source_catalog_patch(patch)
        assert result == {
            "domain_trust": {
                "domains": {"newsite.gov": {"tier": 1, "label": "New Gov Site"}}
            }
        }

    def test_domain_label_omitted_when_none(self):
        patch = SourceCatalogPatch(
            domain_trust_domains={"reuters.com": {"tier": 2}}
        )
        result = build_source_catalog_patch(patch)
        assert "label" not in result["domain_trust"]["domains"]["reuters.com"]

    def test_domain_normalized_with_label(self):
        patch = SourceCatalogPatch(
            domain_trust_domains={"WWW.Example.COM/": {"tier": 2, "label": "Example"}}
        )
        result = build_source_catalog_patch(patch)
        assert "example.com" in result["domain_trust"]["domains"]
        assert result["domain_trust"]["domains"]["example.com"]["label"] == "Example"

    def test_multiplier(self):
        patch = SourceCatalogPatch(
            trust_tier_multipliers={"4": {"entity_multiplier": 0.75}}
        )
        result = build_source_catalog_patch(patch)
        assert result == {
            "trust_tiers": {"4": {"entity_multiplier": 0.75}}
        }


class TestPromptsPatchBuilder:
    def test_single_agent(self):
        patch = PromptsPatch(prompts={"narrative": "Write a report."})
        result = build_prompts_patch(patch)
        assert result == {"narrative": {"system": "Write a report."}}

    def test_multiple_agents(self):
        patch = PromptsPatch(
            prompts={"narrative": "A", "scoring": "B"}
        )
        result = build_prompts_patch(patch)
        assert result == {
            "narrative": {"system": "A"},
            "scoring": {"system": "B"},
        }
