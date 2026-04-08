"""Source catalog tool: discover and look up known data sources by country/category."""
from __future__ import annotations

import logging

from thefuzz import process as fuzz_process

from srmf.snapshots import AssessmentConfigSnapshot
from srmf.models import SourceTrustCatalog
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.models import (
    CategoryInfo,
    SourceCatalogData,
    SourceCatalogInput,
    SourceEntry,
)

logger = logging.getLogger(__name__)


class SourceCatalogTool(ToolBase[SourceCatalogInput, SourceCatalogData]):
    input_model = SourceCatalogInput
    source_id = "source_catalog"
    name = "source_catalog"
    description = (
        "Look up known data sources for a country and/or category. "
        "Empty category returns available categories with source counts (discovery mode). "
        "Category provided returns matching sources with trust tiers (lookup mode)."
    )

    def __init__(self, config: AssessmentConfigSnapshot) -> None:
        self._config = config

    async def run(self, inp: SourceCatalogInput) -> ToolResult[SourceCatalogData]:
        catalog = self._config.source_catalog
        country = inp.country.upper() if inp.country else ""

        # Discovery mode: no category -> list available categories
        if not inp.category:
            cats = catalog.available_categories(country)
            cat_infos = [CategoryInfo(category=c, source_count=n) for c, n in cats]
            return self.success(SourceCatalogData(available_categories=cat_infos))

        # Lookup mode: find matching category using fuzzy match
        category_key = self._match_category(inp.category, catalog, country, inp.sector)

        if category_key is None:
            return self.success(SourceCatalogData())  # ok=True, empty results

        # Resolve global sources
        global_raw = catalog.global_sources(category_key)
        global_entries = [self._to_source_entry(s, catalog, category_key) for s in global_raw]

        # Resolve country sources
        country_raw = catalog.country_sources(country, category_key) if country else []
        country_entries = [self._to_source_entry(s, catalog, category_key) for s in country_raw]

        # Tips and certifications
        tips = catalog.country_tips(country, category_key) if country else None
        certs = catalog.country_certifications(country, category_key) if country else None

        return self.success(SourceCatalogData(
            global_sources=global_entries,
            country_sources=country_entries,
            general_tips=tips,
            certifications=certs,
        ))

    def _match_category(
        self,
        query: str,
        catalog: SourceTrustCatalog,
        country: str,
        sector: str,
    ) -> str | None:
        """Match a free-text category query against known category keys.

        Uses exact match (case-insensitive) first, then fuzzy matching via thefuzz.
        Returns matched category key or None.
        """
        cats = catalog.available_categories(country)
        all_names = [c for c, _ in cats]

        if not all_names:
            return None

        # Exact match (case-insensitive)
        query_lower = query.lower()
        for name in all_names:
            if name.lower() == query_lower:
                return name

        # If sector is provided, also check sector-specific categories
        if sector:
            sector_key = f"{sector.lower()}_sector"
            for name in all_names:
                if name.lower() == sector_key:
                    return name

        # Fuzzy match
        result = fuzz_process.extractOne(query, all_names, score_cutoff=60)
        if result is not None:
            return result[0]

        return None

    def _to_source_entry(
        self,
        raw: dict,
        catalog: SourceTrustCatalog,
        category: str,
    ) -> SourceEntry:
        """Convert a raw source dict from source_catalog.json to a SourceEntry model."""
        source_id = raw.get("source_id")
        name = raw.get("name", "")
        label = None
        tier = None
        kind = None
        coverage = None

        # Resolve tier and label from source registry if source_id is present
        if source_id:
            registered = catalog.source(source_id)
            if registered:
                label = registered.get("label")
                kind = registered.get("kind")
                coverage = registered.get("coverage")
            resolved_tier = catalog.source_tier(source_id)
            if resolved_tier is not None:
                tier = resolved_tier
            if not name and label:
                name = label

        # If no source_id, try resolving tier from URL domain
        if tier is None and raw.get("url"):
            from urllib.parse import urlparse
            parsed = urlparse(raw["url"])
            domain = (parsed.hostname or "").removeprefix("www.")
            if domain:
                tier = catalog.domain_tier(domain)

        return SourceEntry(
            source_id=source_id,
            name=name,
            label=label,
            tier=tier,
            kind=kind,
            url=raw.get("url"),
            tool=raw.get("tool"),
            category=category,
            notes=raw.get("notes"),
            search_pattern=raw.get("search_pattern"),
            coverage=coverage,
        )
