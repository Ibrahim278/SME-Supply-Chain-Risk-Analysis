"""Redis pub/sub event sink and SSE helpers for pipeline event streaming."""
from __future__ import annotations

import json
import logging
from typing import Any

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

_HISTORY_TTL = 3600  # 1 hour


def _channel_name(run_id: str) -> str:
    return f"assessment:{run_id}:events"


def _history_key(run_id: str) -> str:
    return f"assessment:{run_id}:history"


class RedisEventSink:
    """Implements srmf.interfaces.EventSink — publishes events to Redis pub/sub.

    Also persists every event to a Redis list so late-joining SSE clients
    can replay the full history.
    """

    def __init__(self, redis: aioredis.Redis, run_id: str) -> None:
        self._redis = redis
        self._run_id = run_id
        self._channel = _channel_name(run_id)
        self._history = _history_key(run_id)

    async def emit(self, event: Any) -> None:
        """Publish an AssessmentEvent and append to history list."""
        payload = json.dumps(event.to_dict())
        pipe = self._redis.pipeline()
        pipe.publish(self._channel, payload)
        pipe.rpush(self._history, payload)
        pipe.expire(self._history, _HISTORY_TTL)
        await pipe.execute()

    async def emit_dict(self, data: dict) -> None:
        """Publish a raw dict event (for cancellation signals from sme2 code)."""
        payload = json.dumps(data)
        pipe = self._redis.pipeline()
        pipe.publish(self._channel, payload)
        pipe.rpush(self._history, payload)
        pipe.expire(self._history, _HISTORY_TTL)
        await pipe.execute()


async def subscribe_events(redis_url: str, run_id: str):
    """Async generator that yields parsed event dicts.

    Uses the history list as the source of truth. Pub/sub is only used as a
    wake-up signal so we don't poll. On connect, replays all prior events,
    then yields new ones as they arrive. Terminates on terminal events.
    """
    terminal_types = {"run_completed", "run_failed", "run_cancelled"}
    r = aioredis.from_url(redis_url)
    pubsub = r.pubsub()
    hist_key = _history_key(run_id)
    try:
        # Subscribe for wake-up notifications
        await pubsub.subscribe(_channel_name(run_id))

        # Replay existing history
        cursor = 0
        history = await r.lrange(hist_key, 0, -1)
        for raw in history:
            data = json.loads(raw)
            cursor += 1
            yield data
            if data.get("event_type") in terminal_types:
                return

        # Wait for new events via pub/sub, read from history list
        async for message in pubsub.listen():
            if message["type"] != "message":
                continue
            # Pub/sub message is a wake-up — read new entries from history
            new_entries = await r.lrange(hist_key, cursor, -1)
            for raw in new_entries:
                data = json.loads(raw)
                cursor += 1
                yield data
                if data.get("event_type") in terminal_types:
                    return
    finally:
        await pubsub.unsubscribe(_channel_name(run_id))
        await pubsub.aclose()
        await r.aclose()
