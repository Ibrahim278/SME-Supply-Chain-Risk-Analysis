"""Tests for srmf.agents.middleware -- context window trimming + recall."""
from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from srmf.agents.middleware import (
    _DEFAULT_CONTEXT_WINDOW,
    _PROTECTED_HEAD,
    _DEFAULT_PROTECTED_TAIL,
    _TRIMMED_PREFIX,
    _find_tool_name,
    _resolve_trim_threshold,
    _summarize_tool_result,
    build_context_trimmer,
    get_model_context_window,
    reset_context_window_cache,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _tool_result_json(*, ok: bool = True, source_id: str = "test_src", data=None, error=None) -> str:
    """Build a JSON-encoded ToolResult dict."""
    return json.dumps({"ok": ok, "source_id": source_id, "data": data, "error": error})


def _build_messages(n_tool_pairs: int, chars_per_tool: int = 100) -> list:
    """Build a realistic message list with system + human + N (AI+Tool) pairs."""
    msgs: list = [
        SystemMessage(content="You are a test agent.", id="sys_0"),
        HumanMessage(content="Do the thing.", id="human_0"),
    ]
    for i in range(n_tool_pairs):
        call_id = f"call_{i}"
        tool_name = f"test_tool_{i}"
        msgs.append(AIMessage(
            content=f"Reasoning for tool call {i}..." * 5,
            tool_calls=[{"id": call_id, "name": tool_name, "args": {"q": f"query_{i}"}}],
            id=f"ai_{i}",
        ))
        data_payload = {"results": ["x"] * 3}
        msgs.append(ToolMessage(
            content=_tool_result_json(data=data_payload),
            tool_call_id=call_id,
            id=f"tool_{i}",
        ))
    return msgs


# ---------------------------------------------------------------------------
# _find_tool_name
# ---------------------------------------------------------------------------

class TestFindToolName:
    def test_found(self):
        ai = AIMessage(content="", tool_calls=[
            {"id": "call_1", "name": "gleif_lookup", "args": {}},
            {"id": "call_2", "name": "save_finding", "args": {}},
        ])
        assert _find_tool_name(ai, "call_2") == "save_finding"

    def test_not_found(self):
        ai = AIMessage(content="", tool_calls=[
            {"id": "call_1", "name": "gleif_lookup", "args": {}},
        ])
        assert _find_tool_name(ai, "call_99") == "unknown_tool"

    def test_empty_tool_calls(self):
        ai = AIMessage(content="thinking...")
        assert _find_tool_name(ai, "call_1") == "unknown_tool"


# ---------------------------------------------------------------------------
# _summarize_tool_result
# ---------------------------------------------------------------------------

class TestSummarizeToolResult:
    def test_list_data(self):
        msg = ToolMessage(
            content=_tool_result_json(data=[1, 2, 3]),
            tool_call_id="call_7",
        )
        summary = _summarize_tool_result(msg, "brightdata_search")
        assert summary.startswith(_TRIMMED_PREFIX)
        assert "brightdata_search" in summary
        assert "3 items" in summary
        assert "ok=True" in summary
        assert "source_id=test_src" in summary
        assert "call_7" in summary

    def test_dict_data(self):
        msg = ToolMessage(
            content=_tool_result_json(data={"a": 1, "b": 2}),
            tool_call_id="call_8",
        )
        summary = _summarize_tool_result(msg, "get_findings")
        assert "2 fields" in summary

    def test_none_data(self):
        msg = ToolMessage(
            content=_tool_result_json(data=None),
            tool_call_id="call_9",
        )
        summary = _summarize_tool_result(msg, "some_tool")
        assert "no data" in summary

    def test_scalar_data(self):
        msg = ToolMessage(
            content=_tool_result_json(data="just a string"),
            tool_call_id="call_10",
        )
        summary = _summarize_tool_result(msg, "some_tool")
        assert "1 result" in summary

    def test_error_included(self):
        msg = ToolMessage(
            content=_tool_result_json(ok=False, error="Connection refused"),
            tool_call_id="call_11",
        )
        summary = _summarize_tool_result(msg, "broken_tool")
        assert "ok=False" in summary
        assert "Connection refused" in summary

    def test_malformed_json(self):
        msg = ToolMessage(content="not json at all", tool_call_id="call_12")
        summary = _summarize_tool_result(msg, "bad_tool")
        assert summary.startswith(_TRIMMED_PREFIX)
        assert "call_12" in summary

    def test_recall_instruction_present(self):
        msg = ToolMessage(
            content=_tool_result_json(data=[1]),
            tool_call_id="call_13",
        )
        summary = _summarize_tool_result(msg, "tool_x")
        assert "recall_tool_result" in summary
        assert "call_13" in summary


# ---------------------------------------------------------------------------
# build_context_trimmer — middleware behavior
# ---------------------------------------------------------------------------

class TestContextTrimmerMiddleware:
    """Test the @before_model middleware returned by build_context_trimmer."""

    def _invoke_middleware(self, middleware, messages):
        """Invoke middleware with a fake AgentState and return the result."""
        state = {"messages": messages}
        return middleware.before_model(state, None)

    def test_no_trim_under_budget(self):
        """Middleware returns None when token count is under budget."""
        middleware, _ = build_context_trimmer(context_window=1_000_000)
        msgs = _build_messages(3)
        result = self._invoke_middleware(middleware, msgs)
        assert result is None

    def test_trims_when_over_budget(self):
        """Middleware trims old messages when over budget."""
        # Use a tiny budget so any messages trigger trimming
        middleware, _ = build_context_trimmer(context_window=100, trim_ratio=0.5)
        msgs = _build_messages(10)
        result = self._invoke_middleware(middleware, msgs)
        assert result is not None
        new_msgs = result["messages"]
        # First message is RemoveMessage sentinel
        assert hasattr(new_msgs[0], "id")
        # Should have trimmed summaries in the compressible range
        trimmed_tools = [
            m for m in new_msgs[1:]
            if isinstance(m, ToolMessage) and m.content.startswith(_TRIMMED_PREFIX)
        ]
        assert len(trimmed_tools) > 0

    def test_protected_head_preserved(self):
        """System and Human messages at head are never modified."""
        middleware, _ = build_context_trimmer(context_window=100, trim_ratio=0.5)
        msgs = _build_messages(10)
        result = self._invoke_middleware(middleware, msgs)
        new_msgs = result["messages"][1:]  # skip RemoveMessage sentinel
        assert isinstance(new_msgs[0], SystemMessage)
        assert new_msgs[0].content == "You are a test agent."
        assert isinstance(new_msgs[1], HumanMessage)
        assert new_msgs[1].content == "Do the thing."

    def test_protected_tail_preserved(self):
        """Recent messages in the tail are not trimmed."""
        middleware, _ = build_context_trimmer(context_window=100, trim_ratio=0.5)
        msgs = _build_messages(10)
        result = self._invoke_middleware(middleware, msgs)
        new_msgs = result["messages"][1:]  # skip RemoveMessage sentinel

        # The last _DEFAULT_PROTECTED_TAIL messages should be unchanged
        original_tail = msgs[-_DEFAULT_PROTECTED_TAIL:]
        result_tail = new_msgs[-_DEFAULT_PROTECTED_TAIL:]
        for orig, trimmed in zip(original_tail, result_tail):
            if isinstance(orig, ToolMessage):
                # Tail tool messages should NOT be trimmed
                assert not trimmed.content.startswith(_TRIMMED_PREFIX)

    def test_ai_content_stripped_but_tool_calls_preserved(self):
        """AIMessage content is emptied but tool_calls metadata is kept."""
        middleware, _ = build_context_trimmer(context_window=100, trim_ratio=0.5)
        msgs = _build_messages(10)
        result = self._invoke_middleware(middleware, msgs)
        new_msgs = result["messages"][1:]  # skip RemoveMessage sentinel

        # Check a compressible AIMessage (index 2 = first AI after head)
        ai_msg = new_msgs[2]
        assert isinstance(ai_msg, AIMessage)
        assert ai_msg.content == ""  # content stripped
        assert len(ai_msg.tool_calls) == 1  # tool_calls preserved
        assert ai_msg.tool_calls[0]["name"] == "test_tool_0"

    def test_stash_populated(self):
        """Trimmed tool results are stashed for recall."""
        middleware, recall_tool = build_context_trimmer(context_window=100, trim_ratio=0.5)
        msgs = _build_messages(10)
        self._invoke_middleware(middleware, msgs)

        # The recall tool should be able to retrieve stashed content
        original_content = msgs[3].content  # first ToolMessage (index 3)
        call_id = msgs[3].tool_call_id
        recalled = recall_tool.invoke({"tool_call_id": call_id})
        assert recalled == original_content

    def test_already_trimmed_skipped(self):
        """Messages already trimmed are not re-stashed."""
        middleware, recall_tool = build_context_trimmer(context_window=100, trim_ratio=0.5)
        msgs = _build_messages(10)

        # First trim
        result1 = self._invoke_middleware(middleware, msgs)
        new_msgs = result1["messages"][1:]

        # Manually save original for comparison
        original_call_0 = msgs[3].content  # call_0's original content

        # Second trim on already-trimmed messages
        result2 = self._invoke_middleware(middleware, new_msgs)
        if result2 is not None:
            # Even after second trim, recall should return the ORIGINAL content
            recalled = recall_tool.invoke({"tool_call_id": "call_0"})
            assert recalled == original_call_0

    def test_not_enough_messages_to_trim(self):
        """Returns None when there aren't enough messages outside protected zones."""
        middleware, _ = build_context_trimmer(context_window=100, trim_ratio=0.5)
        # Only 2 + 2 = 4 messages (need at least PROTECTED_HEAD + PROTECTED_TAIL + 1)
        msgs = _build_messages(1)
        result = self._invoke_middleware(middleware, msgs)
        # With only 4 messages, compressible range is empty
        assert result is None


# ---------------------------------------------------------------------------
# recall_tool_result tool
# ---------------------------------------------------------------------------

class TestRecallToolResult:
    def test_recall_existing(self):
        """Recall returns stashed content."""
        _, recall_tool = build_context_trimmer(context_window=100, trim_ratio=0.5)
        msgs = _build_messages(10)
        middleware, recall_tool = build_context_trimmer(context_window=100, trim_ratio=0.5)
        state = {"messages": msgs}
        middleware.before_model(state, None)

        content = recall_tool.invoke({"tool_call_id": "call_0"})
        assert "ok" in content
        assert "test_src" in content

    def test_recall_missing(self):
        """Recall returns descriptive error for unknown tool_call_id."""
        _, recall_tool = build_context_trimmer(context_window=1_000_000)
        result = recall_tool.invoke({"tool_call_id": "nonexistent"})
        assert "No stashed result" in result
        assert "nonexistent" in result

    def test_each_trimmer_has_own_stash(self):
        """Two build_context_trimmer calls produce independent stashes."""
        m1, r1 = build_context_trimmer(context_window=100, trim_ratio=0.5)
        m2, r2 = build_context_trimmer(context_window=100, trim_ratio=0.5)
        msgs = _build_messages(10)

        m1.before_model({"messages": msgs}, None)
        # r1 should have data, r2 should not
        assert "ok" in r1.invoke({"tool_call_id": "call_0"})
        assert "No stashed result" in r2.invoke({"tool_call_id": "call_0"})


# ---------------------------------------------------------------------------
# _resolve_trim_threshold
# ---------------------------------------------------------------------------

class TestResolveTrimThreshold:
    def test_explicit_override(self):
        """Explicit override takes precedence over env var."""
        result = _resolve_trim_threshold(override=500_000)
        assert result == 500_000

    def test_zero_override_reads_env(self):
        """Override=0 falls through to env var."""
        with patch("srmf.config.CONTEXT_TRIM_THRESHOLD", 25000):
            result = _resolve_trim_threshold(override=0)
        assert result == 25000

    def test_zero_everywhere_means_disabled(self):
        """0 override + 0 env var = disabled (returns 0)."""
        with patch("srmf.config.CONTEXT_TRIM_THRESHOLD", 0):
            result = _resolve_trim_threshold(override=0)
        assert result == 0

    def test_env_not_present_means_disabled(self):
        """Missing CONTEXT_TRIM_THRESHOLD attr = disabled (returns 0)."""
        import srmf.config as _cfg
        with patch.object(_cfg, "CONTEXT_TRIM_THRESHOLD", 0, create=True):
            result = _resolve_trim_threshold(override=0)
        assert result == 0


# ---------------------------------------------------------------------------
# get_model_context_window
# ---------------------------------------------------------------------------

class TestGetModelContextWindow:
    def setup_method(self):
        reset_context_window_cache()

    def teardown_method(self):
        reset_context_window_cache()

    def test_returns_cached_value(self):
        """Returns cached value without fetching."""
        from srmf.agents.middleware import _context_window_cache
        _context_window_cache["cached/model"] = 999_999
        assert get_model_context_window("cached/model") == 999_999

    def test_fallback_on_fetch_failure(self):
        """Falls back to default when OpenRouter fetch fails."""
        with patch("srmf.agents.middleware.httpx.get", side_effect=Exception("network down")):
            result = get_model_context_window("any/model")
        assert result == _DEFAULT_CONTEXT_WINDOW

    def test_unknown_model_returns_default(self):
        """Unknown model after successful fetch returns default."""
        from srmf.agents.middleware import _context_window_cache
        # Simulate a fetch that populated cache but not with our model
        _context_window_cache["other/model"] = 100_000
        from srmf.agents import middleware
        middleware._models_fetched = True

        result = get_model_context_window("nonexistent/model")
        assert result == _DEFAULT_CONTEXT_WINDOW


# ---------------------------------------------------------------------------
# create_managed_agent
# ---------------------------------------------------------------------------

class TestCreateManagedAgent:
    def test_injects_recall_tool(self):
        """create_managed_agent adds recall_tool_result to tools."""
        from srmf.agents.middleware import create_managed_agent

        original_tools = []
        with patch("srmf.agents.middleware.create_agent") as mock_create:
            mock_create.return_value = "fake_agent"
            with patch("srmf.agents.middleware._resolve_trim_threshold", return_value=200_000):
                create_managed_agent(
                    model="fake",
                    tools=original_tools,
                    system_prompt="test",
                    name="test",
                )
            call_kwargs = mock_create.call_args
            tools_passed = call_kwargs.kwargs.get("tools") or call_kwargs[1].get("tools", [])
            tool_names = [getattr(t, "name", "") for t in tools_passed]
            assert "recall_tool_result" in tool_names

    def test_injects_middleware(self):
        """create_managed_agent adds context_trimmer to middleware."""
        from srmf.agents.middleware import create_managed_agent

        with patch("srmf.agents.middleware.create_agent") as mock_create:
            mock_create.return_value = "fake_agent"
            with patch("srmf.agents.middleware._resolve_trim_threshold", return_value=200_000):
                create_managed_agent(
                    model="fake",
                    tools=[],
                    system_prompt="test",
                    name="test",
                )
            call_kwargs = mock_create.call_args
            middleware = call_kwargs.kwargs.get("middleware", [])
            assert len(middleware) == 1
            assert "context_trimmer" in type(middleware[0]).__name__

    def test_disabled_when_threshold_zero(self):
        """create_managed_agent skips trimmer when threshold is 0."""
        from srmf.agents.middleware import create_managed_agent

        with patch("srmf.agents.middleware.create_agent") as mock_create:
            mock_create.return_value = "fake_agent"
            with patch("srmf.agents.middleware._resolve_trim_threshold", return_value=0):
                create_managed_agent(
                    model="fake",
                    tools=[],
                    system_prompt="test",
                    name="test",
                )
            call_kwargs = mock_create.call_args
            middleware = call_kwargs.kwargs.get("middleware", [])
            assert len(middleware) == 0
            tools_passed = call_kwargs.kwargs.get("tools") or call_kwargs[1].get("tools", [])
            tool_names = [getattr(t, "name", "") for t in tools_passed]
            assert "recall_tool_result" not in tool_names


# ---------------------------------------------------------------------------
# Summary message format (integration-style)
# ---------------------------------------------------------------------------

class TestTrimmedMessageFormat:
    """Verify the trimmed message contains all the information the agent needs."""

    def test_save_finding_tool_call_visible_after_trim(self):
        """After trimming, save_finding tool_calls are visible in AIMessage."""
        middleware, _ = build_context_trimmer(context_window=100, trim_ratio=0.5)

        msgs = [
            SystemMessage(content="System prompt", id="sys"),
            HumanMessage(content="Task", id="human"),
            # Turn 1: search
            AIMessage(
                content="Let me search for this.",
                tool_calls=[{"id": "call_1", "name": "brightdata_search", "args": {"query": "test"}}],
                id="ai_1",
            ),
            ToolMessage(
                content=_tool_result_json(data=[{"url": "http://example.com"}]),
                tool_call_id="call_1",
                id="tool_1",
            ),
            # Turn 2: save finding
            AIMessage(
                content="Found relevant data, saving.",
                tool_calls=[{"id": "call_2", "name": "save_finding", "args": {"source_id": "brightdata"}}],
                id="ai_2",
            ),
            ToolMessage(
                content=_tool_result_json(data={"finding_id": "f_001"}),
                tool_call_id="call_2",
                id="tool_2",
            ),
            # Turn 3-6: more recent work (protected tail)
            AIMessage(content="More work.", tool_calls=[{"id": "call_3", "name": "summarize", "args": {}}], id="ai_3"),
            ToolMessage(content=_tool_result_json(data="summary text"), tool_call_id="call_3", id="tool_3"),
            AIMessage(content="More work.", tool_calls=[{"id": "call_4", "name": "summarize", "args": {}}], id="ai_4"),
            ToolMessage(content=_tool_result_json(data="summary text"), tool_call_id="call_4", id="tool_4"),
            AIMessage(content="Final.", tool_calls=[{"id": "call_5", "name": "get_findings", "args": {}}], id="ai_5"),
            ToolMessage(content=_tool_result_json(data=[]), tool_call_id="call_5", id="tool_5"),
        ]

        result = middleware.before_model({"messages": msgs}, None)
        if result is None:
            pytest.skip("Budget too large for these messages")

        new_msgs = result["messages"][1:]  # skip RemoveMessage

        # The save_finding AIMessage should still have tool_calls with name/id,
        # but args are stripped to reduce context bloat.
        save_ai = [
            m for m in new_msgs
            if isinstance(m, AIMessage) and m.tool_calls
            and any(tc["name"] == "save_finding" for tc in m.tool_calls)
        ]
        assert len(save_ai) == 1
        tc = save_ai[0].tool_calls[0]
        assert tc["name"] == "save_finding"
        assert tc["id"] == "call_2"
        assert tc["args"] == {}

    def test_trimmed_message_includes_recall_instruction(self):
        """Every trimmed ToolMessage mentions recall_tool_result."""
        middleware, _ = build_context_trimmer(context_window=100, trim_ratio=0.5)
        msgs = _build_messages(10)
        result = middleware.before_model({"messages": msgs}, None)
        assert result is not None

        for m in result["messages"][1:]:
            if isinstance(m, ToolMessage) and m.content.startswith(_TRIMMED_PREFIX):
                assert "recall_tool_result" in m.content
                assert m.tool_call_id in m.content
