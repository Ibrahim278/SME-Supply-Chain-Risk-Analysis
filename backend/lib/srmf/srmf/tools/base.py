"""Tool system: generic ToolResult envelope, ToolBase ABC, and make_tool factory."""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any, ClassVar, Generic, TypeVar

from pydantic import BaseModel, ConfigDict

logger = logging.getLogger(__name__)

O = TypeVar("O", bound=BaseModel)
I = TypeVar("I", bound=BaseModel)


class ToolResult(BaseModel, Generic[O]):
    """Generic envelope returned by every tool."""

    model_config = ConfigDict(extra="forbid")

    ok: bool
    source_id: str
    data: O | None = None
    error: str | None = None
    reminder: str | None = None


class ToolBase(ABC, Generic[I, O]):
    """Abstract base for all tools. Subclasses declare ClassVars and implement run()."""

    input_model: ClassVar[type[BaseModel]]
    source_id: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str]
    post_call_reminder: ClassVar[str | None] = None

    def success(self, data: O) -> ToolResult[O]:
        return ToolResult[O](ok=True, source_id=self.source_id, data=data)

    def failure(self, error: str) -> ToolResult[O]:
        return ToolResult[O](ok=False, source_id=self.source_id, error=error)

    @abstractmethod
    async def run(self, inp: I) -> ToolResult[O]: ...


def make_tool(tool_obj: ToolBase):
    """Wrap a ToolBase instance as a LangGraph-compatible @tool function.

    Catches all exceptions so that tool errors are returned as failure
    ToolResults rather than propagating through the agent framework.
    LangGraph's default ToolNode only catches ToolInvocationError; any
    other exception kills the pipeline.
    """
    from langchain_core.tools import tool as lc_tool

    @lc_tool(
        tool_obj.name,
        description=tool_obj.description,
        args_schema=tool_obj.input_model,
    )
    async def _wrapper(**kwargs: Any) -> dict:
        try:
            inp = tool_obj.input_model(**kwargs)
            result = await tool_obj.run(inp)
            if tool_obj.post_call_reminder and result.ok:
                result.reminder = tool_obj.post_call_reminder
            data = result.model_dump(mode="json")
            # Only include reminder when set — avoid noisy null on every tool
            if data.get("reminder") is None:
                data.pop("reminder", None)
            return data
        except Exception as exc:
            logger.error(
                "Tool %s raised %s: %s",
                tool_obj.name, type(exc).__name__, exc,
                exc_info=True,
            )
            data = ToolResult(
                ok=False,
                source_id=tool_obj.source_id,
                error=f"Internal error: {type(exc).__name__}: {exc}",
            ).model_dump(mode="json")
            data.pop("reminder", None)
            return data

    return _wrapper
