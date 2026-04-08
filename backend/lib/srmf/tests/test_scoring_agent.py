"""Tests for the scoring agent wrapper (run_scoring).

All tests use mock LLM and mock agents -- no real API calls.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from srmf.agents.scoring_agent import run_scoring
from srmf.agents.state import initial_state
from srmf.models import ScoringOutcome


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_store(outcome: ScoringOutcome | None = None) -> MagicMock:
    """Create a mock AssessmentStore with async scoring_outcome method."""
    store = MagicMock()
    store.scoring_outcome = AsyncMock(return_value=outcome)
    store.fetch_all = AsyncMock(return_value={})
    store.entity_profile = AsyncMock(return_value={})
    return store


def _dummy_outcome() -> ScoringOutcome:
    """Minimal ScoringOutcome for tests that don't care about scores."""
    return ScoringOutcome(
        theme_scores={"T1": 0.0},
        composite_score=0.0,
        traffic_light="green",
        confidence_grade="C",
    )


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
# Test 1: Reads outcome from store
# ---------------------------------------------------------------------------


@patch("srmf.agents.scoring_agent.create_agent")
async def test_scoring_reads_outcome_from_store(mock_create_agent, show_output):
    """Mock agent populates store with ScoringOutcome. Verify wrapper returns correct fields."""
    outcome = ScoringOutcome(
        theme_scores={"T1": 25.0, "T2": 50.0, "T3": 10.0},
        composite_score=28.5,
        traffic_light="amber",
        confidence_grade="B",
        red_flags=[{"id": 5, "description": "credible labor allegation"}],
        research_gaps=["T4_EPI: no entity-level data"],
    )

    store = _mock_store(outcome)

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_scoring(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    assert result["theme_scores"] == {"T1": 25.0, "T2": 50.0, "T3": 10.0}
    assert result["composite_score"] == 28.5
    assert result["confidence_grade"] == "B"
    assert len(result["red_flags"]) == 1
    assert result["red_flags"][0]["id"] == 5
    assert result["research_gaps"] == ["T4_EPI: no entity-level data"]

    if show_output:
        print(f"\n  theme_scores: {result['theme_scores']}")
        print(f"  composite_score: {result['composite_score']}")
        print(f"  confidence_grade: {result['confidence_grade']}")
        print(f"  red_flags: {result['red_flags']}")
        print(f"  research_gaps: {result['research_gaps']}")


# ---------------------------------------------------------------------------
# Test 2: Returns defaults on empty store
# ---------------------------------------------------------------------------


@patch("srmf.agents.scoring_agent.create_agent")
async def test_scoring_returns_failure_signal_on_empty_store(mock_create_agent, show_output):
    """Agent completes but saves nothing. Verify wrapper returns defaults with failure signal."""
    store = _mock_store(None)

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_scoring(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    assert result["theme_scores"] == {}
    assert result["composite_score"] == 0.0
    assert result["confidence_grade"] == "C"
    assert result["red_flags"] == []
    assert any("SCORING_FAILED" in g for g in result["research_gaps"])

    if show_output:
        print(f"\n  Defaults returned with failure signal:")
        print(f"  theme_scores: {result['theme_scores']}")
        print(f"  composite_score: {result['composite_score']}")
        print(f"  confidence_grade: {result['confidence_grade']}")
        print(f"  research_gaps: {result['research_gaps']}")


# ---------------------------------------------------------------------------
# Test 3: Creates fresh agent
# ---------------------------------------------------------------------------


@patch("srmf.agents.scoring_agent.create_agent")
async def test_scoring_creates_fresh_agent(mock_create_agent, show_output):
    """Verify create_agent is called (not reusing a cached agent)."""
    store = _mock_store(_dummy_outcome())

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    await run_scoring(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    mock_create_agent.assert_called_once()
    call_kwargs = mock_create_agent.call_args
    assert call_kwargs.kwargs.get("name") == "scoring" or (
        len(call_kwargs.args) == 0 and call_kwargs[1].get("name") == "scoring"
    )

    if show_output:
        print(f"\n  create_agent called: {mock_create_agent.called}")
        print(f"  create_agent call count: {mock_create_agent.call_count}")
        print(f"  agent name: 'scoring'")


# ---------------------------------------------------------------------------
# Test 4: Uses correct recursion limit
# ---------------------------------------------------------------------------


@patch("srmf.agents.scoring_agent.config")
@patch("srmf.agents.scoring_agent.create_agent")
async def test_scoring_uses_correct_recursion_limit(
    mock_create_agent, mock_config, show_output,
):
    """Verify ainvoke called with config={"recursion_limit": SCORING_MAX_STEPS}."""
    mock_config.SCORING_MAX_STEPS = 20
    mock_config.LLM_FALLBACK_MODEL = ""

    store = _mock_store(_dummy_outcome())

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")

    await run_scoring(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    ainvoke_call = mock_agent.ainvoke.call_args
    invoke_config = ainvoke_call.kwargs.get("config") or ainvoke_call[1].get("config")
    assert invoke_config["recursion_limit"] == 20, (
        f"Expected recursion_limit=20, got {invoke_config}"
    )

    if show_output:
        print(f"\n  ainvoke config: {invoke_config}")
        print(f"  scoring_max_steps: 20")


# ---------------------------------------------------------------------------
# Test 5: Replay on missing outcome (succeeds)
# ---------------------------------------------------------------------------


@patch("srmf.agents.scoring_agent.create_agent")
async def test_scoring_replays_on_missing_outcome(mock_create_agent, show_output):
    """Store returns None after first run, then outcome after replay.

    Verifies that:
    1. The wrapper triggers replay (calls update_state on the agent)
    2. After replay, outcome is read successfully
    3. Correct results are returned
    """
    outcome = _dummy_outcome()
    store = MagicMock()
    store.scoring_outcome = AsyncMock(side_effect=[None, outcome])
    store.fetch_all = AsyncMock(return_value={})
    store.entity_profile = AsyncMock(return_value={})

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_agent.update_state = MagicMock()
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_scoring(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # update_state must have been called (replay triggered)
    mock_agent.update_state.assert_called_once()

    # ainvoke called twice: initial run + replay
    assert mock_agent.ainvoke.call_count == 2

    # Second ainvoke call should be replay (input=None)
    replay_call = mock_agent.ainvoke.call_args_list[1]
    assert replay_call.args[0] is None, "Replay should invoke with None"

    # Result should have the outcome
    assert result["theme_scores"] == {"T1": 0.0}
    assert result["composite_score"] == 0.0

    if show_output:
        print(f"\n  update_state called: {mock_agent.update_state.call_count}")
        print(f"  ainvoke call count: {mock_agent.ainvoke.call_count}")
        print(f"  replay ainvoke input: None")
        print(f"  result: {result}")


# ---------------------------------------------------------------------------
# Test 6: Replay still fails (outcome missing after both attempts)
# ---------------------------------------------------------------------------


@patch("srmf.agents.scoring_agent.create_agent")
async def test_scoring_replay_still_fails(mock_create_agent, show_output):
    """Store returns None on both checks. Wrapper returns failure defaults."""
    store = MagicMock()
    store.scoring_outcome = AsyncMock(return_value=None)
    store.fetch_all = AsyncMock(return_value={})
    store.entity_profile = AsyncMock(return_value={})

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_agent.update_state = MagicMock()
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    result = await run_scoring(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Replay was attempted
    mock_agent.update_state.assert_called_once()

    # Final result is failure defaults
    assert result["theme_scores"] == {}
    assert result["composite_score"] == 0.0
    assert result["confidence_grade"] == "C"
    assert any("SCORING_FAILED" in g for g in result["research_gaps"])

    if show_output:
        print(f"\n  Replay attempted: {mock_agent.update_state.called}")
        print(f"  scoring_outcome calls: {store.scoring_outcome.call_count}")
        print(f"  Failure defaults returned: {result}")


# ---------------------------------------------------------------------------
# Test 7: Replay uses thread_id in config
# ---------------------------------------------------------------------------


@patch("srmf.agents.scoring_agent.create_agent")
async def test_scoring_replay_uses_thread_id(mock_create_agent, show_output):
    """Verify replay update_state and ainvoke use thread_id in configurable."""
    store = MagicMock()
    store.scoring_outcome = AsyncMock(side_effect=[None, _dummy_outcome()])
    store.fetch_all = AsyncMock(return_value={})
    store.entity_profile = AsyncMock(return_value={})

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(return_value={"messages": []})
    mock_agent.update_state = MagicMock()
    mock_create_agent.return_value = mock_agent

    state = initial_state("Test Corp", "US", "Mining")
    state["metadata"] = {"run_id": "run_abc"}

    await run_scoring(
        state,
        toolsets=_mock_toolsets(),
        assessment_store=store,
        llm_factory=_mock_llm_factory(),
    )

    # Check thread_id in initial ainvoke config
    initial_config = mock_agent.ainvoke.call_args_list[0].kwargs.get("config", {})
    assert initial_config.get("configurable", {}).get("thread_id") == "scoring_run_abc"

    # Check thread_id in update_state
    us_args = mock_agent.update_state.call_args.args
    assert us_args[0]["configurable"]["thread_id"] == "scoring_run_abc"

    # Check thread_id in replay ainvoke
    replay_config = mock_agent.ainvoke.call_args_list[1].kwargs.get("config", {})
    assert replay_config.get("configurable", {}).get("thread_id") == "scoring_run_abc"

    if show_output:
        print(f"\n  Initial config: {initial_config}")
        print(f"  Replay config: {replay_config}")
        print(f"  thread_id: scoring_run_abc")
