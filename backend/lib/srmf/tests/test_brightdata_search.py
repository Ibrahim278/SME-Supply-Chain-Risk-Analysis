"""Tests for BrightdataSearchTool and BrightdataBatchSearchTool."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from srmf.snapshots import AssessmentConfigSnapshot
from srmf.models import RiskFramework, SourceTrustCatalog
from srmf.tools.brightdata import BrightdataBatchSearchTool, BrightdataSearchTool
from srmf.tools.brightdata_mcp import BrightDataError
from srmf.tools.models import (
    BrightdataBatchSearchInput,
    BrightdataSearchInput,
)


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


def _print_search_result(result, label="Search"):
    """Print a search ToolResult for --show-output."""
    print(f"\n--- {label} ---")
    print(f"ok={result.ok}, error={result.error}")
    if result.data:
        print(f"results: {len(result.data.results)}")
        for i, hit in enumerate(result.data.results[:5]):
            print(f"  [{i+1}] {hit.title} | {hit.source_domain} tier={hit.source_tier} ({hit.source_tier_label})")


# ---------------------------------------------------------------------------
# BrightdataSearchTool
# ---------------------------------------------------------------------------


class TestBrightdataSearchTool:

    @pytest.mark.asyncio
    async def test_search_returns_ranked_results(self, show_output):
        """Search returns structured SearchHit list from organic results."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        mock_response = {
            "organic": [
                {
                    "link": "https://reuters.com/article/test",
                    "title": "Test Article",
                    "description": "A test description",
                }
            ],
            "current_page": 1,
        }

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.return_value = mock_response
            result = await tool.run(BrightdataSearchInput(query="test query"))

        if show_output:
            _print_search_result(result, "search_returns_ranked_results")

        assert result.ok is True
        assert result.data is not None
        assert len(result.data.results) == 1
        hit = result.data.results[0]
        assert hit.url == "https://reuters.com/article/test"
        assert hit.title == "Test Article"
        assert hit.description == "A test description"

    @pytest.mark.asyncio
    async def test_search_tier_tagging(self, show_output):
        """Results from reuters.com get tier 3 (Structured Web)."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        mock_response = {
            "organic": [
                {
                    "link": "https://www.reuters.com/business/article",
                    "title": "Reuters",
                    "description": "News",
                }
            ],
        }

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.return_value = mock_response
            result = await tool.run(BrightdataSearchInput(query="test"))

        if show_output:
            _print_search_result(result, "search_tier_tagging (reuters.com)")

        assert result.ok is True
        hit = result.data.results[0]
        assert hit.source_tier == 3
        assert hit.source_tier_label == "Structured Web"
        assert hit.source_domain == "reuters.com"

    @pytest.mark.asyncio
    async def test_search_tier4_unknown_domain(self, show_output):
        """Results from unknown domains get tier 4 (Unstructured Web)."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        mock_response = {
            "organic": [
                {
                    "link": "https://randomsite.xyz/page",
                    "title": "Random",
                    "description": "Unknown",
                }
            ],
        }

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.return_value = mock_response
            result = await tool.run(BrightdataSearchInput(query="test"))

        if show_output:
            _print_search_result(result, "search_tier4_unknown_domain")

        assert result.ok is True
        hit = result.data.results[0]
        assert hit.source_tier == 4
        assert hit.source_tier_label == "Unstructured Web"

    @pytest.mark.asyncio
    async def test_search_no_results(self, show_output):
        """Empty organic list returns ok=True with empty results."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.return_value = {"organic": [], "current_page": 1}
            result = await tool.run(BrightdataSearchInput(query="nothing here"))

        if show_output:
            _print_search_result(result, "search_no_results")

        assert result.ok is True
        assert result.data is not None
        assert len(result.data.results) == 0

    @pytest.mark.asyncio
    async def test_search_brightdata_error(self, show_output):
        """BrightDataError returns ok=False with error message."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.side_effect = BrightDataError("MCP connection failed")
            result = await tool.run(BrightdataSearchInput(query="test"))

        if show_output:
            print(f"\n--- search_brightdata_error ---")
            print(f"ok={result.ok}, error={result.error}")

        assert result.ok is False
        assert "MCP connection failed" in result.error

    @pytest.mark.asyncio
    async def test_search_none_response(self, show_output):
        """If MCP returns null (json.loads -> None), tool returns failure, not crash."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.return_value = None  # json.loads("null") returns None
            result = await tool.run(BrightdataSearchInput(query="test"))

        if show_output:
            print(f"\n--- search_none_response ---")
            print(f"ok={result.ok}, error={result.error}")

        assert result.ok is False
        assert "Unexpected search response type" in result.error

    @pytest.mark.asyncio
    async def test_search_string_response(self, show_output):
        """If MCP returns a bare string, tool returns failure, not crash."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.return_value = "not a dict"
            result = await tool.run(BrightdataSearchInput(query="test"))

        if show_output:
            print(f"\n--- search_string_response ---")
            print(f"ok={result.ok}, error={result.error}")

        assert result.ok is False
        assert "Unexpected search response type" in result.error

    @pytest.mark.asyncio
    async def test_search_geo_location_passed(self):
        """geo_location parameter is forwarded to brightdata_search."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.return_value = {"organic": []}
            await tool.run(BrightdataSearchInput(query="test", geo_location="US"))

        mock_search.assert_called_once_with(
            query="test",
            engine="google",
            geo_location="US",
        )

    @pytest.mark.asyncio
    async def test_search_engine_parameter(self):
        """engine parameter is forwarded to brightdata_search."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.return_value = {"organic": []}
            await tool.run(BrightdataSearchInput(query="test", engine="bing"))

        mock_search.assert_called_once_with(
            query="test",
            engine="bing",
            geo_location="",
        )


# ---------------------------------------------------------------------------
# BrightdataBatchSearchTool
# ---------------------------------------------------------------------------


class TestBrightdataBatchSearchTool:

    @pytest.mark.asyncio
    async def test_batch_search_returns_per_query_results(self, show_output):
        """Batch search returns separate results for each query."""
        config = _make_config()
        tool = BrightdataBatchSearchTool(config=config)

        batch_response = json.dumps([
            {
                "organic": [
                    {"link": "https://reuters.com/a", "title": "Result A", "description": "Desc A"}
                ]
            },
            {
                "organic": [
                    {"link": "https://bbc.com/b", "title": "Result B", "description": "Desc B"}
                ]
            },
        ])

        with patch("srmf.tools.brightdata.brightdata_search_batch", new_callable=AsyncMock) as mock_batch:
            mock_batch.return_value = batch_response
            result = await tool.run(BrightdataBatchSearchInput(
                queries=["query one", "query two"],
            ))

        if show_output:
            print(f"\n--- batch_search_returns_per_query_results ---")
            print(f"ok={result.ok}")
            for br in result.data.batch_results:
                print(f"  query='{br.query}': {len(br.results)} results")
                for hit in br.results:
                    print(f"    {hit.title} | {hit.source_domain} tier={hit.source_tier}")

        assert result.ok is True
        assert result.data is not None
        assert len(result.data.batch_results) == 2
        assert result.data.batch_results[0].query == "query one"
        assert len(result.data.batch_results[0].results) == 1
        assert result.data.batch_results[0].results[0].title == "Result A"
        assert result.data.batch_results[1].query == "query two"
        assert result.data.batch_results[1].results[0].title == "Result B"

    @pytest.mark.asyncio
    async def test_batch_search_tier_tagging(self, show_output):
        """Batch results get tier tags on each SearchHit."""
        config = _make_config()
        tool = BrightdataBatchSearchTool(config=config)

        batch_response = json.dumps([
            {
                "organic": [
                    {"link": "https://treasury.gov/page", "title": "OFAC", "description": ""}
                ]
            },
        ])

        with patch("srmf.tools.brightdata.brightdata_search_batch", new_callable=AsyncMock) as mock_batch:
            mock_batch.return_value = batch_response
            result = await tool.run(BrightdataBatchSearchInput(queries=["ofac"]))

        if show_output:
            print(f"\n--- batch_search_tier_tagging (treasury.gov) ---")
            hit = result.data.batch_results[0].results[0]
            print(f"domain={hit.source_domain}, tier={hit.source_tier}, label={hit.source_tier_label}")

        assert result.ok is True
        hit = result.data.batch_results[0].results[0]
        assert hit.source_tier == 1
        assert hit.source_tier_label == "Authoritative"

    @pytest.mark.asyncio
    async def test_batch_search_error(self, show_output):
        """BrightDataError in batch search returns ok=False."""
        config = _make_config()
        tool = BrightdataBatchSearchTool(config=config)

        with patch("srmf.tools.brightdata.brightdata_search_batch", new_callable=AsyncMock) as mock_batch:
            mock_batch.side_effect = BrightDataError("batch failed")
            result = await tool.run(BrightdataBatchSearchInput(queries=["q1"]))

        if show_output:
            print(f"\n--- batch_search_error ---")
            print(f"ok={result.ok}, error={result.error}")

        assert result.ok is False
        assert "batch failed" in result.error

    @pytest.mark.asyncio
    async def test_search_results_key_fallback(self, show_output):
        """When response uses 'results' instead of 'organic', hits are still extracted."""
        config = _make_config()
        tool = BrightdataSearchTool(config=config)

        mock_response = {
            "results": [
                {
                    "link": "https://reuters.com/article/alt",
                    "title": "Alt Key Result",
                    "description": "Found via results key",
                }
            ],
        }

        with patch("srmf.tools.brightdata.brightdata_search", new_callable=AsyncMock) as mock_search:
            mock_search.return_value = mock_response
            result = await tool.run(BrightdataSearchInput(query="test alt key"))

        if show_output:
            _print_search_result(result, "search_results_key_fallback")

        assert result.ok is True
        assert result.data is not None
        assert len(result.data.results) == 1
        assert result.data.results[0].title == "Alt Key Result"

    @pytest.mark.asyncio
    async def test_batch_search_results_key_fallback(self, show_output):
        """Batch search handles 'results' key instead of 'organic'."""
        config = _make_config()
        tool = BrightdataBatchSearchTool(config=config)

        batch_response = json.dumps([
            {
                "results": [
                    {"link": "https://reuters.com/alt", "title": "Batch Alt", "description": "From results key"}
                ]
            },
        ])

        with patch("srmf.tools.brightdata.brightdata_search_batch", new_callable=AsyncMock) as mock_batch:
            mock_batch.return_value = batch_response
            result = await tool.run(BrightdataBatchSearchInput(queries=["alt query"]))

        if show_output:
            print(f"\n--- batch_search_results_key_fallback ---")
            for br in result.data.batch_results:
                print(f"  query='{br.query}': {len(br.results)} results")

        assert result.ok is True
        assert len(result.data.batch_results) == 1
        assert len(result.data.batch_results[0].results) == 1
        assert result.data.batch_results[0].results[0].title == "Batch Alt"
