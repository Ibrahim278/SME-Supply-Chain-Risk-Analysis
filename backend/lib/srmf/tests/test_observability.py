"""Tests for srmf.observability -- UsageTracker and AgentCallback."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from srmf.events import LlmCompleted, ToolCalled, ToolCompleted, ToolFailed
from srmf.observability import AgentCallback, UsageTracker


# ---------------------------------------------------------------------------
# UsageTracker tests (existing)
# ---------------------------------------------------------------------------


def test_usage_tracker_record_node(show_output: bool) -> None:
    """Verify record_node populates execution_trace correctly."""
    tracker = UsageTracker()
    tracker.record_node("pre_compute", 0.0, 1.5, "completed", ["short_circuit"])
    tracker.record_node("identity", 1.5, 5.0, "completed")

    assert len(tracker.execution_trace) == 2

    entry = tracker.execution_trace[0]
    assert entry["node"] == "pre_compute"
    assert entry["start"] == 0.0
    assert entry["end"] == 1.5
    assert entry["duration"] == 1.5
    assert entry["status"] == "completed"
    assert entry["events"] == ["short_circuit"]

    entry2 = tracker.execution_trace[1]
    assert entry2["node"] == "identity"
    assert entry2["duration"] == 3.5
    assert entry2["events"] == []

    if show_output:
        print(f"Trace entries: {tracker.execution_trace}")


def test_usage_tracker_summary_includes_trace(show_output: bool) -> None:
    """Verify summary() includes execution_trace field."""
    tracker = UsageTracker()
    tracker.record_node("scoring", 10.0, 13.2, "completed")

    summary = tracker.summary()
    assert "execution_trace" in summary
    assert len(summary["execution_trace"]) == 1
    assert summary["execution_trace"][0]["node"] == "scoring"
    assert summary["execution_trace"][0]["duration"] == 3.2

    if show_output:
        print(f"Summary: {summary}")


def test_execution_trace_captures_short_circuit(show_output: bool) -> None:
    """Verify events list includes 'short_circuit' when passed."""
    tracker = UsageTracker()
    tracker.record_node("pre_compute", 0.0, 2.0, "completed", ["short_circuit"])

    entry = tracker.execution_trace[0]
    assert "short_circuit" in entry["events"]

    if show_output:
        print(f"Short-circuit entry: {entry}")


def test_execution_trace_empty_by_default(show_output: bool) -> None:
    """Verify execution_trace starts empty and events default to empty list."""
    tracker = UsageTracker()
    assert tracker.execution_trace == []

    tracker.record_node("narrative", 5.0, 10.0, "completed")
    assert tracker.execution_trace[0]["events"] == []

    if show_output:
        print(f"Default trace: {tracker.execution_trace}")


# ---------------------------------------------------------------------------
# AgentCallback tests -- typed event emission
# ---------------------------------------------------------------------------


def _make_llm_response(
    usage: dict | None = None,
    model: str = "",
    content: str = "",
    tool_calls: list | None = None,
) -> MagicMock:
    """Build a mock LLM response with the expected LangChain structure."""
    msg = MagicMock()
    msg.usage_metadata = usage
    msg.response_metadata = {"model": model}
    msg.content = content
    msg.tool_calls = tool_calls or []

    gen = MagicMock()
    gen.message = msg

    response = MagicMock()
    response.generations = [[gen]]
    return response


@pytest.mark.asyncio
async def test_callback_tool_start_emits_typed_event(
    collector_sink, show_output: bool,
) -> None:
    """on_tool_start emits ToolCalled via event_sink."""
    cb = AgentCallback("identity", event_sink=collector_sink, run_id="test-run")
    await cb.on_tool_start({"name": "gleif_lookup"}, '{"query": "Acme"}')

    events = collector_sink.of_type(ToolCalled)
    assert len(events) == 1
    evt = events[0]
    assert evt.tool_name == "gleif_lookup"
    assert evt.node_name == "identity"
    assert evt.args == '{"query": "Acme"}'
    assert evt.run_id == "test-run"
    assert "gleif_lookup" in cb.tools_called

    if show_output:
        print(f"ToolCalled event: {evt.to_dict()}")


@pytest.mark.asyncio
async def test_callback_tool_end_emits_typed_event(
    collector_sink, show_output: bool,
) -> None:
    """on_tool_end emits ToolCompleted with tool_name from preceding on_tool_start."""
    cb = AgentCallback("identity", event_sink=collector_sink, run_id="test-run")
    await cb.on_tool_start({"name": "gleif_lookup"}, '{"query": "Acme"}')
    await cb.on_tool_end("found=True, lei=ABC123")

    events = collector_sink.of_type(ToolCompleted)
    assert len(events) == 1
    evt = events[0]
    assert evt.tool_name == "gleif_lookup"
    assert evt.node_name == "identity"
    assert evt.result_preview == "found=True, lei=ABC123"

    if show_output:
        print(f"ToolCompleted event: {evt.to_dict()}")


@pytest.mark.asyncio
async def test_callback_tool_error_emits_typed_event(
    collector_sink, show_output: bool,
) -> None:
    """on_tool_error emits ToolFailed with tool_name from preceding on_tool_start."""
    cb = AgentCallback("research", event_sink=collector_sink, run_id="test-run")
    await cb.on_tool_start({"name": "brightdata_search"}, '{"query": "test"}')
    await cb.on_tool_error(ValueError("connection timeout"))

    events = collector_sink.of_type(ToolFailed)
    assert len(events) == 1
    evt = events[0]
    assert evt.tool_name == "brightdata_search"
    assert evt.node_name == "research"
    assert "connection timeout" in evt.error

    if show_output:
        print(f"ToolFailed event: {evt.to_dict()}")


@pytest.mark.asyncio
async def test_callback_llm_end_emits_typed_event(
    collector_sink, show_output: bool,
) -> None:
    """on_llm_end emits LlmCompleted with token usage and content."""
    cb = AgentCallback("scoring", event_sink=collector_sink, run_id="test-run")
    tracker = UsageTracker()
    cb._tracker = tracker

    # Set start time to measure elapsed
    cb._llm_start_time = 100.0  # will be compared against time.monotonic()

    response = _make_llm_response(
        usage={"input_tokens": 500, "output_tokens": 200, "total_tokens": 700},
        model="gpt-4o",
        content="The risk score is 42",
        tool_calls=[{"name": "calculate_theme_score", "args": {"theme": "T1"}}],
    )
    await cb.on_llm_end(response)

    events = collector_sink.of_type(LlmCompleted)
    assert len(events) == 1
    evt = events[0]
    assert evt.node_name == "scoring"
    assert evt.input_tokens == 500
    assert evt.output_tokens == 200
    assert evt.model == "gpt-4o"
    assert evt.content == "The risk score is 42"
    assert len(evt.tool_calls) == 1
    assert evt.tool_calls[0]["name"] == "calculate_theme_score"

    # Tracker should also have recorded
    assert tracker.llm_calls == 1
    assert tracker.input_tokens == 500

    if show_output:
        print(f"LlmCompleted event: {evt.to_dict()}")


@pytest.mark.asyncio
async def test_callback_no_sink_no_error(show_output: bool) -> None:
    """AgentCallback works without event_sink (no-op emission)."""
    cb = AgentCallback("identity")  # no event_sink
    await cb.on_tool_start({"name": "test_tool"}, "args")
    await cb.on_tool_end("result")
    await cb.on_tool_error(RuntimeError("err"))
    await cb.on_llm_error(RuntimeError("llm err"))

    if show_output:
        print("No-sink callback completed without error")


@pytest.mark.asyncio
async def test_callback_tracker_records_tool(
    collector_sink, show_output: bool,
) -> None:
    """on_tool_start records tool call in tracker."""
    tracker = UsageTracker()
    cb = AgentCallback("identity", event_sink=collector_sink, run_id="test-run", tracker=tracker)
    await cb.on_tool_start({"name": "gleif_lookup"}, "args")

    assert tracker.tool_calls == 1

    if show_output:
        print(f"Tracker tool_calls: {tracker.tool_calls}")


@pytest.mark.asyncio
async def test_callback_llm_end_no_usage(collector_sink, show_output: bool) -> None:
    """on_llm_end handles response with no usage metadata gracefully."""
    cb = AgentCallback("scoring", event_sink=collector_sink, run_id="test-run")

    response = MagicMock()
    response.generations = []
    await cb.on_llm_end(response)

    # Should still emit an LlmCompleted event with zero values
    events = collector_sink.of_type(LlmCompleted)
    assert len(events) == 1
    assert events[0].input_tokens == 0
    assert events[0].output_tokens == 0

    if show_output:
        print(f"LlmCompleted (no usage): {events[0].to_dict()}")
