"""Identity sub-agent wrapper -- disambiguates entity, discovers directors/BOs, screens new persons.

Reads entity profile + screening results from store (persisted by pre-compute),
disambiguates OC matches, discovers directors/BOs, screens new persons only.
Sets rejected OpenSanctions matches to status:'rejected' in store and updates entity
profile with confirmed match details.  After the agent finishes, any discovered
subsidiaries are screened against OpenSanctions deterministically.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from srmf import config
from srmf.agents.middleware import create_managed_agent as create_agent
from srmf.agents.context import build_findings_summary, build_identity_task_list
from srmf.agents.prompts import load_prompt
from srmf.agents.runner import AgentContext, AgentRunSpec, AgentRunner, Invocation
from srmf.agents.state import PipelineState
from srmf.events import NodeStarted
from srmf.observability import UsageTracker
from srmf.tools.budget import ExternalCallBudget, apply_budget
from srmf.tools.entity_config import EntityResolutionConfig, load_entity_resolution_config
from srmf.tools.findings import build_finding_record
from srmf.tools.opensanctions import OpenSanctionsMatchTool
from srmf.tools.models import OpenSanctionsMatchInput
from srmf.tools.registry import Toolsets

logger = logging.getLogger(__name__)



async def run_identity(
    state: PipelineState,
    *,
    toolsets: Toolsets,
    assessment_store: Any,
    llm_factory: Any,
    http_client: Any = None,
    run_context: Any | None = None,
    event_sink: Any = None,
) -> dict:
    """Execute the identity sub-agent and return a PipelineState update dict.

    Args:
        state: Current pipeline state.
        toolsets: Tool collections for all agents.
        assessment_store: AssessmentStore for reading/writing findings and entity profile.
        llm_factory: Callable (agent_name: str) -> ChatOpenAI.
        http_client: Unused (kept for signature compat with graph wiring).
        run_context: Optional RunContext for prompt snapshot access.

    Returns:
        Partial PipelineState dict with entity_profile, identified_persons,
        and identity_timing in metadata.
    """
    t0 = time.monotonic()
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
    tracker: UsageTracker | None = (
        state.get("metadata", {}).get("usage_tracker")
    )

    run_id = state.get("metadata", {}).get("run_id", "")
    if event_sink:
        await event_sink.emit(NodeStarted(run_id=run_id, node_name="identity"))

    budget = ExternalCallBudget(config.IDENTITY_EXTERNAL_BUDGET)

    # Extract prompt_snapshot if run_context available
    prompt_snapshot = run_context.prompt_snapshot if run_context else None

    # Snapshot original needs_review IDs before agent runs (for verification gate)
    pre_profile = await assessment_store.entity_profile() or {}
    pre_screening = pre_profile.get("screening") or {}
    original_review_ids = frozenset(
        m.get("opensanctions_id", "")
        for m in pre_screening.get("matches", [])
        if m.get("match_status") == "needs_review"
    )

    async def _build_initial(ctx: AgentContext) -> Invocation:
        summary = await build_findings_summary(ctx.assessment_store)
        task_list = await build_identity_task_list(
            ctx.assessment_store, ctx.state["supplier_name"],
        )
        mode = er_config.disambiguation.mode
        score_margin = er_config.disambiguation.score_margin
        variables = {
            "supplier_name": ctx.state["supplier_name"],
            "supplier_country": ctx.state["supplier_country"],
            "supplier_sector": ctx.state["supplier_sector"],
            "existing_findings_summary": summary,
            "disambiguation_mode": mode,
            "disambiguation_score_margin": str(score_margin),
        }
        prompt = load_prompt("identity", variables, prompt_snapshot=prompt_snapshot)
        llm = ctx.llm_factory("identity")
        tools = apply_budget(ctx.toolsets.identity, budget)
        agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=prompt,
            name="identity",
        )
        user_msg = (
            f"Verify and enrich entity identity for {ctx.state['supplier_name']}.\n\n"
            f"{task_list}"
        )
        return Invocation(
            agent=agent,
            user_message=user_msg,
            recursion_limit=config.IDENTITY_MAX_STEPS,
        )

    async def _build_fallback(ctx: AgentContext, failed_inv: Invocation, exc: Exception) -> Invocation:
        summary = await build_findings_summary(ctx.assessment_store)
        mode = er_config.disambiguation.mode
        score_margin = er_config.disambiguation.score_margin
        variables = {
            "supplier_name": ctx.state["supplier_name"],
            "supplier_country": ctx.state["supplier_country"],
            "supplier_sector": ctx.state["supplier_sector"],
            "existing_findings_summary": summary,
            "disambiguation_mode": mode,
            "disambiguation_score_margin": str(score_margin),
        }
        prompt = load_prompt("identity", variables, prompt_snapshot=prompt_snapshot)
        llm = ctx.llm_factory(config.LLM_FALLBACK_MODEL)
        agent = create_agent(
            model=llm,
            tools=ctx.toolsets.identity,
            system_prompt=prompt,
            name="identity",
        )
        return Invocation(
            agent=agent,
            user_message=failed_inv.user_message,
            recursion_limit=config.IDENTITY_MAX_STEPS,
        )

    ctx = AgentContext(
        state=state,
        toolsets=toolsets,
        assessment_store=assessment_store,
        llm_factory=llm_factory,
        event_sink=event_sink,
        tracker=tracker,
    )
    spec = AgentRunSpec(
        name="identity",
        build_initial=_build_initial,
        build_fallback=_build_fallback,
        fallback_model=config.LLM_FALLBACK_MODEL,
    )
    await AgentRunner.run(spec, ctx)

    # Read results from store
    entity_profile = await assessment_store.entity_profile() or {}
    identified_persons = await assessment_store.fetch_all("identified_persons")

    # Verify all needs_review matches were dispositioned (using pre-agent snapshot)
    await _verify_dispositions(assessment_store, original_review_ids)

    # Screen discovered subsidiaries against OpenSanctions
    subsidiaries = entity_profile.get("subsidiaries", [])
    catalog = _get_catalog(run_context)
    logger.info(
        "Subsidiary screening check: %d subsidiaries, http_client=%s, catalog=%s",
        len(subsidiaries), type(http_client).__name__, type(catalog).__name__,
    )
    if subsidiaries and http_client is not None and catalog is not None:
        upgrades = await _screen_subsidiaries(
            subsidiaries,
            state["supplier_country"],
            http_client,
            assessment_store,
            catalog,
            er_config,
        )
        if upgrades:
            _upgrade_screening_matches(entity_profile, upgrades, er_config)
            await assessment_store.save_entity_profile(entity_profile)
    elif subsidiaries:
        logger.warning(
            "Skipping subsidiary screening: http_client=%s, catalog=%s",
            http_client is not None, catalog is not None,
        )

    elapsed = time.monotonic() - t0

    return {
        "entity_profile": entity_profile,
        "identified_persons": identified_persons,
        "metadata": {
            **state.get("metadata", {}),
            "identity_timing": round(elapsed, 3),
        },
    }


def _get_catalog(run_context: Any | None) -> Any:
    """Extract SourceTrustCatalog from run_context."""
    if run_context is not None:
        return run_context.config_snapshot.source_catalog
    return None


async def _verify_dispositions(
    assessment_store: Any,
    original_review_ids: frozenset[str],
) -> None:
    """Check that every pre-agent needs_review match was dispositioned.

    Uses the original set of needs_review IDs captured before the agent ran,
    not the post-agent entity_profile (which the agent could have mutated).
    Logs warnings for undispositioned matches.
    """
    if not original_review_ids:
        return

    dispositions = await assessment_store.fetch_all("screening_dispositions")
    dispositioned_ids = set(dispositions.keys())

    for entity_id in original_review_ids:
        if entity_id not in dispositioned_ids:
            logger.warning(
                "UNDISPOSITIONED screening match: %s — agent did not call "
                "resolve_screening_match for this needs_review match.",
                entity_id,
            )


def _upgrade_screening_matches(
    entity_profile: dict,
    upgrades: dict[str, dict],
    er_config: EntityResolutionConfig,
) -> None:
    """Replace screening matches with higher-score subsidiary direct hits.

    For each entity ID in *upgrades*, if it exists in entity_profile.screening.matches,
    replace the match object entirely. If it doesn't exist, append it.
    Recompute confirmed_count, review_count, and needs_human_review.
    """
    screening = entity_profile.get("screening")
    if screening is None:
        return

    matches = screening.get("matches", [])
    existing_ids = {m["opensanctions_id"]: i for i, m in enumerate(matches)}

    for entity_id, new_match in upgrades.items():
        if entity_id in existing_ids:
            old = matches[existing_ids[entity_id]]
            # Never downgrade a match already confirmed (e.g., by disposition tool)
            if old["match_status"] == "confirmed" and new_match.get("score", 0) < old["score"]:
                logger.info(
                    "Skipping downgrade of confirmed match %s: %.3f -> %.3f",
                    entity_id, old["score"], new_match["score"],
                )
                continue
            logger.info(
                "Upgrading screening match %s: score %.3f (%s) -> %.3f (%s)",
                entity_id, old["score"], old["match_status"],
                new_match["score"], new_match["match_status"],
            )
            matches[existing_ids[entity_id]] = new_match
        else:
            matches.append(new_match)

    # Recompute counts
    confirmed = sum(1 for m in matches if m["match_status"] == "confirmed")
    review = sum(1 for m in matches if m["match_status"] == "needs_review")
    screening["matches"] = matches
    screening["confirmed_count"] = confirmed
    screening["review_count"] = review
    screening["needs_human_review"] = review > 0


async def _screen_subsidiaries(
    subsidiaries: list[dict],
    parent_country: str,
    http_client: httpx.AsyncClient,
    assessment_store: Any,
    catalog: Any,
    er_config: EntityResolutionConfig,
) -> dict[str, dict]:
    """Screen each subsidiary against OpenSanctions and persist findings.

    Runs after the identity agent finishes so that subsidiary names
    discovered during research get deterministic sanctions screening.

    Returns:
        Dict mapping opensanctions_id -> ScreeningMatch dict for matches
        that should upgrade existing screening entries.
    """
    tool = OpenSanctionsMatchTool(http_client, er_config=er_config)
    timestamp = datetime.now(timezone.utc).isoformat()
    upgrades: dict[str, dict] = {}

    for i, sub in enumerate(subsidiaries):
        name = sub.get("name", "").strip()
        if not name:
            continue
        country = sub.get("country") or parent_country

        try:
            result = await tool.run(
                OpenSanctionsMatchInput(name=name, country=country)
            )
        except Exception as exc:
            logger.warning("Subsidiary screening failed for %s: %s", name, exc)
            continue

        if not result.ok or not result.data or not result.data.matches:
            continue

        for j, match in enumerate(result.data.matches):
            score_pct = match.score * 100
            if score_pct >= er_config.thresholds.confirmed:
                match_status = "confirmed"
            else:
                match_status = "needs_review"

            topics = match.topics or []
            if any(t in topics for t in ("sanction", "debarment")):
                indicator = "T2_FUZZY_HIGH" if match.score >= 0.80 else "T2_FUZZY_PARTIAL"
                theme_tags = ["T2"]
                category = "sanctions"
            elif "role.pep" in topics:
                indicator = "T1_PEP_HIT"
                theme_tags = ["T1"]
                category = "pep"
            else:
                indicator = "T2_FUZZY_PARTIAL"
                theme_tags = ["T2"]
                category = "watchlist"

            entity_url = (
                f"https://opensanctions.org/entities/{match.opensanctions_id}/"
                if match.opensanctions_id else None
            )
            finding_id = f"subsidiary_screen_{i}_{j}"
            finding = await build_finding_record(
                catalog=catalog,
                finding_id=finding_id,
                source_id="opensanctions",
                category=category,
                summary=(
                    f"Subsidiary screening: {match.name} "
                    f"(subsidiary of assessed entity: {name}, "
                    f"score={match.score}, status={match_status})"
                ),
                raw_data={
                    "opensanctions_id": match.opensanctions_id,
                    "name": match.name,
                    "score": match.score,
                    "match_status": match_status,
                    "topics": topics,
                    "datasets": match.datasets or [],
                    "subsidiary_name": name,
                    "subsidiary_country": country,
                },
                confidence=match.score,
                timestamp=timestamp,
                status=match_status,
                source_url=entity_url,
                indicator_ids=[indicator],
                theme_tags=theme_tags,
            )
            await assessment_store.persist(
                "findings", finding_id, finding.model_dump()
            )
            logger.info(
                "Subsidiary screen: %s -> %s (indicators=%s)",
                name, match.name, finding.indicator_ids,
            )

            # Track upgrade for screening matches (keep best score per entity)
            entity_id = match.opensanctions_id
            if entity_id:
                existing = upgrades.get(entity_id)
                if existing is None or match.score > existing["score"]:
                    upgrades[entity_id] = {
                        "opensanctions_id": entity_id,
                        "name": match.name,
                        "score": match.score,
                        "score_basis": ["name_match"],
                        "match_status": match_status,
                        "topics": topics,
                        "datasets": match.datasets or [],
                    }

    return upgrades
