"""Observability for LangGraph agent pipeline.

Provides:
    AgentCallback   -- AsyncCallbackHandler that emits typed events via EventSink
                       and tracks tool calls, LLM I/O, token usage, and timing.
    UsageTracker    -- Accumulates token usage and timing across the full
                       pipeline run.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import AsyncCallbackHandler

from srmf.events import LlmCompleted, ToolCalled, ToolCompleted, ToolFailed

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Usage tracker -- accumulates metrics across a full pipeline run
# ---------------------------------------------------------------------------

@dataclass
class UsageTracker:
    """Accumulates token usage and timing across agent invocations."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    llm_calls: int = 0
    tool_calls: int = 0
    wall_seconds: float = 0.0
    _per_agent: dict[str, dict[str, Any]] = field(default_factory=dict)
    execution_trace: list[dict] = field(default_factory=list)

    def record_llm(
        self,
        agent: str,
        usage: dict[str, int],
        elapsed: float,
        model: str = "",
    ) -> None:
        self.input_tokens += usage.get("input_tokens", 0)
        self.output_tokens += usage.get("output_tokens", 0)
        self.total_tokens += usage.get("total_tokens", 0)
        self.llm_calls += 1
        self.wall_seconds += elapsed

        bucket = self._per_agent.setdefault(agent, {
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "llm_calls": 0,
            "tool_calls": 0,
            "wall_seconds": 0.0,
            "model": model,
        })
        bucket["input_tokens"] += usage.get("input_tokens", 0)
        bucket["output_tokens"] += usage.get("output_tokens", 0)
        bucket["total_tokens"] += usage.get("total_tokens", 0)
        bucket["llm_calls"] += 1
        bucket["wall_seconds"] += elapsed
        if model:
            bucket["model"] = model

    def record_tool(self, agent: str) -> None:
        self.tool_calls += 1
        bucket = self._per_agent.setdefault(agent, {
            "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
            "llm_calls": 0, "tool_calls": 0, "wall_seconds": 0.0,
            "model": "",
        })
        bucket["tool_calls"] += 1

    def record_node(
        self,
        node: str,
        start: float,
        end: float,
        status: str,
        events: list[str] | None = None,
    ) -> None:
        """Record a pipeline node's execution in the trace."""
        self.execution_trace.append({
            "node": node,
            "start": start,
            "end": end,
            "duration": round(end - start, 2),
            "status": status,
            "events": events or [],
        })

    def summary(self) -> dict[str, Any]:
        """Return a dict suitable for logging or JSON serialization."""
        return {
            "totals": {
                "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens,
                "total_tokens": self.total_tokens,
                "llm_calls": self.llm_calls,
                "tool_calls": self.tool_calls,
                "wall_seconds": round(self.wall_seconds, 2),
            },
            "per_agent": dict(self._per_agent),
            "execution_trace": list(self.execution_trace),
        }

    def log_summary(self) -> None:
        """Log a human-readable summary."""
        logger.info(
            "Pipeline tokens: %d in / %d out / %d total | "
            "LLM calls: %d | Tool calls: %d | Wall: %.1fs",
            self.input_tokens, self.output_tokens, self.total_tokens,
            self.llm_calls, self.tool_calls, self.wall_seconds,
        )
        for name, stats in self._per_agent.items():
            logger.info(
                "  %s: %d in / %d out | LLM: %d | Tools: %d | %.1fs%s",
                name,
                stats["input_tokens"], stats["output_tokens"],
                stats["llm_calls"], stats["tool_calls"],
                stats["wall_seconds"],
                f" ({stats['model']})" if stats.get("model") else "",
            )


# ---------------------------------------------------------------------------
# Callback handler -- emits typed events via EventSink
# ---------------------------------------------------------------------------

class AgentCallback(AsyncCallbackHandler):
    """Async callback that emits typed events via EventSink.

    Captures:
        - Tool calls (ToolCalled, ToolCompleted, ToolFailed)
        - LLM completions (LlmCompleted) with token usage, timing, content
        - Per-call tracking via UsageTracker
    """

    def __init__(
        self,
        agent_name: str,
        *,
        event_sink: Any | None = None,
        run_id: str = "",
        tracker: UsageTracker | None = None,
    ) -> None:
        self._agent = agent_name
        self._sink = event_sink
        self._run_id = run_id
        self._tracker = tracker
        self._llm_start_time: float | None = None
        self._last_tool_name: str = ""
        self.tools_called: set[str] = set()

    # -- Tool lifecycle --

    async def on_tool_start(
        self, serialized: dict, input_str: str, **kwargs: Any,
    ) -> None:
        name = serialized.get("name", "?")
        self._last_tool_name = name
        self.tools_called.add(name)
        logger.debug("[%s] tool_start: %s(%s)", self._agent, name, input_str)
        if self._sink:
            await self._sink.emit(ToolCalled(
                run_id=self._run_id,
                tool_name=name,
                node_name=self._agent,
                args=input_str,
            ))
        if self._tracker:
            self._tracker.record_tool(self._agent)

    async def on_tool_end(self, output: Any, **kwargs: Any) -> None:
        tool_name = self._last_tool_name
        self._last_tool_name = ""
        preview = str(output)
        logger.debug("[%s] tool_end: %s", self._agent, preview)
        if self._sink:
            await self._sink.emit(ToolCompleted(
                run_id=self._run_id,
                tool_name=tool_name,
                node_name=self._agent,
                result_preview=preview,
            ))

    async def on_tool_error(self, error: BaseException, **kwargs: Any) -> None:
        tool_name = self._last_tool_name
        self._last_tool_name = ""
        logger.warning("[%s] tool_error (%s): %s", self._agent, tool_name, error, exc_info=True)
        if self._sink:
            await self._sink.emit(ToolFailed(
                run_id=self._run_id,
                tool_name=tool_name,
                node_name=self._agent,
                error=str(error),
            ))

    # -- LLM lifecycle --

    async def on_llm_start(
        self, serialized: dict, prompts: list[str], **kwargs: Any,
    ) -> None:
        self._llm_start_time = time.monotonic()
        model = serialized.get("kwargs", {}).get("model_name", "")
        logger.debug("[%s] llm_start model=%s", self._agent, model)

    async def on_chat_model_start(
        self, serialized: dict, messages: list, **kwargs: Any,
    ) -> None:
        self._llm_start_time = time.monotonic()
        model = serialized.get("kwargs", {}).get("model_name", "")
        logger.debug("[%s] llm_start model=%s", self._agent, model)

    async def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        elapsed = (
            time.monotonic() - self._llm_start_time
            if self._llm_start_time is not None
            else 0.0
        )
        self._llm_start_time = None

        # Extract token usage and model from the response
        usage: dict[str, int] = {}
        model = ""
        content_str = ""
        tool_call_list: list[dict] = []

        if hasattr(response, "generations") and response.generations:
            gen = response.generations[0][0]
            msg = getattr(gen, "message", None)
            if msg:
                usage = getattr(msg, "usage_metadata", None) or {}
                meta = getattr(msg, "response_metadata", {}) or {}
                model = meta.get("model", "")

                # Extract tool calls
                tool_calls = getattr(msg, "tool_calls", None) or []
                for tc in tool_calls:
                    tc_name = tc.get("name", "?")
                    tc_args = tc.get("args", {})
                    logger.info("[%s] -> %s(%s)", self._agent, tc_name, tc_args)
                    tool_call_list.append({"name": tc_name, "args": tc_args})

                # Extract text content
                raw_content = getattr(msg, "content", "")
                if raw_content:
                    if isinstance(raw_content, list):
                        content_str = "".join(
                            block.get("text", "") if isinstance(block, dict) else str(block)
                            for block in raw_content
                            if not (isinstance(block, dict) and block.get("type") == "thinking")
                        )
                    else:
                        content_str = raw_content
                    if content_str:
                        logger.debug("[%s] <- %s", self._agent, content_str)

        if usage and self._tracker:
            self._tracker.record_llm(self._agent, usage, elapsed, model)

        if usage:
            logger.info(
                "[%s] llm_end: %d in / %d out (%.1fs)%s",
                self._agent,
                usage.get("input_tokens", 0),
                usage.get("output_tokens", 0),
                elapsed,
                f" model={model}" if model else "",
            )

        if self._sink:
            await self._sink.emit(LlmCompleted(
                run_id=self._run_id,
                node_name=self._agent,
                input_tokens=usage.get("input_tokens", 0),
                output_tokens=usage.get("output_tokens", 0),
                elapsed_seconds=round(elapsed, 2),
                model=model,
                content=content_str,
                tool_calls=tool_call_list,
            ))

    async def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        logger.warning("[%s] llm_error: %s", self._agent, error)
