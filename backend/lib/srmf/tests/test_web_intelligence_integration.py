"""Integration tests for Phase 5 web intelligence tools.

These tests hit live BrightData MCP and OpenRouter APIs.
Run with: .venv/bin/python -m pytest tests/test_web_intelligence_integration.py -m integration -x -s --tb=short
Skip during CI/normal runs: they require OPENROUTER_API_KEY and BRIGHTDATA_MCP_URL env vars.

NOTE: These tests are expected to be flaky due to external API dependencies.
They exist for manual verification, not CI gates.
"""
from __future__ import annotations

import os

import pytest

from srmf.settings import SrmfSettings
from srmf.providers.store import FileAssessmentStore
from srmf.tools.models import (
    BrightdataSearchInput,
    SourceCatalogInput,
    SummarizeInput,
)

pytestmark = pytest.mark.integration

# Skip entire module if env vars are missing
_SKIP_REASON = None
if not os.environ.get("OPENROUTER_API_KEY"):
    _SKIP_REASON = "OPENROUTER_API_KEY not set"
elif not os.environ.get("BRIGHTDATA_MCP_URL"):
    _SKIP_REASON = "BRIGHTDATA_MCP_URL not set"

if _SKIP_REASON:
    pytest.skip(_SKIP_REASON, allow_module_level=True)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def store() -> FileAssessmentStore:
    """Create a real FileAssessmentStore using project config and data directories."""
    s = SrmfSettings.from_env()
    return FileAssessmentStore(data_dir=s.paths.data_dir)


@pytest.fixture
def tool_deps(store: FileAssessmentStore):
    """Create a ToolDeps-like object with real store, LLM, and embeddings."""
    from srmf.providers.llm import DefaultLlmProvider
    s = SrmfSettings.from_env()
    provider = DefaultLlmProvider(s.llm)

    return type('Deps', (), {
        'store': store,
        'llm': provider.get_llm(),
        'embeddings': provider.get_embeddings(),
    })()


@pytest.fixture
def tool_deps_no_llm(store: FileAssessmentStore):
    """Create a ToolDeps-like object with real store but no LLM."""
    return type('Deps', (), {
        'store': store,
        'llm': None,
        'embeddings': None,
    })()


# ---------------------------------------------------------------------------
# BrightdataSearchTool
# ---------------------------------------------------------------------------


class TestBrightdataSearchLive:

    @pytest.mark.asyncio
    async def test_brightdata_search_live(self, store: FileAssessmentStore):
        """Live search returns structured results with tier tags."""
        from srmf.tools.brightdata import BrightdataSearchTool

        tool = BrightdataSearchTool(store=store)
        result = await tool.run(BrightdataSearchInput(
            query="Nike supplier labor practices",
            engine="google",
        ))

        print(f"\n--- Search: 'Nike supplier labor practices' ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"results: {len(result.data.results)}")
            for i, hit in enumerate(result.data.results[:5]):
                print(f"  [{i+1}] {hit.title}")
                print(f"      url: {hit.url}")
                print(f"      desc: {hit.description[:100]}...")
                print(f"      domain={hit.source_domain}, tier={hit.source_tier}, label={hit.source_tier_label}")

        assert result.ok is True
        assert result.data is not None
        assert len(result.data.results) > 0
        hit = result.data.results[0]
        assert hit.title != ""
        assert hit.url != ""
        assert hit.source_domain != ""
        assert 1 <= hit.source_tier <= 4
        assert hit.source_tier_label != ""

    @pytest.mark.asyncio
    async def test_brightdata_search_geo_location_live(self, store: FileAssessmentStore):
        """Live search with geo_location returns results."""
        from srmf.tools.brightdata import BrightdataSearchTool

        tool = BrightdataSearchTool(store=store)
        result = await tool.run(BrightdataSearchInput(
            query="Bangladesh garment factory audit",
            engine="google",
            geo_location="BD",
        ))

        print(f"\n--- Search (geo=BD): 'Bangladesh garment factory audit' ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"results: {len(result.data.results)}")
            for i, hit in enumerate(result.data.results[:3]):
                print(f"  [{i+1}] {hit.title} | {hit.source_domain} (tier {hit.source_tier})")

        assert result.ok is True
        assert result.data is not None
        assert len(result.data.results) > 0


# ---------------------------------------------------------------------------
# SummarizeTool
# ---------------------------------------------------------------------------


class TestSummarizeLive:

    @pytest.mark.asyncio
    async def test_summarize_short_page_live(self, tool_deps):
        """Live summarize on a known short page goes directly to LLM."""
        from srmf.tools.summarize import SummarizeTool

        tool = SummarizeTool(tool_deps)
        result = await tool.run(SummarizeInput(
            url="https://httpbin.org/html",
            extraction_goal="any notable content or risks",
        ))

        print(f"\n--- Summarize (short): httpbin.org/html ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"summary: {result.data.summary[:300]}")
            print(f"domain={result.data.source_domain}, tier={result.data.source_tier}, label={result.data.source_tier_label}")
            print(f"links: {len(result.data.links)}")
            print(f"failed_sources: {result.data.failed_sources}")

        assert result.ok is True
        assert result.data is not None
        assert result.data.summary != ""
        assert result.data.source_domain == "httpbin.org"
        assert result.data.source_tier > 0
        assert isinstance(result.data.links, list)

    @pytest.mark.asyncio
    async def test_summarize_long_page_live(self, tool_deps):
        """Live summarize on a long page exercises chunk+embed+retrieve path."""
        from srmf.tools.summarize import SummarizeTool

        tool = SummarizeTool(tool_deps)
        result = await tool.run(SummarizeInput(
            url="https://en.wikipedia.org/wiki/Forced_labour",
            extraction_goal="forced labor indicators and risk factors",
        ))

        print(f"\n--- Summarize (long): wikipedia.org/wiki/Forced_labour ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"summary: {result.data.summary[:300]}")
            print(f"domain={result.data.source_domain}, tier={result.data.source_tier}, label={result.data.source_tier_label}")
            print(f"links: {len(result.data.links)}")
            for link in result.data.links[:3]:
                print(f"  -> {link.anchor_text}: {link.url}")

        assert result.ok is True
        assert result.data is not None
        assert result.data.summary != ""
        assert len(result.data.summary) > 50

    @pytest.mark.asyncio
    async def test_summarize_no_content_page_live(self, tool_deps):
        """Summarize a minimal/empty page returns thin-content message or scrape failure."""
        from srmf.tools.summarize import SummarizeTool

        tool = SummarizeTool(tool_deps)
        result = await tool.run(SummarizeInput(
            url="https://httpbin.org/robots.txt",
            extraction_goal="test",
        ))

        print(f"\n--- Summarize (no content): httpbin.org/robots.txt ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"summary: {result.data.summary}")
            print(f"failed_sources: {result.data.failed_sources}")

        if result.ok:
            assert result.data is not None
            assert "no usable content" in result.data.summary.lower() or len(result.data.summary) < 200
        else:
            assert result.error is not None
            assert result.error != ""


# ---------------------------------------------------------------------------
# SourceCatalogTool
# ---------------------------------------------------------------------------


class TestSourceCatalogLive:

    @pytest.mark.asyncio
    async def test_source_catalog_discovery_live(self, store: FileAssessmentStore):
        """Discovery mode lists available categories."""
        from srmf.tools.source_catalog import SourceCatalogTool

        tool = SourceCatalogTool(store=store)
        result = await tool.run(SourceCatalogInput())

        print(f"\n--- Source Catalog: discovery mode ---")
        print(f"ok={result.ok}")
        if result.data and result.data.available_categories:
            for cat in result.data.available_categories:
                print(f"  {cat.category}: {cat.source_count} sources")

        assert result.ok is True
        assert result.data is not None
        assert result.data.available_categories is not None
        assert len(result.data.available_categories) > 0

    @pytest.mark.asyncio
    async def test_source_catalog_lookup_live(self, store: FileAssessmentStore):
        """Lookup mode returns sources for a country/category."""
        from srmf.tools.source_catalog import SourceCatalogTool

        tool = SourceCatalogTool(store=store)
        result = await tool.run(SourceCatalogInput(
            country="BD",
            category="company_registry",
        ))

        print(f"\n--- Source Catalog: BD / company_registry ---")
        print(f"ok={result.ok}")
        if result.data:
            print(f"global_sources: {len(result.data.global_sources)}")
            for s in result.data.global_sources:
                print(f"  global: {s.name or s.source_id} (tier {s.tier})")
            print(f"country_sources: {len(result.data.country_sources)}")
            for s in result.data.country_sources:
                print(f"  country: {s.name or s.source_id} (tier {s.tier})")
            print(f"tips: {result.data.general_tips}")
            print(f"certifications: {result.data.certifications}")

        assert result.ok is True
        assert result.data is not None
        total_sources = len(result.data.global_sources) + len(result.data.country_sources)
        assert total_sources > 0


# ---------------------------------------------------------------------------
# End-to-end: Search then Summarize
# ---------------------------------------------------------------------------


class TestEndToEndLive:

    @pytest.mark.asyncio
    async def test_end_to_end_search_then_summarize(self, store: FileAssessmentStore, tool_deps):
        """Search for a topic, take first result URL, summarize it."""
        from srmf.tools.brightdata import BrightdataSearchTool
        from srmf.tools.summarize import SummarizeTool

        # Step 1: Search
        search_tool = BrightdataSearchTool(store=store)
        search_result = await search_tool.run(BrightdataSearchInput(
            query="Nike supply chain labor violations",
            engine="google",
        ))

        print(f"\n--- E2E: Search ---")
        print(f"ok={search_result.ok}")
        assert search_result.ok is True
        assert len(search_result.data.results) > 0

        first_hit = search_result.data.results[0]
        print(f"first result: {first_hit.title}")
        print(f"url: {first_hit.url}")
        print(f"domain={first_hit.source_domain}, tier={first_hit.source_tier}")

        # Step 2: Summarize the first result
        summarize_tool = SummarizeTool(tool_deps)
        summary_result = await summarize_tool.run(SummarizeInput(
            url=first_hit.url,
            extraction_goal="labor violations supply chain risk",
        ))

        print(f"\n--- E2E: Summarize ---")
        print(f"ok={summary_result.ok}, error={summary_result.error}")
        if summary_result.data:
            print(f"summary: {summary_result.data.summary[:300]}")
            print(f"domain={summary_result.data.source_domain}, tier={summary_result.data.source_tier}")
            print(f"links: {len(summary_result.data.links)}")

        assert summary_result.ok is True
        assert summary_result.data is not None
        assert summary_result.data.summary != ""
        assert summary_result.data.url == first_hit.url
        assert len(summary_result.data.summary) > 50
        assert summary_result.data.source_domain != ""
