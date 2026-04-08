"""Tests for GleifLookupTool -- GLEIF LEI lookup with disambiguation and parent resolution."""
from __future__ import annotations

import copy

import httpx
import pytest
import respx

from tests.conftest import load_fixture
from srmf.config import GLEIF_API_URL
from srmf.tools.gleif import GleifLookupTool
from srmf.tools.models import GleifLookupInput


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PARENT_REL_URL = (
    "https://api.gleif.org/api/v1/lei-records/"
    "969500QW8HSKLBA6L382/direct-parent-relationship"
)

PARENT_LEI_URL = (
    "https://api.gleif.org/api/v1/lei-records/"
    "969500QW8HSKLBA6L382/direct-parent"
)

REPORTING_EXCEPTION_URL_GB = (
    "https://api.gleif.org/api/v1/lei-records/"
    "2138005CD4S1SP96MD71/direct-parent-reporting-exception"
)

REPORTING_EXCEPTION_URL_NL = (
    "https://api.gleif.org/api/v1/lei-records/"
    "724500VS8LA2K3Z3A092/direct-parent-reporting-exception"
)

ULTIMATE_PARENT_REL_URL = (
    "https://api.gleif.org/api/v1/lei-records/"
    "969500QW8HSKLBA6L382/ultimate-parent-relationship"
)

ULTIMATE_PARENT_LEI_URL = (
    "https://api.gleif.org/api/v1/lei-records/"
    "969500QW8HSKLBA6L382/ultimate-parent"
)


def _gleif_fixture():
    return load_fixture("gleif_response")


def _parent_fixture():
    return load_fixture("gleif_parent_response")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_gleif_lookup_found(show_output):
    """GLEIF lookup for known entity returns found=True with lei, legal_name, address, status."""
    fixture = _gleif_fixture()
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture)
        respx.get(PARENT_REL_URL).respond(200, json=_parent_fixture())
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW ASSOCIATES", country="GB"))

    if show_output:
        print("\n--- test_gleif_lookup_found ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, lei={result.data.lei}")
            print(f"legal_name={result.data.legal_name}, status={result.data.status}")
            print(f"address={result.data.address}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is True
    assert result.data.lei is not None
    assert result.data.legal_name is not None
    assert result.data.address is not None
    assert result.data.status is not None


@pytest.mark.asyncio
async def test_gleif_lookup_not_found(show_output):
    """GLEIF lookup returns found=False when API returns empty data array."""
    empty = {"data": [], "meta": {}, "links": {}}
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=empty)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="ZZZZNOTFOUND", country="XX"))

    if show_output:
        print("\n--- test_gleif_lookup_not_found ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is False


@pytest.mark.asyncio
async def test_gleif_parent_lei_resolution(show_output):
    """GLEIF parent LEI resolution makes follow-up request and extracts parent LEI."""
    fixture = _gleif_fixture()
    # The fixture has BMW FINANCE (index 1) with relationship-record link and ISSUED status.
    # Disambiguation should pick it when country matches FR.
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture)
        respx.get(PARENT_REL_URL).respond(200, json=_parent_fixture())
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW FINANCE", country="FR"))

    if show_output:
        print("\n--- test_gleif_parent_lei_resolution ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"lei={result.data.lei}, parent_lei={result.data.parent_lei}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.parent_lei == "PARENT_LEI_12345"


@pytest.mark.asyncio
async def test_gleif_parent_lei_none_when_no_links(show_output):
    """GLEIF parent LEI returns None when no direct-parent relationship links exist."""
    fixture = _gleif_fixture()
    # First record (GB) has only reporting-exception in direct-parent links, no relationship-record
    # Force only that record to be returned
    fixture_copy = copy.deepcopy(fixture)
    fixture_copy["data"] = [fixture_copy["data"][0]]  # only BMW ASSOCIATES (GB, LAPSED, no parent link)
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture_copy)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW ASSOCIATES", country="GB"))

    if show_output:
        print("\n--- test_gleif_parent_lei_none_when_no_links ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, parent_lei={result.data.parent_lei}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is True
    assert result.data.parent_lei is None


@pytest.mark.asyncio
async def test_gleif_disambiguation_ranks_by_similarity(show_output):
    """GLEIF disambiguation ranks by name similarity, then status, then country."""
    fixture = _gleif_fixture()
    # Fixture has: data[0]=LAPSED(GB) "BMW ASSOCIATES",
    #              data[1]=ISSUED(FR) "BMW FINANCE",
    #              data[2]=ISSUED(NL) "BMW Investments B.V."
    # "BMW FINANCE" is closest to query "BMW FINANCE" (score=100), followed by
    # "BMW ASSOCIATES" (score=24), then "BMW Investments B.V." (score=33).
    # BMW FINANCE wins by name similarity despite country=NL.
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture)
        respx.get(PARENT_REL_URL).respond(200, json=_parent_fixture())
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW FINANCE", country="NL"))

    if show_output:
        print("\n--- test_gleif_disambiguation_ranks_by_similarity ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, lei={result.data.lei}, status={result.data.status}")
            print(f"best_match_score={result.data.best_match_score}")
            print(f"address.country={result.data.address.country if result.data.address else None}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is True
    # BMW FINANCE (FR, ISSUED) wins by name similarity
    assert result.data.lei == "969500QW8HSKLBA6L382"
    assert result.data.status == "ISSUED"
    assert result.data.best_match_score == 100


@pytest.mark.asyncio
async def test_gleif_disambiguation_prefers_country_match(show_output):
    """GLEIF disambiguation prefers country-matching candidate when status is tied."""
    fixture = _gleif_fixture()
    # data[1]=ISSUED(FR), data[2]=ISSUED(NL) -- both ISSUED
    # With country=FR, should pick FR
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture)
        respx.get(PARENT_REL_URL).respond(200, json=_parent_fixture())
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW FINANCE", country="FR"))

    if show_output:
        print("\n--- test_gleif_disambiguation_prefers_country_match ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"lei={result.data.lei}, address.country={result.data.address.country if result.data.address else None}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.lei == "969500QW8HSKLBA6L382"
    assert result.data.address.country == "FR"


@pytest.mark.asyncio
async def test_gleif_failure_on_non_200(show_output):
    """GLEIF returns not-found when all API queries fail (graceful degradation)."""
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(500)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW ASSOCIATES", country="GB"))

    if show_output:
        print("\n--- test_gleif_failure_on_non_200 ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}")

    # Both queries fail -> graceful "not found" rather than hard error
    assert result.ok is True
    assert result.data is not None
    assert result.data.found is False


@pytest.mark.asyncio
async def test_gleif_max_candidates_from_config():
    """max_candidates_per_source from config limits number of records processed."""
    fixture = _gleif_fixture()
    # Fixture has 3 records. Config default is 5, so all 3 should be considered.
    # We verify that page[size] param is sent to the API (indirectly through disambiguation working).
    with respx.mock:
        route = respx.get(GLEIF_API_URL).respond(200, json=fixture)
        respx.get(PARENT_REL_URL).respond(200, json=_parent_fixture())
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW FINANCE", country="FR"))

    assert result.ok is True
    # Verify the API was called with page[size] parameter
    assert route.called
    request = route.calls[0].request
    assert b"page%5Bsize%5D" in request.url.raw_path or "page[size]" in str(request.url)


# ---------------------------------------------------------------------------
# Ownership transparency tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_gleif_ownership_disclosed(show_output):
    """Entity with direct-parent relationship-record -> ownership_status='disclosed', parent_name set."""
    fixture = _gleif_fixture()
    parent_lei_fixture = {
        "data": {
            "type": "lei-records",
            "attributes": {
                "entity": {
                    "legalName": {"name": "BMW AG"}
                }
            }
        }
    }
    # BMW FINANCE (data[1]) has relationship-record -> disclosed
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture)
        respx.get(PARENT_REL_URL).respond(200, json=_parent_fixture())
        respx.get(PARENT_LEI_URL).respond(200, json=parent_lei_fixture)
        respx.get(ULTIMATE_PARENT_REL_URL).respond(404)
        respx.get(ULTIMATE_PARENT_LEI_URL).respond(404)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW FINANCE", country="FR"))

    if show_output:
        print("\n--- test_gleif_ownership_disclosed ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"ownership_status={result.data.ownership_status}")
            print(f"parent_lei={result.data.parent_lei}, parent_name={result.data.parent_name}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.ownership_status == "disclosed"
    assert result.data.parent_lei == "PARENT_LEI_12345"
    assert result.data.parent_name == "BMW AG"


@pytest.mark.asyncio
async def test_gleif_ownership_exempt(show_output):
    """Entity with direct-parent reporting-exception -> ownership_status='exempt', reason set."""
    fixture = _gleif_fixture()
    # BMW ASSOCIATES (data[0], GB, LAPSED) has reporting-exception link
    fixture_copy = copy.deepcopy(fixture)
    fixture_copy["data"] = [fixture_copy["data"][0]]
    reporting_exception_fixture = {
        "data": {
            "type": "reporting-exception-records",
            "attributes": {
                "reason": "NATURAL_PERSONS"
            }
        }
    }
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture_copy)
        respx.get(REPORTING_EXCEPTION_URL_GB).respond(200, json=reporting_exception_fixture)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW ASSOCIATES", country="GB"))

    if show_output:
        print("\n--- test_gleif_ownership_exempt ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"ownership_status={result.data.ownership_status}")
            print(f"reporting_exception_reason={result.data.reporting_exception_reason}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.ownership_status == "exempt"
    assert result.data.reporting_exception_reason == "NATURAL_PERSONS"


@pytest.mark.asyncio
async def test_gleif_ownership_unknown(show_output):
    """Entity with no direct-parent links at all -> ownership_status='unknown'."""
    fixture = _gleif_fixture()
    # Create a fixture with a single record that has empty direct-parent links
    fixture_copy = copy.deepcopy(fixture)
    record = fixture_copy["data"][0]
    record["relationships"]["direct-parent"] = {"links": {}}
    record["relationships"]["ultimate-parent"] = {"links": {}}
    fixture_copy["data"] = [record]
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture_copy)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW ASSOCIATES", country="GB"))

    if show_output:
        print("\n--- test_gleif_ownership_unknown ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, ownership_status={result.data.ownership_status}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is True
    assert result.data.ownership_status == "unknown"


@pytest.mark.asyncio
async def test_gleif_ownership_not_applicable(show_output):
    """Entity not found (found=False) -> ownership_status='not_applicable', suggested_followup set."""
    empty = {"data": [], "meta": {}, "links": {}}
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=empty)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="ZZZZNOTFOUND", country="XX"))

    if show_output:
        print("\n--- test_gleif_ownership_not_applicable ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, ownership_status={result.data.ownership_status}")
            print(f"suggested_followup={result.data.suggested_followup}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is False
    assert result.data.ownership_status == "not_applicable"
    assert result.data.suggested_followup is not None


@pytest.mark.asyncio
async def test_gleif_ultimate_parent(show_output):
    """If ultimate-parent links exist, resolve ultimate_parent_lei and ultimate_parent_name."""
    fixture = _gleif_fixture()
    up_rel_fixture = {
        "data": {
            "type": "relationship-records",
            "attributes": {
                "relationship": {
                    "startNode": {"id": "969500QW8HSKLBA6L382"},
                    "endNode": {"id": "ULTIMATE_PARENT_LEI_999"},
                    "type": "IS_ULTIMATELY_CONSOLIDATED_BY"
                }
            }
        }
    }
    up_lei_fixture = {
        "data": {
            "type": "lei-records",
            "attributes": {
                "entity": {
                    "legalName": {"name": "BMW Group SE"}
                }
            }
        }
    }
    parent_lei_fixture = {
        "data": {
            "type": "lei-records",
            "attributes": {
                "entity": {
                    "legalName": {"name": "BMW AG"}
                }
            }
        }
    }
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture)
        respx.get(PARENT_REL_URL).respond(200, json=_parent_fixture())
        respx.get(PARENT_LEI_URL).respond(200, json=parent_lei_fixture)
        respx.get(ULTIMATE_PARENT_REL_URL).respond(200, json=up_rel_fixture)
        respx.get(ULTIMATE_PARENT_LEI_URL).respond(200, json=up_lei_fixture)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW FINANCE", country="FR"))

    if show_output:
        print("\n--- test_gleif_ultimate_parent ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"ultimate_parent_lei={result.data.ultimate_parent_lei}")
            print(f"ultimate_parent_name={result.data.ultimate_parent_name}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.ultimate_parent_lei == "ULTIMATE_PARENT_LEI_999"
    assert result.data.ultimate_parent_name == "BMW Group SE"


# ---------------------------------------------------------------------------
# Similarity threshold tests (false positive prevention)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_gleif_rejects_low_similarity_match(show_output):
    """GLEIF returns found=False when best match similarity is below discard_below threshold.

    Regression test for false entity resolution: "Test Corp" must NOT resolve to
    "Power Test, Inc." or any other low-similarity GLEIF result.
    """
    # Build a fixture with a single record whose name has low similarity to query
    fixture = copy.deepcopy(_gleif_fixture())
    # Replace entity name to simulate "Power Test, Inc." scenario
    fixture["data"] = [fixture["data"][1]]  # use BMW FINANCE record as template
    fixture["data"][0]["attributes"]["entity"]["legalName"]["name"] = "Power Test, Inc."
    fixture["data"][0]["attributes"]["entity"]["legalAddress"]["country"] = "US"

    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="Test Corp", country="US"))

    if show_output:
        print("\n--- test_gleif_rejects_low_similarity_match ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, best_match_score={result.data.best_match_score}")
            print(f"candidates={len(result.data.candidates)}")
            print(f"suggested_followup={result.data.suggested_followup}")

    assert result.ok is True
    assert result.data is not None
    # Must reject -- "Test Corp" vs "Power Test, Inc." similarity (72) is below threshold (90)
    assert result.data.found is False
    assert result.data.best_match_score is not None
    assert result.data.best_match_score < 90
    # Candidates should still be available for LLM review
    assert len(result.data.candidates) > 0
    assert result.data.suggested_followup is not None
    assert "similarity" in result.data.suggested_followup.lower()


@pytest.mark.asyncio
async def test_gleif_accepts_high_similarity_match(show_output):
    """GLEIF returns found=True when best match similarity is above threshold."""
    fixture = copy.deepcopy(_gleif_fixture())
    fixture["data"] = [fixture["data"][1]]  # BMW FINANCE
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture)
        respx.get(PARENT_REL_URL).respond(200, json=_parent_fixture())
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            # Exact match query -> similarity = 100, well above threshold
            result = await tool.run(GleifLookupInput(name="BMW FINANCE", country="FR"))

    if show_output:
        print("\n--- test_gleif_accepts_high_similarity_match ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, best_match_score={result.data.best_match_score}")
            print(f"legal_name={result.data.legal_name}")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is True
    assert result.data.best_match_score is not None
    assert result.data.best_match_score >= 90
    assert result.data.legal_name == "BMW FINANCE"


@pytest.mark.asyncio
async def test_gleif_low_similarity_preserves_candidates(show_output):
    """Below-threshold results still include candidates list for LLM agent review."""
    fixture = _gleif_fixture()
    # Query with a name that partially matches fixture entities but below threshold
    with respx.mock:
        respx.get(GLEIF_API_URL).respond(200, json=fixture)
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW", country="GB"))

    if show_output:
        print("\n--- test_gleif_low_similarity_preserves_candidates ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"found={result.data.found}, best_match_score={result.data.best_match_score}")
            print(f"candidates={len(result.data.candidates)}")
            for c in result.data.candidates:
                print(f"  {c.legal_name} (LEI: {c.lei})")

    assert result.ok is True
    assert result.data is not None
    assert result.data.found is False  # below threshold
    # But candidates are still available
    assert len(result.data.candidates) == 3  # all 3 fixture records
    assert result.data.ownership_status == "not_applicable"
