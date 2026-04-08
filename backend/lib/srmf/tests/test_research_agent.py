"""Tests for the research agent wrapper (run_research).

All tests use mock LLM and mock agents -- no real API calls.
Pre-persist and entity resolution tests have moved to test_pre_compute.py.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from srmf.agents.research_agent import run_research
from srmf.agents.state import initial_state


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_er_config(mode: str = "orchestrator"):
    """Build a minimal entity resolution config for testing."""
    config = MagicMock()
    config.orchestration_mode = mode
    config.disambiguation.mode = "top_match_wins"
    config.disambiguation.score_margin = 5
    return config


def _mock_store() -> MagicMock:
    """Create a mock AssessmentStore with async methods."""
    store = MagicMock()
    _objects: dict[str, dict] = {}
    _entity_profile: dict | None = None

    async def _persist(collection, id, obj):
        _objects.setdefault(collection, {})[id] = obj

    async def _fetch_all(collection):
        return dict(_objects.get(collection, {}))

    async def _entity_profile_fn():
        return _entity_profile

    async def _save_entity_profile(profile):
        nonlocal _entity_profile
        _entity_profile = profile

    store.persist = AsyncMock(side_effect=_persist)
    store.fetch_all = AsyncMock(side_effect=_fetch_all)
    store.entity_profile = AsyncMock(side_effect=_entity_profile_fn)
    store.save_entity_profile = AsyncMock(side_effect=_save_entity_profile)
    store._objects = _objects
    store._entity_profile_ref = lambda: _entity_profile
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
# Test 1: First pass invokes agent and reads from store
# ---------------------------------------------------------------------------


@patch("srmf.agents.research_agent.create_agent")
@patch("srmf.agents.research_agent.load_entity_resolution_config")
async def test_research_first_pass(
    mock_load_config, mock_create_agent, show_output,
):
    """First pass (loop_count=0): invokes agent via AgentRunner, reads from store."""
    er_config = _make_er_config("orchestrator")
    mock_load_config.return_value = er_config

    store = _mock_store()

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_research(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Verify agent was invoked
    mock_agent.ainvoke.assert_called_once()

    # Verify return dict structure
    assert result["research_gaps"] == []
    assert result["loop_count"] == 1
    assert "findings" in result
    assert "entity_profile" in result
    assert "identified_persons" in result
    assert "metadata" in result

    if show_output:
        print(f"\n  First pass result keys: {list(result.keys())}")
        print(f"  loop_count: {result['loop_count']}")
        print(f"  research_gaps: {result['research_gaps']}")


# ---------------------------------------------------------------------------
# Test 2: Agent invoked regardless of orchestration mode
# ---------------------------------------------------------------------------


@patch("srmf.agents.research_agent.create_agent")
@patch("srmf.agents.research_agent.load_entity_resolution_config")
async def test_research_agent_mode(
    mock_load_config, mock_create_agent, show_output,
):
    """Agent mode: research agent still invokes (pre-compute handles resolution separately)."""
    er_config = _make_er_config("agent")
    mock_load_config.return_value = er_config

    store = _mock_store()

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_research(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Verify agent was invoked
    mock_agent.ainvoke.assert_called_once()

    assert result["research_gaps"] == []
    assert result["loop_count"] == 1

    if show_output:
        print(f"\n  Agent mode result keys: {list(result.keys())}")
        print(f"  agent invoked: {mock_agent.ainvoke.called}")


# ---------------------------------------------------------------------------
# Test 3: Second pass has pass-2 user message
# ---------------------------------------------------------------------------


@patch("srmf.agents.research_agent.create_agent")
@patch("srmf.agents.research_agent.load_entity_resolution_config")
async def test_research_second_pass(
    mock_load_config, mock_create_agent, show_output,
):
    """loop_count=1: prompt contains second-pass instruction."""
    er_config = _make_er_config("orchestrator")
    mock_load_config.return_value = er_config

    store = _mock_store()

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    state["loop_count"] = 1  # second pass
    state["research_gaps"] = ["T4_EPI: no entity-level environmental data"]

    result = await run_research(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Verify agent was invoked with second-pass user message
    call_args = mock_agent.ainvoke.call_args
    messages = call_args[0][0]["messages"]
    user_msg = messages[0].content
    assert "pass 2" in user_msg.lower(), f"Expected 'pass 2' in user message, got: {user_msg[:100]}"

    # loop_count incremented from 1 to 2
    assert result["loop_count"] == 2

    if show_output:
        print(f"\n  Second pass user message: {user_msg[:150]}")
        print(f"  loop_count: {result['loop_count']}")


# ---------------------------------------------------------------------------
# Test 4: research_gaps always reset
# ---------------------------------------------------------------------------


@patch("srmf.agents.research_agent.create_agent")
@patch("srmf.agents.research_agent.load_entity_resolution_config")
async def test_research_gaps_always_reset(
    mock_load_config, mock_create_agent, show_output,
):
    """Verify return dict always has research_gaps=[] regardless of input state."""
    er_config = _make_er_config("agent")
    mock_load_config.return_value = er_config

    store = _mock_store()

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    state["research_gaps"] = ["T4_EPI: gap1", "T7_NO_POLICY: gap2"]

    result = await run_research(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    assert result["research_gaps"] == [], (
        f"Expected research_gaps=[], got {result['research_gaps']}"
    )

    if show_output:
        print(f"\n  Input gaps: {state['research_gaps']}")
        print(f"  Output gaps: {result['research_gaps']}")


# ---------------------------------------------------------------------------
# Test 5: Reads from store, not agent return
# ---------------------------------------------------------------------------


@patch("srmf.agents.research_agent.create_agent")
@patch("srmf.agents.research_agent.load_entity_resolution_config")
async def test_research_reads_from_store_not_agent(
    mock_load_config, mock_create_agent, show_output,
):
    """Verify wrapper reads store.all('findings') not agent return dict."""
    er_config = _make_er_config("agent")
    mock_load_config.return_value = er_config

    store = _mock_store()

    # Agent side-effect: writes findings to store during ainvoke
    async def _agent_side_effect(msgs, config=None):
        await store.persist("findings", "web_f1", {
            "finding_id": "web_f1",
            "theme_id": "T5",
            "source": "web",
        })
        # Return dict does NOT contain findings (wrapper should ignore this)
        return {"messages": [], "bogus_findings": {"should_be_ignored": True}}

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(side_effect=_agent_side_effect)
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_research(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Findings should come from store, containing web_f1
    assert "web_f1" in result["findings"]
    # Agent return bogus_findings should NOT be in result
    assert "bogus_findings" not in result

    if show_output:
        print(f"\n  Findings from store: {list(result['findings'].keys())}")
        print(f"  'bogus_findings' in result: {'bogus_findings' in result}")


# ---------------------------------------------------------------------------
# Test 6: Transient error retry (via AgentRunner)
# ---------------------------------------------------------------------------


@patch("srmf.agents.research_agent.create_agent")
@patch("srmf.agents.research_agent.load_entity_resolution_config")
@patch("srmf.agents.runner.asyncio.sleep", new_callable=AsyncMock)
async def test_research_transient_error_retry(
    mock_sleep, mock_load_config, mock_create_agent, show_output,
):
    """Mock ainvoke to raise httpx.TimeoutException once then succeed."""
    er_config = _make_er_config("agent")
    mock_load_config.return_value = er_config

    store = _mock_store()

    call_count = 0

    async def _ainvoke_side_effect(msgs, config=None):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise httpx.TimeoutException("Connection timed out")
        return {"messages": []}

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(side_effect=_ainvoke_side_effect)
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_research(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Should have retried and succeeded
    assert call_count == 2, f"Expected 2 ainvoke calls (1 fail + 1 retry), got {call_count}"
    mock_sleep.assert_called_once_with(2)

    # Still returns valid result
    assert result["loop_count"] == 1
    assert result["research_gaps"] == []

    if show_output:
        print(f"\n  ainvoke call count: {call_count}")
        print(f"  sleep called: {mock_sleep.called}")
        print(f"  Result valid: loop_count={result['loop_count']}")


# ---------------------------------------------------------------------------
# Test 7: Failed sources from store
# ---------------------------------------------------------------------------


@patch("srmf.agents.research_agent.create_agent")
@patch("srmf.agents.research_agent.load_entity_resolution_config")
async def test_research_failed_sources_from_store(
    mock_load_config, mock_create_agent, show_output,
):
    """Verify wrapper reads failed_sources from store, not just from input state."""
    er_config = _make_er_config("agent")
    mock_load_config.return_value = er_config

    store = _mock_store()

    # Agent writes failed_sources to store during execution
    async def _agent_side_effect(msgs, config=None):
        await store.persist("failed_sources", "brightdata", {"error": "rate_limit"})
        await store.persist("failed_sources", "cpi_api", {"error": "timeout"})
        return {"messages": []}

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(side_effect=_agent_side_effect)
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    # Some failed_sources already in state from prior pass
    state["metadata"]["failed_sources"] = ["gleif"]

    result = await run_research(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    failed = result["metadata"]["failed_sources"]
    # Should contain store-reported failures AND state-carried failures
    assert "brightdata" in failed, f"Expected 'brightdata' in failed_sources, got {failed}"
    assert "cpi_api" in failed, f"Expected 'cpi_api' in failed_sources, got {failed}"
    assert "gleif" in failed, f"Expected 'gleif' in failed_sources, got {failed}"

    if show_output:
        print(f"\n  Failed sources: {sorted(failed)}")
        print(f"  From store: brightdata, cpi_api")
        print(f"  From state: gleif")
