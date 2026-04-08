"""Narrative agent wrapper -- bridges ReAct agent loop to PipelineState.

For the normal path: creates a fresh agent per call, invokes it, reads
report from AssessmentStore (not from agent return), and returns a partial
PipelineState update dict with report_markdown and report_json.

Termination condition: save_report must be called.  If the agent
finishes without calling it, the wrapper replays from the last checkpoint
with a nudge message (the agent retains full context from its original run).

For the short-circuit path: directly calls RenderSanctionsAlertTool
(no LLM needed -- sanctions alert is a pure template render).
"""
from __future__ import annotations

import logging
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError

from srmf import config
from srmf.agents.middleware import create_managed_agent as create_agent
from srmf.agents.prompts import load_prompt
from srmf.agents.runner import AgentContext, AgentRunSpec, AgentRunner, Invocation
from srmf.agents.state import PipelineState
from srmf.events import NodeStarted, RunWarning
from srmf.observability import AgentCallback, UsageTracker
from srmf.tools.models import SanctionsAlertInput
from srmf.tools.report import RenderSanctionsAlertTool
from srmf.tools.registry import Toolsets

logger = logging.getLogger(__name__)

_RENDER_NUDGE = (
    "You finished writing the narrative but did NOT call save_report. "
    "The report is NOT SAVED unless you call save_report NOW. "
    "Call save_report with the narratives and executive summary."
)


async def run_narrative(
    state: PipelineState,
    *,
    toolsets: Toolsets,
    assessment_store: Any,
    llm_factory: Any,
    run_context: Any | None = None,
    event_sink: Any = None,
) -> dict:
    """Execute the narrative agent and return a PipelineState update dict.

    If short_circuit is True, renders a sanctions alert report directly
    (no LLM agent needed). Otherwise, runs the full narrative agent.

    Args:
        state: Current pipeline state.
        toolsets: Tool collections for all agents.
        assessment_store: AssessmentStore instance for reading report data.
        llm_factory: Callable (agent_name: str) -> ChatOpenAI.
        run_context: Optional RunContext for prompt snapshot access.

    Returns:
        Partial PipelineState dict with report_markdown and report_json.
    """
    # Short-circuit path: sanctions alert (no LLM)
    if state.get("short_circuit"):
        return await _render_sanctions_alert(assessment_store)

    # Normal path: full narrative agent
    return await _run_narrative_agent(
        state, toolsets=toolsets, assessment_store=assessment_store,
        llm_factory=llm_factory, run_context=run_context,
        event_sink=event_sink,
    )


async def _render_sanctions_alert(assessment_store: Any) -> dict:
    """Render sanctions alert report directly, bypassing LLM agent."""
    tool = RenderSanctionsAlertTool(store=assessment_store)
    result = await tool.run(SanctionsAlertInput())

    if not result.ok:
        logger.warning("Sanctions alert render failed: %s", result.error)
        return {
            "report_markdown": "",
            "report_json": {},
        }

    return {
        "report_markdown": result.data.markdown,
        "report_json": result.data.json_data,
    }


async def _run_narrative_agent(
    state: PipelineState,
    *,
    toolsets: Toolsets,
    assessment_store: Any,
    llm_factory: Any,
    run_context: Any | None = None,
    event_sink: Any = None,
) -> dict:
    """Run the full narrative LLM agent for normal (non-short-circuit) path.

    Termination condition: save_report must be called.  If the agent
    finishes without calling it, replays from checkpoint with a nudge.
    """
    tracker: UsageTracker | None = (
        state.get("metadata", {}).get("usage_tracker")
    )

    run_id = state.get("metadata", {}).get("run_id", "")
    if event_sink:
        await event_sink.emit(NodeStarted(run_id=run_id, node_name="narrative"))

    # Extract prompt_snapshot if run_context available
    prompt_snapshot = run_context.prompt_snapshot if run_context else None

    # Checkpointer enables replay-with-nudge when save_report is missed.
    checkpointer = InMemorySaver()
    thread_id = f"narrative_{run_id}"

    async def _build_initial(ctx: AgentContext) -> Invocation:
        prompt = load_prompt("narrative", {}, prompt_snapshot=prompt_snapshot)
        llm = ctx.llm_factory("narrative")
        agent = create_agent(
            model=llm,
            tools=ctx.toolsets.narrative,
            system_prompt=prompt,
            name="narrative",
            checkpointer=checkpointer,
        )
        user_msg = (
            f"Generate a risk assessment report for {ctx.state['supplier_name']} "
            f"({ctx.state['supplier_country']}, {ctx.state['supplier_sector']})."
        )
        return Invocation(
            agent=agent,
            user_message=user_msg,
            recursion_limit=config.NARRATIVE_MAX_STEPS,
            thread_id=thread_id,
        )

    async def _build_fallback(ctx: AgentContext, failed_inv: Invocation, exc: Exception) -> Invocation:
        nonlocal checkpointer
        checkpointer = InMemorySaver()  # fresh checkpointer for fallback agent
        prompt = load_prompt("narrative", {}, prompt_snapshot=prompt_snapshot)
        agent = create_agent(
            model=ctx.llm_factory(config.LLM_FALLBACK_MODEL),
            tools=ctx.toolsets.narrative,
            system_prompt=prompt,
            name="narrative",
            checkpointer=checkpointer,
        )
        return Invocation(
            agent=agent,
            user_message=failed_inv.user_message,
            recursion_limit=config.NARRATIVE_MAX_STEPS,
            thread_id=thread_id,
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
        name="narrative",
        build_initial=_build_initial,
        build_fallback=_build_fallback,
        fallback_model=config.LLM_FALLBACK_MODEL,
    )
    inv = await AgentRunner.run(spec, ctx)

    # --- Termination check: save_report must have been called ---
    report_data = await assessment_store.report()

    if report_data is None:
        logger.warning(
            "Narrative agent did not call save_report. "
            "Replaying from checkpoint with nudge."
        )
        nudge_cb = AgentCallback("narrative_nudge", event_sink=event_sink, run_id=run_id, tracker=tracker)
        try:
            await AgentRunner.replay(
                inv, _RENDER_NUDGE,
                callbacks=[nudge_cb],
                recursion_limit=10,
            )
        except GraphRecursionError:
            logger.warning("Narrative nudge replay hit recursion limit. Checking store anyway.")

        # Final check
        report_data = await assessment_store.report()

    if report_data is None:
        logger.error(
            "Narrative agent failed to save report even after nudge. "
            "Pipeline cannot produce a report."
        )
        if event_sink:
            await event_sink.emit(RunWarning(
                run_id=run_id,
                message="Report missing from store after narrative replay",
                context={},
            ))
        return {
            "report_markdown": "",
            "report_json": {},
        }

    # Markdown is persisted separately from the JSON report
    report_markdown = await assessment_store.fetch("report", "markdown") or ""
    return {
        "report_markdown": report_markdown,
        "report_json": report_data,
    }
