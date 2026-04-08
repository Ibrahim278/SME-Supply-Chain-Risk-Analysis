"""HTTP client helpers with retry logic for transient errors.

Pure functions only -- no module-level mutable singletons.

Provides:
    create_http_client() -- create a new httpx.AsyncClient with configured transport
    fetch()              -- async request helper that retries on 429/502/503/504
"""
from __future__ import annotations

import httpx
from tenacity import (
    retry,
    retry_if_result,
    stop_after_attempt,
    wait_exponential,
)

from srmf.settings import HttpSettings

RETRIABLE_STATUS_CODES = frozenset({429, 502, 503, 504})


def create_http_client(http_settings: HttpSettings | None = None) -> httpx.AsyncClient:
    """Create a new httpx.AsyncClient with configured transport and timeouts.

    NOT a singleton -- callers are responsible for the client lifecycle.

    IMPORTANT: When passing a custom transport, connection limits MUST be
    set on the transport -- client-level ``limits=`` is ignored.
    """
    if http_settings is None:
        http_settings = HttpSettings()
    transport = httpx.AsyncHTTPTransport(
        retries=3,
        limits=httpx.Limits(
            max_connections=http_settings.max_connections,
            max_keepalive_connections=http_settings.max_keepalive_connections,
        ),
    )
    return httpx.AsyncClient(
        transport=transport,
        timeout=httpx.Timeout(
            connect=http_settings.connect_timeout,
            read=http_settings.read_timeout,
            write=http_settings.write_timeout,
            pool=http_settings.pool_timeout,
        ),
    )


def _is_retriable(response: httpx.Response) -> bool:
    """Return True if the response status code should trigger a retry."""
    return response.status_code in RETRIABLE_STATUS_CODES


@retry(
    stop=stop_after_attempt(4),  # 1 initial + 3 retries
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_result(_is_retriable),
)
async def fetch(
    client: httpx.AsyncClient, method: str, url: str, **kwargs
) -> httpx.Response:
    """Make an HTTP request with retry on transient errors (429/502/503/504).

    Connection-level retries are handled by the transport (retries=3).
    HTTP status retries are handled by tenacity (up to 3 retries with
    exponential backoff).

    Non-retriable statuses (400, 401, 404, 500) are returned immediately.
    """
    return await client.request(method, url, **kwargs)
