"""Tests for RedisEventSink and subscribe_events.

Uses real Redis at the docker-compose port (6380) for integration testing.
"""
import asyncio
import json
import os
from uuid import uuid4

import pytest
import pytest_asyncio
import redis.asyncio as aioredis

from app.services.event_sink import RedisEventSink, subscribe_events, _history_key

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6380/0")


class MockEvent:
    """Minimal event object matching the to_dict() protocol used by RedisEventSink."""

    def __init__(self, event_type: str, run_id: str, **kwargs):
        self.event_type = event_type
        self.run_id = run_id
        self.timestamp = 1234567890.0
        self.extra = kwargs

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "run_id": self.run_id,
            "timestamp": self.timestamp,
            **self.extra,
        }


@pytest_asyncio.fixture
async def redis_conn():
    """Provide a fresh aioredis connection and close it after the test."""
    r = aioredis.from_url(REDIS_URL)
    try:
        await r.ping()
    except Exception as exc:
        pytest.skip(f"Redis not available: {exc}")
    yield r
    await r.aclose()


def _run_id() -> str:
    return uuid4().hex[:8]


# --------------------------------------------------------------------------- #
# 1. emit publishes to the correct Redis channel
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_emit_publishes_to_redis(redis_conn: aioredis.Redis):
    """RedisEventSink.emit() should publish JSON to assessment:{run_id}:events."""
    run_id = _run_id()
    channel = f"assessment:{run_id}:events"

    # Subscribe first so we can capture the published message
    pubsub = redis_conn.pubsub()
    await pubsub.subscribe(channel)
    # Consume the subscribe-confirmation message
    confirmation = await pubsub.get_message(timeout=2.0)
    assert confirmation is not None and confirmation["type"] == "subscribe"

    sink = RedisEventSink(redis_conn, run_id)
    event = MockEvent("step_started", run_id, step="sector_classification")
    await sink.emit(event)

    msg = await pubsub.get_message(timeout=2.0)
    assert msg is not None, "Expected a message on the channel but got None"
    assert msg["type"] == "message"
    payload = json.loads(msg["data"])
    assert payload["event_type"] == "step_started"
    assert payload["run_id"] == run_id
    assert payload["step"] == "sector_classification"
    assert payload["timestamp"] == 1234567890.0

    await pubsub.unsubscribe(channel)
    await pubsub.aclose()

    # Also verify it was persisted to the history list
    history = await redis_conn.lrange(_history_key(run_id), 0, -1)
    assert len(history) == 1
    assert json.loads(history[0])["event_type"] == "step_started"
    await redis_conn.delete(_history_key(run_id))


# --------------------------------------------------------------------------- #
# 2. subscribe_events receives events emitted via the sink
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_subscribe_receives_events(redis_conn: aioredis.Redis):
    """subscribe_events() should yield each event dict that is published."""
    run_id = _run_id()
    received: list[dict] = []

    async def _subscriber():
        async for evt in subscribe_events(REDIS_URL, run_id):
            received.append(evt)

    sub_task = asyncio.create_task(_subscriber())

    # Give the subscriber time to connect and subscribe
    await asyncio.sleep(0.3)

    sink = RedisEventSink(redis_conn, run_id)
    events = [
        MockEvent("step_started", run_id, step="a"),
        MockEvent("step_completed", run_id, step="b"),
        MockEvent("run_completed", run_id),  # terminal — stops subscriber
    ]
    for e in events:
        await sink.emit(e)
        await asyncio.sleep(0.05)

    # Wait for subscriber to finish (it should terminate on run_completed)
    try:
        await asyncio.wait_for(sub_task, timeout=5.0)
    except asyncio.TimeoutError:
        sub_task.cancel()
        pytest.fail("subscribe_events did not terminate after run_completed")

    assert len(received) == 3
    assert received[0]["event_type"] == "step_started"
    assert received[0]["step"] == "a"
    assert received[1]["event_type"] == "step_completed"
    assert received[1]["step"] == "b"
    assert received[2]["event_type"] == "run_completed"


# --------------------------------------------------------------------------- #
# 3. subscribe terminates on run_completed
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_subscribe_terminates_on_run_completed(redis_conn: aioredis.Redis):
    """subscribe_events() must stop iterating when it sees run_completed."""
    run_id = _run_id()
    received: list[dict] = []

    async def _subscriber():
        async for evt in subscribe_events(REDIS_URL, run_id):
            received.append(evt)

    sub_task = asyncio.create_task(_subscriber())
    await asyncio.sleep(0.3)

    sink = RedisEventSink(redis_conn, run_id)
    await sink.emit(MockEvent("step_started", run_id, step="x"))
    await asyncio.sleep(0.05)
    await sink.emit(MockEvent("run_completed", run_id))
    await asyncio.sleep(0.05)
    # This event should NOT be received because the subscriber should have exited
    await sink.emit(MockEvent("step_started", run_id, step="ghost"))

    try:
        await asyncio.wait_for(sub_task, timeout=5.0)
    except asyncio.TimeoutError:
        sub_task.cancel()
        pytest.fail("subscribe_events did not terminate on run_completed")

    event_types = [e["event_type"] for e in received]
    assert "run_completed" in event_types
    assert "ghost" not in [e.get("step") for e in received], (
        "Received event after terminal run_completed"
    )


# --------------------------------------------------------------------------- #
# 4. subscribe terminates on run_failed
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_subscribe_terminates_on_run_failed(redis_conn: aioredis.Redis):
    """subscribe_events() must stop iterating when it sees run_failed."""
    run_id = _run_id()
    received: list[dict] = []

    async def _subscriber():
        async for evt in subscribe_events(REDIS_URL, run_id):
            received.append(evt)

    sub_task = asyncio.create_task(_subscriber())
    await asyncio.sleep(0.3)

    sink = RedisEventSink(redis_conn, run_id)
    await sink.emit(MockEvent("step_started", run_id, step="y"))
    await asyncio.sleep(0.05)
    await sink.emit(MockEvent("run_failed", run_id, error="something broke"))
    await asyncio.sleep(0.05)
    await sink.emit(MockEvent("step_started", run_id, step="ghost"))

    try:
        await asyncio.wait_for(sub_task, timeout=5.0)
    except asyncio.TimeoutError:
        sub_task.cancel()
        pytest.fail("subscribe_events did not terminate on run_failed")

    event_types = [e["event_type"] for e in received]
    assert "run_failed" in event_types
    assert received[-1]["event_type"] == "run_failed"
    assert received[-1]["error"] == "something broke"
    assert "ghost" not in [e.get("step") for e in received]


# --------------------------------------------------------------------------- #
# 5. channel isolation — different run_ids don't interfere
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_channel_isolation(redis_conn: aioredis.Redis):
    """Events for run_id_A must not leak into the subscriber for run_id_B."""
    run_id_a = _run_id()
    run_id_b = _run_id()
    received_a: list[dict] = []
    received_b: list[dict] = []

    async def _sub_a():
        async for evt in subscribe_events(REDIS_URL, run_id_a):
            received_a.append(evt)

    async def _sub_b():
        async for evt in subscribe_events(REDIS_URL, run_id_b):
            received_b.append(evt)

    task_a = asyncio.create_task(_sub_a())
    task_b = asyncio.create_task(_sub_b())
    await asyncio.sleep(0.3)

    sink_a = RedisEventSink(redis_conn, run_id_a)
    sink_b = RedisEventSink(redis_conn, run_id_b)

    # Publish to A only
    await sink_a.emit(MockEvent("step_started", run_id_a, step="only_a"))
    await asyncio.sleep(0.05)

    # Publish to B only
    await sink_b.emit(MockEvent("step_started", run_id_b, step="only_b"))
    await asyncio.sleep(0.05)

    # Terminate both
    await sink_a.emit(MockEvent("run_completed", run_id_a))
    await sink_b.emit(MockEvent("run_completed", run_id_b))

    try:
        await asyncio.wait_for(asyncio.gather(task_a, task_b), timeout=5.0)
    except asyncio.TimeoutError:
        task_a.cancel()
        task_b.cancel()
        pytest.fail("One or both subscribers did not terminate")

    # A should only have its own events
    a_steps = [e.get("step") for e in received_a if e.get("step")]
    b_steps = [e.get("step") for e in received_b if e.get("step")]

    assert "only_a" in a_steps
    assert "only_b" not in a_steps, "run_id_b event leaked into run_id_a subscriber"

    assert "only_b" in b_steps
    assert "only_a" not in b_steps, "run_id_a event leaked into run_id_b subscriber"

    # Each subscriber got exactly 2 events (step_started + run_completed)
    assert len(received_a) == 2
    assert len(received_b) == 2


# --------------------------------------------------------------------------- #
# 6. history replay — late-joining subscriber sees past events
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_subscribe_replays_history(redis_conn: aioredis.Redis):
    """A subscriber connecting after events were emitted should replay full history."""
    run_id = _run_id()
    sink = RedisEventSink(redis_conn, run_id)

    # Emit events BEFORE any subscriber connects
    await sink.emit(MockEvent("assessment_started", run_id))
    await sink.emit(MockEvent("node_started", run_id, node_name="pre_compute"))
    await sink.emit(MockEvent("node_completed", run_id, node_name="pre_compute"))
    await sink.emit(MockEvent("run_completed", run_id))

    # Now subscribe — should replay all 4 events from history
    received: list[dict] = []
    async for evt in subscribe_events(REDIS_URL, run_id):
        received.append(evt)

    assert len(received) == 4
    assert received[0]["event_type"] == "assessment_started"
    assert received[1]["event_type"] == "node_started"
    assert received[1]["node_name"] == "pre_compute"
    assert received[2]["event_type"] == "node_completed"
    assert received[3]["event_type"] == "run_completed"

    # Cleanup
    await redis_conn.delete(_history_key(run_id))


# --------------------------------------------------------------------------- #
# 7. history replay + live events — no duplicates
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_subscribe_deduplicates_replay_and_live(redis_conn: aioredis.Redis):
    """Events emitted before subscribe should appear exactly once (not duped via pub/sub)."""
    run_id = _run_id()
    sink = RedisEventSink(redis_conn, run_id)

    # Emit one event before subscriber connects
    await sink.emit(MockEvent("node_started", run_id, node_name="pre_compute"))

    received: list[dict] = []

    async def _subscriber():
        async for evt in subscribe_events(REDIS_URL, run_id):
            received.append(evt)

    sub_task = asyncio.create_task(_subscriber())
    await asyncio.sleep(0.3)

    # Emit more events after subscriber is connected
    await sink.emit(MockEvent("node_completed", run_id, node_name="pre_compute"))
    await asyncio.sleep(0.05)
    await sink.emit(MockEvent("run_completed", run_id))

    try:
        await asyncio.wait_for(sub_task, timeout=5.0)
    except asyncio.TimeoutError:
        sub_task.cancel()
        pytest.fail("subscribe_events did not terminate")

    # Should get exactly 3: 1 replayed + 2 live
    assert len(received) == 3
    assert received[0]["event_type"] == "node_started"
    assert received[1]["event_type"] == "node_completed"
    assert received[2]["event_type"] == "run_completed"

    await redis_conn.delete(_history_key(run_id))
