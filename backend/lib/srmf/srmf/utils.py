"""Shared utilities."""
from __future__ import annotations

import functools
import logging
import time
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


def timed(fn):
    """Decorator that logs async function execution time at DEBUG level."""
    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        t0 = time.perf_counter()
        result = await fn(*args, **kwargs)
        logger.debug("[timing] %s: %.2fs", fn.__name__, time.perf_counter() - t0)
        return result
    return wrapper


def normalize_url(url: str) -> str:
    """Normalize a URL for use as a cache key: lowercase hostname, strip fragment, keep query params."""
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    path = parsed.path or "/"
    query = f"?{parsed.query}" if parsed.query else ""
    scheme = parsed.scheme or "https"
    return f"{scheme}://{hostname}{path}{query}"
