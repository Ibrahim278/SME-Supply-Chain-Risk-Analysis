"""Tests for CpiLookupTool."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from srmf.interfaces import ReferenceDataProvider
from srmf.models import CpiData
from srmf.tools.cpi import CpiLookupTool
from srmf.tools.models import CpiLookupInput


CPI_FIXTURE = [
    {"iso3": "BGD", "country": "Bangladesh", "year": 2023, "score": 24, "rank": 149},
    {"iso3": "DNK", "country": "Denmark", "year": 2023, "score": 90, "rank": 1},
]


def _make_tool() -> CpiLookupTool:
    ref_data = AsyncMock(spec=ReferenceDataProvider)
    ref_data.cpi = AsyncMock(return_value=CpiData(CPI_FIXTURE))
    return CpiLookupTool(ref_data)


@pytest.mark.asyncio
async def test_cpi_lookup_found(show_output):
    tool = _make_tool()
    result = await tool.run(CpiLookupInput(country_iso2="BD"))

    if show_output:
        print(f"\n--- test_cpi_lookup_found ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, country={result.data.country}, "
                  f"score={result.data.cpi_score}, rank={result.data.rank}, "
                  f"year={result.data.year}")
            print(f"indicator_hints={result.data.indicator_hints}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is True
    assert result.data.cpi_score == 24
    assert result.data.rank == 149
    assert result.data.year == 2023
    assert result.data.country == "Bangladesh"
    assert result.data.indicator_hints == ["T5_CPI_INVERT", "T6_CPI"]


@pytest.mark.asyncio
async def test_cpi_lookup_not_found(show_output):
    tool = _make_tool()
    result = await tool.run(CpiLookupInput(country_iso2="XX"))

    if show_output:
        print(f"\n--- test_cpi_lookup_not_found ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, cpi_score={result.data.cpi_score}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is False
    assert result.data.cpi_score is None


@pytest.mark.asyncio
async def test_cpi_lookup_invalid_iso2(show_output):
    tool = _make_tool()
    result = await tool.run(CpiLookupInput(country_iso2="ZZZZ"))

    if show_output:
        print(f"\n--- test_cpi_lookup_invalid_iso2 ---")
        print(f"ok={result.ok}, error={result.error}")

    assert result.ok is False
    assert result.error is not None
    assert "Invalid" in result.error or "invalid" in result.error.lower()
