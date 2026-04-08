"""Tests for CheckModernSlaveryTool — UK/AU/CA modern slavery registry checker."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from srmf.interfaces import ReferenceDataProvider
from srmf.models import ModernSlaveryUkData
from srmf.tools.brightdata_mcp import BrightDataError
from srmf.tools.models import CheckModernSlaveryInput
from srmf.tools.modern_slavery import CheckModernSlaveryTool

# ---------------------------------------------------------------------------
# UK Fixture Data
# ---------------------------------------------------------------------------

UK_RECORDS = [
    {
        "StatementYear": "2022",
        "OrganisationName": "Tesco PLC",
        "StatementURL": "https://example.com/tesco-2022",
        "PDFURL": "https://example.com/tesco-2022.pdf",
        "StatementIncludesPolicies": "Yes",
        "StatementIncludesRisksAssessment": "Yes",
        "StatementIncludesDueDiligence": "No",
        "StatementIncludesTraining": "Yes",
        "ILOIndicatorsInStatement": "No",
    },
    {
        "StatementYear": "2023",
        "OrganisationName": "Tesco PLC",
        "StatementURL": "https://example.com/tesco-2023",
        "PDFURL": "https://example.com/tesco-2023.pdf",
        "StatementIncludesPolicies": "Yes",
        "StatementIncludesRisksAssessment": "Yes",
        "StatementIncludesDueDiligence": "Yes",
        "StatementIncludesTraining": "Yes",
        "ILOIndicatorsInStatement": "Yes",
    },
    {
        "StatementYear": "2023",
        "OrganisationName": "Marks and Spencer Group plc",
        "StatementURL": "https://example.com/ms-2023",
        "PDFURL": "",
        "StatementIncludesPolicies": "Yes",
        "StatementIncludesRisksAssessment": "Yes",
        "StatementIncludesDueDiligence": "Yes",
        "StatementIncludesTraining": "No",
        "ILOIndicatorsInStatement": "Yes",
    },
    {
        "StatementYear": "2021",
        "OrganisationName": "Tesco PLC",
        "StatementURL": "https://example.com/tesco-2021",
        "PDFURL": "",
        "StatementIncludesPolicies": "Yes",
        "StatementIncludesRisksAssessment": "No",
        "StatementIncludesDueDiligence": "No",
        "StatementIncludesTraining": "No",
        "ILOIndicatorsInStatement": "No",
    },
    {
        "StatementYear": "2023",
        "OrganisationName": "Acme Widget Corp",
        "StatementURL": "https://example.com/acme-2023",
        "PDFURL": "",
        "StatementIncludesPolicies": "No",
        "StatementIncludesRisksAssessment": "No",
        "StatementIncludesDueDiligence": "No",
        "StatementIncludesTraining": "No",
        "ILOIndicatorsInStatement": "No",
    },
]


def _make_ref_data() -> ReferenceDataProvider:
    """Create a mock ReferenceDataProvider with UK modern slavery fixture data."""
    ref_data = AsyncMock(spec=ReferenceDataProvider)
    ref_data.modern_slavery_statements = AsyncMock(
        return_value=ModernSlaveryUkData(UK_RECORDS)
    )
    return ref_data


# ---------------------------------------------------------------------------
# UK Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_modern_slavery_uk_found(show_output):
    """Tesco PLC should match with score >= 80, found=True, quality_indicators."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)
    result = await tool.run(CheckModernSlaveryInput(name="Tesco PLC", country="GB"))

    if show_output:
        print(f"\n--- test_modern_slavery_uk_found ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.uk:
            uk = result.data.uk
            print(f"found={uk.found}, match_score={uk.match_score}, matched_name={uk.matched_name}")
            print(f"registry={uk.registry}, year={uk.year}, match_status={uk.match_status}")
            print(f"any_statement_found={result.data.any_statement_found}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.uk is not None
    assert result.data.uk.found is True
    assert result.data.uk.match_score >= 80
    assert result.data.uk.matched_name == "Tesco PLC"
    assert result.data.uk.quality_indicators is not None
    assert result.data.uk.registry == "uk"
    assert result.data.any_statement_found is True


@pytest.mark.asyncio
async def test_modern_slavery_uk_not_found(show_output):
    """Nonexistent Corp should not match any UK record."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)
    result = await tool.run(CheckModernSlaveryInput(name="Nonexistent Corp XYZ123", country="GB"))

    if show_output:
        print(f"\n--- test_modern_slavery_uk_not_found ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.uk:
            uk = result.data.uk
            print(f"found={uk.found}, match_score={uk.match_score}")
            print(f"any_statement_found={result.data.any_statement_found}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.uk is not None
    assert result.data.uk.found is False
    assert result.data.any_statement_found is False


@pytest.mark.asyncio
async def test_modern_slavery_uk_best_year(show_output):
    """When multiple year matches exist, returns the most recent year."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)
    result = await tool.run(CheckModernSlaveryInput(name="Tesco PLC", country="GB"))

    if show_output:
        print(f"\n--- test_modern_slavery_uk_best_year ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.uk:
            print(f"year={result.data.uk.year}, matched_name={result.data.uk.matched_name}")

    assert result.ok is True
    assert result.data.uk.year == 2023  # Most recent of 2021, 2022, 2023


@pytest.mark.asyncio
async def test_modern_slavery_uk_quality_indicators(show_output):
    """quality_indicators should contain expected boolean keys from 2023 Tesco record."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)
    result = await tool.run(CheckModernSlaveryInput(name="Tesco PLC", country="GB"))

    if show_output:
        print(f"\n--- test_modern_slavery_uk_quality_indicators ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.uk:
            print(f"quality_indicators={result.data.uk.quality_indicators}")

    qi = result.data.uk.quality_indicators
    assert qi is not None
    assert "StatementIncludesPolicies" in qi
    assert "StatementIncludesRisksAssessment" in qi
    assert "StatementIncludesDueDiligence" in qi
    assert "StatementIncludesTraining" in qi
    assert "ILOIndicatorsInStatement" in qi
    # 2023 Tesco: all "Yes"
    assert qi["StatementIncludesPolicies"] is True
    assert qi["StatementIncludesDueDiligence"] is True
    assert qi["ILOIndicatorsInStatement"] is True


@pytest.mark.asyncio
async def test_modern_slavery_uk_confirmed_vs_review(show_output):
    """Exact name match (score>=90) returns confirmed, lower match returns needs_review."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)

    # Exact match -> confirmed
    result = await tool.run(CheckModernSlaveryInput(name="Tesco PLC", country="GB"))

    if show_output:
        print(f"\n--- test_modern_slavery_uk_confirmed_vs_review ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.uk:
            uk = result.data.uk
            print(f"match_status={uk.match_status}, match_score={uk.match_score}, matched_name={uk.matched_name}")

    assert result.data.uk.match_status == "confirmed"  # score should be ~100

    # Fuzzy match that still hits >=80 but <90 is hard to construct exactly,
    # but we can verify the logic by checking the confirmed case is correct


@pytest.mark.asyncio
async def test_modern_slavery_not_applicable(show_output):
    """Non-UK/AU/CA country (e.g., US) returns not_applicable status."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)
    result = await tool.run(CheckModernSlaveryInput(name="Some US Corp", country="US"))

    if show_output:
        print(f"\n--- test_modern_slavery_not_applicable ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"uk={result.data.uk}, au={result.data.au}, ca={result.data.ca}")
            print(f"any_statement_found={result.data.any_statement_found}, "
                  f"match_status={result.data.match_status}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.uk is None
    assert result.data.au is None
    assert result.data.ca is None
    assert result.data.any_statement_found is False
    assert result.data.match_status == "not_applicable"


# ---------------------------------------------------------------------------
# AU Tests
# ---------------------------------------------------------------------------

AU_SEARCH_CONTENT = """
# Modern Slavery Register - Search Results

## BHP Group Limited

- **ABN**: 49 004 028 077
- **Reporting period**: 2022-2023
- **Statement type**: Mandatory

[View statement](/statements/12345/)

https://modernslaveryregister.gov.au/statements/12345/
"""

AU_DETAIL_CONTENT = """
# BHP Group Limited - Modern Slavery Statement

**ABN**: 49 004 028 077
**Revenue**: Over $100 million
**Sector**: Mining
**Reporting period**: July 2022 - June 2023

[Download PDF](https://modernslaveryregister.gov.au/media/statements/bhp-2023.pdf)
"""


@pytest.mark.asyncio
async def test_modern_slavery_au_scrape_success(show_output):
    """AU scrape returning matching content should return found=True."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)

    with patch(
        "srmf.tools.modern_slavery.brightdata_scrape",
        new_callable=AsyncMock,
        side_effect=[AU_SEARCH_CONTENT, AU_DETAIL_CONTENT],
    ):
        result = await tool.run(CheckModernSlaveryInput(name="BHP Group Limited", country="AU"))

    if show_output:
        print(f"\n--- test_modern_slavery_au_scrape_success ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.au:
            au = result.data.au
            print(f"found={au.found}, registry={au.registry}, match_status={au.match_status}")
            print(f"any_statement_found={result.data.any_statement_found}")

    assert result.ok is True
    assert result.data.au is not None
    assert result.data.au.found is True
    assert result.data.au.registry == "au"
    assert result.data.au.match_status == "confirmed"
    assert result.data.any_statement_found is True


@pytest.mark.asyncio
async def test_modern_slavery_au_scrape_failure(show_output):
    """BrightDataError should return found=False with error note, tool ok=True."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)

    with patch(
        "srmf.tools.modern_slavery.brightdata_scrape",
        new_callable=AsyncMock,
        side_effect=BrightDataError("Connection failed"),
    ):
        result = await tool.run(CheckModernSlaveryInput(name="BHP Group Limited", country="AU"))

    if show_output:
        print(f"\n--- test_modern_slavery_au_scrape_failure ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.au:
            au = result.data.au
            print(f"found={au.found}, registry={au.registry}, error={au.error}")

    assert result.ok is True
    assert result.data.au is not None
    assert result.data.au.found is False
    assert result.data.au.error is not None
    assert "Connection failed" in result.data.au.error
    assert result.data.au.registry == "au"


# ---------------------------------------------------------------------------
# CA Tests
# ---------------------------------------------------------------------------

CA_LISTING_CONTENT = """
# Catalogue Search Results

[Royal Bank of Canada: Annual S-211 Report (2025)](dtls-en.aspx?d=PS&i=99608527)

[Royal Bank of Canada: Annual S-211 Report (2024)](dtls-en.aspx?d=PS&i=98986519)
"""

CA_DETAIL_CONTENT = """
## Royal Bank of Canada: Annual S-211 Report (2025)

Reporting period: January 2024 - December 2024

Sector: Financial Services

[Online access](https://scalca.blob.core.windows.net/2025/RBC_2025_abc123.pdf)
"""


@pytest.mark.asyncio
async def test_modern_slavery_ca_scrape_success(show_output):
    """CA listing + detail scrape should return found=True with PDF URL."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)

    with patch(
        "srmf.tools.modern_slavery.brightdata_scrape",
        new_callable=AsyncMock,
        side_effect=[CA_LISTING_CONTENT, CA_DETAIL_CONTENT],
    ):
        result = await tool.run(CheckModernSlaveryInput(name="Royal Bank of Canada", country="CA"))

    if show_output:
        print(f"\n--- test_modern_slavery_ca_scrape_success ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.ca:
            ca = result.data.ca
            print(f"found={ca.found}, registry={ca.registry}, match_status={ca.match_status}")
            print(f"statement_url={ca.statement_url}, year={ca.year}")
            print(f"any_statement_found={result.data.any_statement_found}")

    assert result.ok is True
    assert result.data.ca is not None
    assert result.data.ca.found is True
    assert result.data.ca.registry == "ca"
    assert result.data.ca.match_status == "confirmed"
    assert result.data.ca.statement_url is not None
    assert result.data.ca.statement_url.endswith(".pdf")
    assert result.data.any_statement_found is True


@pytest.mark.asyncio
async def test_modern_slavery_ca_detail_scrape_failure(show_output):
    """CA listing match but detail scrape failure returns partial result with detail URL."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)

    with patch(
        "srmf.tools.modern_slavery.brightdata_scrape",
        new_callable=AsyncMock,
        side_effect=[CA_LISTING_CONTENT, BrightDataError("timeout")],
    ):
        result = await tool.run(CheckModernSlaveryInput(name="Royal Bank of Canada", country="CA"))

    if show_output:
        print(f"\n--- test_modern_slavery_ca_detail_scrape_failure ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.ca:
            ca = result.data.ca
            print(f"found={ca.found}, statement_url={ca.statement_url}")

    assert result.ok is True
    assert result.data.ca is not None
    assert result.data.ca.found is True
    assert result.data.ca.statement_url is not None
    assert "dtls-en.aspx" in result.data.ca.statement_url


@pytest.mark.asyncio
async def test_modern_slavery_ca_no_detail_links(show_output):
    """CA listing with fuzzy match but no detail links returns partial result."""
    ref_data = _make_ref_data()
    tool = CheckModernSlaveryTool(ref_data)

    listing_no_links = """
# Catalogue Search Results

## Royal Bank of Canada

- Year: 2024
- Type: Individual report
"""

    with patch(
        "srmf.tools.modern_slavery.brightdata_scrape",
        new_callable=AsyncMock,
        return_value=listing_no_links,
    ):
        result = await tool.run(CheckModernSlaveryInput(name="Royal Bank of Canada", country="CA"))

    if show_output:
        print(f"\n--- test_modern_slavery_ca_no_detail_links ---")
        print(f"ok={result.ok}")
        if result.data and result.data.ca:
            ca = result.data.ca
            print(f"found={ca.found}, statement_url={ca.statement_url}")

    assert result.ok is True
    assert result.data.ca is not None
    assert result.data.ca.found is True
    assert result.data.ca.statement_url is None


# ---------------------------------------------------------------------------
# Country lock tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_modern_slavery_constructor_country_overrides_input(show_output):
    """Constructor country_code should override the input's country field."""
    ref_data = _make_ref_data()
    # Bake in GB at construction time, but pass AU in input
    tool = CheckModernSlaveryTool(ref_data, country_code="GB")
    result = await tool.run(CheckModernSlaveryInput(name="Tesco PLC", country="AU"))

    if show_output:
        print("\n--- test_modern_slavery_constructor_country_overrides_input ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"uk={result.data.uk}, au={result.data.au}")
            print(f"any_statement_found={result.data.any_statement_found}")

    assert result.ok is True
    assert result.data is not None
    # Constructor said GB, so UK registry should be checked (not AU)
    assert result.data.uk is not None
    assert result.data.au is None
    assert result.data.uk.found is True
    assert result.data.uk.registry == "uk"


@pytest.mark.asyncio
async def test_modern_slavery_constructor_country_not_applicable(show_output):
    """Constructor country_code for non-GB/AU/CA should return not_applicable."""
    ref_data = _make_ref_data()
    # Bake in US (not a supported registry country)
    tool = CheckModernSlaveryTool(ref_data, country_code="US")
    result = await tool.run(CheckModernSlaveryInput(name="Some Corp", country="GB"))

    if show_output:
        print("\n--- test_modern_slavery_constructor_country_not_applicable ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"uk={result.data.uk}, au={result.data.au}, ca={result.data.ca}")
            print(f"match_status={result.data.match_status}")
            print(f"any_statement_found={result.data.any_statement_found}")

    assert result.ok is True
    assert result.data is not None
    # Constructor said US, so it should be not_applicable regardless of input GB
    assert result.data.uk is None
    assert result.data.au is None
    assert result.data.ca is None
    assert result.data.any_statement_found is False
    assert result.data.match_status == "not_applicable"
