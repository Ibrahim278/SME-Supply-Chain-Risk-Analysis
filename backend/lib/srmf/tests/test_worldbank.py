"""Tests for WorldbankEsgTool."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from srmf.interfaces import ReferenceDataProvider
from srmf.models import WgiIndex, ChildLaborIndex
from srmf.tools.country_indices import WorldbankEsgTool
from srmf.tools.models import WorldbankEsgInput


WGI_FIXTURE = {
    "BD": {
        "latest_year": 2023,
        "wgi_avg": -0.816259,
        "indicators": {
            "control_of_corruption": {"2022": -1.1, "2023": -1.05},
            "government_effectiveness": {"2022": -0.8, "2023": -0.75},
            "political_stability": {"2022": -1.0, "2023": -0.95},
            "rule_of_law": {"2022": -0.7, "2023": -0.65},
            "regulatory_quality": {"2022": -0.9, "2023": -0.85},
            "voice_and_accountability": {"2022": -0.6, "2023": -0.55},
        },
    },
    "PA": {
        "latest_year": 2023,
        "wgi_avg": -0.1,
        "indicators": {
            "control_of_corruption": {"2023": -0.5},
            "government_effectiveness": {"2023": 0.1},
            "political_stability": {},
            "rule_of_law": {"2023": -0.2},
            "regulatory_quality": {},
            "voice_and_accountability": {"2023": 0.3},
        },
    },
}

CL_FIXTURE = {
    "BD": {"latest_year": 2013, "rate": 5.002084, "all_years": {"2003": 17.5, "2013": 5.002084}},
}


def _make_tool() -> WorldbankEsgTool:
    ref_data = AsyncMock(spec=ReferenceDataProvider)
    ref_data.wgi = AsyncMock(return_value=WgiIndex(WGI_FIXTURE))
    ref_data.child_labor = AsyncMock(return_value=ChildLaborIndex(CL_FIXTURE))
    return WorldbankEsgTool(ref_data)


@pytest.mark.asyncio
async def test_worldbank_esg_found(show_output):
    tool = _make_tool()
    result = await tool.run(WorldbankEsgInput(country_iso2="BD"))

    if show_output:
        print(f"\n--- test_worldbank_esg_found ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"wgi_avg={d.wgi_avg}, wgi_year={d.wgi_year}, wgi_indicator_count={d.wgi_indicator_count}")
            print(f"wgi_indicators={d.wgi_indicators}")
            print(f"child_labor_rate={d.child_labor_rate}, child_labor_year={d.child_labor_year}")
            print(f"indicator_hints={d.indicator_hints}")

    assert result.ok is True
    d = result.data
    assert d is not None
    assert d.wgi_avg == pytest.approx(-0.816259)
    assert len(d.wgi_indicators) == 6
    assert d.wgi_indicators["control_of_corruption"] == pytest.approx(-1.05)
    assert d.child_labor_rate == pytest.approx(5.002084)
    assert d.wgi_indicator_count == 6
    assert d.wgi_year == 2023
    assert d.child_labor_year == 2013
    assert "T5_WGI_LOW" in d.indicator_hints
    assert "T6_CHILD_LABOR" in d.indicator_hints


@pytest.mark.asyncio
async def test_worldbank_esg_no_data(show_output):
    """A valid ISO-2 code with no data returns empty, not failure."""
    tool = _make_tool()
    result = await tool.run(WorldbankEsgInput(country_iso2="JP"))

    if show_output:
        print(f"\n--- test_worldbank_esg_no_data ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"wgi_avg={d.wgi_avg}, wgi_indicators={d.wgi_indicators}, "
                  f"child_labor_rate={d.child_labor_rate}")

    assert result.ok is True
    d = result.data
    assert d is not None
    assert d.wgi_avg is None
    assert d.wgi_indicators == {}
    assert d.child_labor_rate is None
    assert d.wgi_indicator_count is None


@pytest.mark.asyncio
async def test_worldbank_esg_invalid_code():
    """An invalid ISO-2 code returns failure."""
    tool = _make_tool()
    result = await tool.run(WorldbankEsgInput(country_iso2="XX"))
    assert result.ok is False
    assert "Invalid ISO-2" in result.error


@pytest.mark.asyncio
async def test_worldbank_esg_partial_wgi(show_output):
    """Country with only 4 of 6 WGI indicators having data for latest year."""
    tool = _make_tool()
    result = await tool.run(WorldbankEsgInput(country_iso2="PA"))

    if show_output:
        print(f"\n--- test_worldbank_esg_partial_wgi ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"wgi_avg={d.wgi_avg}, wgi_year={d.wgi_year}, wgi_indicator_count={d.wgi_indicator_count}")
            print(f"wgi_indicators={d.wgi_indicators}")
            print(f"child_labor_rate={d.child_labor_rate}")

    assert result.ok is True
    d = result.data
    assert d is not None
    assert d.wgi_indicator_count == 4
    assert len(d.wgi_indicators) == 4
    # Average of the 4 available: (-0.5 + 0.1 + -0.2 + 0.3) / 4 = -0.075
    assert d.wgi_avg == pytest.approx(-0.075)
    assert d.wgi_year == 2023
    assert d.child_labor_rate is None  # PA not in child labor fixture
