"""Tests for AgentRunner retry/fallback/recursion-limit logic."""
from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from langgraph.errors import GraphRecursionError

from srmf.agents.runner import AgentContext, AgentRunSpec, AgentRunner, Invocation
from srmf.events import RunWarning


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_ctx(collector_sink=None) -> AgentContext:
    """Build a minimal AgentContext with mock dependencies."""
    return AgentContext(
        state={"supplier_name": "TestCo", "supplier_country": "US", "supplier_sector": "tech"},
        toolsets=MagicMock(),
        assessment_store=MagicMock(),
        llm_factory=MagicMock(),
        tracker=None,
        event_sink=collector_sink,
    )


def _make_invocation(agent_mock: AsyncMock | None = None) -> Invocation:
    """Build an Invocation with a mock agent."""
    agent = agent_mock or AsyncMock()
    return Invocation(agent=agent, user_message="test message", recursion_limit=10)


async def _build_initial_ok(ctx: AgentContext) -> Invocation:
    return _make_invocation()


async def _build_initial_with_mock(mock: AsyncMock):
    async def _build(ctx: AgentContext) -> Invocation:
        return _make_invocation(mock)
    return _build


async def _build_fallback_ok(ctx: AgentContext, inv: Invocation, exc: Exception) -> Invocation:
    return _make_invocation()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestAgentRunner:

    @pytest.mark.asyncio
    async def test_run_happy_path(self, show_output):
        """Agent invokes successfully on first try."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.return_value = {"messages": []}

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
        )
        ctx = _make_ctx()
        await AgentRunner.run(spec, ctx)

        if show_output:
            print(f"\n--- test_run_happy_path ---")
            print(f"ainvoke called: {agent_mock.ainvoke.call_count}")

        assert agent_mock.ainvoke.call_count == 1

    @pytest.mark.asyncio
    async def test_run_recursion_limit(self, show_output):
        """GraphRecursionError causes clean break."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.side_effect = GraphRecursionError("limit hit")

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
        )
        ctx = _make_ctx()
        await AgentRunner.run(spec, ctx)

        if show_output:
            print(f"\n--- test_run_recursion_limit ---")
            print(f"ainvoke called: {agent_mock.ainvoke.call_count}")
            print("Runner returned cleanly after GraphRecursionError")

        assert agent_mock.ainvoke.call_count == 1

    @pytest.mark.asyncio
    async def test_run_transient_retry(self, show_output):
        """First call raises TimeoutException, second succeeds."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.side_effect = [
            httpx.TimeoutException("timeout"),
            {"messages": []},
        ]

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
            max_transient_retries=1,
        )
        ctx = _make_ctx()

        with patch("srmf.agents.runner.asyncio.sleep", new_callable=AsyncMock):
            await AgentRunner.run(spec, ctx)

        if show_output:
            print(f"\n--- test_run_transient_retry ---")
            print(f"ainvoke called: {agent_mock.ainvoke.call_count}")

        assert agent_mock.ainvoke.call_count == 2

    @pytest.mark.asyncio
    async def test_run_transient_exhausted(self, show_output):
        """All retries fail, runner breaks without raising."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.side_effect = httpx.ConnectError("refused")

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
            max_transient_retries=1,
        )
        ctx = _make_ctx()

        with patch("srmf.agents.runner.asyncio.sleep", new_callable=AsyncMock):
            await AgentRunner.run(spec, ctx)

        if show_output:
            print(f"\n--- test_run_transient_exhausted ---")
            print(f"ainvoke called: {agent_mock.ainvoke.call_count}")
            print("Runner broke cleanly after exhausting retries")

        # Initial attempt + 1 retry = 2 calls
        assert agent_mock.ainvoke.call_count == 2

    @pytest.mark.asyncio
    async def test_run_fallback_on_value_error(self, show_output, collector_sink):
        """ValueError triggers fallback; fallback agent succeeds."""
        primary_mock = AsyncMock()
        primary_mock.ainvoke.side_effect = ValueError("content moderation")

        fallback_mock = AsyncMock()
        fallback_mock.ainvoke.return_value = {"messages": []}

        async def build_initial(ctx):
            return _make_invocation(primary_mock)

        fallback_called = []

        async def build_fallback(ctx, inv, exc):
            fallback_called.append(str(exc))
            return _make_invocation(fallback_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=build_fallback,
            fallback_model="fallback-model-v1",
        )
        ctx = _make_ctx(collector_sink)
        await AgentRunner.run(spec, ctx)

        warnings = collector_sink.of_type(RunWarning)

        if show_output:
            print(f"\n--- test_run_fallback_on_value_error ---")
            print(f"Primary calls: {primary_mock.ainvoke.call_count}")
            print(f"Fallback calls: {fallback_mock.ainvoke.call_count}")
            print(f"Fallback reason: {fallback_called}")
            print(f"RunWarning events: {[w.message for w in warnings]}")

        assert primary_mock.ainvoke.call_count == 1
        assert fallback_mock.ainvoke.call_count == 1
        assert len(fallback_called) == 1
        assert "content moderation" in fallback_called[0]

    @pytest.mark.asyncio
    async def test_run_fallback_not_available(self, show_output, collector_sink):
        """ValueError with no fallback_model breaks cleanly, emits RunWarning."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.side_effect = ValueError("provider error")

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
            fallback_model="",  # no fallback
        )
        ctx = _make_ctx(collector_sink)
        await AgentRunner.run(spec, ctx)

        warnings = collector_sink.of_type(RunWarning)

        if show_output:
            print(f"\n--- test_run_fallback_not_available ---")
            print(f"ainvoke called: {agent_mock.ainvoke.call_count}")
            print(f"RunWarning events: {[w.message for w in warnings]}")

        assert agent_mock.ainvoke.call_count == 1
        assert len(warnings) == 2
        assert "provider error" in warnings[0].message
        # Second: agent completion summary
        assert warnings[1].context.get("agent_summary") is True

    @pytest.mark.asyncio
    async def test_run_emits_events(self, show_output, collector_sink):
        """Verify RunWarning events emitted for fallback and provider error."""
        primary_mock = AsyncMock()
        primary_mock.ainvoke.side_effect = ValueError("bad")

        fallback_mock = AsyncMock()
        fallback_mock.ainvoke.side_effect = ValueError("also bad")

        async def build_initial(ctx):
            return _make_invocation(primary_mock)

        async def build_fallback(ctx, inv, exc):
            return _make_invocation(fallback_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=build_fallback,
            fallback_model="fallback-v1",
        )
        ctx = _make_ctx(collector_sink)
        await AgentRunner.run(spec, ctx)

        warnings = collector_sink.of_type(RunWarning)

        if show_output:
            print(f"\n--- test_run_emits_events ---")
            print(f"RunWarning events: {[w.message for w in warnings]}")

        assert len(warnings) == 3
        # First warning: model fallback
        assert "falling back to fallback-v1" in warnings[0].message
        assert warnings[0].context["fallback"] == "fallback-v1"
        # Second warning: provider error (fallback also failed)
        assert "provider error" in warnings[1].message
        # Third: agent completion summary
        assert warnings[2].context.get("agent_summary") is True

    @pytest.mark.asyncio
    async def test_run_connect_error_retry(self, show_output):
        """ConnectError is retried as transient error."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.side_effect = [
            httpx.ConnectError("connection refused"),
            {"messages": []},
        ]

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
            max_transient_retries=1,
        )
        ctx = _make_ctx()

        with patch("srmf.agents.runner.asyncio.sleep", new_callable=AsyncMock):
            await AgentRunner.run(spec, ctx)

        if show_output:
            print(f"\n--- test_run_connect_error_retry ---")
            print(f"ainvoke called: {agent_mock.ainvoke.call_count}")

        assert agent_mock.ainvoke.call_count == 2

    @pytest.mark.asyncio
    async def test_retry_message_includes_resume_prefix(self, show_output):
        """On transient retry, user message includes prefix to resume from store."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.side_effect = [
            httpx.TimeoutException("timeout"),
            {"messages": []},
        ]

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
            max_transient_retries=1,
        )
        ctx = _make_ctx()

        with patch("srmf.agents.runner.asyncio.sleep", new_callable=AsyncMock):
            await AgentRunner.run(spec, ctx)

        # First call: original message
        first_call = agent_mock.ainvoke.call_args_list[0]
        first_msg = first_call[0][0]["messages"][0].content
        assert not first_msg.startswith("A previous attempt")

        # Second call: retry with prefix
        second_call = agent_mock.ainvoke.call_args_list[1]
        retry_msg = second_call[0][0]["messages"][0].content
        assert retry_msg.startswith("A previous attempt was interrupted")
        assert "get_findings()" in retry_msg
        assert "test message" in retry_msg

        if show_output:
            print(f"\n--- test_retry_message_includes_resume_prefix ---")
            print(f"First message: {first_msg[:80]}...")
            print(f"Retry message: {retry_msg[:120]}...")

    @pytest.mark.asyncio
    async def test_happy_path_no_retry_prefix(self, show_output):
        """On first attempt, user message has no retry prefix."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.return_value = {"messages": []}

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
        )
        await AgentRunner.run(spec, _make_ctx())

        call_msg = agent_mock.ainvoke.call_args[0][0]["messages"][0].content
        assert call_msg == "test message"

        if show_output:
            print(f"\n--- test_happy_path_no_retry_prefix ---")
            print(f"Message: {call_msg}")


# ---------------------------------------------------------------------------
# Error taxonomy classification tests
# ---------------------------------------------------------------------------

class TestErrorTaxonomyClassification:
    """Verify that runner logs include ExternalServiceError classification."""

    @pytest.mark.asyncio
    async def test_transient_exhausted_logs_taxonomy(self, show_output, caplog):
        """Transient retry exhaustion log includes ExternalServiceError class name."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.side_effect = httpx.ConnectError("refused")

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test_agent",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
            max_transient_retries=1,
        )
        ctx = _make_ctx()

        with (
            patch("srmf.agents.runner.asyncio.sleep", new_callable=AsyncMock),
            caplog.at_level(logging.WARNING, logger="srmf.agents.runner"),
        ):
            await AgentRunner.run(spec, ctx)

        # Find the "failed after N retries" log message
        exhausted_msgs = [r.message for r in caplog.records if "failed after" in r.message]
        if show_output:
            print(f"\n--- test_transient_exhausted_logs_taxonomy ---")
            print(f"Warning log messages: {[r.message for r in caplog.records]}")
            print(f"Exhausted messages: {exhausted_msgs}")

        assert len(exhausted_msgs) >= 1
        assert "ExternalServiceError" in exhausted_msgs[0]

    @pytest.mark.asyncio
    async def test_value_error_no_fallback_logs_taxonomy(self, show_output, caplog):
        """ValueError with no fallback log includes ExternalServiceError class name."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.side_effect = ValueError("bad provider")

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test_agent",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
            fallback_model="",  # no fallback
        )
        ctx = _make_ctx()

        with caplog.at_level(logging.WARNING, logger="srmf.agents.runner"):
            await AgentRunner.run(spec, ctx)

        error_msgs = [r.message for r in caplog.records if "LLM provider error" in r.message]
        if show_output:
            print(f"\n--- test_value_error_no_fallback_logs_taxonomy ---")
            print(f"Warning log messages: {[r.message for r in caplog.records]}")
            print(f"LLM provider error messages: {error_msgs}")

        assert len(error_msgs) >= 1
        assert "ExternalServiceError" in error_msgs[0]
        assert "retriable=False" in error_msgs[0]

    @pytest.mark.asyncio
    async def test_value_error_with_fallback_logs_taxonomy(self, show_output, caplog):
        """ValueError with fallback log includes ExternalServiceError class name."""
        primary_mock = AsyncMock()
        primary_mock.ainvoke.side_effect = ValueError("content blocked")

        fallback_mock = AsyncMock()
        fallback_mock.ainvoke.return_value = {"messages": []}

        async def build_initial(ctx):
            return _make_invocation(primary_mock)

        async def build_fallback(ctx, inv, exc):
            return _make_invocation(fallback_mock)

        spec = AgentRunSpec(
            name="test_agent",
            build_initial=build_initial,
            build_fallback=build_fallback,
            fallback_model="fallback-v1",
        )
        ctx = _make_ctx()

        with caplog.at_level(logging.WARNING, logger="srmf.agents.runner"):
            await AgentRunner.run(spec, ctx)

        fallback_msgs = [r.message for r in caplog.records if "Retrying with fallback" in r.message]
        if show_output:
            print(f"\n--- test_value_error_with_fallback_logs_taxonomy ---")
            print(f"Warning log messages: {[r.message for r in caplog.records]}")
            print(f"Fallback messages: {fallback_msgs}")

        assert len(fallback_msgs) >= 1
        assert "ExternalServiceError" in fallback_msgs[0]

    @pytest.mark.asyncio
    async def test_recursion_error_no_taxonomy(self, show_output, caplog):
        """GraphRecursionError log does NOT reference ExternalServiceError."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.side_effect = GraphRecursionError("limit")

        async def build_initial(ctx):
            return _make_invocation(agent_mock)

        spec = AgentRunSpec(
            name="test_agent",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
        )
        ctx = _make_ctx()

        with caplog.at_level(logging.WARNING, logger="srmf.agents.runner"):
            await AgentRunner.run(spec, ctx)

        recursion_msgs = [r.message for r in caplog.records if "recursion limit" in r.message]
        if show_output:
            print(f"\n--- test_recursion_error_no_taxonomy ---")
            print(f"Warning log messages: {[r.message for r in caplog.records]}")
            print(f"Recursion messages: {recursion_msgs}")

        assert len(recursion_msgs) >= 1
        assert "ExternalServiceError" not in recursion_msgs[0]

    def test_runner_imports_external_service_error(self, show_output):
        """runner.py imports ExternalServiceError from srmf.errors."""
        import srmf.agents.runner as runner_mod
        from srmf.errors import ExternalServiceError

        assert hasattr(runner_mod, "ExternalServiceError")
        assert runner_mod.ExternalServiceError is ExternalServiceError
        if show_output:
            print(f"\n--- test_runner_imports_external_service_error ---")
            print(f"ExternalServiceError imported: {runner_mod.ExternalServiceError}")


# ---------------------------------------------------------------------------
# Checkpoint replay tests
# ---------------------------------------------------------------------------


class TestAgentRunnerReplay:

    @pytest.mark.asyncio
    async def test_run_returns_invocation(self, show_output):
        """AgentRunner.run() returns the Invocation used for replay."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.return_value = {"messages": []}

        async def build_initial(ctx):
            return Invocation(agent=agent_mock, user_message="test", recursion_limit=10)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
        )
        inv = await AgentRunner.run(spec, _make_ctx())

        assert inv is not None
        assert inv.agent is agent_mock
        assert inv.user_message == "test"

        if show_output:
            print(f"\n--- test_run_returns_invocation ---")
            print(f"Returned inv.agent is agent_mock: {inv.agent is agent_mock}")

    @pytest.mark.asyncio
    async def test_run_includes_thread_id_in_config(self, show_output):
        """When thread_id is set, configurable is included in ainvoke config."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.return_value = {"messages": []}

        async def build_initial(ctx):
            return Invocation(
                agent=agent_mock, user_message="test",
                recursion_limit=10, thread_id="scoring_run123",
            )

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
        )
        await AgentRunner.run(spec, _make_ctx())

        call_kwargs = agent_mock.ainvoke.call_args
        invoke_config = call_kwargs.kwargs.get("config") or call_kwargs[1].get("config")
        assert "configurable" in invoke_config
        assert invoke_config["configurable"]["thread_id"] == "scoring_run123"

        if show_output:
            print(f"\n--- test_run_includes_thread_id_in_config ---")
            print(f"Config: {invoke_config}")

    @pytest.mark.asyncio
    async def test_run_omits_configurable_without_thread_id(self, show_output):
        """When thread_id is None, no configurable key in ainvoke config."""
        agent_mock = AsyncMock()
        agent_mock.ainvoke.return_value = {"messages": []}

        async def build_initial(ctx):
            return Invocation(agent=agent_mock, user_message="test", recursion_limit=10)

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=_build_fallback_ok,
        )
        await AgentRunner.run(spec, _make_ctx())

        call_kwargs = agent_mock.ainvoke.call_args
        invoke_config = call_kwargs.kwargs.get("config") or call_kwargs[1].get("config")
        assert "configurable" not in invoke_config

        if show_output:
            print(f"\n--- test_run_omits_configurable_without_thread_id ---")
            print(f"Config: {invoke_config}")

    @pytest.mark.asyncio
    async def test_replay_calls_update_state_and_ainvoke(self, show_output):
        """replay() injects nudge via update_state, then ainvoke(None)."""
        agent_mock = MagicMock()
        agent_mock.update_state = MagicMock()
        agent_mock.ainvoke = AsyncMock(return_value={"messages": []})

        inv = Invocation(
            agent=agent_mock, user_message="original",
            recursion_limit=10, thread_id="test_thread",
        )

        await AgentRunner.replay(inv, "Please call save_scoring_outcome.")

        # Verify update_state called with correct args
        agent_mock.update_state.assert_called_once()
        us_args, us_kwargs = agent_mock.update_state.call_args
        assert us_args[0] == {"configurable": {"thread_id": "test_thread"}}
        assert len(us_args[1]["messages"]) == 1
        assert us_args[1]["messages"][0].content == "Please call save_scoring_outcome."
        assert us_kwargs.get("as_node") == "__start__"

        # Verify ainvoke called with None and correct config
        agent_mock.ainvoke.assert_called_once()
        ai_args, ai_kwargs = agent_mock.ainvoke.call_args
        assert ai_args[0] is None
        ai_config = ai_kwargs.get("config") or ai_args[1] if len(ai_args) > 1 else ai_kwargs.get("config")
        assert ai_config["configurable"]["thread_id"] == "test_thread"
        assert ai_config["recursion_limit"] == 10  # default

        if show_output:
            print(f"\n--- test_replay_calls_update_state_and_ainvoke ---")
            print(f"update_state called: {agent_mock.update_state.call_count}")
            print(f"ainvoke called with None: {ai_args[0] is None}")

    @pytest.mark.asyncio
    async def test_replay_raises_without_thread_id(self, show_output):
        """replay() raises ValueError when Invocation has no thread_id."""
        inv = Invocation(
            agent=MagicMock(), user_message="test",
            recursion_limit=10, thread_id=None,
        )

        with pytest.raises(ValueError, match="Cannot replay without thread_id"):
            await AgentRunner.replay(inv, "nudge")

        if show_output:
            print(f"\n--- test_replay_raises_without_thread_id ---")
            print("ValueError raised as expected")

    @pytest.mark.asyncio
    async def test_replay_passes_callbacks_and_recursion_limit(self, show_output):
        """replay() forwards callbacks and custom recursion_limit to ainvoke."""
        agent_mock = MagicMock()
        agent_mock.update_state = MagicMock()
        agent_mock.ainvoke = AsyncMock(return_value={"messages": []})

        inv = Invocation(
            agent=agent_mock, user_message="original",
            recursion_limit=10, thread_id="test_thread",
        )

        mock_cb = MagicMock()
        await AgentRunner.replay(
            inv, "nudge",
            callbacks=[mock_cb],
            recursion_limit=5,
        )

        ai_config = agent_mock.ainvoke.call_args.kwargs.get("config")
        assert ai_config["recursion_limit"] == 5
        assert ai_config["callbacks"] == [mock_cb]

        if show_output:
            print(f"\n--- test_replay_passes_callbacks_and_recursion_limit ---")
            print(f"Config: {ai_config}")

    @pytest.mark.asyncio
    async def test_run_returns_fallback_invocation(self, show_output):
        """After fallback, run() returns the fallback Invocation (not the initial)."""
        primary_mock = AsyncMock()
        primary_mock.ainvoke.side_effect = ValueError("blocked")

        fallback_mock = AsyncMock()
        fallback_mock.ainvoke.return_value = {"messages": []}

        async def build_initial(ctx):
            return Invocation(
                agent=primary_mock, user_message="test",
                recursion_limit=10, thread_id="t1",
            )

        async def build_fallback(ctx, inv, exc):
            return Invocation(
                agent=fallback_mock, user_message="test",
                recursion_limit=10, thread_id="t1",
            )

        spec = AgentRunSpec(
            name="test",
            build_initial=build_initial,
            build_fallback=build_fallback,
            fallback_model="fallback-v1",
        )
        inv = await AgentRunner.run(spec, _make_ctx())

        assert inv.agent is fallback_mock, "Should return fallback agent for replay"

        if show_output:
            print(f"\n--- test_run_returns_fallback_invocation ---")
            print(f"Returned agent is fallback: {inv.agent is fallback_mock}")
