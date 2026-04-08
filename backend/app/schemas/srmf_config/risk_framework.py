"""Patch schema for risk_framework.json — admin-editable fields only."""
from __future__ import annotations

from pydantic import BaseModel, Field


class TrafficLightBandPatch(BaseModel):
    min: int | None = Field(default=None, ge=0, le=100)
    max: int | None = Field(default=None, ge=0, le=100)


class TrafficLightPatch(BaseModel):
    green: TrafficLightBandPatch | None = None
    amber: TrafficLightBandPatch | None = None
    red: TrafficLightBandPatch | None = None


class IndicatorScoringPatch(BaseModel):
    """Only the tunable numeric fields — type/ordinal keys are immutable."""

    points: int | None = None
    points_range: list[int] | None = Field(default=None, min_length=2, max_length=2)


class IndicatorPatch(BaseModel):
    """Editable indicator fields. Keyed by indicator ID (e.g. 'T1_NO_BO')."""

    description: str | None = None
    scoring_guidance: str | None = None
    scoring: IndicatorScoringPatch | None = None


class ThemePatch(BaseModel):
    """Editable theme fields. Keyed by theme ID (e.g. 'T1')."""

    name: str | None = None
    description: str | None = None
    weight: float | None = Field(default=None, gt=0, le=1)
    indicators: dict[str, IndicatorPatch] | None = None


class InterpretationRulePatch(BaseModel):
    """Editable interpretation rule fields. Keyed by rule key (e.g. 'cpi')."""

    thresholds: dict[str, float | int | str] | None = None
    scale: list[float] | None = Field(default=None, min_length=2, max_length=2)


class RedFlagTriggerPatch(BaseModel):
    """Editable red flag trigger fields. Keyed by trigger ID (int as string)."""

    trigger: str | None = None


class RiskFrameworkPatch(BaseModel):
    """Top-level patch for risk_framework config. All fields optional."""

    themes: dict[str, ThemePatch] | None = None
    traffic_light: TrafficLightPatch | None = None
    interpretation_rules: dict[str, InterpretationRulePatch] | None = None
    red_flag_triggers: dict[int, RedFlagTriggerPatch] | None = None
