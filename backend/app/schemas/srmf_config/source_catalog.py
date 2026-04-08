"""Patch schema for source_catalog.json — admin-editable fields only."""
from __future__ import annotations

from pydantic import BaseModel, Field


class DomainEntryPatch(BaseModel):
    """Change the trust tier (and optionally label) for a domain."""

    tier: int = Field(ge=1, le=4)
    label: str | None = Field(None, min_length=1, max_length=200)


class TrustTierPatch(BaseModel):
    """Change the entity multiplier for a trust tier."""

    entity_multiplier: float = Field(gt=0, le=2)


class SourceCatalogPatch(BaseModel):
    """Top-level patch for source_catalog config. All fields optional."""

    domain_trust_domains: dict[str, DomainEntryPatch] | None = None
    trust_tier_multipliers: dict[str, TrustTierPatch] | None = None
