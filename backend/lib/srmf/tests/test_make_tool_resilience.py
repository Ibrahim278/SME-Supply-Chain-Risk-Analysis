"""Tests for make_tool exception resilience.

Verifies that make_tool catches all exceptions from tool.run() and returns
a failure ToolResult instead of propagating. This prevents LangGraph's
ToolNode (which only catches ToolInvocationError) from crashing the pipeline.
"""
from __future__ import annotations

import pytest
from pydantic import BaseModel, ConfigDict

from srmf.tools.base import ToolBase, ToolResult, make_tool


# ---------------------------------------------------------------------------
# Stub tool that can be configured to raise specific exceptions
# ---------------------------------------------------------------------------


class StubInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str = ""


class StubOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result: str = ""


class StubTool(ToolBase[StubInput, StubOutput]):
    input_model = StubInput
    source_id = "test"
    name = "stub_tool"
    description = "A stub tool for testing."

    def __init__(self, *, exc: Exception | None = None):
        self._exc = exc

    async def run(self, inp: StubInput) -> ToolResult[StubOutput]:
        if self._exc is not None:
            raise self._exc
        return self.success(StubOutput(result=f"ok:{inp.value}"))


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_make_tool_happy_path(show_output):
    """Tool succeeds -> returns ok ToolResult dict."""
    tool_fn = make_tool(StubTool())
    result = await tool_fn.ainvoke({"value": "hello"})
    if show_output:
        print(f"result = {result}")
    assert result["ok"] is True
    assert result["data"]["result"] == "ok:hello"
    assert result["error"] is None


# ---------------------------------------------------------------------------
# Exception resilience
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_make_tool_catches_attribute_error(show_output):
    """AttributeError in tool.run() -> returns failure ToolResult, not crash."""
    exc = AttributeError("'NoneType' object has no attribute 'get'")
    tool_fn = make_tool(StubTool(exc=exc))
    result = await tool_fn.ainvoke({"value": "x"})
    if show_output:
        print(f"result = {result}")
    assert result["ok"] is False
    assert "AttributeError" in result["error"]
    assert "'NoneType' object has no attribute 'get'" in result["error"]
    assert result["source_id"] == "test"


@pytest.mark.asyncio
async def test_make_tool_catches_type_error(show_output):
    """TypeError in tool.run() -> returns failure ToolResult."""
    exc = TypeError("expected str, got NoneType")
    tool_fn = make_tool(StubTool(exc=exc))
    result = await tool_fn.ainvoke({"value": "x"})
    if show_output:
        print(f"result = {result}")
    assert result["ok"] is False
    assert "TypeError" in result["error"]


@pytest.mark.asyncio
async def test_make_tool_catches_runtime_error(show_output):
    """RuntimeError in tool.run() -> returns failure ToolResult."""
    exc = RuntimeError("unexpected failure")
    tool_fn = make_tool(StubTool(exc=exc))
    result = await tool_fn.ainvoke({"value": "x"})
    if show_output:
        print(f"result = {result}")
    assert result["ok"] is False
    assert "RuntimeError" in result["error"]


@pytest.mark.asyncio
async def test_make_tool_catches_key_error(show_output):
    """KeyError in tool.run() -> returns failure ToolResult."""
    exc = KeyError("missing_key")
    tool_fn = make_tool(StubTool(exc=exc))
    result = await tool_fn.ainvoke({"value": "x"})
    if show_output:
        print(f"result = {result}")
    assert result["ok"] is False
    assert "KeyError" in result["error"]


@pytest.mark.asyncio
async def test_make_tool_catches_value_error(show_output):
    """ValueError in tool.run() -> returns failure ToolResult."""
    exc = ValueError("bad input")
    tool_fn = make_tool(StubTool(exc=exc))
    result = await tool_fn.ainvoke({"value": "x"})
    if show_output:
        print(f"result = {result}")
    assert result["ok"] is False
    assert "ValueError" in result["error"]


# ---------------------------------------------------------------------------
# Input validation errors (Pydantic)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pydantic_validation_error_is_framework_level(show_output):
    """Pydantic validation from bad kwargs happens in LangChain before our wrapper.

    This is expected: LangChain validates input schema before calling the tool
    function. These errors indicate the LLM called the tool incorrectly.
    """
    from pydantic import ValidationError

    tool_fn = make_tool(StubTool())
    with pytest.raises(ValidationError):
        await tool_fn.ainvoke({"value": "ok", "bogus_field": 123})
    if show_output:
        print("Pydantic ValidationError raised as expected (framework-level)")


# ---------------------------------------------------------------------------
# Verify source_id is preserved in error response
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_make_tool_error_preserves_source_id(show_output):
    """Failure ToolResult includes the tool's source_id."""
    exc = RuntimeError("boom")
    tool_fn = make_tool(StubTool(exc=exc))
    result = await tool_fn.ainvoke({"value": "x"})
    if show_output:
        print(f"source_id = {result['source_id']}")
    assert result["source_id"] == "test"
    assert result["data"] is None
