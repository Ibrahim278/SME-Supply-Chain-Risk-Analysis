"""AgentRunner -- standardized retry/fallback loop for all agent wrappers.

Extracts the ~40-line retry/fallback pattern duplicated across research,
scoring, and narrative agent wrappers into a single reusable class with
hook-based customization.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import httpx
from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError

from srmf.errors import ExternalServiceError
from srmf.events import RunWarning
from srmf.observability import AgentCallback, UsageTracker

logger = logging.getLogger(__name__)

_TRANSIENT_ERRORS = (httpx.TimeoutException, httpx.ConnectError)


@dataclass
class Invocation:
    """A ready-to-invoke agent with its message and recursion limit."""

    agent: Any  # compiled ReAct agent
    user_message: str
    recursion_limit: int
    thread_id: str | None = None  # enables checkpoint/replay when set


@dataclass
class AgentContext:
    """Shared context passed to build_initial / build_fallback hooks."""

    state: dict  # PipelineState (TypedDict)
    toolsets: Any  # Toolsets dataclass
    assessment_store: Any  # AssessmentStore
    llm_factory: Any  # Callable(agent_name) -> ChatOpenAI
    tracker: UsageTracker | None = None
    llm_provider: Any = None  # LlmProvider -- Any to avoid import cycle at runtime
    event_sink: Any = None  # EventSink for typed event emission


def _extract_run_id(ctx: AgentContext) -> str:
    """Extract run_id from pipeline state metadata."""
    return ctx.state.get("metadata", {}).get("run_id", "")


@dataclass
class AgentRunSpec:
    """Specification for an agent run, including build hooks."""

    name: str
    build_initial: Callable[[AgentContext], Awaitable[Invocation]]
    build_fallback: Callable[[AgentContext, Invocation, Exception], Awaitable[Invocation]]
    max_transient_retries: int = 1
    fallback_model: str = ""


class AgentRunner:
    """Execute an agent with standardized retry/fallback logic."""

    @staticmethod
    def _build_config(inv: Invocation, callbacks: list) -> dict:
        """Build invocation config, including thread_id when checkpointing."""
        cfg: dict[str, Any] = {
            "recursion_limit": inv.recursion_limit,
            "callbacks": callbacks,
        }
        if inv.thread_id:
            cfg["configurable"] = {"thread_id": inv.thread_id}
        return cfg

    @staticmethod
    async def run(spec: AgentRunSpec, ctx: AgentContext) -> Invocation:
        """Execute agent with retry on transient errors and fallback on ValueError.

        Handles three error classes:
        - GraphRecursionError: break, use partial results from store
        - Transient errors (httpx.TimeoutException, httpx.ConnectError): retry
        - ValueError: try fallback model if configured, then break

        Returns the final Invocation used (for checkpoint replay).
        """
        inv = await spec.build_initial(ctx)
        run_id = _extract_run_id(ctx)
        callbacks = [AgentCallback(
            spec.name,
            event_sink=ctx.event_sink,
            run_id=run_id,
            tracker=ctx.tracker,
        )]
        retries = 0

        _RETRY_PREFIX = (
            "A previous attempt was interrupted. Call get_findings() first "
            "to see what has already been saved. Continue from where it left off. "
            "Do not repeat searches or scrapes for findings already stored.\n\n"
        )

        while True:
            message = inv.user_message
            if retries > 0:
                message = _RETRY_PREFIX + message
            try:
                await inv.agent.ainvoke(
                    {"messages": [HumanMessage(content=message)]},
                    config=AgentRunner._build_config(inv, callbacks),
                )
                break
            except GraphRecursionError:
                logger.warning(
                    "%s hit recursion limit (%d steps). Reading partial results.",
                    spec.name, inv.recursion_limit,
                )
                if ctx.event_sink:
                    await ctx.event_sink.emit(RunWarning(
                        run_id=run_id,
                        message=f"{spec.name} hit recursion limit ({inv.recursion_limit} steps)",
                        context={"log_marker": True, "node": spec.name, "style": "bright_red"},
                    ))
                break
            except _TRANSIENT_ERRORS as exc:
                if retries < spec.max_transient_retries:
                    retries += 1
                    logger.warning(
                        "%s transient error (attempt %d/%d): %s. Retrying...",
                        spec.name, retries, spec.max_transient_retries + 1, exc,
                    )
                    await asyncio.sleep(2)
                else:
                    logger.warning(
                        "%s failed after %d retries: %s (%s). Using partial results.",
                        spec.name, spec.max_transient_retries + 1, exc,
                        ExternalServiceError.__name__,
                    )
                    break
            except ValueError as exc:
                if spec.fallback_model and retries == 0:
                    retries += 1
                    logger.warning(
                        "%s LLM provider error (%s): %s. Retrying with fallback: %s",
                        spec.name, ExternalServiceError.__name__, exc, spec.fallback_model,
                    )
                    if ctx.event_sink:
                        await ctx.event_sink.emit(RunWarning(
                            run_id=run_id,
                            message=f"{spec.name} falling back to {spec.fallback_model}",
                            context={"error": str(exc)[:120], "fallback": spec.fallback_model},
                        ))
                    inv = await spec.build_fallback(ctx, inv, exc)
                    callbacks = [AgentCallback(
                        spec.name,
                        event_sink=ctx.event_sink,
                        run_id=run_id,
                        tracker=ctx.tracker,
                    )]
                    continue
                logger.warning(
                    "%s LLM provider error (%s, retriable=False): %s. Using partial results.",
                    spec.name, ExternalServiceError.__name__, exc,
                )
                if ctx.event_sink:
                    await ctx.event_sink.emit(RunWarning(
                        run_id=run_id,
                        message=f"{spec.name} LLM provider error",
                        context={"error": str(exc)[:200]},
                    ))
                break

        # Emit agent completion summary
        cb = callbacks[0] if callbacks else None
        if cb and ctx.event_sink:
            tools = sorted(cb.tools_called) if cb.tools_called else []
            await ctx.event_sink.emit(RunWarning(
                run_id=run_id,
                message=(
                    f"{spec.name} completed: {len(tools)} tool calls "
                    f"[{', '.join(tools)}]"
                ),
                context={"agent_summary": True, "agent": spec.name, "tools": tools},
            ))

        return inv

    @staticmethod
    async def replay(
        inv: Invocation,
        nudge_message: str,
        *,
        callbacks: list | None = None,
        recursion_limit: int = 10,
    ) -> None:
        """Resume an agent from its last checkpoint with an injected nudge.

        Requires the agent to have been compiled with a checkpointer and
        invoked with a ``thread_id``.  Injects *nudge_message* as a
        ``HumanMessage`` and resumes execution so the agent retains full
        context from the original run.

        Raises ``ValueError`` if the invocation has no ``thread_id``.
        """
        if not inv.thread_id:
            raise ValueError("Cannot replay without thread_id on Invocation")

        config: dict[str, Any] = {"configurable": {"thread_id": inv.thread_id}}
        inv.agent.update_state(
            config,
            {"messages": [HumanMessage(content=nudge_message)]},
            as_node="__start__",
        )

        run_config: dict[str, Any] = {
            "configurable": {"thread_id": inv.thread_id},
            "recursion_limit": recursion_limit,
        }
        if callbacks:
            run_config["callbacks"] = callbacks

        await inv.agent.ainvoke(None, config=run_config)
