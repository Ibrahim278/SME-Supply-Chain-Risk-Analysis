"""Tests for CheckForcedLaborTool — ILAB forced labor goods checker."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from srmf.interfaces import ReferenceDataProvider
from srmf.models import IlabData
from srmf.tools.forced_labor import CheckForcedLaborTool
from srmf.tools.models import CheckForcedLaborInput

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

BANGLADESH_GOODS = [
    {"country": "Bangladesh", "good": "Bricks", "child_labor": True, "forced_labor": False},
    {"country": "Bangladesh", "good": "Garments", "child_labor": True, "forced_labor": True},
    {"country": "Bangladesh", "good": "Shrimp", "child_labor": True, "forced_labor": False},
    {"country": "Bangladesh", "good": "Dried Fish", "child_labor": True, "forced_labor": True},
    {"country": "Bangladesh", "good": "Leather", "child_labor": True, "forced_labor": False},
    {"country": "Bangladesh", "good": "Textiles", "child_labor": True, "forced_labor": False},
    {"country": "Bangladesh", "good": "Jute (textiles)", "child_labor": True, "forced_labor": False},
]

ILAB_ALL = {"source": "DOL ILAB", "goods": BANGLADESH_GOODS}


def _make_ref_data(ilab_data: dict) -> ReferenceDataProvider:
    """Create a mock ReferenceDataProvider with given ILAB data."""
    ref_data = AsyncMock(spec=ReferenceDataProvider)
    ref_data.ilab = AsyncMock(return_value=IlabData(ilab_data))
    return ref_data


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_forced_labor_match(show_output):
    """BD + textiles should match Garments, Leather, Textiles from sector mapping."""
    ref_data = _make_ref_data(ILAB_ALL)
    tool = CheckForcedLaborTool(ref_data)
    result = await tool.run(CheckForcedLaborInput(country="BD", sector="textiles"))

    if show_output:
        print(f"\n--- test_forced_labor_match ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            goods_names = [g.good for g in d.matched_goods]
            print(f"ilab_match={d.ilab_match}, child_labor={d.child_labor}, forced_labor={d.forced_labor}")
            print(f"matched_goods ({len(d.matched_goods)}): {goods_names}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.ilab_match is True
    goods_names = [g.good for g in result.data.matched_goods]
    assert "Garments" in goods_names
    assert result.data.child_labor is True  # all Bangladesh goods have child_labor


@pytest.mark.asyncio
async def test_forced_labor_no_match_sector(show_output):
    """BD + electronics has no matching electronics goods in Bangladesh ILAB data."""
    ref_data = _make_ref_data(ILAB_ALL)
    tool = CheckForcedLaborTool(ref_data)
    result = await tool.run(CheckForcedLaborInput(country="BD", sector="electronics"))

    if show_output:
        print(f"\n--- test_forced_labor_no_match_sector ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"ilab_match={result.data.ilab_match}, matched_goods={result.data.matched_goods}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.ilab_match is False
    assert result.data.matched_goods == []


@pytest.mark.asyncio
async def test_forced_labor_no_match_country(show_output):
    """DK (Denmark) has no ILAB goods at all."""
    ref_data = _make_ref_data(ILAB_ALL)
    tool = CheckForcedLaborTool(ref_data)
    result = await tool.run(CheckForcedLaborInput(country="DK", sector="textiles"))

    if show_output:
        print(f"\n--- test_forced_labor_no_match_country ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"ilab_match={result.data.ilab_match}, matched_goods={result.data.matched_goods}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.ilab_match is False
    assert result.data.matched_goods == []


@pytest.mark.asyncio
async def test_forced_labor_iso2_to_name():
    """Verify country='BD' internally resolves to 'Bangladesh' for ILAB lookup."""
    ref_data = _make_ref_data(ILAB_ALL)
    tool = CheckForcedLaborTool(ref_data)
    result = await tool.run(CheckForcedLaborInput(country="BD", sector="textiles"))

    # If ISO-2 conversion works, we get matches (Bangladesh has textiles goods)
    assert result.ok is True
    assert result.data.ilab_match is True


@pytest.mark.asyncio
async def test_forced_labor_child_and_forced_flags(show_output):
    """Verify child_labor and forced_labor aggregate flags are set correctly."""
    ref_data = _make_ref_data(ILAB_ALL)
    tool = CheckForcedLaborTool(ref_data)
    result = await tool.run(CheckForcedLaborInput(country="BD", sector="textiles"))

    if show_output:
        print(f"\n--- test_forced_labor_child_and_forced_flags ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"ilab_match={d.ilab_match}, child_labor={d.child_labor}, forced_labor={d.forced_labor}")
            print(f"matched_goods: {[g.good for g in d.matched_goods]}")

    assert result.ok is True
    assert result.data is not None
    # Garments has forced_labor=True, so data.forced_labor should be True
    assert result.data.forced_labor is True
    # All Bangladesh goods have child_labor=True
    assert result.data.child_labor is True


@pytest.mark.asyncio
async def test_forced_labor_invalid_country_code():
    """Invalid ISO-2 code returns failure."""
    ref_data = _make_ref_data(ILAB_ALL)
    tool = CheckForcedLaborTool(ref_data)
    result = await tool.run(CheckForcedLaborInput(country="ZZ", sector="textiles"))

    assert result.ok is False
    assert "Invalid" in result.error or "invalid" in result.error.lower()


@pytest.mark.asyncio
async def test_forced_labor_unknown_sector(show_output):
    """Unknown sector returns empty match (no fallback to all goods)."""
    ref_data = _make_ref_data(ILAB_ALL)
    tool = CheckForcedLaborTool(ref_data)
    result = await tool.run(CheckForcedLaborInput(country="BD", sector="space_travel"))

    if show_output:
        print(f"\n--- test_forced_labor_unknown_sector ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"ilab_match={result.data.ilab_match}, matched_goods={result.data.matched_goods}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.ilab_match is False
    assert result.data.matched_goods == []
