"""Event capture sinks for evaluation trajectory recording -- zero deepeval imports.

CaptureEventSink collects ToolCalled/ToolCompleted/NodeCompleted events into
a structured trajectory dictionary. CompositeEventSink fans events to multiple
sinks, logging failures without propagation.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from srmf.events import AssessmentEvent

logger = logging.getLogger(__name__)


class CaptureEventSink:
    """Collects pipeline events into a structured trajectory.

    Satisfies the EventSink protocol (async def emit(event)).
    """

    def __init__(self) -> None:
        self._tool_calls: list[dict] = []
        self._nodes: list[str] = []
        self._call_counter: int = 0

    async def emit(self, event: AssessmentEvent) -> None:
        """Capture trajectory-relevant events."""
        from srmf.events import NodeCompleted, ToolCalled, ToolCompleted

        if isinstance(event, ToolCalled):
            self._call_counter += 1
            self._tool_calls.append({
                "tool_name": event.tool_name,
                "node_name": event.node_name,
                "args": event.args,
                "seq": self._call_counter,
            })

        elif isinstance(event, ToolCompleted):
            # Pair with the last unmatched ToolCalled entry matching
            # both tool_name and node_name.
            for tc in reversed(self._tool_calls):
                if (
                    tc["tool_name"] == event.tool_name
                    and tc["node_name"] == event.node_name
                    and "result_preview" not in tc
                ):
                    tc["result_preview"] = event.result_preview
                    break

        elif isinstance(event, NodeCompleted):
            if event.node_name not in self._nodes:
                self._nodes.append(event.node_name)

    def to_trajectory(self) -> dict:
        """Return captured trajectory as a plain dictionary."""
        return {
            "tool_calls": [
                {
                    "tool_name": tc["tool_name"],
                    "node_name": tc["node_name"],
                    "args": tc.get("args", ""),
                    "result_preview": tc.get("result_preview", ""),
                }
                for tc in self._tool_calls
            ],
            "nodes_executed": list(self._nodes),
        }


class CompositeEventSink:
    """Fans events to multiple sinks, logging failures without propagation.

    Satisfies the EventSink protocol (async def emit(event)).
    If one sink raises, others still receive the event.
    """

    def __init__(self, sinks: list) -> None:
        self._sinks = sinks

    async def emit(self, event: AssessmentEvent) -> None:
        """Emit event to all sinks, catching per-sink failures."""
        for sink in self._sinks:
            try:
                await sink.emit(event)
            except Exception:
                logger.warning(
                    "EventSink %s.emit() failed for %s",
                    type(sink).__name__,
                    event.event_type,
                    exc_info=True,
                )
