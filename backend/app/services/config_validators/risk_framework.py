"""Validation for risk_framework config patches."""
from __future__ import annotations

import math

from app.schemas.srmf_config.risk_framework import RiskFrameworkPatch

_THEME_IDS = {"T1", "T2", "T3", "T4", "T5", "T6", "T7"}


def validate_risk_framework_patch(
    current: dict, patch: RiskFrameworkPatch
) -> list[str]:
    """Return a list of validation errors (empty = valid)."""
    errors: list[str] = []
    _validate_themes(current, patch, errors)
    _validate_traffic_light(current, patch, errors)
    _validate_interpretation_rules(current, patch, errors)
    _validate_red_flag_triggers(current, patch, errors)
    return errors


def _validate_themes(
    current: dict, patch: RiskFrameworkPatch, errors: list[str]
) -> None:
    if not patch.themes:
        return

    # Reject unknown theme IDs
    for tid in patch.themes:
        if tid not in _THEME_IDS:
            errors.append(f"Unknown theme ID '{tid}'. Valid: {sorted(_THEME_IDS)}")

    # Check weights sum to 1.0 after applying patch
    weights: dict[str, float] = {}
    for tid, theme_data in current.get("themes", {}).items():
        weights[tid] = theme_data.get("weight", 0)
    for tid, theme_patch in patch.themes.items():
        if theme_patch.weight is not None and tid in _THEME_IDS:
            weights[tid] = theme_patch.weight

    total = sum(weights.values())
    if not math.isclose(total, 1.0, abs_tol=0.001):
        errors.append(f"Theme weights must sum to 1.0, got {total:.4f}")

    # Validate indicator patches reference existing indicators
    for tid, theme_patch in patch.themes.items():
        if not theme_patch.indicators or tid not in _THEME_IDS:
            continue
        existing_ids = {
            ind["id"]
            for ind in current.get("themes", {}).get(tid, {}).get("indicators", [])
        }
        for ind_id in theme_patch.indicators:
            if ind_id not in existing_ids:
                errors.append(
                    f"Unknown indicator '{ind_id}' in theme '{tid}'. "
                    f"Valid: {sorted(existing_ids)}"
                )

    # Validate points_range ordering
    for tid, theme_patch in patch.themes.items():
        if not theme_patch.indicators:
            continue
        for ind_id, ind_patch in theme_patch.indicators.items():
            if ind_patch.scoring and ind_patch.scoring.points_range:
                lo, hi = ind_patch.scoring.points_range
                if lo > hi:
                    errors.append(
                        f"Indicator '{ind_id}': points_range min ({lo}) > max ({hi})"
                    )


def _validate_traffic_light(
    current: dict, patch: RiskFrameworkPatch, errors: list[str]
) -> None:
    if not patch.traffic_light:
        return

    # Build merged bands
    bands: dict[str, dict] = {}
    for color in ("green", "amber", "red"):
        existing = current.get("traffic_light", {}).get(color, {})
        bands[color] = {"min": existing.get("min", 0), "max": existing.get("max", 0)}

    patch_tl = patch.traffic_light
    if patch_tl.green:
        bands["green"].update(patch_tl.green.model_dump(exclude_none=True))
    if patch_tl.amber:
        bands["amber"].update(patch_tl.amber.model_dump(exclude_none=True))
    if patch_tl.red:
        bands["red"].update(patch_tl.red.model_dump(exclude_none=True))

    # Bands must cover 0–100 contiguously
    sorted_bands = sorted(bands.values(), key=lambda b: b["min"])
    if sorted_bands[0]["min"] != 0:
        errors.append("Traffic light bands must start at 0")
    if sorted_bands[-1]["max"] != 100:
        errors.append("Traffic light bands must end at 100")

    for i in range(len(sorted_bands) - 1):
        if sorted_bands[i]["max"] + 1 != sorted_bands[i + 1]["min"]:
            errors.append(
                f"Traffic light gap/overlap between "
                f"[{sorted_bands[i]['min']}-{sorted_bands[i]['max']}] and "
                f"[{sorted_bands[i+1]['min']}-{sorted_bands[i+1]['max']}]"
            )


def _validate_interpretation_rules(
    current: dict, patch: RiskFrameworkPatch, errors: list[str]
) -> None:
    if not patch.interpretation_rules:
        return

    existing_keys = set(current.get("interpretation_rules", {}).keys())
    for key in patch.interpretation_rules:
        if key not in existing_keys:
            errors.append(
                f"Unknown interpretation rule '{key}'. Valid: {sorted(existing_keys)}"
            )

    # Validate scale ordering
    for key, rule_patch in patch.interpretation_rules.items():
        if rule_patch.scale:
            lo, hi = rule_patch.scale
            if lo >= hi:
                errors.append(
                    f"Interpretation rule '{key}': scale min ({lo}) must be < max ({hi})"
                )


def _validate_red_flag_triggers(
    current: dict, patch: RiskFrameworkPatch, errors: list[str]
) -> None:
    if not patch.red_flag_triggers:
        return

    existing_ids = {t["id"] for t in current.get("red_flag_triggers", [])}
    for trigger_id in patch.red_flag_triggers:
        if trigger_id not in existing_ids:
            errors.append(
                f"Unknown red flag trigger ID {trigger_id}. "
                f"Valid: {sorted(existing_ids)}"
            )
