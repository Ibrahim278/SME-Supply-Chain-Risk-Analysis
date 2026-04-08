"""BrightData MCP client helpers and module-level wrapper functions.

Module globals for MCP state (_mcp_client, _tool_map, _init_lock,
_connect_failures, _bd_settings) have been replaced by:
    - A single ``_client: BrightDataClient | None`` reference
    - ``set_client()`` / ``reset_client()`` for DI wiring
    - Thin wrapper functions that delegate to the client

Pure helpers kept:
    - BrightDataError (exception class)
    - _CAPTCHA_INDICATORS, _is_captcha_page (content detection)
    - _normalize_tool_output (LangChain output normalization)
"""
from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Custom exception
# ---------------------------------------------------------------------------


class BrightDataError(Exception):
    """Raised for all BrightData MCP failures."""


# ---------------------------------------------------------------------------
# Internal pure helpers
# ---------------------------------------------------------------------------


_CAPTCHA_INDICATORS = (
    "cf-challenge",
    "captcha",
    "verify you are human",
    "access denied",
    "just a moment",
    "enable javascript",
)


def _is_captcha_page(content: str) -> bool:
    """Return True if *content* looks like a captcha/bot-block page."""
    lower = content.lower()
    return any(indicator in lower for indicator in _CAPTCHA_INDICATORS)


def _normalize_tool_output(result: Any) -> str:
    """Convert LangChain MCP tool output to a plain string.

    ainvoke() on MCP-backed tools may return:
    - str: pass through
    - list[dict]: content blocks with ``{"type": "text", "text": "..."}``
    - tuple: ``(content, artifact)`` -- extract first element and recurse
    - other: str() fallback
    """
    if isinstance(result, str):
        return result
    if isinstance(result, tuple):
        return _normalize_tool_output(result[0])
    if isinstance(result, list):
        parts: list[str] = []
        for block in result:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts) if parts else ""
    return str(result)


# ---------------------------------------------------------------------------
# Module-level client reference (set by CLI/service, not auto-created)
# ---------------------------------------------------------------------------

# Type annotation uses string to avoid import cycle with interfaces.py
_client: Any = None  # BrightDataClient instance


def set_client(client: Any) -> None:
    """Set the BrightData client for module-level functions. Called during DI wiring."""
    global _client
    _client = client


def reset_client() -> None:
    """Reset for test teardown."""
    global _client
    _client = None


# ---------------------------------------------------------------------------
# Public API -- thin wrappers delegating to the client instance
# ---------------------------------------------------------------------------


async def brightdata_scrape_html(url: str) -> str:
    """Scrape a URL and return raw HTML via BrightData MCP ``scrape_as_html`` tool.

    Returns raw HTML string.
    Raises BrightDataError if client not configured, disabled, circuit breaker
    open, or MCP failure.
    """
    if _client is None:
        raise BrightDataError("BrightData client not configured. Call set_client() first.")
    return await _client.scrape_html(url)


async def brightdata_scrape(url: str) -> str:
    """Scrape a URL via BrightData MCP ``scrape_as_markdown`` tool.

    Returns clean markdown string.
    Raises BrightDataError if client not configured, disabled, circuit breaker
    open, captcha, or MCP failure.
    """
    if _client is None:
        raise BrightDataError("BrightData client not configured. Call set_client() first.")
    return await _client.scrape(url)


async def brightdata_search(
    query: str,
    engine: str = "google",
    geo_location: str | None = None,
) -> dict:
    """Search via BrightData MCP ``search_engine`` tool.

    Returns parsed search results as a dict.
    Raises BrightDataError if client not configured, disabled, circuit breaker
    open, parse failure, or MCP failure.
    """
    if _client is None:
        raise BrightDataError("BrightData client not configured. Call set_client() first.")
    return await _client.search(query, engine, geo_location)


async def brightdata_search_batch(
    queries: list[dict],
) -> str:
    """Batch search via BrightData MCP search_engine_batch tool.

    queries: list of dicts, each with "query" key plus optional "engine", "geo_location".
    Returns raw string output (caller parses per-query results).
    Raises BrightDataError on failure.
    """
    if _client is None:
        raise BrightDataError("BrightData client not configured. Call set_client() first.")
    return await _client.search_batch(queries)


async def brightdata_scrape_batch(
    urls: list[str],
) -> str:
    """Batch scrape via BrightData MCP scrape_batch tool.

    Returns raw string output (caller parses per-URL results).
    Raises BrightDataError on failure.
    """
    if _client is None:
        raise BrightDataError("BrightData client not configured. Call set_client() first.")
    return await _client.scrape_batch(urls)
