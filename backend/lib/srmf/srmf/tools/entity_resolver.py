"""Composite entity resolution orchestrator (Mode A).

Chains GLEIF and OpenSanctions in parallel via asyncio.gather, merges results with
GLEIF-first priority into a populated EntityProfile, and checks web fallback
trigger conditions.

Both orchestration modes (A=orchestrator, B=agent-sequenced) are toggleable
via entity_resolution.json orchestration_mode.
"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict

from srmf.entity import country_iso3
from srmf.models import EntityProfile
from srmf.tools.base import ToolResult
from srmf.tools.entity_config import EntityResolutionConfig, load_entity_resolution_config
from srmf.tools.gleif import GleifLookupTool
from srmf.tools.models import (
    GleifCandidate,
    GleifLookupData,
    GleifLookupInput,
    OcMatch,
    ScreeningMatch,
    ScreeningResult,
    OpenSanctionsMatchData,
    OpenSanctionsMatchInput,
)
from srmf.tools.opensanctions import OpenSanctionsMatchTool


class EntityResolutionResult(BaseModel):
    """Result envelope from resolve_entity() with profile + metadata."""

    model_config = ConfigDict(extra="forbid")

    profile: EntityProfile
    gleif_candidates: list[GleifCandidate] = []
    oc_candidates: list[OcMatch] = []  # always empty; kept for backward compat
    failed_sources: list[str] = []
    needs_web_fallback: bool = False
    web_fallback_fields: list[str] = []
    source_results: dict[str, str] = {}  # source_id -> "success" | "failure" | "no_match"


def _classify_source(
    result: Any, source_id: str, has_data_fn: Any,
) -> tuple[str, bool]:
    """Classify a source result as success/failure/no_match.

    Returns (status_string, is_failed).
    """
    if isinstance(result, BaseException):
        return "failure", True
    if not isinstance(result, ToolResult):
        return "failure", True
    if not result.ok:
        return "failure", True
    if result.data is None:
        return "no_match", False
    if not has_data_fn(result.data):
        return "no_match", False
    return "success", False


async def resolve_entity(
    name: str,
    country: str,
    http_client: httpx.AsyncClient,
    config: EntityResolutionConfig | None = None,
) -> EntityResolutionResult:
    """Resolve entity identity by querying GLEIF and OpenSanctions in parallel.

    Merges with GLEIF-first priority. Never aborts on source failure.

    Args:
        name: Supplier / entity name to resolve.
        country: ISO-2 country code.
        http_client: Shared async HTTP client.
        config: Optional config override (defaults to loading from disk).

    Returns:
        EntityResolutionResult with populated EntityProfile and metadata.
    """
    if config is None:
        config = load_entity_resolution_config()

    # Create tool instances — pass config to avoid disk reads
    gleif_tool = GleifLookupTool(http_client, er_config=config)
    opensanctions_tool = OpenSanctionsMatchTool(http_client, er_config=config)

    # Run GLEIF + OpenSanctions in parallel -- return_exceptions=True so failures
    # don't abort the gather
    gleif_result, opensanctions_result = await asyncio.gather(
        gleif_tool.run(GleifLookupInput(name=name, country=country)),
        opensanctions_tool.run(OpenSanctionsMatchInput(name=name, country=country)),
        return_exceptions=True,
    )

    # Track source outcomes
    failed_sources: list[str] = []
    source_results: dict[str, str] = {}

    # --- Classify GLEIF ---
    gleif_status, gleif_failed = _classify_source(
        gleif_result, "gleif",
        lambda d: getattr(d, "found", False),
    )
    source_results["gleif"] = gleif_status
    if gleif_failed:
        failed_sources.append("gleif")

    # --- Classify OpenSanctions ---
    opensanctions_status, opensanctions_failed = _classify_source(
        opensanctions_result, "opensanctions",
        lambda d: len(getattr(d, "matches", [])) > 0,
    )
    source_results["opensanctions"] = opensanctions_status
    if opensanctions_failed:
        failed_sources.append("opensanctions")

    # --- Build EntityProfile with GLEIF-first priority ---
    profile = EntityProfile()

    gleif_data: GleifLookupData | None = None
    opensanctions_data: OpenSanctionsMatchData | None = None

    # Extract data safely
    if gleif_status == "success" and isinstance(gleif_result, ToolResult):
        gleif_data = gleif_result.data
    if opensanctions_status in ("success", "no_match") and isinstance(opensanctions_result, ToolResult) and opensanctions_result.ok:
        opensanctions_data = opensanctions_result.data

    # --- GLEIF merge (best match sets identity, all candidates passed through) ---
    gleif_found = gleif_data is not None and gleif_data.found
    gleif_candidates: list[GleifCandidate] = []
    if gleif_found and gleif_data is not None:
        profile.legal_name = gleif_data.legal_name
        profile.lei = gleif_data.lei
        if gleif_data.address:
            profile.registered_country = gleif_data.address.country
        profile.registered_country_iso3 = country_iso3(
            profile.registered_country or country
        )
        profile.parent_lei = gleif_data.parent_lei
        profile.parent_name = gleif_data.parent_name
        profile.resolution_depth = "lei"
        gleif_candidates = list(gleif_data.candidates)

    # --- Identity fallback (nothing found) ---
    if not gleif_found:
        profile.legal_name = name
        profile.registered_country = country
        profile.registered_country_iso3 = country_iso3(country)
        profile.resolution_depth = "name_only"

    # --- OpenSanctions merge (structured screening + backward-compat hits) ---
    if opensanctions_data is not None:
        screening_matches: list[ScreeningMatch] = []
        confirmed_count = 0
        review_count = 0

        for match in opensanctions_data.matches:
            # Classify match_status based on config thresholds
            score_pct = match.score * 100
            if score_pct >= config.thresholds.confirmed:
                match_status = "confirmed"
                confirmed_count += 1
            else:
                # Already above discard_below (filtered in opensanctions.py)
                match_status = "needs_review"
                review_count += 1

            screening_matches.append(
                ScreeningMatch(
                    opensanctions_id=match.opensanctions_id,
                    name=match.name,
                    score=match.score,
                    score_basis=match.score_basis,
                    match_status=match_status,
                    topics=match.topics,
                    datasets=match.datasets,
                )
            )

            # Backward compat: only confirmed matches go into flat hit lists
            topics = match.topics
            if match_status == "confirmed":
                if "sanction" in topics:
                    profile.sanctions_hits.append(match.name)
                if any(t in topics for t in ("role.pep", "pep")):
                    profile.pep_hits.append(match.name)

        profile.screening = ScreeningResult(
            matches=screening_matches,
            confirmed_count=confirmed_count,
            review_count=review_count,
            needs_human_review=review_count > 0,
        )

    # --- Web fallback check ---
    empty_trigger_fields: list[str] = []
    for field_name in config.web_fallback.trigger_fields:
        value = getattr(profile, field_name, None)
        if value is None or (isinstance(value, list) and len(value) == 0):
            empty_trigger_fields.append(field_name)

    needs_web_fallback = len(empty_trigger_fields) > 0

    return EntityResolutionResult(
        profile=profile,
        gleif_candidates=gleif_candidates,
        oc_candidates=[],
        failed_sources=failed_sources,
        needs_web_fallback=needs_web_fallback,
        web_fallback_fields=empty_trigger_fields,
        source_results=source_results,
    )
