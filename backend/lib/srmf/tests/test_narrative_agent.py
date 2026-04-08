"""Tests for the narrative agent wrapper (run_narrative).

All tests use mock LLM and mock agents -- no real API calls.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from srmf.agents.narrative_agent import run_narrative
from srmf.agents.state import initial_state


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_store(report_data: dict | None = None, markdown: str = "") -> MagicMock:
    """Create a mock AssessmentStore with async report and fetch methods."""
    store = MagicMock()
    store.report = AsyncMock(return_value=report_data)
    store.fetch = AsyncMock(return_value=markdown)
    return store


def _mock_llm_factory():
    """Return a callable that returns a mock LLM."""
    mock_llm = MagicMock()
    return lambda agent_name: mock_llm


def _mock_toolsets() -> MagicMock:
    """Create a mock Toolsets with empty tool lists."""
    toolsets = MagicMock()
    toolsets.research = []
    toolsets.scoring = []
    toolsets.narrative = []
    return toolsets


# ---------------------------------------------------------------------------
# Test 1: Reads report from store
# ---------------------------------------------------------------------------


@patch("srmf.agents.narrative_agent.create_agent")
async def test_narrative_reads_report_from_store(mock_create_agent, show_output):
    """Mock agent populates store with report. Verify wrapper returns report_markdown and report_json."""
    report_data = {
        "executive_summary": "Medium risk supplier in Mining sector",
        "themes": {"T1": {"score": 25.0, "assessment": "LEI verified"}},
    }
    report_markdown = "# Risk Assessment\n\nTest Corp is a medium-risk supplier..."

    store = _mock_store(report_data, markdown=report_markdown)

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_narrative(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    assert result["report_markdown"] == "# Risk Assessment\n\nTest Corp is a medium-risk supplier..."
    assert result["report_json"] == report_data
    assert "themes" in result["report_json"]

    if show_output:
        print(f"\n  report_markdown length: {len(result['report_markdown'])}")
        print(f"  report_json keys: {list(result['report_json'].keys())}")
        print(f"  report_markdown preview: {result['report_markdown'][:80]}")


# ---------------------------------------------------------------------------
# Test 2: Returns defaults on empty store
# ---------------------------------------------------------------------------


@patch("srmf.agents.narrative_agent.create_agent")
async def test_narrative_returns_defaults_on_empty_store(mock_create_agent, show_output):
    """Agent completes but saves nothing. Verify wrapper returns empty defaults."""
    store = _mock_store(None)

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_narrative(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    assert result["report_markdown"] == ""
    assert result["report_json"] == {}

    if show_output:
        print(f"\n  Defaults returned:")
        print(f"  report_markdown: '{result['report_markdown']}'")
        print(f"  report_json: {result['report_json']}")


# ---------------------------------------------------------------------------
# Test 3: Creates fresh agent
# ---------------------------------------------------------------------------


@patch("srmf.agents.narrative_agent.create_agent")
async def test_narrative_creates_fresh_agent(mock_create_agent, show_output):
    """Verify create_agent is called fresh per invocation."""
    store = _mock_store(None)

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_agent.update_state = MagicMock()
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    await run_narrative(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    mock_create_agent.assert_called_once()
    call_kwargs = mock_create_agent.call_args
    assert call_kwargs.kwargs.get("name") == "narrative" or (
        len(call_kwargs.args) == 0 and call_kwargs[1].get("name") == "narrative"
    )

    if show_output:
        print(f"\n  create_agent called: {mock_create_agent.called}")
        print(f"  create_agent call count: {mock_create_agent.call_count}")
        print(f"  agent name: 'narrative'")


# ---------------------------------------------------------------------------
# Test 4: Replay on missing report (succeeds)
# ---------------------------------------------------------------------------


@patch("srmf.agents.narrative_agent.create_agent")
async def test_narrative_replays_on_missing_report(mock_create_agent, show_output):
    """Store returns None after first run, then report after replay.

    Verifies that:
    1. The wrapper triggers replay (calls update_state on the agent)
    2. After replay, report is read successfully
    3. Correct results are returned
    """
    report_data = {
        "executive_summary": "Low risk",
    }
    store = MagicMock()
    store.report = AsyncMock(side_effect=[None, report_data])
    store.fetch = AsyncMock(return_value="# Risk Report\nTest Corp assessment...")

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_agent.update_state = MagicMock()
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_narrative(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Replay triggered
    mock_agent.update_state.assert_called_once()

    # ainvoke called twice: initial run + replay
    assert mock_agent.ainvoke.call_count == 2

    # Second ainvoke is replay (input=None)
    replay_call = mock_agent.ainvoke.call_args_list[1]
    assert replay_call.args[0] is None, "Replay should invoke with None"

    # Result should have the report
    assert result["report_markdown"] == "# Risk Report\nTest Corp assessment..."
    assert result["report_json"] == report_data

    if show_output:
        print(f"\n  update_state called: {mock_agent.update_state.call_count}")
        print(f"  ainvoke call count: {mock_agent.ainvoke.call_count}")
        print(f"  result markdown: {result['report_markdown'][:60]}")


# ---------------------------------------------------------------------------
# Test 5: Replay still fails (report missing after both attempts)
# ---------------------------------------------------------------------------


@patch("srmf.agents.narrative_agent.create_agent")
async def test_narrative_replay_still_fails(mock_create_agent, show_output):
    """Store returns None on both checks. Wrapper returns empty defaults."""
    store = MagicMock()
    store.report = AsyncMock(return_value=None)

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_agent.update_state = MagicMock()
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_narrative(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Replay was attempted
    mock_agent.update_state.assert_called_once()

    # Final result is empty defaults
    assert result["report_markdown"] == ""
    assert result["report_json"] == {}

    if show_output:
        print(f"\n  Replay attempted: {mock_agent.update_state.called}")
        print(f"  report() calls: {store.report.call_count}")
        print(f"  Empty defaults returned: {result}")


# ---------------------------------------------------------------------------
# Test 6: Replay uses thread_id in config
# ---------------------------------------------------------------------------


@patch("srmf.agents.narrative_agent.create_agent")
async def test_narrative_replay_uses_thread_id(mock_create_agent, show_output):
    """Verify replay update_state and ainvoke use thread_id in configurable."""
    report_data = {"summary": "ok"}
    store = MagicMock()
    store.report = AsyncMock(side_effect=[None, report_data])
    store.fetch = AsyncMock(return_value="# Report")

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_agent.update_state = MagicMock()
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    state["metadata"] = {"run_id": "run_xyz"}

    await run_narrative(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Check thread_id in initial ainvoke config
    initial_config = mock_agent.ainvoke.call_args_list[0].kwargs.get("config", {})
    assert initial_config.get("configurable", {}).get("thread_id") == "narrative_run_xyz"

    # Check thread_id in update_state
    us_args = mock_agent.update_state.call_args.args
    assert us_args[0]["configurable"]["thread_id"] == "narrative_run_xyz"

    # Check thread_id in replay ainvoke
    replay_config = mock_agent.ainvoke.call_args_list[1].kwargs.get("config", {})
    assert replay_config.get("configurable", {}).get("thread_id") == "narrative_run_xyz"

    if show_output:
        print(f"\n  Initial config: {initial_config}")
        print(f"  Replay config: {replay_config}")
        print(f"  thread_id: narrative_run_xyz")


# ---------------------------------------------------------------------------
# Test 7: Short-circuit path does not use replay
# ---------------------------------------------------------------------------


@patch("srmf.agents.narrative_agent.RenderSanctionsAlertTool")
async def test_narrative_short_circuit_no_replay(mock_alert_tool_cls, show_output):
    """Short-circuit (sanctions alert) bypasses agent entirely, no replay needed."""
    mock_tool = MagicMock()
    mock_result = MagicMock()
    mock_result.ok = True
    mock_result.data.markdown = "## SANCTIONS ALERT"
    mock_result.data.json_data = {"alert": True}
    mock_tool.run = AsyncMock(return_value=mock_result)
    mock_alert_tool_cls.return_value = mock_tool

    store = MagicMock()
    state = initial_state("Test Corp", "US", "Mining")
    state["short_circuit"] = True

    result = await run_narrative(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    assert result["report_markdown"] == "## SANCTIONS ALERT"
    assert result["report_json"] == {"alert": True}
    # store.report should NOT have been called (short-circuit path)
    store.report.assert_not_called()

    if show_output:
        print(f"\n  Short-circuit result: {result}")
        print(f"  store.report called: {store.report.called}")
