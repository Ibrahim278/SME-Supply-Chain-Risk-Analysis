"""Tests for BrightData MCP client module -- helpers and wrapper functions."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from srmf.tools.brightdata_mcp import (
    BrightDataError,
    _is_captcha_page,
    _normalize_tool_output,
    set_client,
    reset_client,
)


@pytest.fixture(autouse=True)
def _cleanup_client():
    """Reset module-level client after each test."""
    yield
    reset_client()


# ---------------------------------------------------------------------------
# _normalize_tool_output
# ---------------------------------------------------------------------------


class TestNormalizeToolOutput:
    """Test _normalize_tool_output with various LangChain ainvoke return types."""

    def test_plain_string_passthrough(self):
        assert _normalize_tool_output("hello world") == "hello world"

    def test_list_of_content_blocks(self):
        blocks = [
            {"type": "text", "text": "first block"},
            {"type": "text", "text": "second block"},
        ]
        result = _normalize_tool_output(blocks)
        assert "first block" in result
        assert "second block" in result

    def test_tuple_content_artifact(self):
        result = _normalize_tool_output(("content string", {"artifact": True}))
        assert result == "content string"

    def test_tuple_with_list_first_element(self):
        blocks = [{"type": "text", "text": "from tuple"}]
        result = _normalize_tool_output((blocks, None))
        assert result == "from tuple"

    def test_empty_list_returns_empty_string(self):
        assert _normalize_tool_output([]) == ""

    def test_non_text_block_skipped(self):
        blocks = [
            {"type": "image", "data": "binary"},
            {"type": "text", "text": "real content"},
        ]
        result = _normalize_tool_output(blocks)
        assert result == "real content"

    def test_fallback_to_str(self):
        result = _normalize_tool_output(12345)
        assert result == "12345"


# ---------------------------------------------------------------------------
# _is_captcha_page
# ---------------------------------------------------------------------------


class TestIsCaptchaPage:
    """Test captcha/bot-block detection heuristic."""

    def test_normal_content_passes(self):
        assert _is_captcha_page("Normal company info page with data") is False

    def test_cloudflare_challenge(self):
        assert _is_captcha_page("Please wait... <div class='cf-challenge'>") is True

    def test_captcha_keyword(self):
        assert _is_captcha_page("Please solve the captcha to continue") is True

    def test_verify_human(self):
        assert _is_captcha_page("verify you are human") is True

    def test_access_denied(self):
        assert _is_captcha_page("Access Denied - you have been blocked") is True

    def test_just_a_moment(self):
        assert _is_captcha_page("Just a moment...") is True

    def test_enable_javascript(self):
        assert _is_captcha_page("Enable JavaScript and cookies to continue") is True


# ---------------------------------------------------------------------------
# brightdata_scrape
# ---------------------------------------------------------------------------


class TestBrightdataScrape:
    """Test brightdata_scrape wrapper function."""

    @pytest.mark.asyncio
    async def test_scrape_raises_when_no_client(self):
        """brightdata_scrape raises BrightDataError when no client is set."""
        from srmf.tools.brightdata_mcp import brightdata_scrape
        with pytest.raises(BrightDataError, match="not configured"):
            await brightdata_scrape("https://example.com")

    @pytest.mark.asyncio
    async def test_scrape_delegates_to_client(self, show_output):
        """brightdata_scrape delegates to the set client."""
        mock_client = AsyncMock()
        mock_client.scrape.return_value = "# Example\nSome content"
        set_client(mock_client)

        from srmf.tools.brightdata_mcp import brightdata_scrape
        result = await brightdata_scrape("https://example.com")

        if show_output:
            print("\n--- test_scrape_delegates_to_client ---")
            print(f"result={repr(result)}")

        assert result == "# Example\nSome content"
        mock_client.scrape.assert_called_once_with("https://example.com")

    @pytest.mark.asyncio
    async def test_scrape_propagates_client_error(self):
        """brightdata_scrape propagates BrightDataError from client."""
        mock_client = AsyncMock()
        mock_client.scrape.side_effect = BrightDataError("BrightData is not enabled")
        set_client(mock_client)

        from srmf.tools.brightdata_mcp import brightdata_scrape
        with pytest.raises(BrightDataError, match="not enabled"):
            await brightdata_scrape("https://example.com")


# ---------------------------------------------------------------------------
# brightdata_search
# ---------------------------------------------------------------------------


class TestBrightdataSearch:
    """Test brightdata_search wrapper function."""

    @pytest.mark.asyncio
    async def test_search_delegates_to_client(self, show_output):
        """brightdata_search delegates to the set client."""
        mock_client = AsyncMock()
        mock_client.search.return_value = {"results": [{"title": "Test"}]}
        set_client(mock_client)

        from srmf.tools.brightdata_mcp import brightdata_search
        result = await brightdata_search("test query", "google", "us")

        if show_output:
            print("\n--- test_search_delegates_to_client ---")
            print(f"result keys={list(result.keys())}")
            print(f"results[0]={result['results'][0]}")

        assert isinstance(result, dict)
        assert "results" in result
        assert result["results"][0]["title"] == "Test"
        mock_client.search.assert_called_once_with("test query", "google", "us")


# ---------------------------------------------------------------------------
# Circuit breaker (now tested via DefaultBrightDataClient in test_providers_wrappers.py)
# ---------------------------------------------------------------------------


class TestCircuitBreaker:
    """Test circuit breaker behavior via client delegation."""

    @pytest.mark.asyncio
    async def test_circuit_breaker_error_propagates(self):
        """Client circuit breaker error propagates through wrapper."""
        mock_client = AsyncMock()
        mock_client.scrape.side_effect = BrightDataError("Circuit breaker open")
        set_client(mock_client)

        from srmf.tools.brightdata_mcp import brightdata_scrape
        with pytest.raises(BrightDataError, match="[Cc]ircuit breaker"):
            await brightdata_scrape("https://example.com")
