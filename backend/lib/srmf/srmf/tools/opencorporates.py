"""OpenCorporates company registry search via BrightData MCP scraping.

Scrapes the OC search results page (via BrightData Web Unlocker) to extract
company name, company_number, and jurisdiction. Detail pages
(/companies/{jurisdiction}/{number}) are login-gated and NOT scraped --
search results provide sufficient data.

Uses brightdata_scrape() from srmf.tools.brightdata_mcp which handles
captcha bypass, circuit breaking, and MCP client management.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from thefuzz import fuzz

import httpx

from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.brightdata_mcp import BrightDataError, brightdata_scrape
from srmf.tools.entity_config import EntityResolutionConfig, load_entity_resolution_config
from srmf.tools.models import OcMatch, OpenCorporatesLookupData, OpenCorporatesLookupInput

# Regex for markdown links from BrightData scrape_as_markdown output.
# Matches: [Company Name](/companies/jurisdiction/number)
# or: [Company Name](https://opencorporates.com/companies/jurisdiction/number)
# Capture groups: (name, jurisdiction, company_number)
_OC_COMPANY_LINK_MD_RE = re.compile(
    r"\[([^\]]+)\]\((?:https?://opencorporates\.com)?/companies/(?!country/)([a-z_]+)/([A-Za-z0-9]+)[^)]*\)",
)

# Fallback HTML regex for legacy/raw HTML responses.
# Capture groups: (jurisdiction, company_number, name) -- different order from MD regex.
_OC_COMPANY_LINK_RE = re.compile(
    r'<a\s+href="/companies/([a-z_]+)/([A-Za-z0-9]+)"[^>]*>\s*([^<]+?)\s*</a>',
    re.IGNORECASE,
)

_LEGAL_SUFFIXES = re.compile(
    r"\b(CORPORATION|CORP|INCORPORATED|INC|LIMITED|LTD|PLC|LLC|CO|GMBH|AG|SA|SAS|BV|NV)\b\.?",
    re.IGNORECASE,
)


def _normalize_company_name(name: str) -> str:
    """Strip legal suffixes and punctuation for fuzzy comparison."""
    s = _LEGAL_SUFFIXES.sub("", name.upper())
    s = re.sub(r"[^\w\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


class OpenCorporatesLookupTool(ToolBase[OpenCorporatesLookupInput, OpenCorporatesLookupData]):
    input_model = OpenCorporatesLookupInput
    source_id = "opencorporates"
    name = "opencorporates_lookup"
    description = (
        "Search OpenCorporates for company registrations by name and country. "
        "If no results are returned, do NOT retry with name variants — "
        "OpenCorporates coverage varies by jurisdiction. Use brightdata_search instead."
    )

    _MAX_EMPTY_PER_COUNTRY = 2

    def __init__(self, client: httpx.AsyncClient, country_code: str = "", er_config: EntityResolutionConfig | None = None) -> None:
        # Client kept for interface compatibility with entity_resolver.py.
        # Scraping is done via BrightData MCP, not direct httpx.
        self._client = client
        self._country_code = country_code.lower()
        self._empty_counts: dict[str, int] = {}
        self._er_config = er_config

    async def _scrape_oc_search(self, url: str) -> str:
        """Fetch OC search page content via BrightData MCP.

        BrightData Web Unlocker handles captcha bypass. Returns markdown
        content from scrape_as_markdown MCP tool. Raises BrightDataError
        on failure (captcha, circuit breaker, disabled).
        """
        return await brightdata_scrape(url)

    async def run(self, inp: OpenCorporatesLookupInput) -> ToolResult[OpenCorporatesLookupData]:
        config = self._er_config or load_entity_resolution_config()
        country_code = self._country_code or inp.country_code.lower()

        # Short-circuit after repeated empty results for the same country
        if self._empty_counts.get(country_code, 0) >= self._MAX_EMPTY_PER_COUNTRY:
            return self.success(
                OpenCorporatesLookupData(
                    query=inp.supplier_name,
                    country_code=country_code,
                    matches=[],
                    hint=f"OpenCorporates returned no results for {self._MAX_EMPTY_PER_COUNTRY} "
                    f"previous queries in {country_code.upper()}. Coverage may be limited. "
                    f"Use brightdata_search to find registry info via Google instead.",
                )
            )

        search_url = (
            f"https://opencorporates.com/companies/country/{country_code}"
            f"?q={quote(inp.supplier_name)}&type=companies"
            f"&utf8=%E2%9C%93"
        )

        try:
            content = await self._scrape_oc_search(search_url)
        except BrightDataError as exc:
            return self.failure(f"OpenCorporates scrape error: {exc}")
        except Exception as exc:
            return self.failure(f"OpenCorporates scrape error: {exc}")

        # Parse company links -- try markdown format first, fall back to HTML
        raw_matches = _OC_COMPANY_LINK_MD_RE.findall(content)
        if raw_matches:
            # MD regex: (name, jurisdiction, company_number)
            matches: list[OcMatch] = []
            for name, jurisdiction, company_number in raw_matches:
                matches.append(
                    OcMatch(
                        name=name.strip(),
                        company_number=company_number,
                        jurisdiction=jurisdiction.lower(),
                    )
                )
        else:
            # Fallback HTML regex: (jurisdiction, company_number, name)
            raw_matches = _OC_COMPANY_LINK_RE.findall(content)
            matches = []
            for jurisdiction, company_number, name in raw_matches:
                matches.append(
                    OcMatch(
                        name=name.strip(),
                        company_number=company_number,
                        jurisdiction=jurisdiction.lower(),
                    )
                )

        # Dedup by (jurisdiction, company_number) — same entity registered in
        # multiple states appears multiple times in OC search results
        seen: set[tuple[str, str]] = set()
        deduped: list[OcMatch] = []
        for m in matches:
            key = (m.jurisdiction, m.company_number)
            if key not in seen:
                seen.add(key)
                deduped.append(m)
        matches = deduped

        # Rank by name similarity to input query, then truncate
        query_norm = _normalize_company_name(inp.supplier_name)
        matches.sort(
            key=lambda m: fuzz.ratio(query_norm, _normalize_company_name(m.name)),
            reverse=True,
        )
        matches = matches[: config.max_candidates_per_source]

        # Track empty results per country to short-circuit future retries
        if not matches:
            self._empty_counts[country_code] = self._empty_counts.get(country_code, 0) + 1

        return self.success(
            OpenCorporatesLookupData(
                query=inp.supplier_name,
                country_code=country_code,
                matches=matches,
            )
        )
