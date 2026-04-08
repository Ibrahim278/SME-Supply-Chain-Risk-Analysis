"""Patch schema for entity_resolution.json — admin-editable fields only."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ThresholdsPatch(BaseModel):
    confirmed: int | None = Field(default=None, ge=50, le=100)
    discard_below: int | None = Field(default=None, ge=50, le=100)


class PepThresholdsPatch(BaseModel):
    confirmed: int | None = Field(default=None, ge=50, le=100)
    discard_below: int | None = Field(default=None, ge=50, le=100)


class ScreeningPatch(BaseModel):
    pep_thresholds: PepThresholdsPatch | None = None
    xml_fuzzy_threshold: int | None = Field(default=None, ge=50, le=100)


class DisambiguationPatch(BaseModel):
    score_margin: int | None = Field(default=None, ge=1, le=50)


class WebFallbackPatch(BaseModel):
    scrape_cap: int | None = Field(default=None, ge=1, le=20)


class EntityResolutionPatch(BaseModel):
    """Top-level patch for entity_resolution config. All fields optional."""

    thresholds: ThresholdsPatch | None = None
    disambiguation: DisambiguationPatch | None = None
    screening: ScreeningPatch | None = None
    web_fallback: WebFallbackPatch | None = None
    max_candidates_per_source: int | None = Field(default=None, ge=1, le=50)
