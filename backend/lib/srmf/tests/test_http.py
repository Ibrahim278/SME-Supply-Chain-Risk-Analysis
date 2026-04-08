"""Tests for srmf.http -- HTTP client helpers and retry logic (no singletons)."""
from __future__ import annotations

import httpx
import pytest
import respx
from tenacity import wait_none

from srmf.http import create_http_client, fetch
from srmf.settings import HttpSettings


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _fast_retry():
    """Patch fetch retry wait to wait_none() for test speed."""
    original_wait = fetch.retry.wait
    fetch.retry.wait = wait_none()
    yield
    fetch.retry.wait = original_wait


# ---------------------------------------------------------------------------
# create_http_client tests
# ---------------------------------------------------------------------------

class TestCreateHttpClient:
    def test_returns_async_client(self):
        client = create_http_client()
        assert isinstance(client, httpx.AsyncClient)

    def test_each_call_returns_new_instance(self):
        """create_http_client returns fresh instances (no singleton)."""
        client1 = create_http_client()
        client2 = create_http_client()
        assert client1 is not client2

    def test_correct_timeout_values(self):
        hs = HttpSettings()
        client = create_http_client(hs)
        timeout = client.timeout
        assert timeout.connect == hs.connect_timeout  # 5.0
        assert timeout.read == hs.read_timeout  # 15.0
        assert timeout.write == hs.write_timeout  # 5.0
        assert timeout.pool == hs.pool_timeout  # 10.0


# ---------------------------------------------------------------------------
# fetch() retry tests
# ---------------------------------------------------------------------------

class TestFetch:
    async def test_200_returns_without_retry(self, show_output):
        call_count = 0

        def side_effect(request):
            nonlocal call_count
            call_count += 1
            return httpx.Response(200, text="ok")

        async with respx.mock:
            respx.get("https://test.example.com/ok").mock(side_effect=side_effect)
            async with httpx.AsyncClient() as client:
                resp = await fetch(client, "GET", "https://test.example.com/ok")

                if show_output:
                    print(f"\n--- test_200_returns_without_retry ---")
                    print(f"status_code: {resp.status_code}")
                    print(f"call_count: {call_count}")

                assert resp.status_code == 200
                assert call_count == 1

    async def test_429_retries_then_succeeds(self, show_output):
        call_count = 0

        def side_effect(request):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return httpx.Response(429, text="rate limited")
            return httpx.Response(200, text="ok")

        async with respx.mock:
            respx.get("https://test.example.com/rate").mock(side_effect=side_effect)
            async with httpx.AsyncClient() as client:
                resp = await fetch(client, "GET", "https://test.example.com/rate")

                if show_output:
                    print(f"\n--- test_429_retries_then_succeeds ---")
                    print(f"final status_code: {resp.status_code}")
                    print(f"call_count: {call_count}")

                assert resp.status_code == 200
                assert call_count == 2

    async def test_503_retries_then_succeeds(self, show_output):
        call_count = 0

        def side_effect(request):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return httpx.Response(503, text="unavailable")
            return httpx.Response(200, text="ok")

        async with respx.mock:
            respx.get("https://test.example.com/unavail").mock(side_effect=side_effect)
            async with httpx.AsyncClient() as client:
                resp = await fetch(client, "GET", "https://test.example.com/unavail")

                if show_output:
                    print(f"\n--- test_503_retries_then_succeeds ---")
                    print(f"final status_code: {resp.status_code}")
                    print(f"call_count: {call_count}")

                assert resp.status_code == 200
                assert call_count == 2

    async def test_404_does_not_retry(self, show_output):
        call_count = 0

        def side_effect(request):
            nonlocal call_count
            call_count += 1
            return httpx.Response(404, text="not found")

        async with respx.mock:
            respx.get("https://test.example.com/missing").mock(side_effect=side_effect)
            async with httpx.AsyncClient() as client:
                resp = await fetch(client, "GET", "https://test.example.com/missing")

                if show_output:
                    print(f"\n--- test_404_does_not_retry ---")
                    print(f"status_code: {resp.status_code}")
                    print(f"call_count: {call_count}")

                assert resp.status_code == 404
                assert call_count == 1

    async def test_401_does_not_retry(self, show_output):
        call_count = 0

        def side_effect(request):
            nonlocal call_count
            call_count += 1
            return httpx.Response(401, text="unauthorized")

        async with respx.mock:
            respx.get("https://test.example.com/auth").mock(side_effect=side_effect)
            async with httpx.AsyncClient() as client:
                resp = await fetch(client, "GET", "https://test.example.com/auth")

                if show_output:
                    print(f"\n--- test_401_does_not_retry ---")
                    print(f"status_code: {resp.status_code}")
                    print(f"call_count: {call_count}")

                assert resp.status_code == 401
                assert call_count == 1
