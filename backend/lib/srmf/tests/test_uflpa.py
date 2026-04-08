"""Tests for CheckUflpaTool -- UFLPA curated entity list fuzzy matching."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from srmf.interfaces import ReferenceDataProvider
from srmf.models import UflpaData
from srmf.tools.forced_labor import CheckUflpaTool
from srmf.tools.models import CheckUflpaInput


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

UFLPA_FIXTURE = [
    {
        "name": "Hoshine Silicon Industry Co., Ltd.",
        "aliases": [
            "Hoshine Silicon Industry Co Ltd",
            "Hesheng Silicon Industry",
        ],
        "added": "2022-06-21",
        "basis": "UFLPA Strategy",
    },
    {
        "name": "Xinjiang Junggar Cotton and Linen Co., Ltd.",
        "aliases": ["Junggar Cotton and Linen"],
        "added": "2022-06-21",
        "basis": "UFLPA Strategy",
    },
]


def _make_mock_ref_data() -> AsyncMock:
    """Create a mock ReferenceDataProvider that returns UFLPA fixture data."""
    ref_data = AsyncMock(spec=ReferenceDataProvider)
    ref_data.uflpa.return_value = UflpaData(UFLPA_FIXTURE)
    return ref_data


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_uflpa_exact_match(show_output):
    """Exact entity name -> found=True, score>=90, match_status='confirmed'."""
    ref_data = _make_mock_ref_data()
    tool = CheckUflpaTool(ref_data)
    result = await tool.run(CheckUflpaInput(name="Hoshine Silicon Industry Co., Ltd."))

    if show_output:
        print(f"\n--- test_uflpa_exact_match ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"found={d.found}, score={d.score}, match_status={d.match_status}")
            print(f"matched_entity={d.matched_entity}, basis={d.basis}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is True
    assert result.data.score is not None
    assert result.data.score >= 90
    assert result.data.match_status == "confirmed"
    assert result.data.matched_entity == "Hoshine Silicon Industry Co., Ltd."
    assert result.data.basis == "UFLPA Strategy"


@pytest.mark.asyncio
async def test_uflpa_fuzzy_match(show_output):
    """Partial entity name -> found=True, 80<=score<90, match_status='needs_review'."""
    ref_data = _make_mock_ref_data()
    tool = CheckUflpaTool(ref_data)
    result = await tool.run(CheckUflpaInput(name="Hoshine Silicon Industry"))

    if show_output:
        print(f"\n--- test_uflpa_fuzzy_match ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"found={d.found}, score={d.score}, match_status={d.match_status}")
            print(f"matched_entity={d.matched_entity}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is True
    assert result.data.score is not None
    assert result.data.score >= 80
    assert result.data.score < 90
    assert result.data.match_status == "needs_review"


@pytest.mark.asyncio
async def test_uflpa_alias_match(show_output):
    """Alias name -> found=True."""
    ref_data = _make_mock_ref_data()
    tool = CheckUflpaTool(ref_data)
    result = await tool.run(CheckUflpaInput(name="Hesheng Silicon Industry"))

    if show_output:
        print(f"\n--- test_uflpa_alias_match ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            d = result.data
            print(f"found={d.found}, score={d.score}, match_status={d.match_status}")
            print(f"matched_entity={d.matched_entity}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is True
    assert result.data.score is not None
    assert result.data.score >= 80


@pytest.mark.asyncio
async def test_uflpa_no_match(show_output):
    """Completely unrelated entity -> found=False."""
    ref_data = _make_mock_ref_data()
    tool = CheckUflpaTool(ref_data)
    result = await tool.run(CheckUflpaInput(name="Totally Random Corp"))

    if show_output:
        print(f"\n--- test_uflpa_no_match ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, score={result.data.score}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is False


@pytest.mark.asyncio
async def test_uflpa_below_threshold(show_output):
    """Entity with score < 80 -> found=False."""
    ref_data = _make_mock_ref_data()
    tool = CheckUflpaTool(ref_data)
    # Use a name that has some overlap but not enough for 80
    result = await tool.run(CheckUflpaInput(name="Silicon Valley Bank"))

    if show_output:
        print(f"\n--- test_uflpa_below_threshold ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, score={result.data.score}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is False
