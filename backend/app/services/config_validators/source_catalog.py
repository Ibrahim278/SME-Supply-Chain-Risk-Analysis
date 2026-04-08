"""Validation for source_catalog config patches."""
from __future__ import annotations

from app.schemas.srmf_config.source_catalog import SourceCatalogPatch

_VALID_TIERS = {"1", "2", "3", "4"}


def validate_source_catalog_patch(
    current: dict, patch: SourceCatalogPatch
) -> list[str]:
    """Return a list of validation errors (empty = valid)."""
    errors: list[str] = []

    if patch.trust_tier_multipliers:
        for tier_key in patch.trust_tier_multipliers:
            if tier_key not in _VALID_TIERS:
                errors.append(
                    f"Unknown trust tier '{tier_key}'. Valid: {sorted(_VALID_TIERS)}"
                )

    return errors
