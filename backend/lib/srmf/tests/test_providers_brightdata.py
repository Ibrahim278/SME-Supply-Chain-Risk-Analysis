"""Behavioral tests for DefaultBrightDataClient and NullBrightDataClient.

Covers:
    - MCP tool lookup failure handling (missing tools in tool_map)
    - JSON parse failure in search()
    - Circuit breaker triggering after consecutive failures
    - NullBrightDataClient raising BrightDataError on all 4 methods
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import asyncio

import pytest

from srmf.providers.brightdata import DefaultBrightDataClient, NullBrightDataClient
from srmf.settings import BrightDataSettings
from srmf.tools.brightdata_mcp import BrightDataError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client(
    mcp_url: str = "http://brightdata:8080",
    max_connect_failures: int = 3,
) -> DefaultBrightDataClient:
    """Create a DefaultBrightDataClient with test settings."""
    settings = BrightDataSettings(
        mcp_url=mcp_url,
        max_connect_failures=max_connect_failures,
    )
    return DefaultBrightDataClient(settings)


def _inject_tool_map(
    client: DefaultBrightDataClient,
    tool_map: dict | None = None,
) -> None:
    """Inject a pre-built tool_map so _ensure_mcp() skips real MCP connection."""
    client._tool_map = tool_map if tool_map is not None else {}


# ---------------------------------------------------------------------------
# MCP tool lookup failures
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scrape_missing_tool_raises(show_output):
    """scrape() raises BrightDataError when scrape_as_markdown tool is absent."""
    client = _make_client()
    _inject_tool_map(client, {"search_engine": MagicMock()})

    with pytest.raises(BrightDataError, match="scrape_as_markdown.*not found"):
        await client.scrape("http://example.com")
    if show_output:
        print("scrape() correctly raised BrightDataError for missing tool")


@pytest.mark.asyncio
async def test_search_missing_tool_raises(show_output):
    """search() raises BrightDataError when search_engine tool is absent."""
    client = _make_client()
    _inject_tool_map(client, {"scrape_as_markdown": MagicMock()})

    with pytest.raises(BrightDataError, match="search_engine.*not found"):
        await client.search("test query")
    if show_output:
        print("search() correctly raised BrightDataError for missing tool")


@pytest.mark.asyncio
async def test_scrape_batch_missing_tool_raises(show_output):
    """scrape_batch() raises BrightDataError when scrape_batch tool is absent."""
    client = _make_client()
    _inject_tool_map(client, {})

    with pytest.raises(BrightDataError, match="scrape_batch.*not found"):
        await client.scrape_batch(["http://example.com"])
    if show_output:
        print("scrape_batch() correctly raised BrightDataError for missing tool")


@pytest.mark.asyncio
async def test_search_batch_missing_tool_raises(show_output):
    """search_batch() raises BrightDataError when search_engine_batch tool is absent."""
    client = _make_client()
    _inject_tool_map(client, {})

    with pytest.raises(BrightDataError, match="search_engine_batch.*not found"):
        await client.search_batch([{"query": "test"}])
    if show_output:
        print("search_batch() correctly raised BrightDataError for missing tool")


# ---------------------------------------------------------------------------
# JSON parse failure in search()
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_search_json_parse_failure(show_output):
    """search() raises BrightDataError when MCP returns non-JSON content."""
    client = _make_client()

    mock_tool = MagicMock()
    mock_tool.ainvoke = AsyncMock(return_value="not valid json {{{")
    _inject_tool_map(client, {"search_engine": mock_tool})

    with pytest.raises(BrightDataError, match="Failed to parse search response as JSON"):
        await client.search("test query")
    if show_output:
        print("search() correctly raised BrightDataError for non-JSON response")


@pytest.mark.asyncio
async def test_search_valid_json(show_output):
    """search() returns parsed dict when MCP returns valid JSON."""
    client = _make_client()

    mock_tool = MagicMock()
    mock_tool.ainvoke = AsyncMock(return_value='{"results": [{"title": "test"}]}')
    _inject_tool_map(client, {"search_engine": mock_tool})

    result = await client.search("test query")
    assert isinstance(result, dict)
    assert result["results"][0]["title"] == "test"
    if show_output:
        print(f"search() returned parsed dict: {result}")


# ---------------------------------------------------------------------------
# Circuit breaker
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_failures(show_output):
    """After max_connect_failures consecutive errors, circuit breaker opens."""
    client = _make_client(max_connect_failures=2)
    # Simulate 2 consecutive connection failures
    client._connect_failures = 2

    _inject_tool_map(client, {"scrape_as_markdown": MagicMock()})

    with pytest.raises(BrightDataError, match="Circuit breaker open"):
        await client.scrape("http://example.com")
    if show_output:
        print("Circuit breaker correctly opened after max failures")


@pytest.mark.asyncio
async def test_connect_failure_increments_counter(show_output):
    """A connection error during scrape increments _connect_failures."""
    client = _make_client()

    mock_tool = MagicMock()
    mock_tool.ainvoke = AsyncMock(side_effect=ConnectionError("refused"))
    _inject_tool_map(client, {"scrape_as_markdown": mock_tool})

    assert client._connect_failures == 0
    with pytest.raises(BrightDataError, match="MCP scrape failed"):
        await client.scrape("http://example.com")
    assert client._connect_failures == 1
    if show_output:
        print(f"_connect_failures incremented to {client._connect_failures}")


@pytest.mark.asyncio
async def test_successful_call_resets_failure_counter(show_output):
    """A successful scrape resets _connect_failures to 0."""
    client = _make_client()
    client._connect_failures = 2

    mock_tool = MagicMock()
    mock_tool.ainvoke = AsyncMock(return_value="some markdown content")
    _inject_tool_map(client, {"scrape_as_markdown": mock_tool})

    result = await client.scrape("http://example.com")
    assert client._connect_failures == 0
    assert "some markdown content" in result
    if show_output:
        print(f"_connect_failures reset to {client._connect_failures} after success")


# ---------------------------------------------------------------------------
# NullBrightDataClient -- all 4 methods raise
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_null_client_scrape_raises(show_output):
    """NullBrightDataClient.scrape() raises BrightDataError."""
    client = NullBrightDataClient()
    with pytest.raises(BrightDataError, match="not configured"):
        await client.scrape("http://example.com")
    if show_output:
        print("NullBrightDataClient.scrape() raised BrightDataError")


@pytest.mark.asyncio
async def test_null_client_scrape_batch_raises(show_output):
    """NullBrightDataClient.scrape_batch() raises BrightDataError."""
    client = NullBrightDataClient()
    with pytest.raises(BrightDataError, match="not configured"):
        await client.scrape_batch(["http://example.com"])
    if show_output:
        print("NullBrightDataClient.scrape_batch() raised BrightDataError")


@pytest.mark.asyncio
async def test_null_client_search_raises(show_output):
    """NullBrightDataClient.search() raises BrightDataError."""
    client = NullBrightDataClient()
    with pytest.raises(BrightDataError, match="not configured"):
        await client.search("test query")
    if show_output:
        print("NullBrightDataClient.search() raised BrightDataError")


@pytest.mark.asyncio
async def test_null_client_search_batch_raises(show_output):
    """NullBrightDataClient.search_batch() raises BrightDataError."""
    client = NullBrightDataClient()
    with pytest.raises(BrightDataError, match="not configured"):
        await client.search_batch([{"query": "test"}])
    if show_output:
        print("NullBrightDataClient.search_batch() raised BrightDataError")


# ---------------------------------------------------------------------------
# Client reset on failure
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_client_reset_on_connection_failure(show_output):
    """MCP client and tool_map are reset after a connection failure."""
    client = _make_client()

    mock_tool = MagicMock()
    mock_tool.ainvoke = AsyncMock(side_effect=RuntimeError("connection lost"))
    _inject_tool_map(client, {"scrape_as_markdown": mock_tool})
    client._mcp_client = MagicMock()

    with pytest.raises(BrightDataError):
        await client.scrape("http://example.com")

    assert client._tool_map is None
    assert client._mcp_client is None
    if show_output:
        print("Client state correctly reset after connection failure")


# ---------------------------------------------------------------------------
# Per-tool timeouts
# ---------------------------------------------------------------------------


def _make_client_with_timeouts(
    search_timeout: float = 30.0,
    search_batch_timeout: float = 60.0,
    scrape_timeout: float = 120.0,
    scrape_batch_timeout: float = 180.0,
) -> DefaultBrightDataClient:
    """Create a client with custom timeout settings."""
    settings = BrightDataSettings(
        mcp_url="http://brightdata:8080",
        search_timeout=search_timeout,
        search_batch_timeout=search_batch_timeout,
        scrape_timeout=scrape_timeout,
        scrape_batch_timeout=scrape_batch_timeout,
    )
    return DefaultBrightDataClient(settings)


@pytest.mark.asyncio
async def test_search_timeout_raises_brightdata_error(show_output):
    """search() raises BrightDataError when MCP call exceeds timeout."""
    client = _make_client_with_timeouts(search_timeout=0.1)

    async def slow_invoke(_args):
        await asyncio.sleep(5)

    mock_tool = MagicMock()
    mock_tool.ainvoke = slow_invoke
    _inject_tool_map(client, {"search_engine": mock_tool})

    with pytest.raises(BrightDataError, match="timed out after 0s"):
        await client.search("test query")
    assert client._connect_failures == 1
    assert client._tool_map is None  # client reset
    if show_output:
        print("search() timed out correctly and incremented failure counter")


@pytest.mark.asyncio
async def test_search_batch_timeout_raises(show_output):
    """search_batch() raises BrightDataError on timeout."""
    client = _make_client_with_timeouts(search_batch_timeout=0.1)

    async def slow_invoke(_args):
        await asyncio.sleep(5)

    mock_tool = MagicMock()
    mock_tool.ainvoke = slow_invoke
    _inject_tool_map(client, {"search_engine_batch": mock_tool})

    with pytest.raises(BrightDataError, match="timed out"):
        await client.search_batch([{"query": "test"}])
    assert client._connect_failures == 1
    if show_output:
        print("search_batch() timed out correctly")


@pytest.mark.asyncio
async def test_scrape_timeout_raises(show_output):
    """scrape() raises BrightDataError on timeout."""
    client = _make_client_with_timeouts(scrape_timeout=0.1)

    async def slow_invoke(_args):
        await asyncio.sleep(5)

    mock_tool = MagicMock()
    mock_tool.ainvoke = slow_invoke
    _inject_tool_map(client, {"scrape_as_markdown": mock_tool})

    with pytest.raises(BrightDataError, match="timed out"):
        await client.scrape("http://example.com")
    assert client._connect_failures == 1
    if show_output:
        print("scrape() timed out correctly")


@pytest.mark.asyncio
async def test_scrape_html_timeout_raises(show_output):
    """scrape_html() raises BrightDataError on timeout."""
    client = _make_client_with_timeouts(scrape_timeout=0.1)

    async def slow_invoke(_args):
        await asyncio.sleep(5)

    mock_tool = MagicMock()
    mock_tool.ainvoke = slow_invoke
    _inject_tool_map(client, {"scrape_as_html": mock_tool})

    with pytest.raises(BrightDataError, match="timed out"):
        await client.scrape_html("http://example.com")
    assert client._connect_failures == 1
    if show_output:
        print("scrape_html() timed out correctly")


@pytest.mark.asyncio
async def test_scrape_batch_timeout_raises(show_output):
    """scrape_batch() raises BrightDataError on timeout."""
    client = _make_client_with_timeouts(scrape_batch_timeout=0.1)

    async def slow_invoke(_args):
        await asyncio.sleep(5)

    mock_tool = MagicMock()
    mock_tool.ainvoke = slow_invoke
    _inject_tool_map(client, {"scrape_batch": mock_tool})

    with pytest.raises(BrightDataError, match="timed out"):
        await client.scrape_batch(["http://example.com"])
    assert client._connect_failures == 1
    if show_output:
        print("scrape_batch() timed out correctly")


@pytest.mark.asyncio
async def test_fast_call_completes_within_timeout(show_output):
    """A fast MCP call completes normally within the timeout window."""
    client = _make_client_with_timeouts(search_timeout=5.0)

    mock_tool = MagicMock()
    mock_tool.ainvoke = AsyncMock(return_value='{"results": []}')
    _inject_tool_map(client, {"search_engine": mock_tool})

    result = await client.search("test query")
    assert result == {"results": []}
    assert client._connect_failures == 0
    if show_output:
        print(f"Fast call completed normally: {result}")
