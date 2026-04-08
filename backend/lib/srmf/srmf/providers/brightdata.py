"""DefaultBrightDataClient and NullBrightDataClient -- BrightDataClient implementations.

DefaultBrightDataClient moves all module-level singleton state from
srmf/tools/brightdata_mcp.py into instance attributes. The public API
(scrape, scrape_batch, search, search_batch) replicates the module-level
functions with instance-scoped MCP client, tool map, init lock, and
circuit breaker counter.

NullBrightDataClient implements the null object pattern -- raises
BrightDataError on all calls. Used when BrightData is not configured.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient

from srmf.settings import BrightDataSettings
from srmf.tools.brightdata_mcp import (
    BrightDataError,
    _is_captcha_page,
    _normalize_tool_output,
)

logger = logging.getLogger(__name__)


class DefaultBrightDataClient:
    """BrightDataClient implementation wrapping MCP client with instance-scoped state.

    Does NOT inherit from BrightDataClient Protocol -- uses structural subtyping only.
    """

    def __init__(self, settings: BrightDataSettings) -> None:
        self._settings = settings
        self._mcp_client: MultiServerMCPClient | None = None
        self._tool_map: dict[str, Any] | None = None
        self._init_lock: asyncio.Lock | None = None
        self._connect_failures: int = 0

    def _get_init_lock(self) -> asyncio.Lock:
        """Return the instance asyncio.Lock, creating it on first call.

        Defers Lock creation to avoid event-loop-before-creation issues.
        """
        if self._init_lock is None:
            self._init_lock = asyncio.Lock()
        return self._init_lock

    async def _ensure_mcp(self) -> dict[str, Any]:
        """Return cached tool map or create a new MCP client connection.

        Uses double-checked locking to ensure safe lazy initialization.
        """
        if self._tool_map is not None:
            return self._tool_map

        lock = self._get_init_lock()
        async with lock:
            if self._tool_map is not None:
                return self._tool_map

            client = MultiServerMCPClient({
                "brightdata": {
                    "transport": "streamable_http",
                    "url": self._settings.mcp_url,
                }
            })
            tools = await client.get_tools()
            tool_map = {t.name: t for t in tools}
            self._mcp_client = client
            self._tool_map = tool_map
            logger.info(
                "BrightData MCP connected, %d tools available: %s",
                len(tool_map),
                list(tool_map.keys()),
            )
            return self._tool_map

    def _reset_client(self) -> None:
        """Reset the cached MCP client (called on failure)."""
        self._mcp_client = None
        self._tool_map = None

    def _check_enabled(self) -> None:
        """Raise if BrightData is not enabled."""
        if not self._settings.enabled:
            raise BrightDataError("BrightData is not enabled (BRIGHTDATA_MCP_URL not set)")

    def _check_circuit_breaker(self) -> None:
        """Raise if circuit breaker is open."""
        if self._connect_failures >= self._settings.max_connect_failures:
            raise BrightDataError(
                f"Circuit breaker open: {self._connect_failures} consecutive MCP failures"
            )

    async def _invoke_with_timeout(
        self, tool_name: str, args: dict[str, Any], timeout: float,
    ) -> str:
        """Invoke an MCP tool with a timeout, returning normalized string output.

        Raises BrightDataError on timeout or MCP failure.
        """
        tool_map = await self._ensure_mcp()
        tool = tool_map.get(tool_name)
        if tool is None:
            raise BrightDataError(f"MCP tool {tool_name!r} not found")
        try:
            raw = await asyncio.wait_for(tool.ainvoke(args), timeout=timeout)
        except TimeoutError:
            self._connect_failures += 1
            self._reset_client()
            raise BrightDataError(
                f"MCP {tool_name} timed out after {timeout:.0f}s"
            )
        return _normalize_tool_output(raw)

    async def scrape(self, url: str) -> str:
        """Scrape a URL via BrightData MCP scrape_as_markdown tool.

        Returns clean markdown string.
        Raises BrightDataError on failure.
        """
        self._check_enabled()
        self._check_circuit_breaker()

        try:
            content = await self._invoke_with_timeout(
                "scrape_as_markdown", {"url": url},
                self._settings.scrape_timeout,
            )
        except BrightDataError:
            raise
        except Exception as exc:
            self._connect_failures += 1
            self._reset_client()
            raise BrightDataError(f"MCP scrape failed: {exc}") from exc

        self._connect_failures = 0
        if _is_captcha_page(content):
            raise BrightDataError(
                f"BrightData returned a captcha/bot-block page for {url}"
            )
        return content

    async def scrape_html(self, url: str) -> str:
        """Scrape a URL via BrightData MCP scrape_as_html tool.

        Returns raw HTML string.
        Raises BrightDataError on failure.
        """
        self._check_enabled()
        self._check_circuit_breaker()

        try:
            content = await self._invoke_with_timeout(
                "scrape_as_html", {"url": url},
                self._settings.scrape_timeout,
            )
        except BrightDataError:
            raise
        except Exception as exc:
            self._connect_failures += 1
            self._reset_client()
            raise BrightDataError(f"MCP scrape_html failed: {exc}") from exc

        self._connect_failures = 0
        return content

    async def search(
        self,
        query: str,
        engine: str = "google",
        geo_location: str | None = None,
    ) -> dict:
        """Search via BrightData MCP search_engine tool.

        Returns parsed search results as a dict.
        Raises BrightDataError on failure.
        """
        self._check_enabled()
        self._check_circuit_breaker()

        try:
            invoke_args: dict[str, Any] = {"query": query, "engine": engine}
            if geo_location:
                invoke_args["geo_location"] = geo_location
            content = await self._invoke_with_timeout(
                "search_engine", invoke_args,
                self._settings.search_timeout,
            )
        except BrightDataError:
            raise
        except Exception as exc:
            self._connect_failures += 1
            self._reset_client()
            raise BrightDataError(f"MCP search failed: {exc}") from exc

        self._connect_failures = 0
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise BrightDataError(f"Failed to parse search response as JSON: {exc}") from exc

    async def search_batch(self, queries: list[dict]) -> str:
        """Batch search via BrightData MCP search_engine_batch tool.

        Returns raw string output.
        Raises BrightDataError on failure.
        """
        self._check_enabled()
        self._check_circuit_breaker()

        try:
            content = await self._invoke_with_timeout(
                "search_engine_batch", {"queries": queries},
                self._settings.search_batch_timeout,
            )
        except BrightDataError:
            raise
        except Exception as exc:
            self._connect_failures += 1
            self._reset_client()
            raise BrightDataError(f"MCP batch search failed: {exc}") from exc

        self._connect_failures = 0
        return content

    async def scrape_batch(self, urls: list[str]) -> str:
        """Batch scrape via BrightData MCP scrape_batch tool.

        Returns raw string output.
        Raises BrightDataError on failure.
        """
        self._check_enabled()
        self._check_circuit_breaker()

        try:
            content = await self._invoke_with_timeout(
                "scrape_batch", {"urls": urls},
                self._settings.scrape_batch_timeout,
            )
        except BrightDataError:
            raise
        except Exception as exc:
            self._connect_failures += 1
            self._reset_client()
            raise BrightDataError(f"MCP batch scrape failed: {exc}") from exc

        self._connect_failures = 0
        return content


class NullBrightDataClient:
    """Raises BrightDataError on all calls. Used when BrightData is not configured."""

    async def scrape(self, url: str) -> str:
        raise BrightDataError("BrightData is not configured")

    async def scrape_html(self, url: str) -> str:
        raise BrightDataError("BrightData is not configured")

    async def scrape_batch(self, urls: list[str]) -> str:
        raise BrightDataError("BrightData is not configured")

    async def search(
        self,
        query: str,
        engine: str = "google",
        geo_location: str | None = None,
    ) -> dict:
        raise BrightDataError("BrightData is not configured")

    async def search_batch(self, queries: list[dict]) -> str:
        raise BrightDataError("BrightData is not configured")
