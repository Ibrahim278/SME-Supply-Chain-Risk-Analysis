"""Tests for srmf.events -- typed event dataclasses for pipeline observability."""
from __future__ import annotations

import json
import time

import pytest

from srmf.events import (
    AssessmentEvent,
    AssessmentStarted,
    LlmCompleted,
    NodeCompleted,
    NodeStarted,
    RunCancelled,
    RunCompleted,
    RunFailed,
    RunWarning,
    ToolCalled,
    ToolCompleted,
    ToolFailed,
)


# ---------------------------------------------------------------------------
# Base class tests
# ---------------------------------------------------------------------------


def test_assessment_event_fields(show_output: bool) -> None:
    """AssessmentEvent has run_id, event_type, timestamp, schema_version."""
    evt = AssessmentEvent(run_id="r1")
    assert evt.run_id == "r1"
    assert evt.event_type == ""
    assert evt.schema_version == "1"
    assert isinstance(evt.timestamp, float)
    assert evt.timestamp > 0

    if show_output:
        print(f"Base event: run_id={evt.run_id}, ts={evt.timestamp}, sv={evt.schema_version}")


def test_assessment_event_auto_timestamp(show_output: bool) -> None:
    """__post_init__ sets timestamp to time.time() when not provided."""
    before = time.time()
    evt = AssessmentEvent(run_id="r1")
    after = time.time()
    assert before <= evt.timestamp <= after

    if show_output:
        print(f"Auto timestamp: {evt.timestamp} (between {before} and {after})")


def test_assessment_event_explicit_timestamp(show_output: bool) -> None:
    """Explicit timestamp is preserved."""
    evt = AssessmentEvent(run_id="r1", timestamp=42.0)
    assert evt.timestamp == 42.0

    if show_output:
        print(f"Explicit timestamp: {evt.timestamp}")


def test_assessment_event_to_dict(show_output: bool) -> None:
    """to_dict() returns a dict via dataclasses.asdict()."""
    evt = AssessmentEvent(run_id="r1", timestamp=1.0)
    d = evt.to_dict()
    assert isinstance(d, dict)
    assert d["run_id"] == "r1"
    assert d["timestamp"] == 1.0
    assert d["schema_version"] == "1"
    assert d["event_type"] == ""

    if show_output:
        print(f"to_dict: {d}")


# ---------------------------------------------------------------------------
# Subclass tests
# ---------------------------------------------------------------------------


def test_assessment_started(show_output: bool) -> None:
    """AssessmentStarted has event_type, supplier_name, country_code fields."""
    evt = AssessmentStarted(run_id="r1", supplier_name="Acme", country_code="US")
    assert evt.event_type == "assessment_started"
    assert evt.supplier_name == "Acme"
    assert evt.country_code == "US"

    if show_output:
        print(f"AssessmentStarted: {evt.to_dict()}")


def test_node_started(show_output: bool) -> None:
    """NodeStarted has event_type and node_name field."""
    evt = NodeStarted(run_id="r1", node_name="identity")
    assert evt.event_type == "node_started"
    assert evt.node_name == "identity"

    if show_output:
        print(f"NodeStarted: {evt.to_dict()}")


def test_node_completed(show_output: bool) -> None:
    """NodeCompleted has event_type, node_name, duration_seconds fields."""
    evt = NodeCompleted(run_id="r1", node_name="scoring", duration_seconds=3.14)
    assert evt.event_type == "node_completed"
    assert evt.node_name == "scoring"
    assert evt.duration_seconds == 3.14

    if show_output:
        print(f"NodeCompleted: {evt.to_dict()}")


def test_tool_called(show_output: bool) -> None:
    """ToolCalled has event_type, tool_name, node_name, args fields."""
    evt = ToolCalled(run_id="r1", tool_name="gleif_lookup", node_name="identity", args='{"name":"Acme"}')
    assert evt.event_type == "tool_called"
    assert evt.tool_name == "gleif_lookup"
    assert evt.node_name == "identity"
    assert evt.args == '{"name":"Acme"}'

    if show_output:
        print(f"ToolCalled: {evt.to_dict()}")


def test_tool_completed(show_output: bool) -> None:
    """ToolCompleted has event_type, tool_name, node_name, result_preview fields."""
    evt = ToolCompleted(run_id="r1", tool_name="gleif_lookup", node_name="identity", result_preview="found=True")
    assert evt.event_type == "tool_completed"
    assert evt.tool_name == "gleif_lookup"
    assert evt.result_preview == "found=True"

    if show_output:
        print(f"ToolCompleted: {evt.to_dict()}")


def test_tool_failed(show_output: bool) -> None:
    """ToolFailed has event_type, tool_name, node_name, error fields."""
    evt = ToolFailed(run_id="r1", tool_name="scrape", node_name="research", error="timeout")
    assert evt.event_type == "tool_failed"
    assert evt.tool_name == "scrape"
    assert evt.error == "timeout"

    if show_output:
        print(f"ToolFailed: {evt.to_dict()}")


def test_llm_completed(show_output: bool) -> None:
    """LlmCompleted has all expected fields including tool_calls list."""
    evt = LlmCompleted(
        run_id="r1",
        node_name="scoring",
        input_tokens=100,
        output_tokens=50,
        elapsed_seconds=1.5,
        model="gpt-4o",
        content="score is 42",
        tool_calls=[{"name": "calculate_theme_score", "args": "{}"}],
    )
    assert evt.event_type == "llm_completed"
    assert evt.input_tokens == 100
    assert evt.output_tokens == 50
    assert evt.elapsed_seconds == 1.5
    assert evt.model == "gpt-4o"
    assert evt.content == "score is 42"
    assert len(evt.tool_calls) == 1

    if show_output:
        print(f"LlmCompleted: {evt.to_dict()}")


def test_run_warning(show_output: bool) -> None:
    """RunWarning has event_type, message, context fields."""
    evt = RunWarning(run_id="r1", message="low confidence", context={"grade": "C"})
    assert evt.event_type == "run_warning"
    assert evt.message == "low confidence"
    assert evt.context == {"grade": "C"}

    if show_output:
        print(f"RunWarning: {evt.to_dict()}")


def test_run_completed(show_output: bool) -> None:
    """RunCompleted has event_type, duration_seconds, findings_count fields."""
    evt = RunCompleted(run_id="r1", duration_seconds=120.5, findings_count=15)
    assert evt.event_type == "run_completed"
    assert evt.duration_seconds == 120.5
    assert evt.findings_count == 15

    if show_output:
        print(f"RunCompleted: {evt.to_dict()}")


def test_run_failed(show_output: bool) -> None:
    """RunFailed has event_type, error_type, error_message fields."""
    evt = RunFailed(run_id="r1", error_type="ValueError", error_message="bad input")
    assert evt.event_type == "run_failed"
    assert evt.error_type == "ValueError"
    assert evt.error_message == "bad input"

    if show_output:
        print(f"RunFailed: {evt.to_dict()}")


def test_run_cancelled(show_output: bool) -> None:
    """RunCancelled has event_type and reason field with default 'unknown'."""
    evt = RunCancelled(run_id="r1")
    assert evt.event_type == "run_cancelled"
    assert evt.reason == "unknown"

    evt2 = RunCancelled(run_id="r1", reason="user_abort")
    assert evt2.reason == "user_abort"

    if show_output:
        print(f"RunCancelled default: {evt.to_dict()}")
        print(f"RunCancelled custom: {evt2.to_dict()}")


# ---------------------------------------------------------------------------
# Cross-cutting tests
# ---------------------------------------------------------------------------


def test_all_event_types_unique(show_output: bool) -> None:
    """All 11 subclasses have unique event_type values."""
    classes = [
        AssessmentStarted, NodeStarted, NodeCompleted,
        ToolCalled, ToolCompleted, ToolFailed,
        LlmCompleted, RunWarning, RunCompleted,
        RunFailed, RunCancelled,
    ]
    types = [cls(run_id="r1").event_type for cls in classes]
    assert len(set(types)) == 11, f"Duplicate event_type found: {types}"

    if show_output:
        print(f"Unique event_types: {types}")


def test_to_dict_is_json_serializable(show_output: bool) -> None:
    """to_dict() output is JSON-serializable for all event types."""
    events = [
        AssessmentStarted(run_id="r1", supplier_name="Acme", country_code="US"),
        NodeStarted(run_id="r1", node_name="identity"),
        NodeCompleted(run_id="r1", node_name="scoring", duration_seconds=1.0),
        ToolCalled(run_id="r1", tool_name="t", node_name="n", args="{}"),
        ToolCompleted(run_id="r1", tool_name="t", node_name="n", result_preview="ok"),
        ToolFailed(run_id="r1", tool_name="t", node_name="n", error="err"),
        LlmCompleted(run_id="r1", node_name="n", input_tokens=1, output_tokens=2,
                      elapsed_seconds=0.1, model="m", content="c", tool_calls=[]),
        RunWarning(run_id="r1", message="w", context={"k": "v"}),
        RunCompleted(run_id="r1", duration_seconds=10.0, findings_count=5),
        RunFailed(run_id="r1", error_type="E", error_message="msg"),
        RunCancelled(run_id="r1", reason="timeout"),
    ]
    for evt in events:
        d = evt.to_dict()
        serialized = json.dumps(d)
        assert isinstance(serialized, str)

    if show_output:
        for evt in events:
            print(f"{evt.event_type}: {json.dumps(evt.to_dict(), indent=2)}")


# ---------------------------------------------------------------------------
# CollectorEventSink tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_collector_sink_emit(collector_sink, show_output: bool) -> None:
    """CollectorEventSink.emit() appends events to the list."""
    evt1 = AssessmentStarted(run_id="r1", supplier_name="Acme", country_code="US")
    evt2 = NodeStarted(run_id="r1", node_name="identity")
    await collector_sink.emit(evt1)
    await collector_sink.emit(evt2)
    assert len(collector_sink.events) == 2
    assert collector_sink.events[0] is evt1
    assert collector_sink.events[1] is evt2

    if show_output:
        print(f"Collected {len(collector_sink.events)} events")


@pytest.mark.asyncio
async def test_collector_sink_of_type(collector_sink, show_output: bool) -> None:
    """CollectorEventSink.of_type() filters events by class."""
    await collector_sink.emit(AssessmentStarted(run_id="r1", supplier_name="A", country_code="US"))
    await collector_sink.emit(NodeStarted(run_id="r1", node_name="identity"))
    await collector_sink.emit(NodeStarted(run_id="r1", node_name="scoring"))
    await collector_sink.emit(RunCompleted(run_id="r1", duration_seconds=10.0, findings_count=5))

    node_events = collector_sink.of_type(NodeStarted)
    assert len(node_events) == 2

    started = collector_sink.of_type(AssessmentStarted)
    assert len(started) == 1
    assert started[0].supplier_name == "A"

    if show_output:
        print(f"NodeStarted events: {len(node_events)}")
        print(f"AssessmentStarted events: {len(started)}")
