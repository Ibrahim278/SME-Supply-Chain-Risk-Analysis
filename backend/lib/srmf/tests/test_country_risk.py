"""Tests for CountryIndicesTool."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from srmf.interfaces import ReferenceDataProvider
from srmf.models import EpiIndex, ItucIndex, GsiIndex, TipIndex
from srmf.tools.country_indices import CountryIndicesTool
from srmf.tools.models import CountryIndicesInput


EPI_FIXTURE = {"year": 2024, "scores": {"BD": 28.4, "DK": 77.9}}
ITUC_FIXTURE = {"year": 2025, "ratings": {"BD": 5, "MM": "5+", "DK": 1}}
GSI_FIXTURE = {
    "year": 2023,
    "countries": {
        "BD": {
            "country_name": "Bangladesh",
            "prevalence_per_1000": 7.0563,
            "vulnerability_total": 58.09,
            "govt_response_total": 48.72,
        },
        "DK": {
            "country_name": "Denmark",
            "prevalence_per_1000": 1.1,
            "vulnerability_total": 10.0,
            "govt_response_total": 80.0,
        },
    },
}
TIP_FIXTURE = {"year": 2024, "tiers": {"BD": "Tier 2 Watch List", "DK": "Tier 1"}}


def _make_tool() -> CountryIndicesTool:
    ref_data = AsyncMock(spec=ReferenceDataProvider)
    ref_data.epi = AsyncMock(return_value=EpiIndex(EPI_FIXTURE))
    ref_data.ituc = AsyncMock(return_value=ItucIndex(ITUC_FIXTURE))
    ref_data.gsi = AsyncMock(return_value=GsiIndex(GSI_FIXTURE))
    ref_data.tip = AsyncMock(return_value=TipIndex(TIP_FIXTURE))
    return CountryIndicesTool(ref_data)


@pytest.mark.asyncio
async def test_country_indices_found(show_output):
    tool = _make_tool()
    result = await tool.run(CountryIndicesInput(country_iso2="BD"))

    if show_output:
        print(f"\n--- test_country_indices_found ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"epi={d.epi.value if d.epi else None} (year={d.epi.year if d.epi else None})")
            print(f"ituc={d.ituc.value if d.ituc else None} (year={d.ituc.year if d.ituc else None})")
            print(f"gsi={d.gsi.value if d.gsi else None}, gsi_govt_response={d.gsi_govt_response}")
            print(f"tip={d.tip.value if d.tip else None} (year={d.tip.year if d.tip else None})")
            print(f"indicator_hints={d.indicator_hints}")

    assert result.ok is True
    d = result.data
    assert d is not None
    assert d.epi is not None
    assert d.epi.value == 28.4
    assert d.epi.year == 2024
    assert d.ituc is not None
    assert d.ituc.value == 5
    assert d.ituc.year == 2025
    assert d.gsi is not None
    assert d.gsi.value == 7.0563
    assert d.tip is not None
    assert d.tip.value == "Tier 2 Watch List"
    assert d.tip.year == 2024
    assert d.gsi_govt_response == pytest.approx(48.72)
    assert "T4_LOW_EPI" in d.indicator_hints


@pytest.mark.asyncio
async def test_country_indices_no_data(show_output):
    """A valid ISO-2 code not present in any index returns empty, not failure."""
    tool = _make_tool()
    result = await tool.run(CountryIndicesInput(country_iso2="JP"))

    if show_output:
        print(f"\n--- test_country_indices_no_data ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"epi={d.epi}, ituc={d.ituc}, gsi={d.gsi}, tip={d.tip}")

    assert result.ok is True
    d = result.data
    assert d is not None
    assert d.epi is None
    assert d.ituc is None
    assert d.gsi is None
    assert d.tip is None
    assert d.gsi_govt_response is None


@pytest.mark.asyncio
async def test_country_indices_invalid_code():
    """An invalid ISO-2 code returns failure."""
    tool = _make_tool()
    result = await tool.run(CountryIndicesInput(country_iso2="XX"))
    assert result.ok is False
    assert "Invalid ISO-2" in result.error


@pytest.mark.asyncio
async def test_country_indices_ituc_5plus(show_output):
    """ITUC '5+' should be stored as value='5+' (the raw label)."""
    tool = _make_tool()
    result = await tool.run(CountryIndicesInput(country_iso2="MM"))

    if show_output:
        print(f"\n--- test_country_indices_ituc_5plus ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data and result.data.ituc:
            print(f"ituc.value={result.data.ituc.value}, ituc.year={result.data.ituc.year}")

    assert result.ok is True
    d = result.data
    assert d is not None
    assert d.ituc is not None
    assert d.ituc.value == "5+"
    assert d.ituc.year == 2025


@pytest.mark.asyncio
async def test_country_indices_gsi_govt_response(show_output):
    tool = _make_tool()
    result = await tool.run(CountryIndicesInput(country_iso2="DK"))

    if show_output:
        print(f"\n--- test_country_indices_gsi_govt_response ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"gsi={d.gsi.value if d.gsi else None}, gsi_govt_response={d.gsi_govt_response}")
            print(f"epi={d.epi.value if d.epi else None}, tip={d.tip.value if d.tip else None}")

    assert result.ok is True
    d = result.data
    assert d.gsi_govt_response == pytest.approx(80.0)
