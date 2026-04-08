"""Pre-compute node -- deterministic lookups before any LLM agent.

Runs entity resolution (GLEIF + OpenSanctions) and all country index lookups
concurrently via asyncio.gather. Persists findings to store for
crash-safety. Detects short-circuit on exact sanctions match.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from srmf.agents.state import PipelineState
from srmf.entity import country_iso3
from srmf.events import NodeStarted, RunWarning
from srmf.models import PipelineInput
from srmf.tools.entity_config import EntityResolutionConfig, load_entity_resolution_config
from srmf.tools.entity_resolver import resolve_entity
from srmf.tools.findings import build_finding_record

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Country-level data fetchers (use ReferenceDataProvider)
# ---------------------------------------------------------------------------

async def _fetch_cpi_raw_data(ref_data: Any, iso2: str) -> dict[str, Any] | None:
    iso3 = country_iso3(iso2)
    if not iso3:
        return None
    cpi_data = await ref_data.cpi()
    record = cpi_data.latest(iso3.upper())
    if not record:
        return None
    return {
        "cpi_score": record.get("score"),
        "cpi_rank": record.get("rank"),
        "cpi_year": record.get("year"),
    }


async def _fetch_epi_raw_data(ref_data: Any, iso2: str) -> dict[str, Any] | None:
    idx = await ref_data.epi()
    val = idx.score(iso2)
    return {"epi_score": val, "year": idx.year} if val is not None else None


async def _fetch_ituc_raw_data(ref_data: Any, iso2: str) -> dict[str, Any] | None:
    idx = await ref_data.ituc()
    val = idx.rating(iso2)
    return {"ituc_rating": val, "year": idx.year} if val is not None else None


async def _fetch_gsi_raw_data(ref_data: Any, iso2: str) -> dict[str, Any] | None:
    idx = await ref_data.gsi()
    val = idx.prevalence(iso2)
    return {"gsi_prevalence": val, "year": idx.year} if val is not None else None


async def _fetch_tip_raw_data(ref_data: Any, iso2: str) -> dict[str, Any] | None:
    idx = await ref_data.tip()
    val = idx.tier(iso2)
    return {"tip_tier": val, "year": idx.year} if val is not None else None


async def _fetch_worldbank_esg_raw_data(ref_data: Any, iso2: str) -> dict[str, Any] | None:
    wgi_idx = await ref_data.wgi()
    cl_idx = await ref_data.child_labor()

    raw_data: dict[str, Any] = {}

    wgi_avg = wgi_idx.wgi_avg(iso2)
    if wgi_avg is not None:
        raw_data["wgi_avg"] = wgi_avg

    cl_rate = cl_idx.rate(iso2)
    if cl_rate is not None:
        raw_data["child_labor_rate"] = cl_rate

    return raw_data or None


_COUNTRY_FINDINGS = [
    {"finding_id": "cpi_country",     "source_id": "cpi",             "category": "governance",      "fetcher": _fetch_cpi_raw_data},
    {"finding_id": "epi_country",     "source_id": "epi",             "category": "country_context", "fetcher": _fetch_epi_raw_data},
    {"finding_id": "ituc_country",    "source_id": "ituc",            "category": "country_context", "fetcher": _fetch_ituc_raw_data},
    {"finding_id": "gsi_country",     "source_id": "gsi",             "category": "country_context", "fetcher": _fetch_gsi_raw_data},
    {"finding_id": "tip_country",     "source_id": "tip",             "category": "country_context", "fetcher": _fetch_tip_raw_data},
    {"finding_id": "worldbank_esg",   "source_id": "worldbank_esg",   "category": "country_context", "fetcher": _fetch_worldbank_esg_raw_data},
]


# ---------------------------------------------------------------------------
# Country data persistence
# ---------------------------------------------------------------------------

async def _persist_country_findings(
    assessment_store: Any,
    ref_data: Any,
    catalog: Any,
    iso2: str,
    timestamp: str,
) -> int:
    """Fetch and persist country-level index data. Returns count persisted."""
    count = 0
    for spec in _COUNTRY_FINDINGS:
        try:
            raw_data = await spec["fetcher"](ref_data, iso2)
            if not raw_data:
                continue

            if spec["source_id"] == "cpi":
                summary = (
                    f"CPI score: {raw_data.get('cpi_score')} "
                    f"(rank {raw_data.get('cpi_rank')}, {raw_data.get('cpi_year')})"
                )
            else:
                summary = (
                    f"{spec['source_id']} for {iso2}: "
                    + ", ".join(f"{k}={v}" for k, v in raw_data.items())
                )

            finding = await build_finding_record(
                catalog=catalog,
                finding_id=spec["finding_id"],
                source_id=spec["source_id"],
                category=spec["category"],
                summary=summary,
                raw_data=raw_data,
                timestamp=timestamp,
            )
            await assessment_store.persist(
                "findings", finding.finding_id, finding.model_dump(mode="json"),
            )
            count += 1
        except Exception:
            logger.warning(
                "%s pre-persist failed", spec["source_id"], exc_info=True,
            )
    return count


# ---------------------------------------------------------------------------
# Entity resolution + screening persistence
# ---------------------------------------------------------------------------

async def _run_entity_resolution(
    state: PipelineState,
    assessment_store: Any,
    catalog: Any,
    http_client: httpx.AsyncClient | None,
    timestamp: str,
    run_context: Any | None = None,
) -> tuple[dict[str, Any], bool, list[str]]:
    """Run entity resolution and persist findings.

    Returns:
        (entity_profile_dict, short_circuit, failed_sources)
    """
    er_config = None
    er_dict = getattr(
        getattr(run_context, "config_snapshot", None),
        "entity_resolution_config", None,
    )
    if er_dict:
        try:
            er_config = EntityResolutionConfig(**er_dict)
        except Exception:
            pass
    if er_config is None:
        er_config = load_entity_resolution_config()
    short_circuit = False
    entity_profile: dict[str, Any] = {}
    failed_sources: list[str] = []

    if er_config.orchestration_mode != "orchestrator":
        return entity_profile, short_circuit, failed_sources

    client = http_client or httpx.AsyncClient()
    owns_client = http_client is None
    try:
        resolution_result = await resolve_entity(
            state["supplier_name"],
            state["supplier_country"],
            client,
            config=er_config,
        )

        failed_sources = list(resolution_result.failed_sources)

        # Persist entity profile
        await assessment_store.save_entity_profile(resolution_result.profile.model_dump())
        entity_profile = resolution_result.profile.model_dump()

        # Pre-persist GLEIF findings
        if resolution_result.profile.lei:
            gleif_finding = await build_finding_record(
                catalog=catalog,
                finding_id="gleif_lei",
                source_id="gleif",
                category="identity",
                summary=f"LEI found: {resolution_result.profile.lei} ({resolution_result.profile.legal_name})",
                raw_data={
                    "lei": resolution_result.profile.lei,
                    "legal_name": resolution_result.profile.legal_name,
                },
                timestamp=timestamp,
                indicator_ids=["T1_CLEAR"],
                theme_tags=["T1"],
            )
            await assessment_store.persist("findings", "gleif_lei", gleif_finding.model_dump())
        else:
            gleif_finding = await build_finding_record(
                catalog=catalog,
                finding_id="gleif_none",
                source_id="gleif",
                category="identity",
                summary="No LEI found for entity",
                raw_data={"status": "not_found"},
                timestamp=timestamp,
                status="negative",
                indicator_ids=["T1_NO_LEI"],
                theme_tags=["T1"],
            )
            await assessment_store.persist("findings", "gleif_none", gleif_finding.model_dump())

        # Pre-persist OpenSanctions screening hits
        screening = resolution_result.profile.screening
        if screening and screening.matches:
            exact_match_count = 0
            for i, match in enumerate(screening.matches):
                topics = match.topics or []
                if any(t in topics for t in ("sanction", "debarment")):
                    indicator = "T2_FUZZY_HIGH" if match.score >= 0.80 else "T2_FUZZY_PARTIAL"
                    opensanctions_theme_tags = ["T2"]
                    category = "sanctions"
                elif "role.pep" in topics:
                    indicator = "T1_PEP_HIT"
                    opensanctions_theme_tags = ["T1"]
                    category = "pep"
                else:
                    indicator = "T2_FUZZY_PARTIAL"
                    opensanctions_theme_tags = ["T2"]
                    category = "watchlist"
                entity_url = (
                    f"https://opensanctions.org/entities/{match.opensanctions_id}/"
                    if match.opensanctions_id else None
                )
                opensanctions_finding = await build_finding_record(
                    catalog=catalog,
                    finding_id=f"opensanctions_{i}",
                    source_id="opensanctions",
                    category=category,
                    summary=f"OpenSanctions match: {match.name} (score={match.score}, status={match.match_status})",
                    raw_data={
                        "opensanctions_id": match.opensanctions_id,
                        "name": match.name,
                        "score": match.score,
                        "match_status": match.match_status,
                        "topics": topics,
                        "datasets": match.datasets or [],
                    },
                    confidence=match.score,
                    timestamp=timestamp,
                    status=match.match_status,
                    source_url=entity_url,
                    indicator_ids=[indicator],
                    theme_tags=opensanctions_theme_tags,
                )
                await assessment_store.persist("findings", f"opensanctions_{i}", opensanctions_finding.model_dump())

                # Track exact sanctions matches for short-circuit
                if match.score >= 0.99 and match.match_status == "confirmed":
                    if any(t in topics for t in ("sanction", "debarment")):
                        exact_match_count += 1

            # Short-circuit: single unambiguous exact match
            if exact_match_count == 1 and len(screening.matches) == 1:
                short_circuit = True
                logger.info(
                    "Short-circuit: single exact sanctions match (score >= 99) for %s",
                    state["supplier_name"],
                )

        # Handle OpenSanctions-down degradation
        if "opensanctions" in failed_sources:
            await assessment_store.persist("failed_sources", "opensanctions", {
                "source": "opensanctions",
                "reason": "unreachable",
            })
            logger.warning(
                "OpenSanctions unreachable -- degraded screening (PEP/Interpol not checked)"
            )

    except Exception:
        logger.warning("Entity resolution failed", exc_info=True)
        failed_sources = list(set(failed_sources + ["gleif", "opensanctions"]))
        await assessment_store.persist("failed_sources", "opensanctions", {
            "source": "opensanctions",
            "reason": "resolution_failed",
        })
    finally:
        if owns_client:
            await client.aclose()

    return entity_profile, short_circuit, failed_sources


# ---------------------------------------------------------------------------
# Main pre-compute function
# ---------------------------------------------------------------------------

async def run_pre_compute(
    state: PipelineState,
    *,
    assessment_store: Any,
    reference_data: Any,
    http_client: httpx.AsyncClient | None = None,
    run_context: Any | None = None,
    event_sink: Any = None,
) -> dict:
    """Run all deterministic lookups before any LLM agent.

    Concurrent workstreams:
    1. Country/curated index lookups (CPI, EPI, ITUC, GSI, TIP, WGI, child labor)
    2. Entity resolution + screening via resolve_entity()

    Args:
        state: Current pipeline state.
        assessment_store: AssessmentStore for mutable state writes.
        reference_data: ReferenceDataProvider for country index reads.
        http_client: Optional shared httpx client.
        run_context: Optional RunContext for config snapshot access.

    Returns:
        Partial PipelineState dict with entity_profile, short_circuit, metadata.
    """
    t0 = time.monotonic()
    run_id = state.get("metadata", {}).get("run_id", "")
    if event_sink:
        await event_sink.emit(NodeStarted(run_id=run_id, node_name="pre_compute"))
    _ts = datetime.now(timezone.utc).isoformat()
    iso2 = state["supplier_country"].strip().upper()

    # Resolve source catalog for build_finding_record
    if run_context is not None:
        catalog = run_context.config_snapshot.source_catalog
    else:
        # Fallback: load from reference_data provider (legacy path)
        catalog = None

    # Persist pipeline_input for report rendering
    try:
        await assessment_store.save_pipeline_input(PipelineInput(
            supplier_name=state["supplier_name"],
            country=state["supplier_country"],
            sector=state["supplier_sector"],
        ))
    except Exception:
        logger.warning("Pipeline input persistence failed", exc_info=True)

    # Run country lookups and entity resolution concurrently
    country_result, entity_result = await asyncio.gather(
        _persist_country_findings(assessment_store, reference_data, catalog, iso2, _ts),
        _run_entity_resolution(state, assessment_store, catalog, http_client, _ts, run_context),
        return_exceptions=True,
    )

    # Handle country result
    country_count = 0
    if isinstance(country_result, BaseException):
        logger.warning("Country findings failed: %s", country_result)
    else:
        country_count = country_result

    # Handle entity result
    entity_profile: dict[str, Any] = {}
    short_circuit = False
    all_failed: list[str] = []

    if isinstance(entity_result, BaseException):
        logger.warning("Entity resolution failed: %s", entity_result)
        all_failed = ["gleif", "opensanctions"]
        await assessment_store.persist("failed_sources", "opensanctions", {
            "source": "opensanctions",
            "reason": "resolution_failed",
        })
    else:
        entity_profile, short_circuit, all_failed = entity_result

    elapsed = time.monotonic() - t0

    # Count sanctions and PEP hits from entity_profile screening
    sanctions_hit_count = 0
    pep_hit_count = 0
    screening = entity_profile.get("screening") or {}
    screening_matches = screening.get("matches", []) if isinstance(screening, dict) else []
    for match in screening_matches:
        topics = match.get("topics", []) if isinstance(match, dict) else []
        if any(t in topics for t in ("sanction", "debarment")):
            sanctions_hit_count += 1
        if "role.pep" in topics:
            pep_hit_count += 1

    if event_sink:
        await event_sink.emit(RunWarning(
            run_id=run_id,
            message="Pre-compute complete",
            context={
                "country_indicators": country_count,
                "sanctions_hits": sanctions_hit_count,
                "pep_hits": pep_hit_count,
                "short_circuit": short_circuit,
            },
        ))

    return {
        "entity_profile": entity_profile,
        "short_circuit": short_circuit,
        "loop_count": 0,
        "metadata": {
            **state.get("metadata", {}),
            "failed_sources": all_failed,
            "pre_compute_timing": round(elapsed, 3),
            "pre_compute_country_count": country_count,
        },
    }
