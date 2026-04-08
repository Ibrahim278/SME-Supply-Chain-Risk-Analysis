"""Unit tests for srmf.eval.judge.OpenRouterJudge."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import BaseModel

from srmf.eval.judge import OpenRouterJudge, _extract_text


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _SampleSchema(BaseModel):
    """Tiny schema for structured-output tests."""
    key: str
    value: int


def _mock_ai_message(content):
    """Return an object mimicking langchain AIMessage with .content."""
    msg = MagicMock()
    msg.content = content
    return msg


# ---------------------------------------------------------------------------
# Construction / model resolution
# ---------------------------------------------------------------------------

class TestJudgeConstruction:
    """Tests for OpenRouterJudge.__init__ and model configuration."""

    @patch("srmf.eval.judge.ChatOpenAI")
    def test_judge_uses_env_var_model(self, mock_chat, monkeypatch, show_output):
        """EVAL_JUDGE_MODEL env var is used when no model param given."""
        monkeypatch.setenv("EVAL_JUDGE_MODEL", "anthropic/claude-3-haiku")
        monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-env")

        judge = OpenRouterJudge()

        assert judge.get_model_name() == "anthropic/claude-3-haiku"
        if show_output:
            print(f"model_name: {judge.get_model_name()}")
            print(f"name attr: {judge.name}")

    @patch("srmf.eval.judge.ChatOpenAI")
    def test_judge_explicit_model_overrides_env(self, mock_chat, monkeypatch, show_output):
        """Explicit model param takes priority over EVAL_JUDGE_MODEL env var."""
        monkeypatch.setenv("EVAL_JUDGE_MODEL", "should-be-ignored")

        judge = OpenRouterJudge(model="google/gemini-2.0-flash", api_key="k")

        assert judge.get_model_name() == "google/gemini-2.0-flash"
        if show_output:
            print(f"model_name: {judge.get_model_name()}")

    @patch("srmf.eval.judge.ChatOpenAI")
    def test_judge_default_model(self, mock_chat, monkeypatch, show_output):
        """Without env var or param, default is openai/gpt-4.1."""
        monkeypatch.delenv("EVAL_JUDGE_MODEL", raising=False)

        judge = OpenRouterJudge(api_key="k")

        assert judge.get_model_name() == "openai/gpt-4.1"
        if show_output:
            print(f"default model: {judge.get_model_name()}")

    @patch("srmf.eval.judge.ChatOpenAI")
    def test_load_model_returns_llm(self, mock_chat, show_output):
        """load_model() returns the ChatOpenAI instance."""
        judge = OpenRouterJudge(model="test/m", api_key="k")

        result = judge.load_model()

        assert result is judge._llm
        if show_output:
            print(f"load_model type: {type(result).__name__}")


# ---------------------------------------------------------------------------
# generate()
# ---------------------------------------------------------------------------

class TestGenerate:
    """Tests for synchronous generate()."""

    @patch("srmf.eval.judge.ChatOpenAI")
    def test_generate_returns_text(self, mock_chat_cls, show_output):
        """generate() invokes LLM and returns plain text."""
        judge = OpenRouterJudge(model="test/m", api_key="k")
        judge._llm.invoke = MagicMock(
            return_value=_mock_ai_message("Risk assessment complete.")
        )

        result = judge.generate("Evaluate this supplier")

        assert result == "Risk assessment complete."
        judge._llm.invoke.assert_called_once()
        if show_output:
            print(f"generate result: {result!r}")

    @patch("srmf.eval.judge.ChatOpenAI")
    def test_generate_with_schema_uses_structured_output(self, mock_chat_cls, show_output):
        """generate() with schema uses with_structured_output."""
        judge = OpenRouterJudge(model="test/m", api_key="k")

        expected = _SampleSchema(key="risk", value=42)
        mock_structured = MagicMock()
        mock_structured.invoke = MagicMock(return_value=expected)
        judge._llm.with_structured_output = MagicMock(return_value=mock_structured)

        result = judge.generate("Give me structured data", schema=_SampleSchema)

        judge._llm.with_structured_output.assert_called_once_with(_SampleSchema)
        mock_structured.invoke.assert_called_once()
        assert result == expected
        assert result.key == "risk"
        assert result.value == 42
        if show_output:
            print(f"structured result: {result}")

    @patch("srmf.eval.judge.ChatOpenAI")
    def test_generate_handles_list_content(self, mock_chat_cls, show_output):
        """generate() handles AIMessage.content being a list of content blocks."""
        judge = OpenRouterJudge(model="test/m", api_key="k")
        list_content = [
            {"type": "text", "text": "hello"},
            {"type": "text", "text": " world"},
        ]
        judge._llm.invoke = MagicMock(
            return_value=_mock_ai_message(list_content)
        )

        result = judge.generate("Test prompt")

        assert result == "hello world"
        if show_output:
            print(f"list content result: {result!r}")


# ---------------------------------------------------------------------------
# a_generate()
# ---------------------------------------------------------------------------

class TestAsyncGenerate:
    """Tests for async a_generate()."""

    @pytest.mark.asyncio
    @patch("srmf.eval.judge.ChatOpenAI")
    async def test_a_generate_returns_text(self, mock_chat_cls, show_output):
        """a_generate() invokes LLM asynchronously and returns text."""
        judge = OpenRouterJudge(model="test/m", api_key="k")
        judge._llm.ainvoke = AsyncMock(
            return_value=_mock_ai_message("Async risk result.")
        )

        result = await judge.a_generate("Evaluate async")

        assert result == "Async risk result."
        judge._llm.ainvoke.assert_called_once()
        if show_output:
            print(f"a_generate result: {result!r}")

    @pytest.mark.asyncio
    @patch("srmf.eval.judge.ChatOpenAI")
    async def test_a_generate_with_schema(self, mock_chat_cls, show_output):
        """a_generate() with schema uses with_structured_output + ainvoke."""
        judge = OpenRouterJudge(model="test/m", api_key="k")

        expected = _SampleSchema(key="async_risk", value=99)
        mock_structured = MagicMock()
        mock_structured.ainvoke = AsyncMock(return_value=expected)
        judge._llm.with_structured_output = MagicMock(return_value=mock_structured)

        result = await judge.a_generate("Structured async", schema=_SampleSchema)

        judge._llm.with_structured_output.assert_called_once_with(_SampleSchema)
        mock_structured.ainvoke.assert_called_once()
        assert result == expected
        if show_output:
            print(f"async structured result: {result}")

    @pytest.mark.asyncio
    @patch("srmf.eval.judge.ChatOpenAI")
    async def test_a_generate_handles_list_content(self, mock_chat_cls, show_output):
        """a_generate() handles AIMessage.content being a list."""
        judge = OpenRouterJudge(model="test/m", api_key="k")
        list_content = [
            {"type": "text", "text": "async "},
            {"type": "text", "text": "list content"},
        ]
        judge._llm.ainvoke = AsyncMock(
            return_value=_mock_ai_message(list_content)
        )

        result = await judge.a_generate("Test async list")

        assert result == "async list content"
        if show_output:
            print(f"async list content result: {result!r}")


# ---------------------------------------------------------------------------
# _extract_text helper
# ---------------------------------------------------------------------------

class TestExtractText:
    """Tests for the _extract_text helper function."""

    def test_extract_text_from_string(self, show_output):
        """Plain string content returned as-is."""
        result = _extract_text("plain text")
        assert result == "plain text"
        if show_output:
            print(f"string: {result!r}")

    def test_extract_text_from_list_of_dicts(self, show_output):
        """List of dicts with 'text' keys are concatenated."""
        content = [
            {"type": "text", "text": "part1"},
            {"type": "text", "text": " part2"},
        ]
        result = _extract_text(content)
        assert result == "part1 part2"
        if show_output:
            print(f"list of dicts: {result!r}")

    def test_extract_text_from_list_of_strings(self, show_output):
        """List of plain strings are concatenated."""
        content = ["hello", " ", "world"]
        result = _extract_text(content)
        assert result == "hello world"
        if show_output:
            print(f"list of strings: {result!r}")

    def test_extract_text_from_mixed_list(self, show_output):
        """Mixed dict and string content blocks are handled."""
        content = [
            {"type": "text", "text": "dict part"},
            " string part",
        ]
        result = _extract_text(content)
        assert result == "dict part string part"
        if show_output:
            print(f"mixed list: {result!r}")

    def test_extract_text_empty_list(self, show_output):
        """Empty list returns empty string."""
        result = _extract_text([])
        assert result == ""
        if show_output:
            print(f"empty list: {result!r}")
