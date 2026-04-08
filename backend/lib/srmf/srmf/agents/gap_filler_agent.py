"""Gap-filler sub-agent wrapper -- targeted research to fill specific scoring gaps.

Runs only when confidence grade is C and gaps are in fillable themes (T3-T7).
Low recursion limit, constrained prompt: one targeted search per gap.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from srmf import config
from srmf.agents.middleware import create_managed_agent as create_agent
from srmf.agents.context import build_findings_summary
from srmf.agents.prompts import load_prompt
from srmf.agents.runner import AgentContext, AgentRunSpec, AgentRunner, Invocation
from srmf.agents.state import PipelineState
from srmf.events import NodeStarted
from srmf.observability import UsageTracker
from srmf.tools.budget import ExternalCallBudget, apply_budget
from srmf.tools.registry import Toolsets

logger = logging.getLogger(__name__)


def _translate_gaps(gaps: list[str], framework_data: dict) -> list[str]:
    """Translate theme/indicator IDs in gaps to natural language descriptions.

    Uses the risk_framework themes dict to map IDs like T3, T4_INCIDENT
    to their human-readable descriptions.
    """
    themes = framework_data.get("themes", {})

    # Build indicator -> description index
    indicator_desc: dict[str, str] = {}
    theme_desc: dict[str, str] = {}
    for theme_id, theme_data in themes.items():
        theme_desc[theme_id] = theme_data.get("description", theme_id)
        for ind in theme_data.get("indicators", []):
            indicator_desc[ind["id"]] = ind.get("description", ind["id"])

    translated: list[str] = []
    for gap in gaps:
        # Try to match indicator ID at the start of the gap string
        parts = gap.split(":", 1)
        gap_id = parts[0].strip()
        gap_detail = parts[1].strip() if len(parts) > 1 else ""

        desc = indicator_desc.get(gap_id) or theme_desc.get(gap_id)
        if desc:
            label = f"{gap_id} ({desc})"
            if gap_detail:
                label += f": {gap_detail}"
            translated.append(label)
        else:
            translated.append(gap)  # keep as-is if no match

    return translated




async def run_gap_filler(
    state: PipelineState,
    *,
    toolsets: Toolsets,
    assessment_store: Any,
    llm_factory: Any,
    run_context: Any | None = None,
    event_sink: Any = None,
) -> dict:
    """Execute the gap-filler sub-agent and return a PipelineState update dict.

    Args:
        state: Current pipeline state (must have research_gaps).
        toolsets: Tool collections for all agents.
        assessment_store: AssessmentStore for persisting findings.
        llm_factory: Callable (agent_name: str) -> ChatOpenAI.
        run_context: Optional RunContext for prompt snapshot and config access.

    Returns:
        Partial PipelineState dict with updated metadata and loop_count.
    """
    t0 = time.monotonic()
    tracker: UsageTracker | None = (
        state.get("metadata", {}).get("usage_tracker")
    )

    run_id = state.get("metadata", {}).get("run_id", "")
    if event_sink:
        await event_sink.emit(NodeStarted(run_id=run_id, node_name="gap_filler"))
    budget = ExternalCallBudget(config.GAP_FILLER_EXTERNAL_BUDGET)

    # Translate gap IDs to natural language
    # Access risk_framework from run_context (required for translation)
    if run_context is not None:
        rf = run_context.config_snapshot.risk_framework
    else:
        rf = None

    gaps = state.get("research_gaps", [])
    if rf is not None:
        translated_gaps = _translate_gaps(gaps, rf._data)
    else:
        translated_gaps = gaps
    gaps_list = "\n".join(f"- {g}" for g in translated_gaps) if translated_gaps else "- (none)"

    # Extract prompt_snapshot if run_context available
    prompt_snapshot = run_context.prompt_snapshot if run_context else None

    async def _build_initial(ctx: AgentContext) -> Invocation:
        summary = await build_findings_summary(ctx.assessment_store)
        variables = {
            "supplier_name": ctx.state["supplier_name"],
            "supplier_country": ctx.state["supplier_country"],
            "supplier_sector": ctx.state["supplier_sector"],
            "existing_findings_summary": summary,
            "research_gaps": gaps_list,
        }
        prompt = load_prompt("gap_filler", variables, prompt_snapshot=prompt_snapshot)
        llm = ctx.llm_factory("gap_filler")
        tools = apply_budget(ctx.toolsets.gap_filler, budget)
        agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=prompt,
            name="gap_filler",
        )
        user_msg = (
            f"Fill the research gaps for {ctx.state['supplier_name']} "
            f"({ctx.state['supplier_country']}, {ctx.state['supplier_sector']}). "
            f"Gaps: {json.dumps(gaps)}"
        )
        return Invocation(
            agent=agent,
            user_message=user_msg,
            recursion_limit=config.GAP_FILLER_MAX_STEPS,
        )

    async def _build_fallback(ctx: AgentContext, failed_inv: Invocation, exc: Exception) -> Invocation:
        summary = await build_findings_summary(ctx.assessment_store)
        variables = {
            "supplier_name": ctx.state["supplier_name"],
            "supplier_country": ctx.state["supplier_country"],
            "supplier_sector": ctx.state["supplier_sector"],
            "existing_findings_summary": summary,
            "research_gaps": gaps_list,
        }
        prompt = load_prompt("gap_filler", variables, prompt_snapshot=prompt_snapshot)
        llm = ctx.llm_factory(config.LLM_FALLBACK_MODEL)
        agent = create_agent(
            model=llm,
            tools=ctx.toolsets.gap_filler,
            system_prompt=prompt,
            name="gap_filler",
        )
        return Invocation(
            agent=agent,
            user_message=failed_inv.user_message,
            recursion_limit=config.GAP_FILLER_MAX_STEPS,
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
        name="gap_filler",
        build_initial=_build_initial,
        build_fallback=_build_fallback,
        fallback_model=config.LLM_FALLBACK_MODEL,
    )
    await AgentRunner.run(spec, ctx)

    elapsed = time.monotonic() - t0

    # Gap-filler runs sequentially, so returning metadata is safe
    return {
        "metadata": {
            **state.get("metadata", {}),
            "gap_filler_timing": round(elapsed, 3),
        },
        "loop_count": state["loop_count"] + 1,
    }
