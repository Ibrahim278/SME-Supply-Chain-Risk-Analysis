"""Tests for OpenCorporatesLookupTool -- company registry search via BrightData MCP."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from srmf.tools.brightdata_mcp import BrightDataError
from srmf.tools.opencorporates import OpenCorporatesLookupTool
from srmf.tools.models import OpenCorporatesLookupInput

# ---------------------------------------------------------------------------
# Test fixtures (markdown format from BrightData scrape_as_markdown)
# ---------------------------------------------------------------------------

OC_SEARCH_RESULTS_MD = """\
# Search Results

* [Acme Industries Ltd](/companies/gb/12345678)
  United Kingdom
* [Acme Corp Ltd](/companies/gb/87654321)
  United Kingdom
* [Acme GmbH](/companies/de/HRB12345)
  Germany
"""

OC_SEARCH_RESULTS_FULL_URL_MD = """\
# Search Results

* [Acme Industries Ltd](https://opencorporates.com/companies/gb/12345678)
  United Kingdom
* [Acme Corp Ltd](https://opencorporates.com/companies/gb/87654321)
  United Kingdom
"""

# Real BrightData output includes markdown link titles
OC_SEARCH_RESULTS_WITH_TITLES_MD = """\
[Acme Industries Ltd](/companies/gb/12345678 "More Free And Open Company Data On Acme Industries Ltd")
[Acme Corp Ltd](/companies/gb/87654321 "More Free And Open Company Data On Acme Corp Ltd")
"""

OC_SEARCH_NO_RESULTS_MD = """\
# Search Results

Your search for "xyznonexistent123" returned no results.
"""

OC_MALFORMED_MD = """\
Some random content with no company links at all.
Just a [link to about](/about) page.
"""

# Legacy HTML fixture for fallback testing
OC_SEARCH_RESULTS_HTML = """\
<ul class="companies">
  <li>
    <a href="/companies/gb/12345678">Acme Industries Ltd</a>
    <span class="jurisdiction">United Kingdom</span>
  </li>
</ul>
"""


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_constructs_correct_url_with_lowered_country(mock_scrape, show_output):
    """OC lookup lowercases country code and URL-encodes supplier name."""
    mock_scrape.return_value = OC_SEARCH_RESULTS_MD

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client)
        inp = OpenCorporatesLookupInput(
            supplier_name="Acme Industries", country_code="GB"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_constructs_correct_url_with_lowered_country ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"country_code={result.data.country_code}, matches={len(result.data.matches)}")
        print(f"scrape called with url={mock_scrape.call_args[0][0]}")

    assert result.ok
    assert result.data is not None
    assert result.data.country_code == "gb"
    # Verify brightdata_scrape was called with correct URL
    call_url = mock_scrape.call_args[0][0]
    assert "/companies/country/gb" in call_url
    assert "Acme" in call_url


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_parses_markdown_company_matches(mock_scrape, show_output):
    """OC lookup extracts name, company_number, and jurisdiction from markdown."""
    mock_scrape.return_value = OC_SEARCH_RESULTS_MD

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client)
        inp = OpenCorporatesLookupInput(
            supplier_name="Acme Industries", country_code="gb"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_parses_markdown_company_matches ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches count={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  name={m.name}, company_number={m.company_number}, jurisdiction={m.jurisdiction}")

    assert result.ok
    assert result.data is not None
    matches = result.data.matches
    assert len(matches) >= 2  # At least the first two GB matches

    # Check first match fields
    first = matches[0]
    assert first.name == "Acme Industries Ltd"
    assert first.company_number == "12345678"
    assert first.jurisdiction == "gb"


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_parses_full_url_markdown(mock_scrape, show_output):
    """OC lookup handles markdown links with full https://opencorporates.com URLs."""
    mock_scrape.return_value = OC_SEARCH_RESULTS_FULL_URL_MD

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client)
        inp = OpenCorporatesLookupInput(
            supplier_name="Acme Industries", country_code="gb"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_parses_full_url_markdown ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches count={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  name={m.name}, company_number={m.company_number}")

    assert result.ok
    assert result.data is not None
    assert len(result.data.matches) == 2
    assert result.data.matches[0].name == "Acme Industries Ltd"
    assert result.data.matches[0].company_number == "12345678"


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_html_fallback(mock_scrape, show_output):
    """OC lookup falls back to HTML regex when markdown regex finds no matches."""
    mock_scrape.return_value = OC_SEARCH_RESULTS_HTML

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client)
        inp = OpenCorporatesLookupInput(
            supplier_name="Acme Industries", country_code="gb"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_html_fallback ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches count={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  name={m.name}, company_number={m.company_number}, jurisdiction={m.jurisdiction}")

    assert result.ok
    assert result.data is not None
    assert len(result.data.matches) == 1
    assert result.data.matches[0].name == "Acme Industries Ltd"
    assert result.data.matches[0].company_number == "12345678"


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_parses_markdown_with_link_titles(mock_scrape, show_output):
    """OC lookup handles markdown links that include title attributes (real BrightData output)."""
    mock_scrape.return_value = OC_SEARCH_RESULTS_WITH_TITLES_MD

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client)
        inp = OpenCorporatesLookupInput(
            supplier_name="Acme Industries", country_code="gb"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_parses_markdown_with_link_titles ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches count={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  name={m.name}, company_number={m.company_number}")

    assert result.ok
    assert result.data is not None
    assert len(result.data.matches) == 2
    assert result.data.matches[0].name == "Acme Industries Ltd"
    assert result.data.matches[0].company_number == "12345678"
    assert result.data.matches[1].name == "Acme Corp Ltd"


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_empty_results(mock_scrape, show_output):
    """OC lookup returns empty matches when no results found."""
    mock_scrape.return_value = OC_SEARCH_NO_RESULTS_MD

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client)
        inp = OpenCorporatesLookupInput(
            supplier_name="xyznonexistent123", country_code="gb"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_empty_results ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"query={result.data.query}, matches={result.data.matches}")

    assert result.ok
    assert result.data is not None
    assert result.data.matches == []
    assert result.data.query == "xyznonexistent123"


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_brightdata_error(mock_scrape, show_output):
    """OC lookup returns failure ToolResult when BrightData raises error."""
    mock_scrape.side_effect = BrightDataError("Circuit breaker open")

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client)
        inp = OpenCorporatesLookupInput(
            supplier_name="Acme", country_code="gb"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_brightdata_error ---")
        print(f"ok={result.ok}, error={result.error}, source_id={result.source_id}")

    assert not result.ok
    assert result.error is not None
    assert "Circuit breaker" in result.error
    assert result.source_id == "opencorporates"


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_respects_max_candidates(mock_scrape, show_output):
    """OC lookup limits results to max_candidates_per_source from config."""
    # Create markdown with many results
    many_results = "# Results\n"
    for i in range(10):
        many_results += f"* [Company {i}](/companies/gb/{i:08d})\n"
    mock_scrape.return_value = many_results

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client)
        inp = OpenCorporatesLookupInput(
            supplier_name="Company", country_code="gb"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_respects_max_candidates ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches count={len(result.data.matches)} (max=5)")
            for m in result.data.matches:
                print(f"  name={m.name}, company_number={m.company_number}")

    assert result.ok
    assert result.data is not None
    # Default max_candidates_per_source is 5
    assert len(result.data.matches) <= 5


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_handles_malformed_content(mock_scrape, show_output):
    """OC lookup handles unexpected content gracefully (no crash)."""
    mock_scrape.return_value = OC_MALFORMED_MD

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client)
        inp = OpenCorporatesLookupInput(
            supplier_name="Acme", country_code="gb"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_handles_malformed_content ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches={result.data.matches}")

    # Should succeed but with no matches (no crash)
    assert result.ok
    assert result.data is not None
    assert result.data.matches == []


# ---------------------------------------------------------------------------
# Country lock tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_constructor_country_overrides_input(mock_scrape, show_output):
    """Constructor country_code should override the input's country_code."""
    mock_scrape.return_value = OC_SEARCH_RESULTS_MD

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client, country_code="AU")
        inp = OpenCorporatesLookupInput(
            supplier_name="Acme Industries", country_code="GB"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_constructor_country_overrides_input ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"country_code={result.data.country_code}")
        print(f"scrape url={mock_scrape.call_args[0][0]}")

    assert result.ok
    assert result.data is not None
    # Constructor set AU, input said GB -- AU should win
    assert result.data.country_code == "au"
    call_url = mock_scrape.call_args[0][0]
    assert "/companies/country/au" in call_url
    assert "/companies/country/gb" not in call_url


@pytest.mark.asyncio
@patch("srmf.tools.opencorporates.brightdata_scrape", new_callable=AsyncMock)
async def test_oc_empty_constructor_country_uses_input(mock_scrape, show_output):
    """Empty constructor country_code should fall back to input's country_code."""
    mock_scrape.return_value = OC_SEARCH_RESULTS_MD

    async with httpx.AsyncClient() as client:
        tool = OpenCorporatesLookupTool(client, country_code="")
        inp = OpenCorporatesLookupInput(
            supplier_name="Acme Industries", country_code="DE"
        )
        result = await tool.run(inp)

    if show_output:
        print("\n--- test_oc_empty_constructor_country_uses_input ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"country_code={result.data.country_code}")
        print(f"scrape url={mock_scrape.call_args[0][0]}")

    assert result.ok
    assert result.data is not None
    # Constructor empty, input said DE -- DE should be used
    assert result.data.country_code == "de"
    call_url = mock_scrape.call_args[0][0]
    assert "/companies/country/de" in call_url
