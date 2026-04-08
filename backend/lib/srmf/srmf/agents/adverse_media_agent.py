"""Adverse media sub-agent wrapper -- searches for T3_ALLEGATION, T4_INCIDENT, T5_CORRUPTION.

Runs in parallel with the disclosure agent via LangGraph fan-out.
Returns ONLY unique PipelineState keys (adverse_media_done, adverse_media_timing)
to avoid InvalidUpdateError on parallel fan-in.
Findings are persisted to the store, not returned via state.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from srmf import config
from srmf.agents.middleware import create_managed_agent as create_agent
from srmf.agents.context import build_adverse_media_task_list, build_findings_summary
from srmf.agents.prompts import load_prompt
from srmf.agents.runner import AgentContext, AgentRunSpec, AgentRunner, Invocation
from srmf.agents.state import PipelineState
from srmf.events import NodeStarted
from srmf.observability import UsageTracker
from srmf.tools.budget import ExternalCallBudget, apply_budget
from srmf.tools.registry import Toolsets

logger = logging.getLogger(__name__)



async def run_adverse_media(
    state: PipelineState,
    *,
    toolsets: Toolsets,
    assessment_store: Any,
    llm_factory: Any,
    run_context: Any | None = None,
    event_sink: Any = None,
) -> dict:
    """Execute the adverse media sub-agent and return unique state keys.

    Returns ONLY adverse_media_done and adverse_media_timing to avoid
    key overlap with the parallel disclosure agent.

    Args:
        state: Current pipeline state.
        toolsets: Tool collections for all agents.
        assessment_store: AssessmentStore for persisting findings.
        llm_factory: Callable (agent_name: str) -> ChatOpenAI.
        run_context: Optional RunContext for prompt snapshot access.

    Returns:
        Dict with adverse_media_done (bool) and adverse_media_timing (float).
    """
    t0 = time.monotonic()
    tracker: UsageTracker | None = (
        state.get("metadata", {}).get("usage_tracker")
    )

    run_id = state.get("metadata", {}).get("run_id", "")
    if event_sink:
        await event_sink.emit(NodeStarted(run_id=run_id, node_name="adverse_media"))
    budget = ExternalCallBudget(config.ADVERSE_MEDIA_EXTERNAL_BUDGET)

    # Extract prompt_snapshot if run_context available
    prompt_snapshot = run_context.prompt_snapshot if run_context else None

    async def _build_initial(ctx: AgentContext) -> Invocation:
        summary = await build_findings_summary(ctx.assessment_store)
        task_list = await build_adverse_media_task_list(
            ctx.assessment_store, ctx.state["supplier_name"],
        )
        variables = {
            "supplier_name": ctx.state["supplier_name"],
            "supplier_country": ctx.state["supplier_country"],
            "supplier_sector": ctx.state["supplier_sector"],
            "existing_findings_summary": summary,
        }
        prompt = load_prompt("adverse_media", variables, prompt_snapshot=prompt_snapshot)
        llm = ctx.llm_factory("adverse_media")
        tools = apply_budget(ctx.toolsets.adverse_media, budget)
        agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=prompt,
            name="adverse_media",
        )
        user_msg = (
            f"Search for adverse media about {ctx.state['supplier_name']} "
            f"({ctx.state['supplier_country']}, {ctx.state['supplier_sector']}).\n\n"
            f"{task_list}"
        )
        return Invocation(
            agent=agent,
            user_message=user_msg,
            recursion_limit=config.ADVERSE_MEDIA_MAX_STEPS,
        )

    async def _build_fallback(ctx: AgentContext, failed_inv: Invocation, exc: Exception) -> Invocation:
        summary = await build_findings_summary(ctx.assessment_store)
        variables = {
            "supplier_name": ctx.state["supplier_name"],
            "supplier_country": ctx.state["supplier_country"],
            "supplier_sector": ctx.state["supplier_sector"],
            "existing_findings_summary": summary,
        }
        prompt = load_prompt("adverse_media", variables, prompt_snapshot=prompt_snapshot)
        llm = ctx.llm_factory(config.LLM_FALLBACK_MODEL)
        agent = create_agent(
            model=llm,
            tools=ctx.toolsets.adverse_media,
            system_prompt=prompt,
            name="adverse_media",
        )
        return Invocation(
            agent=agent,
            user_message=failed_inv.user_message,
            recursion_limit=config.ADVERSE_MEDIA_MAX_STEPS,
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
        name="adverse_media",
        build_initial=_build_initial,
        build_fallback=_build_fallback,
        fallback_model=config.LLM_FALLBACK_MODEL,
    )
    await AgentRunner.run(spec, ctx)

    elapsed = time.monotonic() - t0

    # Return ONLY unique state keys -- findings are in the store
    return {
        "adverse_media_done": True,
        "adverse_media_timing": round(elapsed, 3),
    }
