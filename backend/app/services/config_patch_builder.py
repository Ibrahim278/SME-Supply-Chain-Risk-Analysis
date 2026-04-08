"""Convert typed Pydantic patch schemas into raw dicts for deep-merging.

Each builder transforms a typed patch into the nested dict structure
matching the original config JSON, with only changed fields present.
"""
from __future__ import annotations

from typing import Any

from app.schemas.srmf_config.risk_framework import RiskFrameworkPatch
from app.schemas.srmf_config.entity_resolution import EntityResolutionPatch
from app.schemas.srmf_config.source_catalog import SourceCatalogPatch
from app.schemas.srmf_config.prompts import PromptsPatch


def build_risk_framework_patch(
    patch: RiskFrameworkPatch, current: dict
) -> dict[str, Any]:
    """Build a deep-merge-ready dict from a RiskFrameworkPatch."""
    result: dict[str, Any] = {}

    if patch.themes:
        themes: dict[str, Any] = {}
        for tid, tp in patch.themes.items():
            theme_dict: dict[str, Any] = {}
            if tp.name is not None:
                theme_dict["name"] = tp.name
            if tp.description is not None:
                theme_dict["description"] = tp.description
            if tp.weight is not None:
                theme_dict["weight"] = tp.weight
            if tp.indicators:
                # Indicators are a list in the config, indexed by ID.
                # Build a new indicators list with patches applied.
                existing_inds = current.get("themes", {}).get(tid, {}).get("indicators", [])
                new_inds = []
                for ind in existing_inds:
                    ind_id = ind["id"]
                    if ind_id in tp.indicators:
                        ip = tp.indicators[ind_id]
                        updated = dict(ind)
                        if ip.description is not None:
                            updated["description"] = ip.description
                        if ip.scoring_guidance is not None:
                            updated["scoring_guidance"] = ip.scoring_guidance
                        if ip.scoring:
                            scoring = dict(updated.get("scoring", {}))
                            if ip.scoring.points is not None:
                                scoring["points"] = ip.scoring.points
                            if ip.scoring.points_range is not None:
                                scoring["points_range"] = ip.scoring.points_range
                            updated["scoring"] = scoring
                        new_inds.append(updated)
                    else:
                        new_inds.append(ind)
                theme_dict["indicators"] = new_inds
            if theme_dict:
                themes[tid] = theme_dict
        if themes:
            result["themes"] = themes

    if patch.traffic_light:
        tl: dict[str, Any] = {}
        for color in ("green", "amber", "red"):
            band_patch = getattr(patch.traffic_light, color)
            if band_patch:
                tl[color] = band_patch.model_dump(exclude_none=True)
        if tl:
            result["traffic_light"] = tl

    if patch.interpretation_rules:
        rules: dict[str, Any] = {}
        for key, rp in patch.interpretation_rules.items():
            rule_dict: dict[str, Any] = {}
            if rp.thresholds is not None:
                rule_dict["thresholds"] = rp.thresholds
            if rp.scale is not None:
                rule_dict["scale"] = rp.scale
            if rule_dict:
                rules[key] = rule_dict
        if rules:
            result["interpretation_rules"] = rules

    if patch.red_flag_triggers:
        # Red flags are a list — rebuild with patched trigger text
        existing_triggers = current.get("red_flag_triggers", [])
        patched_ids = {tid for tid in patch.red_flag_triggers}
        new_triggers = []
        for trigger in existing_triggers:
            if trigger["id"] in patched_ids:
                tp = patch.red_flag_triggers[trigger["id"]]
                updated = dict(trigger)
                if tp.trigger is not None:
                    updated["trigger"] = tp.trigger
                new_triggers.append(updated)
            else:
                new_triggers.append(trigger)
        result["red_flag_triggers"] = new_triggers

    return result


def build_entity_resolution_patch(patch: EntityResolutionPatch) -> dict[str, Any]:
    """Build a deep-merge-ready dict from an EntityResolutionPatch."""
    result: dict[str, Any] = {}

    if patch.thresholds:
        result["thresholds"] = patch.thresholds.model_dump(exclude_none=True)
    if patch.disambiguation:
        result["disambiguation"] = patch.disambiguation.model_dump(exclude_none=True)
    if patch.screening:
        screening: dict[str, Any] = {}
        if patch.screening.pep_thresholds:
            screening["pep_thresholds"] = patch.screening.pep_thresholds.model_dump(
                exclude_none=True
            )
        if patch.screening.xml_fuzzy_threshold is not None:
            screening["xml_fuzzy_threshold"] = patch.screening.xml_fuzzy_threshold
        if screening:
            result["screening"] = screening
    if patch.web_fallback:
        result["web_fallback"] = patch.web_fallback.model_dump(exclude_none=True)
    if patch.max_candidates_per_source is not None:
        result["max_candidates_per_source"] = patch.max_candidates_per_source

    return result


def build_source_catalog_patch(patch: SourceCatalogPatch) -> dict[str, Any]:
    """Build a deep-merge-ready dict from a SourceCatalogPatch."""
    result: dict[str, Any] = {}

    if patch.domain_trust_domains:
        domains: dict[str, Any] = {}
        for domain, dp in patch.domain_trust_domains.items():
            # Normalize to match SRMF's runtime lookup: lowercase, strip www., strip trailing /
            normalized = domain.lower().removeprefix("www.").rstrip("/")
            entry: dict[str, Any] = {"tier": dp.tier}
            if dp.label is not None:
                entry["label"] = dp.label
            domains[normalized] = entry
        result["domain_trust"] = {"domains": domains}

    if patch.trust_tier_multipliers:
        tiers: dict[str, Any] = {}
        for tier_key, tp in patch.trust_tier_multipliers.items():
            tiers[tier_key] = {"entity_multiplier": tp.entity_multiplier}
        result["trust_tiers"] = tiers

    return result


def build_prompts_patch(patch: PromptsPatch) -> dict[str, Any]:
    """Build a deep-merge-ready dict from a PromptsPatch."""
    result: dict[str, Any] = {}
    for agent_name, new_text in patch.prompts.items():
        result[agent_name] = {"system": new_text}
    return result
