"""Shared test fixtures for SRMF test suite."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest


FIXTURE_DIR = Path(__file__).parent / "fixtures"


def pytest_addoption(parser):
    parser.addoption(
        "--show-output", action="store_true", default=False,
        help="Print tool/function results in tests for manual inspection",
    )


@pytest.fixture(autouse=True)
def _reset_scrape_failed_domains():
    """Reset the per-run failed domains set between tests."""
    from srmf.tools.scrape import reset_failed_domains
    reset_failed_domains()


@pytest.fixture(autouse=True)
def _reset_config_shim():
    """Reset the backward-compat settings shim so each test gets fresh settings."""
    from srmf.config import _reset_settings_shim
    _reset_settings_shim()
    yield
    _reset_settings_shim()


@pytest.fixture
def show_output(request) -> bool:
    """True when --show-output flag is passed. Tests use this to print results."""
    return request.config.getoption("--show-output")


@pytest.fixture
def fixture_dir() -> Path:
    """Return the path to the test fixtures directory."""
    return FIXTURE_DIR


def load_fixture(name: str) -> Any:
    """Load a JSON fixture file by name (with or without .json extension)."""
    path = FIXTURE_DIR / name
    if not path.suffix:
        path = path.with_suffix(".json")
    with open(path) as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Event testing utilities
# ---------------------------------------------------------------------------


class CollectorEventSink:
    """Test utility that collects emitted events for assertion.

    Implements the EventSink protocol (async emit) and provides
    of_type() for filtering collected events by class.
    """

    def __init__(self) -> None:
        from srmf.events import AssessmentEvent
        self.events: list[AssessmentEvent] = []

    async def emit(self, event: Any) -> None:
        self.events.append(event)

    def of_type(self, event_cls: type) -> list:
        return [e for e in self.events if isinstance(e, event_cls)]


@pytest.fixture
def collector_sink() -> CollectorEventSink:
    """Provide a CollectorEventSink instance for event collection tests."""
    return CollectorEventSink()
