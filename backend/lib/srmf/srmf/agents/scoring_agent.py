"""Scoring agent wrapper -- bridges ReAct agent loop to PipelineState.

Creates a fresh agent per call, invokes it, reads ScoringOutcome from
AssessmentStore (not from agent return), and returns a partial PipelineState
update dict with theme_scores, composite_score, confidence_grade,
red_flags, and research_gaps.

Termination condition: save_scoring_outcome must be called. If the agent
finishes without calling it, the wrapper replays from the last checkpoint
with a nudge message (the agent retains full context from its original run).
"""
from __future__ import annotations

import logging
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError

from srmf import config
from srmf.agents.context import build_scoring_task_list
from srmf.agents.middleware import create_managed_agent as create_agent
from srmf.agents.prompts import load_prompt
from srmf.agents.runner import AgentContext, AgentRunSpec, AgentRunner, Invocation
from srmf.agents.state import PipelineState
from srmf.events import NodeStarted, RunWarning
from srmf.models import ScoringOutcome
from srmf.observability import AgentCallback, UsageTracker
from srmf.tools.models import AssessConfidenceInput, CheckRedFlagsInput
from srmf.tools.registry import Toolsets
from srmf.tools.scoring import AssessConfidenceTool, CheckRedFlagsTool

logger = logging.getLogger(__name__)

async def _deterministic_fallback(
    assessment_store: Any,
    config_snapshot: Any,
) -> ScoringOutcome | None:
    """Build and save a ScoringOutcome from store data when the agent fails.

    Reads computed_indicators (persisted by score_all_themes /
    apply_judgment_overrides), runs confidence and red-flag checks
    deterministically, and saves the outcome.  Judgemental red flags
    are skipped — only deterministic triggers fire.

    Returns None if score_all_themes was never called (no computed_indicators).
    """
    try:
        return await _do_deterministic_fallback(assessment_store, config_snapshot)
    except Exception as exc:
        logger.error("Deterministic fallback crashed: %s", exc, exc_info=True)
        return None


async def _do_deterministic_fallback(
    assessment_store: Any,
    config_snapshot: Any,
) -> ScoringOutcome | None:
    """Inner implementation — separated so the caller can catch exceptions."""
    rf = config_snapshot.risk_framework

    # 1. Build theme_scores + indicators_fired from store
    theme_scores: dict[str, float] = {}
    indicators_fired: dict[str, list[dict]] = {}
    has_any = False
    missing_themes: list[str] = []
    for theme_id in rf.theme_ids():
        stored = await assessment_store.fetch("computed_indicators", theme_id)
        if stored is not None:
            indicators_fired[theme_id] = stored
            theme_scores[theme_id] = sum(
                ind.get("points", 0.0) for ind in stored
            )
            has_any = True
        else:
            theme_scores[theme_id] = 0.0
            indicators_fired[theme_id] = []
            missing_themes.append(theme_id)

    if not has_any:
        return None  # score_all_themes was never called

    # 2. Assess confidence (reuse tool — reads findings from store)
    conf_tool = AssessConfidenceTool(config_snapshot, assessment_store)
    conf_result = await conf_tool.run(AssessConfidenceInput())
    if conf_result.ok and conf_result.data is not None:
        grade = conf_result.data.grade
        conf_reasoning = (
            f"{conf_result.data.reasoning} "
            f"[deterministic fallback]"
        )
    else:
        grade = "C"
        conf_reasoning = "Confidence unknown [deterministic fallback]"

    # 3. Check red flags (reuse tool — reads indicators from store,
    #    deterministic triggers fire, judgemental returned as needs_judgment
    #    which we ignore in fallback mode)
    rf_tool = CheckRedFlagsTool(config_snapshot, assessment_store)
    rf_result = await rf_tool.run(CheckRedFlagsInput())
    if rf_result.ok and rf_result.data is not None:
        red_flags = [f.model_dump(mode="json") for f in rf_result.data.red_flags]
    else:
        red_flags = []

    # 4. Composite score
    composite = round(sum(
        theme_scores[tid] * rf.theme_weight(tid)
        for tid in rf.theme_ids()
    ))

    # 5. Build research gaps
    gaps = [
        "SCORING_DEGRADED: agent did not call save_scoring_outcome; "
        "judgmental red flags not evaluated"
    ]
    if missing_themes:
        gaps.append(
            f"SCORING_DEGRADED: no computed_indicators for "
            f"{', '.join(missing_themes)} (scored as 0)"
        )

    # 6. Build and save
    outcome = ScoringOutcome(
        theme_scores=theme_scores,
        composite_score=composite,
        traffic_light=rf.traffic_light(composite),
        confidence_grade=grade,
        confidence_reasoning=conf_reasoning,
        red_flags=red_flags,
        research_gaps=gaps,
        indicators_fired=indicators_fired,
    )
    await assessment_store.save_scoring_outcome(outcome)
    return outcome


_SAVE_NUDGE = (
    "You finished scoring but did NOT call save_scoring_outcome. "
    "Your work is lost unless you save it NOW. "
    "Call score_all_themes to recompute, then call save_scoring_outcome "
    "with theme_scores, confidence_grade, red_flags, and indicators_fired."
)


async def run_scoring(
    state: PipelineState,
    *,
    toolsets: Toolsets,
    assessment_store: Any,
    llm_factory: Any,
    run_context: Any | None = None,
    event_sink: Any = None,
) -> dict:
    """Execute the scoring agent and return a PipelineState update dict.

    Termination condition: save_scoring_outcome must be called.
    If the agent finishes without calling it, replays from checkpoint
    with a nudge (the agent retains full context from its original run).
    """
    tracker: UsageTracker | None = (
        state.get("metadata", {}).get("usage_tracker")
    )

    run_id = state.get("metadata", {}).get("run_id", "")
    if event_sink:
        await event_sink.emit(NodeStarted(run_id=run_id, node_name="scoring"))

    # Extract prompt_snapshot if run_context available
    prompt_snapshot = run_context.prompt_snapshot if run_context else None

    # Checkpointer enables replay-with-nudge when save_scoring_outcome is missed.
    checkpointer = InMemorySaver()
    thread_id = f"scoring_{run_id}"

    async def _build_initial(ctx: AgentContext) -> Invocation:
        task_list = await build_scoring_task_list(
            ctx.assessment_store, ctx.state["supplier_name"],
        )
        prompt = load_prompt("scoring", {"supplier_name": ctx.state["supplier_name"]}, prompt_snapshot=prompt_snapshot)
        llm = ctx.llm_factory("scoring")
        agent = create_agent(
            model=llm,
            tools=ctx.toolsets.scoring,
            system_prompt=prompt,
            name="scoring",
            checkpointer=checkpointer,
        )
        user_msg = (
            f"Score the supplier {ctx.state['supplier_name']}.\n\n"
            f"{task_list}"
        )
        return Invocation(
            agent=agent,
            user_message=user_msg,
            recursion_limit=config.SCORING_MAX_STEPS,
            thread_id=thread_id,
        )

    async def _build_fallback(ctx: AgentContext, failed_inv: Invocation, exc: Exception) -> Invocation:
        nonlocal checkpointer
        checkpointer = InMemorySaver()  # fresh checkpointer for fallback agent
        prompt = load_prompt("scoring", {"supplier_name": ctx.state["supplier_name"]}, prompt_snapshot=prompt_snapshot)
        agent = create_agent(
            model=ctx.llm_factory(config.LLM_FALLBACK_MODEL),
            tools=ctx.toolsets.scoring,
            system_prompt=prompt,
            name="scoring",
            checkpointer=checkpointer,
        )
        return Invocation(
            agent=agent,
            user_message=failed_inv.user_message,
            recursion_limit=config.SCORING_MAX_STEPS,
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
        name="scoring",
        build_initial=_build_initial,
        build_fallback=_build_fallback,
        fallback_model=config.LLM_FALLBACK_MODEL,
    )
    inv = await AgentRunner.run(spec, ctx)

    # --- Helper for structured log markers ---
    async def _marker(msg: str, style: str = "bright_white") -> None:
        if event_sink:
            await event_sink.emit(RunWarning(
                run_id=run_id,
                message=msg,
                context={"log_marker": True, "node": "scoring", "style": style},
            ))

    # --- Termination check: save_scoring_outcome must have been called ---
    try:
        outcome = await assessment_store.scoring_outcome()
    except Exception as exc:
        logger.error("scoring_outcome() read failed: %s", exc, exc_info=True)
        outcome = None

    saved = outcome is not None
    await _marker(
        f"TERMINATION CHECK: save_scoring_outcome {'CALLED' if saved else 'NOT called'}",
        "bright_green" if saved else "bright_red",
    )

    if outcome is None:
        logger.warning(
            "Scoring agent did not call save_scoring_outcome. "
            "Replaying from checkpoint with nudge."
        )
        await _marker("NUDGE REPLAY started", "bright_yellow")
        nudge_cb = AgentCallback("scoring_nudge", event_sink=event_sink, run_id=run_id, tracker=tracker)
        try:
            await AgentRunner.replay(
                inv, _SAVE_NUDGE,
                callbacks=[nudge_cb],
                recursion_limit=10,
            )
        except GraphRecursionError:
            logger.warning("Scoring nudge replay hit recursion limit. Checking store anyway.")
        except Exception as exc:
            logger.error(
                "Scoring nudge replay failed: %s: %s",
                type(exc).__name__, exc, exc_info=True,
            )
            await _marker(
                f"NUDGE REPLAY crashed: {type(exc).__name__}: {exc}",
                "bright_red",
            )

        # Final check
        try:
            outcome = await assessment_store.scoring_outcome()
        except Exception as exc:
            logger.error("scoring_outcome() read failed after nudge: %s", exc)
            outcome = None

        nudge_saved = outcome is not None
        await _marker(
            f"NUDGE REPLAY ended — save_scoring_outcome {'CALLED' if nudge_saved else 'still NOT called'}",
            "bright_green" if nudge_saved else "bright_red",
        )

    if outcome is None:
        logger.warning(
            "Scoring agent failed to save outcome even after nudge. "
            "Attempting deterministic fallback."
        )
        await _marker("DETERMINISTIC FALLBACK triggered", "bright_yellow")
        config_snapshot = run_context.config_snapshot if run_context else None
        if config_snapshot:
            outcome = await _deterministic_fallback(
                assessment_store, config_snapshot,
            )
        if outcome is not None:
            logger.info(
                "Deterministic fallback saved scoring outcome: "
                "composite=%s, grade=%s",
                outcome.composite_score, outcome.confidence_grade,
            )
            await _marker(
                f"DETERMINISTIC FALLBACK saved: composite={outcome.composite_score}, "
                f"grade={outcome.confidence_grade}",
                "bright_green",
            )
            if event_sink:
                await event_sink.emit(RunWarning(
                    run_id=run_id,
                    message=(
                        f"Scoring fallback: {outcome.confidence_grade}/"
                        f"{outcome.composite_score} (deterministic only)"
                    ),
                    context={
                        "grade": outcome.confidence_grade,
                        "score": outcome.composite_score,
                        "deterministic_fallback": True,
                    },
                ))
        else:
            logger.error(
                "Deterministic fallback failed — no computed_indicators in store."
            )
            await _marker("DETERMINISTIC FALLBACK failed — no computed_indicators", "bright_red")
            if event_sink:
                await event_sink.emit(RunWarning(
                    run_id=run_id,
                    message="Scoring outcome missing from store",
                    context={},
                ))
            return {
                "theme_scores": {},
                "composite_score": 0.0,
                "confidence_grade": "C",
                "red_flags": [],
                "research_gaps": [
                    "SCORING_FAILED: scoring agent did not persist results"
                ],
            }

    if event_sink:
        await event_sink.emit(RunWarning(
            run_id=run_id,
            message=f"Scoring complete: {outcome.confidence_grade}/{outcome.composite_score}",
            context={"grade": outcome.confidence_grade, "score": outcome.composite_score},
        ))
    return {
        "theme_scores": outcome.theme_scores,
        "composite_score": outcome.composite_score,
        "confidence_grade": outcome.confidence_grade,
        "red_flags": [rf for rf in outcome.red_flags],
        "research_gaps": outcome.research_gaps,
    }
