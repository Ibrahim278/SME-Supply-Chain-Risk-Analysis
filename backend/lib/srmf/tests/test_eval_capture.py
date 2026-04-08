"""Unit tests for CaptureEventSink and CompositeEventSink."""
from __future__ import annotations

import pytest

from srmf.eval.capture import CaptureEventSink, CompositeEventSink
from srmf.events import (
    AssessmentEvent,
    AssessmentStarted,
    NodeCompleted,
    RunCompleted,
    ToolCalled,
    ToolCompleted,
)


def _tool_called(
    tool_name: str, node_name: str = "identity", args: str = "",
) -> ToolCalled:
    return ToolCalled(
        run_id="test", tool_name=tool_name, node_name=node_name, args=args,
    )


def _tool_completed(
    tool_name: str, node_name: str = "identity", result_preview: str = "",
) -> ToolCompleted:
    return ToolCompleted(
        run_id="test",
        tool_name=tool_name,
        node_name=node_name,
        result_preview=result_preview,
    )


def _node_completed(node_name: str) -> NodeCompleted:
    return NodeCompleted(run_id="test", node_name=node_name, duration_seconds=1.0)


# ---------------------------------------------------------------------------
# CaptureEventSink tests
# ---------------------------------------------------------------------------


async def test_capture_sink_collects_tool_called():
    """CaptureEventSink.emit() collects ToolCalled events into tool_calls list."""
    sink = CaptureEventSink()
    await sink.emit(_tool_called("gleif_lookup", args='{"name": "Acme"}'))
    await sink.emit(_tool_called("opensanctions_search", args='{"query": "Acme"}'))

    traj = sink.to_trajectory()
    assert len(traj["tool_calls"]) == 2
    assert traj["tool_calls"][0]["tool_name"] == "gleif_lookup"
    assert traj["tool_calls"][0]["args"] == '{"name": "Acme"}'
    assert traj["tool_calls"][1]["tool_name"] == "opensanctions_search"


async def test_capture_sink_pairs_tool_completed():
    """CaptureEventSink.emit() pairs ToolCompleted with matching ToolCalled."""
    sink = CaptureEventSink()
    await sink.emit(_tool_called("gleif_lookup", "identity", args='{"name": "Acme"}'))
    await sink.emit(
        _tool_completed("gleif_lookup", "identity", result_preview="LEI found")
    )

    traj = sink.to_trajectory()
    assert len(traj["tool_calls"]) == 1
    assert traj["tool_calls"][0]["tool_name"] == "gleif_lookup"
    assert traj["tool_calls"][0]["result_preview"] == "LEI found"


async def test_capture_sink_duplicate_tool_pairs_with_last_unmatched():
    """Same tool called twice in same node -- ToolCompleted pairs with last unmatched."""
    sink = CaptureEventSink()
    # Two calls to same tool in same node
    await sink.emit(_tool_called("gleif_lookup", "identity", args="call1"))
    await sink.emit(_tool_called("gleif_lookup", "identity", args="call2"))

    # First completion should pair with the LAST unmatched (call2)
    await sink.emit(
        _tool_completed("gleif_lookup", "identity", result_preview="result2")
    )
    # Second completion should pair with call1 (now the last unmatched)
    await sink.emit(
        _tool_completed("gleif_lookup", "identity", result_preview="result1")
    )

    traj = sink.to_trajectory()
    assert len(traj["tool_calls"]) == 2
    # call1 gets result1, call2 gets result2
    assert traj["tool_calls"][0]["args"] == "call1"
    assert traj["tool_calls"][0]["result_preview"] == "result1"
    assert traj["tool_calls"][1]["args"] == "call2"
    assert traj["tool_calls"][1]["result_preview"] == "result2"


async def test_capture_sink_collects_nodes_no_duplicates():
    """CaptureEventSink.emit() collects NodeCompleted without duplicates."""
    sink = CaptureEventSink()
    await sink.emit(_node_completed("identity"))
    await sink.emit(_node_completed("scoring"))
    await sink.emit(_node_completed("identity"))  # duplicate

    traj = sink.to_trajectory()
    assert traj["nodes_executed"] == ["identity", "scoring"]


async def test_capture_sink_to_trajectory_structure():
    """to_trajectory() returns dict with tool_calls and nodes_executed keys."""
    sink = CaptureEventSink()
    await sink.emit(_tool_called("gleif_lookup"))
    await sink.emit(_node_completed("identity"))

    traj = sink.to_trajectory()
    assert "tool_calls" in traj
    assert "nodes_executed" in traj
    assert isinstance(traj["tool_calls"], list)
    assert isinstance(traj["nodes_executed"], list)
    # tool_calls entries have required keys
    tc = traj["tool_calls"][0]
    assert set(tc.keys()) == {"tool_name", "node_name", "args", "result_preview"}


# ---------------------------------------------------------------------------
# CompositeEventSink tests
# ---------------------------------------------------------------------------


class _MockSink:
    """Test helper -- records received events."""

    def __init__(self) -> None:
        self.events: list[AssessmentEvent] = []

    async def emit(self, event: AssessmentEvent) -> None:
        self.events.append(event)


class _FailingSink:
    """Test helper -- always raises on emit."""

    async def emit(self, event: AssessmentEvent) -> None:
        raise RuntimeError("sink failure")


async def test_composite_sink_fans_out():
    """CompositeEventSink delivers event to all sinks."""
    sink_a = _MockSink()
    sink_b = _MockSink()
    composite = CompositeEventSink([sink_a, sink_b])

    event = _tool_called("gleif_lookup")
    await composite.emit(event)

    assert len(sink_a.events) == 1
    assert len(sink_b.events) == 1
    assert sink_a.events[0] is event
    assert sink_b.events[0] is event


async def test_composite_sink_continues_on_failure():
    """CompositeEventSink continues to remaining sinks when one raises."""
    failing = _FailingSink()
    healthy = _MockSink()
    composite = CompositeEventSink([failing, healthy])

    event = _tool_called("gleif_lookup")
    # Should NOT raise
    await composite.emit(event)

    # Healthy sink still received the event
    assert len(healthy.events) == 1
    assert healthy.events[0] is event


async def test_capture_sink_ignores_irrelevant_events():
    """CaptureEventSink ignores events it does not track."""
    sink = CaptureEventSink()
    await sink.emit(AssessmentStarted(run_id="test", supplier_name="Acme"))
    await sink.emit(RunCompleted(run_id="test", duration_seconds=5.0))

    traj = sink.to_trajectory()
    assert traj["tool_calls"] == []
    assert traj["nodes_executed"] == []


async def test_capture_sink_tool_completed_matches_by_node_name():
    """ToolCompleted matches on both tool_name AND node_name."""
    sink = CaptureEventSink()
    # Same tool in different nodes
    await sink.emit(_tool_called("gleif_lookup", "identity"))
    await sink.emit(_tool_called("gleif_lookup", "gap_filler"))

    # Complete only the gap_filler one
    await sink.emit(
        _tool_completed("gleif_lookup", "gap_filler", result_preview="gap result")
    )

    traj = sink.to_trajectory()
    assert len(traj["tool_calls"]) == 2
    # identity call should NOT have result_preview
    assert traj["tool_calls"][0]["result_preview"] == ""
    # gap_filler call should have result_preview
    assert traj["tool_calls"][1]["result_preview"] == "gap result"
