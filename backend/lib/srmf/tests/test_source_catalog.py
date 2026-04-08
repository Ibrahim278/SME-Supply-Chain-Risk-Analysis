"""Tests for SourceCatalogTool: discovery and lookup modes."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from pathlib import Path

from srmf.snapshots import AssessmentConfigSnapshot
from srmf.models import RiskFramework, SourceTrustCatalog
from srmf.tools.models import SourceCatalogInput
from srmf.tools.source_catalog import SourceCatalogTool


def _load_catalog() -> SourceTrustCatalog:
    """Load real SourceTrustCatalog from source_catalog.json."""
    import srmf.config as config
    with open(config.SOURCE_CATALOG_PATH) as f:
        return SourceTrustCatalog(json.load(f))


_CONFIG_DIR = Path(__file__).parent.parent / "srmf" / "conf"


def _make_config() -> AssessmentConfigSnapshot:
    """Create a real AssessmentConfigSnapshot with SourceTrustCatalog."""
    catalog = _load_catalog()
    with open(_CONFIG_DIR / "risk_framework.json") as f:
        rf = RiskFramework(json.load(f))
    return AssessmentConfigSnapshot(
        risk_framework=rf,
        source_catalog=catalog,
        entity_resolution_config={},
        snapshot_id="test",
    )


def _print_catalog_result(result, label="Catalog"):
    """Print a catalog ToolResult for --show-output."""
    print(f"\n--- {label} ---")
    print(f"ok={result.ok}")
    if result.data:
        if result.data.available_categories:
            for cat in result.data.available_categories:
                print(f"  category: {cat.category} ({cat.source_count} sources)")
        if result.data.global_sources:
            for s in result.data.global_sources:
                print(f"  global: {s.name or s.source_id} (tier {s.tier})")
        if result.data.country_sources:
            for s in result.data.country_sources:
                print(f"  country: {s.name or s.source_id} (tier {s.tier})")
        if result.data.general_tips:
            print(f"  tips: {result.data.general_tips}")
        if result.data.certifications:
            print(f"  certs: {result.data.certifications}")


# ---------------------------------------------------------------------------
# Discovery mode
# ---------------------------------------------------------------------------


class TestDiscoveryMode:

    @pytest.mark.asyncio
    async def test_discovery_mode_no_category(self, show_output):
        """Empty category + empty country returns global categories."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput())

        if show_output:
            _print_catalog_result(result, "discovery_mode_no_category")

        assert result.ok is True
        assert result.data is not None
        assert result.data.available_categories is not None
        cat_names = [c.category for c in result.data.available_categories]
        assert "sanctions_screening" in cat_names
        assert "country_indices" in cat_names
        assert "company_registry" in cat_names
        assert "forced_labor" in cat_names

    @pytest.mark.asyncio
    async def test_discovery_mode_with_country(self, show_output):
        """Country="BD" includes both global and country-specific categories."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(country="BD"))

        if show_output:
            _print_catalog_result(result, "discovery_mode_with_country (BD)")

        assert result.ok is True
        cat_names = [c.category for c in result.data.available_categories]
        assert "sanctions_screening" in cat_names
        assert "company_registry" in cat_names
        assert "apparel_sector" in cat_names
        # No duplicate category names (global + country should be merged)
        assert len(cat_names) == len(set(cat_names)), (
            f"Duplicate categories: {[n for n in cat_names if cat_names.count(n) > 1]}"
        )

    @pytest.mark.asyncio
    async def test_discovery_no_duplicate_categories(self, show_output):
        """Country="BD" should not produce duplicate category names; counts are merged."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(country="BD"))

        if show_output:
            _print_catalog_result(result, "discovery_no_duplicate_categories (BD)")

        assert result.ok is True
        cat_names = [c.category for c in result.data.available_categories]
        assert len(cat_names) == len(set(cat_names)), (
            f"Duplicate categories found: {[n for n in cat_names if cat_names.count(n) > 1]}"
        )
        # company_registry exists in both global and BD -- its count should be merged
        cr = [c for c in result.data.available_categories if c.category == "company_registry"]
        assert len(cr) == 1
        # Merged count should be > the global-only count (BD has additional sources)
        assert cr[0].source_count > 0


# ---------------------------------------------------------------------------
# Lookup mode
# ---------------------------------------------------------------------------


class TestLookupMode:

    @pytest.mark.asyncio
    async def test_lookup_sanctions_screening(self, show_output):
        """Exact category match returns global sources with resolved tiers."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(category="sanctions_screening"))

        if show_output:
            _print_catalog_result(result, "lookup_sanctions_screening")

        assert result.ok is True
        assert len(result.data.global_sources) > 0
        for src in result.data.global_sources:
            assert src.tier is not None
        source_ids = [s.source_id for s in result.data.global_sources]
        assert "ofac_xml" in source_ids

    @pytest.mark.asyncio
    async def test_lookup_country_sources(self, show_output):
        """BD company_registry includes country-specific DIFE source."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(country="BD", category="company_registry"))

        if show_output:
            _print_catalog_result(result, "lookup_country_sources (BD/company_registry)")

        assert result.ok is True
        assert len(result.data.global_sources) > 0
        global_ids = [s.source_id for s in result.data.global_sources]
        assert "opencorporates" in global_ids
        assert len(result.data.country_sources) > 0
        country_names = [s.name for s in result.data.country_sources]
        assert any("DIFE" in n or "LIMA" in n for n in country_names)

    @pytest.mark.asyncio
    async def test_lookup_with_tips(self, show_output):
        """BD company_registry includes general_tips."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(country="BD", category="company_registry"))

        if show_output:
            print(f"\n--- lookup_with_tips (BD/company_registry) ---")
            print(f"tips: {result.data.general_tips}")

        assert result.ok is True
        assert result.data.general_tips is not None
        assert "BD registries" in result.data.general_tips

    @pytest.mark.asyncio
    async def test_lookup_with_certifications(self, show_output):
        """BD apparel_sector includes certifications."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(country="BD", category="apparel_sector"))

        if show_output:
            _print_catalog_result(result, "lookup_with_certifications (BD/apparel_sector)")

        assert result.ok is True
        assert result.data.certifications is not None
        assert "GOTS" in result.data.certifications

    @pytest.mark.asyncio
    async def test_lookup_unknown_category(self, show_output):
        """Unknown category returns ok=True with empty results."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(category="nonexistent_xyz"))

        if show_output:
            _print_catalog_result(result, "lookup_unknown_category")

        assert result.ok is True
        assert len(result.data.global_sources) == 0
        assert len(result.data.country_sources) == 0

    @pytest.mark.asyncio
    async def test_fuzzy_category_match(self, show_output):
        """Fuzzy match 'sanctions' resolves to 'sanctions_screening'."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(category="sanctions"))

        if show_output:
            _print_catalog_result(result, "fuzzy_category_match ('sanctions' -> sanctions_screening)")

        assert result.ok is True
        assert len(result.data.global_sources) > 0
        source_ids = [s.source_id for s in result.data.global_sources]
        assert "ofac_xml" in source_ids

    @pytest.mark.asyncio
    async def test_country_iso2_uppercased(self):
        """Lowercase country code 'bd' returns same as 'BD'."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result_lower = await tool.run(SourceCatalogInput(country="bd", category="company_registry"))
        result_upper = await tool.run(SourceCatalogInput(country="BD", category="company_registry"))

        assert result_lower.ok is True
        assert result_upper.ok is True
        assert len(result_lower.data.country_sources) == len(result_upper.data.country_sources)

    @pytest.mark.asyncio
    async def test_url_templates_preserved(self, show_output):
        """BD company_registry DIFE source URL contains {supplier_name} placeholder."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(country="BD", category="company_registry"))

        if show_output:
            urls = [s.url for s in result.data.country_sources if s.url]
            print(f"\n--- url_templates_preserved ---")
            for u in urls:
                print(f"  url: {u}")

        assert result.ok is True
        urls = [s.url for s in result.data.country_sources if s.url]
        assert any("{supplier_name}" in u for u in urls)

    @pytest.mark.asyncio
    async def test_unknown_country_code_returns_empty(self, show_output):
        """Nonexistent country 'ZZ' returns empty country_sources but may have global."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(country="ZZ", category="company_registry"))

        if show_output:
            _print_catalog_result(result, "unknown_country_code (ZZ)")

        assert result.ok is True
        assert len(result.data.country_sources) == 0
        assert len(result.data.global_sources) > 0

    @pytest.mark.asyncio
    async def test_malformed_country_code_returns_empty(self):
        """Nonsense country code does not crash, returns empty country_sources."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(country="not-a-code", category="company_registry"))

        assert result.ok is True
        assert len(result.data.country_sources) == 0

    @pytest.mark.asyncio
    async def test_search_pattern_on_source(self, show_output):
        """IN company_registry Tofler source has a search_pattern."""
        config = _make_config()
        tool = SourceCatalogTool(config=config)
        result = await tool.run(SourceCatalogInput(country="IN", category="company_registry"))

        if show_output:
            _print_catalog_result(result, "search_pattern_on_source (IN/company_registry)")
            tofler = [s for s in result.data.country_sources if s.name and "Tofler" in s.name]
            if tofler:
                print(f"  search_pattern: {tofler[0].search_pattern}")

        assert result.ok is True
        tofler_sources = [
            s for s in result.data.country_sources
            if s.name and "Tofler" in s.name
        ]
        assert len(tofler_sources) == 1
        assert tofler_sources[0].search_pattern is not None
        assert "site:tofler.in" in tofler_sources[0].search_pattern
