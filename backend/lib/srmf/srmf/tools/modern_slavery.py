from __future__ import annotations

import re
from urllib.parse import quote

from srmf.interfaces import ReferenceDataProvider
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.brightdata_mcp import BrightDataError, brightdata_scrape
from srmf.tools.pdf import PDF_URL_RE
from srmf.tools.models import (
    CheckModernSlaveryData,
    CheckModernSlaveryInput,
    ModernSlaveryHit,
)

_UK_QUALITY_COLS = [
    "StatementIncludesPolicies",
    "StatementIncludesRisksAssessment",
    "StatementIncludesDueDiligence",
    "StatementIncludesTraining",
    "ILOIndicatorsInStatement",
]


def _fuzzy_match_content(name: str, content: str, threshold: int = 80) -> tuple[str | None, int]:
    """Fuzzy-match *name* against non-trivial lines in scraped content.

    Returns (best_matching_line, score) or (None, 0) if no line meets the threshold.
    """
    from thefuzz import fuzz

    best_line: str | None = None
    best_score = 0
    name_lower = name.lower()
    for raw_line in content.splitlines():
        line = raw_line.strip()
        # Strip markdown heading markers so "## BHP Group" becomes "BHP Group"
        clean = re.sub(r"^#{1,6}\s+", "", line)
        # Strip markdown link syntax: [text](url) -> text
        clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
        # Skip short/noisy lines (URLs, table rows, horizontal rules)
        if len(clean) < 4 or clean.startswith(("http", "|", "---")):
            continue
        score = fuzz.token_set_ratio(name_lower, clean.lower())
        if score > best_score:
            best_score = score
            best_line = clean
    if best_score >= threshold:
        return best_line, best_score
    return None, 0


_REGISTRY_LABELS = {
    "GB": "UK Modern Slavery Registry",
    "AU": "Australian Modern Slavery Register",
    "CA": "Canadian Modern Slavery Reports",
}


class CheckModernSlaveryTool(ToolBase[CheckModernSlaveryInput, CheckModernSlaveryData]):
    input_model = CheckModernSlaveryInput
    source_id = "modern_slavery"
    name = "check_modern_slavery"

    def __init__(self, ref_data: ReferenceDataProvider, country_code: str = "") -> None:
        self._ref_data = ref_data
        self._country_code = country_code.upper()
        label = _REGISTRY_LABELS.get(self._country_code, "modern slavery registry")
        self.description = f"Check the {label} for a company."

    async def run(self, inp: CheckModernSlaveryInput) -> ToolResult[CheckModernSlaveryData]:
        try:
            country = self._country_code or inp.country.upper()

            # Determine which registry to check
            if country == "GB":
                hit = await self._check_uk(inp.name)
                data = CheckModernSlaveryData(
                    uk=hit,
                    any_statement_found=hit.found,
                    indicator_hints=["T7_MSA_MISSING", "T7_MSA_QUALITY"],
                )
            elif country == "AU":
                hit = await self._check_au(inp.name)
                data = CheckModernSlaveryData(
                    au=hit,
                    any_statement_found=hit.found,
                    indicator_hints=["T7_MSA_MISSING", "T7_MSA_QUALITY"],
                )
            elif country == "CA":
                hit = await self._check_ca(inp.name)
                data = CheckModernSlaveryData(
                    ca=hit,
                    any_statement_found=hit.found,
                    indicator_hints=["T7_MSA_MISSING", "T7_MSA_QUALITY"],
                )
            else:
                return self.success(
                    CheckModernSlaveryData(
                        any_statement_found=False,
                        match_status="not_applicable",
                    )
                )

            if not data.any_statement_found:
                data.suggested_followup = (
                    f"Search web for modern slavery statements by {inp.name}"
                )

            return self.success(data)
        except Exception as e:
            return self.failure(str(e))

    async def _check_uk(self, name: str) -> ModernSlaveryHit:
        from thefuzz import fuzz

        uk_data = await self._ref_data.modern_slavery_statements()

        best_match: dict | None = None
        best_score = 0
        best_year = 0

        for record in uk_data.all_records:
            org_name = record.get("OrganisationName", "")
            if not org_name:
                continue
            score = fuzz.token_sort_ratio(name.lower(), org_name.lower())
            if score >= 80:
                try:
                    year = int(record.get("StatementYear", 0))
                except (ValueError, TypeError):
                    year = 0
                # Keep most recent match, break ties by score
                if year > best_year or (year == best_year and score > best_score):
                    best_match = record
                    best_score = score
                    best_year = year

        if best_match is None:
            return ModernSlaveryHit(found=False, registry="uk")

        quality = {
            col: best_match.get(col, "") == "Yes" for col in _UK_QUALITY_COLS
        }
        match_status = "confirmed" if best_score >= 90 else "needs_review"
        url = best_match.get("StatementURL") or best_match.get("PDFURL") or None

        return ModernSlaveryHit(
            found=True,
            matched_name=best_match.get("OrganisationName"),
            match_score=best_score,
            statement_url=url,
            year=best_year,
            quality_indicators=quality,
            match_status=match_status,
            registry="uk",
        )

    async def _check_au(self, name: str) -> ModernSlaveryHit:
        search_url = (
            f"https://modernslaveryregister.gov.au/statements/?q={quote(name)}"
        )
        try:
            content = await brightdata_scrape(search_url)
        except BrightDataError as e:
            return ModernSlaveryHit(found=False, registry="au", error=str(e))

        # Step 1: Find matching statement on search results page (fuzzy)
        matched_name, score = _fuzzy_match_content(name, content)
        if matched_name is None:
            return ModernSlaveryHit(found=False, registry="au")

        # Extract detail page URL from search results
        match_status = "confirmed" if score >= 90 else "needs_review"

        stmt_urls = re.findall(
            r"https?://modernslaveryregister\.gov\.au/statements/\d+/?",
            content,
        )
        if not stmt_urls:
            # Name matched but no detail link found -- return partial result
            return ModernSlaveryHit(
                found=True,
                matched_name=matched_name,
                match_score=score,
                registry="au",
                match_status=match_status,
            )

        # Step 2: Follow to detail page for full fields
        detail_url = stmt_urls[0]
        try:
            detail = await brightdata_scrape(detail_url)
        except BrightDataError:
            # Search matched but detail scrape failed -- return what we have
            return ModernSlaveryHit(
                found=True,
                matched_name=matched_name,
                match_score=score,
                statement_url=detail_url,
                registry="au",
                match_status=match_status,
            )

        # Extract fields from detail page (BrightData returns markdown)
        # Look for PDF link
        pdf_urls = PDF_URL_RE.findall(detail)
        pdf_url = pdf_urls[0] if pdf_urls else None

        # Extract revenue band (look for patterns like "Over $100 million")
        revenue_match = re.search(
            r"(?:revenue|turnover)[:\s]*([^\n]+)",
            detail,
            re.IGNORECASE,
        )
        revenue = revenue_match.group(1).strip() if revenue_match else None

        # Extract sectors
        sector_match = re.search(
            r"(?:sector|industry)[:\s]*([^\n]+)",
            detail,
            re.IGNORECASE,
        )
        sectors = sector_match.group(1).strip() if sector_match else None

        return ModernSlaveryHit(
            found=True,
            matched_name=matched_name,
            match_score=score,
            statement_url=pdf_url or detail_url,
            registry="au",
            match_status=match_status,
            quality_indicators={
                "has_pdf": pdf_url is not None,
                "revenue_band": revenue is not None,
                "sectors_listed": sectors is not None,
            },
        )

    async def _check_ca(self, name: str) -> ModernSlaveryHit:
        _CA_BASE = "https://www.publicsafety.gc.ca/cnt/rsrcs/lbrr/ctlg/"
        search_url = f"{_CA_BASE}rslts-en.aspx?l=7&qs={quote(name)}"
        try:
            content = await brightdata_scrape(search_url)
        except BrightDataError as e:
            return ModernSlaveryHit(found=False, registry="ca", error=str(e))

        # Step 1: Find matching report on listing page (fuzzy)
        matched_name, score = _fuzzy_match_content(name, content)
        if matched_name is None:
            return ModernSlaveryHit(found=False, registry="ca")

        match_status = "confirmed" if score >= 90 else "needs_review"

        # Extract year from the matched title (e.g. "Nike Canada Corp.: Annual S-211 Report (2025)")
        year_match = re.search(r"\((\d{4})\)", matched_name)
        year = int(year_match.group(1)) if year_match else None

        # Extract detail page links (dtls-en.aspx?d=PS&i=...)
        detail_paths = re.findall(r'dtls-en\.aspx\?d=PS&(?:amp;)?i=\d+', content)
        if not detail_paths:
            return ModernSlaveryHit(
                found=True,
                matched_name=matched_name,
                match_score=score,
                year=year,
                registry="ca",
                match_status=match_status,
            )

        # Step 2: Follow the first (most recent) detail page to get the PDF
        detail_url = _CA_BASE + detail_paths[0].replace("&amp;", "&")
        try:
            detail = await brightdata_scrape(detail_url)
        except BrightDataError:
            return ModernSlaveryHit(
                found=True,
                matched_name=matched_name,
                match_score=score,
                statement_url=detail_url,
                year=year,
                registry="ca",
                match_status=match_status,
            )

        # Extract PDF link from detail page
        pdf_urls = PDF_URL_RE.findall(detail)
        pdf_url = pdf_urls[0] if pdf_urls else None

        return ModernSlaveryHit(
            found=True,
            matched_name=matched_name,
            match_score=score,
            statement_url=pdf_url or detail_url,
            year=year,
            registry="ca",
            match_status=match_status,
        )
