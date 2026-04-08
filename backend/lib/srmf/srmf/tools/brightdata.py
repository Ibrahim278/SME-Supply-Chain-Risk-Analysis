"""BrightData search tools: single and batch web search with trust tier tagging."""
from __future__ import annotations

import json
import logging
from urllib.parse import urlparse

from srmf.snapshots import AssessmentConfigSnapshot
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.brightdata_mcp import (
    BrightDataError,
    brightdata_search,
    brightdata_search_batch,
)
from srmf.tools.models import (
    BatchSearchResult,
    BrightdataBatchSearchData,
    BrightdataBatchSearchInput,
    BrightdataSearchData,
    BrightdataSearchInput,
    SearchHit,
    SummarizePageData,
    SummarizePageInput,
)

logger = logging.getLogger(__name__)


class BrightdataSearchTool(ToolBase[BrightdataSearchInput, BrightdataSearchData]):
    input_model = BrightdataSearchInput
    source_id = "brightdata"
    name = "brightdata_search"
    description = "Search the web via BrightData. Returns ranked results with title, URL, description, and trust tier."

    def __init__(self, config: AssessmentConfigSnapshot) -> None:
        self._config = config

    async def run(self, inp: BrightdataSearchInput) -> ToolResult[BrightdataSearchData]:
        try:
            catalog = self._config.source_catalog
            # TODO: pagination for max_pages > 1 (MCP pagination mechanism uncertain)
            response = await brightdata_search(
                query=inp.query,
                engine=inp.engine,
                geo_location=inp.geo_location,
            )
            if not isinstance(response, dict):
                return self.failure(f"Unexpected search response type: {type(response).__name__}")
            organic = response.get("organic", response.get("results", []))
            hits: list[SearchHit] = []
            for hit in organic:
                link = hit.get("link", hit.get("url", ""))
                parsed = urlparse(link)
                domain = (parsed.hostname or "").removeprefix("www.")
                tier = catalog.domain_tier(domain) if domain else 4
                tier_config = catalog.trust_tier_config(tier)
                hits.append(SearchHit(
                    title=hit.get("title", ""),
                    url=link,
                    description=hit.get("description", ""),
                    source_domain=domain,
                    source_tier=tier,
                    source_tier_label=tier_config["label"],
                ))
            return self.success(BrightdataSearchData(results=hits))
        except BrightDataError as exc:
            return self.failure(str(exc))


class BrightdataBatchSearchTool(ToolBase[BrightdataBatchSearchInput, BrightdataBatchSearchData]):
    input_model = BrightdataBatchSearchInput
    source_id = "brightdata"
    name = "brightdata_batch_search"
    description = "Batch search: up to 10 queries in one MCP call. Returns per-query ranked results."

    def __init__(self, config: AssessmentConfigSnapshot) -> None:
        self._config = config

    async def run(self, inp: BrightdataBatchSearchInput) -> ToolResult[BrightdataBatchSearchData]:
        try:
            catalog = self._config.source_catalog
            queries = []
            for q in inp.queries:
                entry: dict = {"query": q, "engine": inp.engine}
                if inp.geo_location:
                    entry["geo_location"] = inp.geo_location
                queries.append(entry)

            raw_content = await brightdata_search_batch(queries)
            # Parse the batch response -- expects JSON array or object with per-query results
            try:
                parsed = json.loads(raw_content) if isinstance(raw_content, str) else raw_content
            except json.JSONDecodeError as exc:
                return self.failure(f"Failed to parse batch search response: {exc}")

            batch_results: list[BatchSearchResult] = []
            # Handle list of per-query results
            results_list = parsed if isinstance(parsed, list) else [parsed]
            for i, result in enumerate(results_list):
                query_str = inp.queries[i] if i < len(inp.queries) else ""
                # Batch response nests results: {"query": ..., "engine": ..., "result": {"organic": [...]}}
                inner = result.get("result", result) if isinstance(result, dict) else {}
                organic = (inner.get("organic", inner.get("results", [])) if isinstance(inner, dict) else [])
                hits: list[SearchHit] = []
                for hit in organic:
                    link = hit.get("link", hit.get("url", ""))
                    parsed_url = urlparse(link)
                    domain = (parsed_url.hostname or "").removeprefix("www.")
                    tier = catalog.domain_tier(domain) if domain else 4
                    tier_config = catalog.trust_tier_config(tier)
                    hits.append(SearchHit(
                        title=hit.get("title", ""),
                        url=link,
                        description=hit.get("description", ""),
                        source_domain=domain,
                        source_tier=tier,
                        source_tier_label=tier_config["label"],
                    ))
                batch_results.append(BatchSearchResult(query=query_str, results=hits))

            return self.success(BrightdataBatchSearchData(batch_results=batch_results))
        except BrightDataError as exc:
            return self.failure(str(exc))


# DEPRECATED: SummarizePageTool stub retained for backward compatibility with registry.py.
# Will move to srmf/tools/summarize.py in Plan 05-02.
class SummarizePageTool(ToolBase[SummarizePageInput, SummarizePageData]):
    input_model = SummarizePageInput
    source_id = "web"
    name = "summarize_page"
    description = (
        "Scrape and summarize a web page. extraction_goal describes WHAT to look for."
    )

    def __init__(self, config: AssessmentConfigSnapshot) -> None:
        self._config = config

    async def run(self, inp: SummarizePageInput) -> ToolResult[SummarizePageData]:
        raise NotImplementedError("SummarizePageTool moves to summarize.py in Plan 05-02")
