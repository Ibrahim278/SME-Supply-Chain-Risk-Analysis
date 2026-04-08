"""Research agent wrapper -- bridges ReAct agent loop to PipelineState.

Creates a fresh agent per call, invokes it, reads results from AssessmentStore
(not from agent return), and returns a partial PipelineState update dict.

Pre-compute node handles entity resolution and country data lookups.
Research agent reads from store (populated by pre_compute) and focuses
on LLM-driven web research.
"""
from __future__ import annotations

import logging
from typing import Any

from srmf import config
from srmf.agents.middleware import create_managed_agent as create_agent
from srmf.agents.context import build_findings_summary
from srmf.agents.prompts import load_prompt
from srmf.agents.runner import AgentContext, AgentRunSpec, AgentRunner, Invocation
from srmf.agents.state import PipelineState
from srmf.events import NodeStarted
from srmf.observability import UsageTracker
from srmf.tools.entity_config import (
    EntityResolutionConfig,
    load_entity_resolution_config,
)
from srmf.tools.registry import Toolsets

logger = logging.getLogger(__name__)


# Backward-compat alias -- callers that import _build_findings_summary from here
# will still work, but the canonical location is srmf.agents.context.
_build_findings_summary = build_findings_summary


async def _build_research_prompt(
    state: PipelineState,
    assessment_store: Any,
    er_config: EntityResolutionConfig | None = None,
    *,
    config_dir: Any = None,
    prompt_snapshot: Any = None,
) -> str:
    """Build the full research agent system prompt with context injection."""
    er_config = er_config or load_entity_resolution_config()

    variables: dict[str, Any] = {
        "supplier_name": state["supplier_name"],
        "supplier_country": state["supplier_country"],
        "supplier_sector": state["supplier_sector"],
        "research_gaps": "",
        "existing_findings_summary": "",
    }

    if state["loop_count"] > 0:
        # Second pass: inject findings summary and research gaps
        summary = await _build_findings_summary(assessment_store)
        variables["existing_findings_summary"] = summary

        gaps = state.get("research_gaps", [])
        if gaps:
            variables["research_gaps"] = (
                "RESEARCH GAPS (focus on these):\n"
                + "\n".join(f"- {g}" for g in gaps)
            )
    else:
        # First pass: if Mode A pre-resolution succeeded, show what we have
        summary = await _build_findings_summary(assessment_store)
        if summary:
            variables["existing_findings_summary"] = summary

    prompt = load_prompt("research", variables, config_dir=config_dir, prompt_snapshot=prompt_snapshot)

    # Inject OC disambiguation config
    mode = er_config.disambiguation.mode
    score_margin = er_config.disambiguation.score_margin
    prompt += (
        f"\n\nOC Disambiguation: mode={mode}, score_margin={score_margin}. "
        "When investigating OpenCorporates leads: if mode is 'top_match_wins', "
        "investigate the best name-similarity match first (use thefuzz "
        "token_sort_ratio), use others as fallback. If mode is 'needs_review', "
        "investigate multiple leads and flag ambiguity (status=needs_review). "
        "For GLEIF+OC overlap, match by name similarity >= 85."
    )

    return prompt


async def run_research(
    state: PipelineState,
    *,
    toolsets: Toolsets,
    assessment_store: Any,
    llm_factory: Any,
    run_context: Any | None = None,
    event_sink: Any = None,
) -> dict:
    """Execute the research agent and return a PipelineState update dict.

    Pre-compute node handles entity resolution and country data lookups.
    Research agent reads from store (populated by pre_compute) and focuses
    on LLM-driven web research.

    Args:
        state: Current pipeline state.
        toolsets: Tool collections for all agents.
        assessment_store: AssessmentStore for reading/writing findings.
        llm_factory: Callable (agent_name: str) -> ChatOpenAI.
        run_context: Optional RunContext for prompt snapshot access.

    Returns:
        Partial PipelineState dict with findings, entity_profile,
        identified_persons, metadata, loop_count, research_gaps.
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

    tracker: UsageTracker | None = (
        state.get("metadata", {}).get("usage_tracker")
    )

    # Extract prompt_snapshot if run_context available
    prompt_snapshot = run_context.prompt_snapshot if run_context else None

    run_id = state.get("metadata", {}).get("run_id", "")
    if event_sink:
        await event_sink.emit(NodeStarted(run_id=run_id, node_name="research"))

    # Pre-compute already handled entity resolution and country data.
    # Research agent reads from store and focuses on web research.

    async def _build_initial(ctx: AgentContext) -> Invocation:
        prompt = await _build_research_prompt(ctx.state, ctx.assessment_store, er_config, prompt_snapshot=prompt_snapshot)
        llm = ctx.llm_factory("research")
        agent = create_agent(
            model=llm,
            tools=ctx.toolsets.research,
            system_prompt=prompt,
            name="research",
        )
        user_msg = (
            f"Assess supplier: {ctx.state['supplier_name']} in "
            f"{ctx.state['supplier_country']}, sector: {ctx.state['supplier_sector']}"
        )
        if ctx.state["loop_count"] > 0:
            user_msg = (
                "This is pass 2. Focus on the gaps below. "
                "Do not repeat completed research.\n\n" + user_msg
            )
        return Invocation(
            agent=agent,
            user_message=user_msg,
            recursion_limit=config.RESEARCH_MAX_STEPS,
        )

    async def _build_fallback(ctx: AgentContext, failed_inv: Invocation, exc: Exception) -> Invocation:
        # Rebuild prompt with current store state
        prompt = await _build_research_prompt(ctx.state, ctx.assessment_store, er_config, prompt_snapshot=prompt_snapshot)
        from srmf import config as _config
        fallback_llm = ctx.llm_factory(_config.LLM_FALLBACK_MODEL)
        agent = create_agent(
            model=fallback_llm,
            tools=ctx.toolsets.research,
            system_prompt=prompt,
            name="research",
        )
        # Tell fallback agent what's already done
        findings_so_far = await ctx.assessment_store.fetch_all("findings")
        if findings_so_far:
            user_msg = (
                f"Continue assessing supplier: {ctx.state['supplier_name']} in "
                f"{ctx.state['supplier_country']}, sector: {ctx.state['supplier_sector']}. "
                f"Previous agent saved {len(findings_so_far)} findings before failing. "
                f"Check existing findings in store before doing new research — "
                f"do not duplicate completed work."
            )
        else:
            user_msg = failed_inv.user_message
        return Invocation(
            agent=agent,
            user_message=user_msg,
            recursion_limit=_config.RESEARCH_MAX_STEPS,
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
        name="research",
        build_initial=_build_initial,
        build_fallback=_build_fallback,
        fallback_model=config.LLM_FALLBACK_MODEL,
    )
    await AgentRunner.run(spec, ctx)

    # --- Read results from store (NOT from agent return) ---
    findings = await assessment_store.fetch_all("findings")
    entity_profile = await assessment_store.entity_profile() or {}
    identified_persons = await assessment_store.fetch_all("identified_persons")

    # --- Read failed_sources from store ---
    stored_failures = await assessment_store.fetch_all("failed_sources")
    prior_failed = state.get("metadata", {}).get("failed_sources", [])
    all_failed = list(set(
        list(stored_failures.keys()) + prior_failed
    ))

    # --- Compute delta metadata ---
    prev_findings = state.get("findings", {})
    new_finding_ids = [fid for fid in findings if fid not in prev_findings]
    findings_changed = len(new_finding_ids) > 0

    return {
        "findings": findings,
        "entity_profile": entity_profile,
        "identified_persons": identified_persons,
        "metadata": {
            **state.get("metadata", {}),
            "failed_sources": all_failed,
            "new_finding_ids": new_finding_ids,
            "findings_changed": findings_changed,
            "finding_count": len(findings),
        },
        "loop_count": state["loop_count"] + 1,
        "research_gaps": [],  # CRITICAL: always reset gaps
    }
