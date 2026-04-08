"""Entity resolution config loader -- shared by gleif.py and opensanctions.py."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from srmf.settings import PathSettings

# Resolve config directory once at import time via importlib.resources
_CONFIG_DIR = PathSettings().config_dir


class Thresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: int = 90
    needs_review: int = 70
    discard_below: int = 70


class Disambiguation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    mode: str = "top_match_wins"
    score_margin: int = 5


class WebFallback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trigger_fields: list[str] = ["directors", "parent_name"]
    scrape_cap: int = 3


class EntityResolutionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thresholds: Thresholds = Thresholds()
    disambiguation: Disambiguation = Disambiguation()
    gleif_status_priority: list[str] = ["ISSUED", "LAPSED", "RETIRED"]
    web_fallback: WebFallback = WebFallback()
    orchestration_mode: str = "orchestrator"
    max_candidates_per_source: int = 5
    resolution_depth_labels: dict[str, str] = {}
    screening: dict[str, Any] | None = None  # parsed separately by load_screening_config()


class PepThresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: int = 95
    needs_review: int = 80
    discard_below: int = 80


class ScreeningConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pep_thresholds: PepThresholds = PepThresholds()
    sanctions_dedup: str = "per_list"
    dataset_routing: dict[str, str] = {}
    xml_fuzzy_threshold: int = 85
    xml_list_routing: dict[str, str] = {}


class SanctionsRefinementConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exact: str
    fuzzy_high: str
    fuzzy_partial: str


class SanctionsRolesConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_indicator: str
    family_indicators: list[str]
    refinement: SanctionsRefinementConfig


class ScreeningRolesConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pep_indicators: list[str] = []
    interpol_indicators: list[str] = []
    sanctions: SanctionsRolesConfig


class FrameworkIndicators:
    """Validated, normalized indicator semantics for screening."""

    def __init__(
        self,
        pep_indicators: set[str],
        interpol_indicators: set[str],
        sanctions_base_indicator: str,
        sanctions_family_indicators: set[str],
        sanctions_refinement_map: dict[str, str],
    ) -> None:
        self.pep_indicators = pep_indicators
        self.interpol_indicators = interpol_indicators
        self.sanctions_base_indicator = sanctions_base_indicator
        self.sanctions_family_indicators = sanctions_family_indicators
        self.sanctions_refinement_map = sanctions_refinement_map


# Dict-based caches keyed by config_dir string (Path is unhashable for lru_cache)
_screening_cache: dict[str, ScreeningConfig] = {}
_entity_res_cache: dict[str, EntityResolutionConfig] = {}


def load_screening_config(config_dir: Path | None = None) -> ScreeningConfig:
    """Load and cache screening section from entity_resolution.json."""
    resolved = config_dir or _CONFIG_DIR
    key = str(resolved)
    if key not in _screening_cache:
        path = resolved / "entity_resolution.json"
        with open(path) as f:
            raw = json.load(f)
        _screening_cache[key] = ScreeningConfig(**raw.get("screening", {}))
    return _screening_cache[key]


def load_entity_resolution_config(config_dir: Path | None = None) -> EntityResolutionConfig:
    """Load and cache entity_resolution.json as a Pydantic model."""
    resolved = config_dir or _CONFIG_DIR
    key = str(resolved)
    if key not in _entity_res_cache:
        path = resolved / "entity_resolution.json"
        with open(path) as f:
            raw = json.load(f)
        _entity_res_cache[key] = EntityResolutionConfig(**raw)
    return _entity_res_cache[key]


# Valid xml_list_routing keys (ScreenSanctionsFilesData field names)
_VALID_XML_LIST_KEYS = {"ofac", "un", "eu", "uk"}


_framework_cache: dict[str, FrameworkIndicators] = {}


def load_framework_indicators(config_dir: Path | None = None) -> FrameworkIndicators:
    """Load and validate screening indicator semantics from risk_framework.json.

    Reads screening_roles from risk_framework.json and validates all indicator
    references against actual framework theme definitions. Raises ValueError
    with actionable messages on any config mismatch.
    """
    resolved = config_dir or _CONFIG_DIR
    key = str(resolved)
    if key in _framework_cache:
        return _framework_cache[key]
    path = resolved / "risk_framework.json"
    with open(path) as f:
        raw = json.load(f)

    # Parse screening_roles (raises if missing or malformed)
    screening_roles_raw = raw.get("screening_roles")
    if screening_roles_raw is None:
        raise ValueError(
            "risk_framework.json missing 'screening_roles' section. "
            "Add screening_roles with pep_indicators, interpol_indicators, "
            "and sanctions config."
        )
    roles = ScreeningRolesConfig(**screening_roles_raw)

    # Collect all real indicator IDs from all themes
    real_indicators: set[str] = set()
    themes = raw.get("themes", {})
    for theme_data in themes.values():
        for ind in theme_data.get("indicators", []):
            real_indicators.add(ind["id"])

    base = roles.sanctions.base_indicator
    family = set(roles.sanctions.family_indicators)
    refinement = roles.sanctions.refinement

    # a. base_indicator must be in family_indicators
    if base not in family:
        raise ValueError(
            f"sanctions.base_indicator '{base}' must be listed in "
            f"sanctions.family_indicators, got: {sorted(family)}"
        )

    # b. Every pep_indicators entry must exist in real indicator IDs
    for pid in roles.pep_indicators:
        if pid not in real_indicators:
            raise ValueError(
                f"pep_indicators references unknown indicator '{pid}'. "
                f"It must be defined in a theme's indicators list."
            )

    # c. Every interpol_indicators entry must exist in real indicator IDs
    for iid in roles.interpol_indicators:
        if iid not in real_indicators:
            raise ValueError(
                f"interpol_indicators references unknown indicator '{iid}'. "
                f"It must be defined in a theme's indicators list."
            )

    # d. Every family_indicators entry must exist in real indicator IDs,
    #    EXCEPT base_indicator (virtual)
    for fid in family:
        if fid == base:
            continue  # virtual base allowed
        if fid not in real_indicators:
            raise ValueError(
                f"sanctions.family_indicators contains unknown indicator "
                f"'{fid}'. It must be defined in a theme's indicators list "
                f"(or be the virtual base_indicator '{base}')."
            )

    # e. Every refinement target must exist in real indicator IDs
    refinement_targets = {
        "exact": refinement.exact,
        "fuzzy_high": refinement.fuzzy_high,
        "fuzzy_partial": refinement.fuzzy_partial,
    }
    for key, target in refinement_targets.items():
        if target not in real_indicators:
            raise ValueError(
                f"sanctions.refinement.{key} references unknown indicator "
                f"'{target}'. It must be defined in a theme's indicators list."
            )

    # f. Every refinement target must also be in family_indicators
    for key, target in refinement_targets.items():
        if target not in family:
            raise ValueError(
                f"sanctions.refinement.{key} target '{target}' must also be "
                f"listed in sanctions.family_indicators, got: {sorted(family)}"
            )

    # Validate routing configs
    screening_config = load_screening_config(resolved)

    # g. xml_list_routing keys must be valid
    for xml_key in screening_config.xml_list_routing:
        if xml_key not in _VALID_XML_LIST_KEYS:
            raise ValueError(
                f"xml_list_routing contains invalid key '{xml_key}'. "
                f"Valid keys: {sorted(_VALID_XML_LIST_KEYS)}"
            )

    # h. Every dataset_routing value must be a real indicator or base_indicator
    allowed = real_indicators | {base}
    for ds, ind_id in screening_config.dataset_routing.items():
        if ind_id not in allowed:
            raise ValueError(
                f"dataset_routing['{ds}'] references unknown indicator "
                f"'{ind_id}'. Must be a framework indicator or the virtual "
                f"base_indicator '{base}'."
            )

    # i. Every xml_list_routing value must be a real indicator or base_indicator
    for xml_key, ind_id in screening_config.xml_list_routing.items():
        if ind_id not in allowed:
            raise ValueError(
                f"xml_list_routing['{xml_key}'] references unknown indicator "
                f"'{ind_id}'. Must be a framework indicator or the virtual "
                f"base_indicator '{base}'."
            )

    result = FrameworkIndicators(
        pep_indicators=set(roles.pep_indicators),
        interpol_indicators=set(roles.interpol_indicators),
        sanctions_base_indicator=base,
        sanctions_family_indicators=family,
        sanctions_refinement_map={
            "exact": refinement.exact,
            "fuzzy_high": refinement.fuzzy_high,
            "fuzzy_partial": refinement.fuzzy_partial,
        },
    )
    _framework_cache[key] = result
    return result


def reset_framework_indicators() -> None:
    """Clear all config caches (for testing)."""
    _entity_res_cache.clear()
    _screening_cache.clear()
    _framework_cache.clear()
