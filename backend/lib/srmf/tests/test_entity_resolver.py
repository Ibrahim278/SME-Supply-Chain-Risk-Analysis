"""Tests for composite entity resolution orchestrator (resolve_entity).

After Phase 7 refactor: resolve_entity() runs GLEIF + OpenSanctions only (no OC).
resolution_depth is either "lei" (GLEIF found) or "name_only" (nothing found).
oc_candidates is always empty (field kept for backward compat).
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from srmf.models import EntityProfile
from srmf.tools.base import ToolResult
from srmf.tools.entity_config import EntityResolutionConfig
from srmf.tools.models import (
    GleifAddress,
    GleifCandidate,
    GleifLookupData,
    ScreeningMatch,
    ScreeningResult,
    OpenSanctionsMatch,
    OpenSanctionsMatchData,
)

# ---------------------------------------------------------------------------
# Helper factories for mock ToolResult returns
# ---------------------------------------------------------------------------


def _gleif_success(
    lei: str = "529900T8BM49AURSDO55",
    legal_name: str = "Acme Industries Ltd",
    country: str = "GB",
    status: str = "ISSUED",
    parent_lei: str | None = "549300EXAMPLE00001",
) -> ToolResult[GleifLookupData]:
    return ToolResult(
        ok=True,
        source_id="gleif",
        data=GleifLookupData(
            found=True,
            lei=lei,
            legal_name=legal_name,
            address=GleifAddress(country=country, city="London"),
            status=status,
            parent_lei=parent_lei,
            candidates=[
                GleifCandidate(
                    lei=lei,
                    legal_name=legal_name,
                    address=GleifAddress(country=country, city="London"),
                    status=status,
                ),
            ],
        ),
    )


def _gleif_not_found() -> ToolResult[GleifLookupData]:
    return ToolResult(
        ok=True,
        source_id="gleif",
        data=GleifLookupData(found=False),
    )


def _gleif_failure() -> ToolResult[GleifLookupData]:
    return ToolResult(ok=False, source_id="gleif", error="GLEIF API timeout")


def _opensanctions_success(
    matches: list[OpenSanctionsMatch] | None = None,
) -> ToolResult[OpenSanctionsMatchData]:
    if matches is None:
        matches = [
            OpenSanctionsMatch(
                opensanctions_id="NK-aaC24ZNjyjpsbJCy3UySv6",
                name="Acme Industries Ltd",
                score=0.99,
                score_basis=["name_match"],
                datasets=["us_ofac_sdn"],
                topics=["sanction"],
            ),
            OpenSanctionsMatch(
                opensanctions_id="NK-bbD35ZNjyjpsbJCy4VzTw7",
                name="Acme Corp Political Fund",
                score=0.96,
                score_basis=["name_match"],
                datasets=["us_cia_world_leaders"],
                topics=["role.pep"],
            ),
        ]
    return ToolResult(
        ok=True,
        source_id="opensanctions",
        data=OpenSanctionsMatchData(matches=matches, total_matches=len(matches)),
    )


def _opensanctions_no_matches() -> ToolResult[OpenSanctionsMatchData]:
    return ToolResult(
        ok=True,
        source_id="opensanctions",
        data=OpenSanctionsMatchData(matches=[], total_matches=0),
    )


def _opensanctions_failure() -> ToolResult[OpenSanctionsMatchData]:
    return ToolResult(ok=False, source_id="opensanctions", error="OpenSanctions connection error")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_resolve_entity_gleif_and_opensanctions_success(show_output):
    """resolve_entity() calls GLEIF + OpenSanctions in parallel and returns populated EntityProfile."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_gleif_and_opensanctions_success ---")
        p = result.profile
        print(f"legal_name={p.legal_name}, lei={p.lei}, country={p.registered_country}")
        print(f"resolution_depth={p.resolution_depth}, parent_lei={p.parent_lei}")
        print(f"failed_sources={result.failed_sources}")
        print(f"oc_candidates={len(result.oc_candidates)}, gleif_candidates={len(result.gleif_candidates)}")

    profile = result.profile
    assert profile.legal_name == "Acme Industries Ltd"
    assert profile.lei == "529900T8BM49AURSDO55"
    assert profile.registered_country == "GB"
    assert profile.resolution_depth == "lei"
    assert profile.parent_lei == "549300EXAMPLE00001"
    assert len(result.failed_sources) == 0
    # OC candidates always empty after Phase 7 refactor
    assert result.oc_candidates == []
    # GLEIF candidates passed through
    assert len(result.gleif_candidates) == 1
    assert result.gleif_candidates[0].lei == "529900T8BM49AURSDO55"


@pytest.mark.asyncio
async def test_resolve_entity_gleif_first_priority(show_output):
    """GLEIF legal_name, LEI, and country set profile identity."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(
            return_value=_gleif_success(legal_name="GLEIF Acme Ltd")
        )
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_gleif_first_priority ---")
        p = result.profile
        print(f"legal_name={p.legal_name}, lei={p.lei}, country={p.registered_country}")

    # GLEIF values should set identity
    assert result.profile.legal_name == "GLEIF Acme Ltd"
    assert result.profile.lei == "529900T8BM49AURSDO55"
    assert result.profile.registered_country == "GB"
    assert result.profile.resolution_depth == "lei"


@pytest.mark.asyncio
async def test_resolve_entity_oc_candidates_always_empty(show_output):
    """After OC removal, oc_candidates is always empty."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_oc_candidates_always_empty ---")
        print(f"oc_candidates={result.oc_candidates}")

    assert result.oc_candidates == []


@pytest.mark.asyncio
async def test_resolve_entity_no_gleif_gives_name_only(show_output):
    """No GLEIF match: resolution_depth='name_only'."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_not_found())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_no_gleif_gives_name_only ---")
        print(f"resolution_depth={result.profile.resolution_depth}, legal_name={result.profile.legal_name}")

    assert result.profile.resolution_depth == "name_only"
    assert result.profile.legal_name == "Acme Industries"


@pytest.mark.asyncio
async def test_resolve_entity_sanctions_hits_from_opensanctions(show_output):
    """sanctions_hits populated from OpenSanctions matches with 'sanction' in topics."""
    matches = [
        OpenSanctionsMatch(
            opensanctions_id="NK-ccE46ZNjyjpsbJCy5WaTx8",
            name="Acme Sanctioned Corp",
            score=0.99,
            score_basis=["name_match"],
            datasets=["us_ofac_sdn"],
            topics=["sanction"],
        ),
        OpenSanctionsMatch(
            opensanctions_id="NK-ddF57ZNjyjpsbJCy6XbUy9",
            name="Acme Clean Corp",
            score=0.99,
            score_basis=["name_match"],
            datasets=["us_cia_world_leaders"],
            topics=["role.pep"],
        ),
    ]

    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success(matches))

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_sanctions_hits_from_opensanctions ---")
        p = result.profile
        print(f"sanctions_hits={p.sanctions_hits}")
        print(f"pep_hits={p.pep_hits}")

    assert "Acme Sanctioned Corp" in result.profile.sanctions_hits
    assert "Acme Sanctioned Corp" not in result.profile.pep_hits


@pytest.mark.asyncio
async def test_resolve_entity_pep_hits_from_opensanctions(show_output):
    """Confirmed PEP matches populate pep_hits; review-zone PEPs go to screening only."""
    matches = [
        OpenSanctionsMatch(
            opensanctions_id="NK-eeG68ZNjyjpsbJCy7YcVz0",
            name="John Acme (PEP)",
            score=0.99,  # confirmed (>= 99)
            score_basis=["name_match"],
            datasets=["us_cia_world_leaders"],
            topics=["role.pep"],
        ),
    ]

    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success(matches))

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_pep_hits_from_opensanctions ---")
        p = result.profile
        print(f"pep_hits={p.pep_hits}")
        print(f"sanctions_hits={p.sanctions_hits}")

    assert "John Acme (PEP)" in result.profile.pep_hits
    assert "John Acme (PEP)" not in result.profile.sanctions_hits


@pytest.mark.asyncio
async def test_resolve_entity_gleif_failure_fallback(show_output):
    """GLEIF failure: name_only depth, gleif in failed_sources."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_failure())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_gleif_failure_fallback ---")
        p = result.profile
        print(f"legal_name={p.legal_name}, lei={p.lei}")
        print(f"resolution_depth={p.resolution_depth}, failed_sources={result.failed_sources}")

    assert result.profile.legal_name == "Acme Industries"
    assert result.profile.lei is None
    assert result.profile.resolution_depth == "name_only"
    assert "gleif" in result.failed_sources


@pytest.mark.asyncio
async def test_resolve_entity_all_sources_fail(show_output):
    """All sources fail returns minimal EntityProfile with resolution_depth='name_only'."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_failure())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_failure())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_all_sources_fail ---")
        p = result.profile
        print(f"legal_name={p.legal_name}, country={p.registered_country}")
        print(f"resolution_depth={p.resolution_depth}, failed_sources={result.failed_sources}")

    assert result.profile.legal_name == "Acme Industries"
    assert result.profile.registered_country == "GB"
    assert result.profile.resolution_depth == "name_only"
    assert set(result.failed_sources) == {"gleif", "opensanctions"}


@pytest.mark.asyncio
async def test_resolve_entity_resolution_depth_lei(show_output):
    """resolution_depth='lei' when GLEIF found LEI."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_resolution_depth_lei ---")
        print(f"resolution_depth={result.profile.resolution_depth}")

    assert result.profile.resolution_depth == "lei"


@pytest.mark.asyncio
async def test_resolve_entity_resolution_depth_name_only(show_output):
    """resolution_depth='name_only' when GLEIF found nothing."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_not_found())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_resolution_depth_name_only ---")
        print(f"resolution_depth={result.profile.resolution_depth}, legal_name={result.profile.legal_name}")

    assert result.profile.resolution_depth == "name_only"
    assert result.profile.legal_name == "Acme Industries"


@pytest.mark.asyncio
async def test_resolve_entity_web_fallback_triggered(show_output):
    """needs_web_fallback is True when trigger_fields (directors, parent_name) are empty."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        # GLEIF has no parent_name, directors always empty from sources
        MockGleif.return_value.run = AsyncMock(
            return_value=_gleif_success(parent_lei=None)
        )
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_web_fallback_triggered ---")
        print(f"needs_web_fallback={result.needs_web_fallback}")
        print(f"web_fallback_fields={result.web_fallback_fields}")

    assert result.needs_web_fallback is True
    assert "directors" in result.web_fallback_fields
    assert "parent_name" in result.web_fallback_fields


@pytest.mark.asyncio
async def test_resolve_entity_failed_sources_tracked(show_output):
    """failed_sources list tracks which sources errored."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_failure())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_failed_sources_tracked ---")
        print(f"failed_sources={result.failed_sources}")

    assert "gleif" in result.failed_sources
    assert "opensanctions" not in result.failed_sources


@pytest.mark.asyncio
async def test_resolve_entity_opensanctions_needs_review(show_output):
    """OpenSanctions matches in needs_review range (95-98 score) are included."""
    matches = [
        OpenSanctionsMatch(
            opensanctions_id="NK-ffH79ZNjyjpsbJCy8ZdWa1",
            name="Acme Maybe Match",
            score=0.96,  # 96 -> needs_review range (95-98)
            score_basis=["name_match"],
            datasets=["some_dataset"],
            topics=["sanction"],
        ),
    ]

    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success(matches))

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_opensanctions_needs_review ---")
        p = result.profile
        print(f"sanctions_hits={p.sanctions_hits}")
        if p.screening:
            print(f"screening.review_count={p.screening.review_count}")
            print(f"screening.needs_human_review={p.screening.needs_human_review}")
            for m in p.screening.matches:
                print(f"  match: name={m.name}, score={m.score:.4f}, status={m.match_status}")

    # Review-zone matches are NOT added to backward-compat sanctions_hits
    # (only confirmed matches go there), but are captured in screening
    assert "Acme Maybe Match" not in result.profile.sanctions_hits
    assert result.profile.screening is not None
    assert result.profile.screening.review_count == 1
    assert result.profile.screening.matches[0].match_status == "needs_review"
    assert result.profile.screening.needs_human_review is True


@pytest.mark.asyncio
async def test_resolve_entity_source_results_tracking(show_output):
    """source_results dict tracks success/failure/no_match per source."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_source_results_tracking ---")
        print(f"source_results={result.source_results}")

    assert result.source_results["gleif"] == "success"
    assert result.source_results["opensanctions"] == "no_match"
    # No opencorporates key in source_results after Phase 7 refactor
    assert "opencorporates" not in result.source_results


@pytest.mark.asyncio
async def test_resolve_entity_exception_from_gather(show_output):
    """resolve_entity handles exceptions raised during asyncio.gather."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(
            side_effect=RuntimeError("unexpected crash")
        )
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_resolve_entity_exception_from_gather ---")
        print(f"failed_sources={result.failed_sources}")
        print(f"resolution_depth={result.profile.resolution_depth}")

    assert "gleif" in result.failed_sources
    assert result.profile.resolution_depth == "name_only"


# ---------------------------------------------------------------------------
# ScreeningResult tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_screening_result_attached_to_profile(show_output):
    """ScreeningResult is attached to resolved EntityProfile when OpenSanctions returns matches."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_screening_result_attached_to_profile ---")
        screening = result.profile.screening
        if screening:
            print(f"matches count={len(screening.matches)}")
            for m in screening.matches:
                print(f"  name={m.name}, score={m.score:.4f}, status={m.match_status}, topics={m.topics}")

    assert result.profile.screening is not None
    assert isinstance(result.profile.screening, ScreeningResult)
    assert len(result.profile.screening.matches) == 2


@pytest.mark.asyncio
async def test_screening_confirmed_threshold(show_output):
    """Matches with score >= 0.99 get match_status 'confirmed'."""
    matches = [
        OpenSanctionsMatch(
            opensanctions_id="NK-conf1",
            name="Confirmed Corp",
            score=1.0,
            score_basis=["name_match", "lei_code_match"],
            datasets=["us_ofac_sdn"],
            topics=["sanction"],
        ),
        OpenSanctionsMatch(
            opensanctions_id="NK-conf2",
            name="Also Confirmed Corp",
            score=0.99,
            score_basis=["name_match"],
            datasets=["eu_fsf"],
            topics=["sanction"],
        ),
    ]

    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success(matches))

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_screening_confirmed_threshold ---")
        screening = result.profile.screening
        if screening:
            print(f"confirmed_count={screening.confirmed_count}, review_count={screening.review_count}")
            print(f"needs_human_review={screening.needs_human_review}")
            for m in screening.matches:
                print(f"  name={m.name}, score={m.score:.4f}, status={m.match_status}")

    screening = result.profile.screening
    assert screening is not None
    assert screening.confirmed_count == 2
    assert screening.review_count == 0
    assert screening.needs_human_review is False
    for m in screening.matches:
        assert m.match_status == "confirmed"


@pytest.mark.asyncio
async def test_screening_review_threshold(show_output):
    """Matches with score 0.95-0.98 get match_status 'review'."""
    matches = [
        OpenSanctionsMatch(
            opensanctions_id="NK-rev1",
            name="Maybe Match Corp",
            score=0.96,
            score_basis=["name_match"],
            datasets=["some_dataset"],
            topics=["sanction"],
        ),
        OpenSanctionsMatch(
            opensanctions_id="NK-rev2",
            name="Borderline Corp",
            score=0.97,
            score_basis=["name_match"],
            datasets=["eu_fsf"],
            topics=["debarment"],
        ),
    ]

    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success(matches))

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_screening_review_threshold ---")
        screening = result.profile.screening
        if screening:
            print(f"confirmed_count={screening.confirmed_count}, review_count={screening.review_count}")
            print(f"needs_human_review={screening.needs_human_review}")
            for m in screening.matches:
                print(f"  name={m.name}, score={m.score:.4f}, status={m.match_status}")

    screening = result.profile.screening
    assert screening is not None
    assert screening.confirmed_count == 0
    assert screening.review_count == 2
    assert screening.needs_human_review is True
    for m in screening.matches:
        assert m.match_status == "needs_review"


@pytest.mark.asyncio
async def test_screening_mixed_confirmed_and_review(show_output):
    """Mixed scores produce correct confirmed_count, review_count, and needs_human_review."""
    matches = [
        OpenSanctionsMatch(
            opensanctions_id="NK-mix1",
            name="Confirmed Sanction Corp",
            score=0.99,
            score_basis=["name_match"],
            datasets=["us_ofac_sdn"],
            topics=["sanction"],
        ),
        OpenSanctionsMatch(
            opensanctions_id="NK-mix2",
            name="Review Zone Corp",
            score=0.96,
            score_basis=["name_match"],
            datasets=["us_cia_world_leaders"],
            topics=["role.pep"],
        ),
    ]

    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success(matches))

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_screening_mixed_confirmed_and_review ---")
        screening = result.profile.screening
        if screening:
            print(f"confirmed_count={screening.confirmed_count}, review_count={screening.review_count}")
            print(f"needs_human_review={screening.needs_human_review}")
        print(f"sanctions_hits={result.profile.sanctions_hits}")
        print(f"pep_hits={result.profile.pep_hits}")

    screening = result.profile.screening
    assert screening is not None
    assert screening.confirmed_count == 1
    assert screening.review_count == 1
    assert screening.needs_human_review is True

    # Confirmed match goes to backward-compat sanctions_hits
    assert "Confirmed Sanction Corp" in result.profile.sanctions_hits
    # Review match does NOT go to backward-compat pep_hits
    assert "Review Zone Corp" not in result.profile.pep_hits


@pytest.mark.asyncio
async def test_screening_score_basis_preserved(show_output):
    """score_basis from OpenSanctionsMatch is preserved in ScreeningMatch."""
    matches = [
        OpenSanctionsMatch(
            opensanctions_id="NK-basis1",
            name="Multi-Signal Corp",
            score=0.95,
            score_basis=["name_match", "lei_code_match"],
            datasets=["us_ofac_sdn"],
            topics=["sanction"],
        ),
    ]

    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_success(matches))

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_screening_score_basis_preserved ---")
        screening = result.profile.screening
        if screening and screening.matches:
            sm = screening.matches[0]
            print(f"name={sm.name}, score_basis={sm.score_basis}")

    screening = result.profile.screening
    assert screening is not None
    sm = screening.matches[0]
    assert sm.score_basis == ["name_match", "lei_code_match"]


@pytest.mark.asyncio
async def test_screening_no_matches(show_output):
    """ScreeningResult with empty matches when OpenSanctions returns no results."""
    with patch(
        "srmf.tools.entity_resolver.GleifLookupTool"
    ) as MockGleif, patch(
        "srmf.tools.entity_resolver.OpenSanctionsMatchTool"
    ) as MockOpenSanctions:
        MockGleif.return_value.run = AsyncMock(return_value=_gleif_success())
        MockOpenSanctions.return_value.run = AsyncMock(return_value=_opensanctions_no_matches())

        from srmf.tools.entity_resolver import resolve_entity

        async with httpx.AsyncClient() as client:
            result = await resolve_entity("Acme Industries", "GB", client)

    if show_output:
        print("\n--- test_screening_no_matches ---")
        screening = result.profile.screening
        if screening:
            print(f"matches={screening.matches}, confirmed_count={screening.confirmed_count}")
            print(f"review_count={screening.review_count}, needs_human_review={screening.needs_human_review}")

    screening = result.profile.screening
    assert screening is not None
    assert screening.matches == []
    assert screening.confirmed_count == 0
    assert screening.review_count == 0
    assert screening.needs_human_review is False
