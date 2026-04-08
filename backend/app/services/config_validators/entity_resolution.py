"""Validation for entity_resolution config patches."""
from __future__ import annotations

from app.schemas.srmf_config.entity_resolution import EntityResolutionPatch


def validate_entity_resolution_patch(
    current: dict, patch: EntityResolutionPatch
) -> list[str]:
    """Return a list of validation errors (empty = valid)."""
    errors: list[str] = []
    _validate_thresholds(current, patch, errors)
    _validate_screening(current, patch, errors)
    return errors


def _validate_thresholds(
    current: dict, patch: EntityResolutionPatch, errors: list[str]
) -> None:
    if not patch.thresholds:
        return

    # Build merged thresholds
    existing = current.get("thresholds", {})
    confirmed = patch.thresholds.confirmed or existing.get("confirmed", 99)
    discard = patch.thresholds.discard_below or existing.get("discard_below", 90)

    if discard >= confirmed:
        errors.append(
            f"discard_below ({discard}) must be less than confirmed ({confirmed})"
        )


def _validate_screening(
    current: dict, patch: EntityResolutionPatch, errors: list[str]
) -> None:
    if not patch.screening or not patch.screening.pep_thresholds:
        return

    existing_pep = current.get("screening", {}).get("pep_thresholds", {})
    confirmed = (
        patch.screening.pep_thresholds.confirmed
        or existing_pep.get("confirmed", 99)
    )
    discard = (
        patch.screening.pep_thresholds.discard_below
        or existing_pep.get("discard_below", 90)
    )

    if discard >= confirmed:
        errors.append(
            f"PEP discard_below ({discard}) must be less than confirmed ({confirmed})"
        )
