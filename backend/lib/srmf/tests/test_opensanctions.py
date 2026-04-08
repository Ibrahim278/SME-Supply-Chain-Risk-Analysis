"""Tests for OpenSanctionsMatchTool -- OpenSanctions fuzzy entity matching."""
from __future__ import annotations

import httpx
import pytest
import respx

from tests.conftest import load_fixture
from srmf.settings import ServiceUrls
from srmf.tools.opensanctions import OpenSanctionsMatchTool
from srmf.tools.models import OpenSanctionsMatchInput

OPENSANCTIONS_MATCH_URL = ServiceUrls().opensanctions_match_url


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _opensanctions_fixture():
    return load_fixture("yente_response")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_opensanctions_match_found(show_output):
    """OpenSanctions match returns scored candidates with name, score, datasets, topics."""
    fixture = _opensanctions_fixture()
    with respx.mock:
        respx.post(OPENSANCTIONS_MATCH_URL).respond(200, json=fixture)
        async with httpx.AsyncClient() as client:
            tool = OpenSanctionsMatchTool(client=client)
            result = await tool.run(
                OpenSanctionsMatchInput(name="Huawei Technologies", country="cn")
            )

    if show_output:
        print("\n--- test_opensanctions_match_found ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"total_matches={result.data.total_matches}, returned={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  opensanctions_id={m.opensanctions_id}, name={m.name}, score={m.score:.4f}")
                print(f"    datasets={m.datasets}, topics={m.topics}, score_basis={m.score_basis}")

    assert result.ok is True
    assert result.data is not None
    assert len(result.data.matches) > 0

    first = result.data.matches[0]
    assert first.opensanctions_id  # OpenSanctions entity ID captured
    assert first.name  # caption mapped to name
    assert first.score > 0
    assert isinstance(first.datasets, list)
    assert isinstance(first.topics, list)
    # score_basis captured from features dict
    assert isinstance(first.score_basis, list)
    assert "name_match" in first.score_basis


@pytest.mark.asyncio
async def test_opensanctions_response_nesting(show_output):
    """OpenSanctions match correctly accesses nested response path responses.q1.results."""
    fixture = _opensanctions_fixture()
    with respx.mock:
        respx.post(OPENSANCTIONS_MATCH_URL).respond(200, json=fixture)
        async with httpx.AsyncClient() as client:
            tool = OpenSanctionsMatchTool(client=client)
            result = await tool.run(
                OpenSanctionsMatchInput(name="Huawei Technologies", country="cn")
            )

    if show_output:
        print("\n--- test_opensanctions_response_nesting ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches count={len(result.data.matches)}")

    assert result.ok is True
    # Fixture scores: 0.9588, 0.9239 are above default discard_below=90
    assert len(result.data.matches) == 2


@pytest.mark.asyncio
async def test_opensanctions_discard_below_threshold(show_output):
    """OpenSanctions match discards candidates with score below discard_below threshold."""
    fixture = _opensanctions_fixture()
    # Fixture scores: 0.9588, 0.9239, 0.8586, 0.85, 0.8333
    # All above 0.70, so all should pass the default 70 threshold
    with respx.mock:
        respx.post(OPENSANCTIONS_MATCH_URL).respond(200, json=fixture)
        async with httpx.AsyncClient() as client:
            tool = OpenSanctionsMatchTool(client=client)
            result = await tool.run(
                OpenSanctionsMatchInput(name="Huawei Technologies", country="cn")
            )

    if show_output:
        print("\n--- test_opensanctions_discard_below_threshold ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches count={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  name={m.name}, score={m.score:.4f} (score*100={m.score*100:.1f})")

    assert result.ok is True
    # 0.9588 and 0.9239 are above 90/100 threshold
    assert len(result.data.matches) == 2
    for m in result.data.matches:
        assert m.score * 100 >= 90


@pytest.mark.asyncio
async def test_opensanctions_high_threshold_filters(show_output):
    """With higher threshold, only high-score matches remain."""
    fixture = _opensanctions_fixture()
    # Patch config to use threshold 90 (only scores >= 0.90 survive)
    # Fixture scores: 0.9588, 0.9239 are >= 90; others are below
    from unittest.mock import patch
    from srmf.tools.entity_config import (
        EntityResolutionConfig,
        Thresholds,
    )

    high_config = EntityResolutionConfig(
        thresholds=Thresholds(confirmed=90, needs_review=70, discard_below=90),
        max_candidates_per_source=5,
    )
    with respx.mock:
        respx.post(OPENSANCTIONS_MATCH_URL).respond(200, json=fixture)
        with patch(
            "srmf.tools.opensanctions.load_entity_resolution_config",
            return_value=high_config,
        ):
            async with httpx.AsyncClient() as client:
                tool = OpenSanctionsMatchTool(client=client)
                result = await tool.run(
                    OpenSanctionsMatchInput(name="Huawei Technologies", country="cn")
                )

    if show_output:
        print("\n--- test_opensanctions_high_threshold_filters ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches count={len(result.data.matches)} (threshold=90)")
            for m in result.data.matches:
                print(f"  name={m.name}, score={m.score:.4f}")

    assert result.ok is True
    assert len(result.data.matches) == 2
    for m in result.data.matches:
        assert m.score * 100 >= 90


@pytest.mark.asyncio
async def test_opensanctions_total_matches(show_output):
    """OpenSanctions match populates total_matches from responses.q1.total.value."""
    fixture = _opensanctions_fixture()
    with respx.mock:
        respx.post(OPENSANCTIONS_MATCH_URL).respond(200, json=fixture)
        async with httpx.AsyncClient() as client:
            tool = OpenSanctionsMatchTool(client=client)
            result = await tool.run(
                OpenSanctionsMatchInput(name="Huawei Technologies", country="cn")
            )

    if show_output:
        print("\n--- test_opensanctions_total_matches ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"total_matches={result.data.total_matches}")

    assert result.ok is True
    # Fixture total.value is 14
    assert result.data.total_matches == 14


@pytest.mark.asyncio
async def test_opensanctions_country_in_properties():
    """OpenSanctions match sends country in properties when provided."""
    fixture = _opensanctions_fixture()
    with respx.mock:
        route = respx.post(OPENSANCTIONS_MATCH_URL).respond(200, json=fixture)
        async with httpx.AsyncClient() as client:
            tool = OpenSanctionsMatchTool(client=client)
            await tool.run(
                OpenSanctionsMatchInput(name="Huawei Technologies", country="cn")
            )

    assert route.called
    import json
    body = json.loads(route.calls[0].request.content)
    assert "country" in body["queries"]["q1"]["properties"]
    assert body["queries"]["q1"]["properties"]["country"] == ["cn"]


@pytest.mark.asyncio
async def test_opensanctions_country_always_sent():
    """OpenSanctions match always includes country in properties."""
    fixture = _opensanctions_fixture()
    with respx.mock:
        route = respx.post(OPENSANCTIONS_MATCH_URL).respond(200, json=fixture)
        async with httpx.AsyncClient() as client:
            tool = OpenSanctionsMatchTool(client=client)
            await tool.run(
                OpenSanctionsMatchInput(name="Huawei Technologies", country="cn")
            )

    assert route.called
    import json
    body = json.loads(route.calls[0].request.content)
    assert body["queries"]["q1"]["properties"]["country"] == ["cn"]


@pytest.mark.asyncio
async def test_opensanctions_empty_results(show_output):
    """OpenSanctions match returns empty matches list and total_matches=0 when no results above threshold."""
    empty_response = {
        "responses": {
            "q1": {
                "status": 200,
                "results": [],
                "total": {"value": 0, "relation": "eq"},
                "query": {},
            }
        }
    }
    with respx.mock:
        respx.post(OPENSANCTIONS_MATCH_URL).respond(200, json=empty_response)
        async with httpx.AsyncClient() as client:
            tool = OpenSanctionsMatchTool(client=client)
            result = await tool.run(
                OpenSanctionsMatchInput(name="ZZZZNOTFOUND", country="XX")
            )

    if show_output:
        print("\n--- test_opensanctions_empty_results ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches={result.data.matches}, total_matches={result.data.total_matches}")

    assert result.ok is True
    assert result.data.matches == []
    assert result.data.total_matches == 0


@pytest.mark.asyncio
async def test_opensanctions_failure_on_non_200(show_output):
    """OpenSanctions match returns failure ToolResult on non-200 API response."""
    with respx.mock:
        respx.post(OPENSANCTIONS_MATCH_URL).respond(500)
        async with httpx.AsyncClient() as client:
            tool = OpenSanctionsMatchTool(client=client)
            result = await tool.run(
                OpenSanctionsMatchInput(name="Huawei Technologies", country="cn")
            )

    if show_output:
        print("\n--- test_opensanctions_failure_on_non_200 ---")
        print(f"ok={result.ok}, error={result.error}")

    assert result.ok is False
    assert result.error is not None
    assert "500" in result.error


@pytest.mark.asyncio
async def test_opensanctions_max_candidates_from_config(show_output):
    """max_candidates_per_source from config limits returned matches."""
    fixture = _opensanctions_fixture()
    from unittest.mock import patch
    from srmf.tools.entity_config import EntityResolutionConfig

    limited_config = EntityResolutionConfig(max_candidates_per_source=2)
    with respx.mock:
        respx.post(OPENSANCTIONS_MATCH_URL).respond(200, json=fixture)
        with patch(
            "srmf.tools.opensanctions.load_entity_resolution_config",
            return_value=limited_config,
        ):
            async with httpx.AsyncClient() as client:
                tool = OpenSanctionsMatchTool(client=client)
                result = await tool.run(
                    OpenSanctionsMatchInput(name="Huawei Technologies", country="cn")
                )

    if show_output:
        print("\n--- test_opensanctions_max_candidates_from_config ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"matches count={len(result.data.matches)} (max_candidates=2)")
            for m in result.data.matches:
                print(f"  name={m.name}, score={m.score:.4f}")

    assert result.ok is True
    assert len(result.data.matches) <= 2
