"""ExternalCallBudget — per-agent limit on expensive external tool calls.

External tools (BrightData search/scrape, OC lookup, summarize) check the
budget before executing.  When exhausted they return a message telling the
agent to save its findings.  Internal tools (save_finding, get_findings, etc.)
bypass the budget entirely and always execute.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

BUDGET_WARNING_MSG = (
    "\n\n⚠ BUDGET WARNING: {remaining} external call(s) remaining out of {limit}. "
    "Start wrapping up your research and save your findings using save_finding."
)

BUDGET_EXHAUSTED_MSG = (
    "External call budget exhausted ({count}/{limit}). "
    "You have used all your research calls. "
    "Save your findings NOW using save_finding for each piece of evidence you collected. "
    "Do NOT attempt further searches or scrapes — they will all return this message."
)

# Tool names that count as external (expensive) calls.
# These are the LangChain tool names from registry.py, NOT the MCP-level names.
# Scrape tools (scrape_as_markdown, scrape_batch) are not listed because agents
# never call them directly — they're called internally by summarize tools.
EXTERNAL_TOOL_NAMES = frozenset({
    "brightdata_search", "brightdata_batch_search",
    "opencorporates_lookup",
    "summarize", "summarize_batch",
    "opensanctions_match", "opensanctions_batch_match",
})

# When remaining calls drop to this threshold, start warning
BUDGET_WARNING_THRESHOLD = 3


class ExternalCallBudget:
    """Track external tool call count for a single agent execution."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.count = 0

    def check(self) -> str | None:
        """Return None if budget remains, or an exhaustion message."""
        if self.count >= self.limit:
            return BUDGET_EXHAUSTED_MSG.format(count=self.count, limit=self.limit)
        self.count += 1
        return None

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.count)

    def warning_if_low(self) -> str | None:
        """Return a warning string to append to tool results when budget is low."""
        if self.remaining <= BUDGET_WARNING_THRESHOLD and self.remaining > 0:
            return BUDGET_WARNING_MSG.format(remaining=self.remaining, limit=self.limit)
        return None


def apply_budget(tools: list[Any], budget: ExternalCallBudget) -> list[Any]:
    """Wrap external tools in a tool list with budget checking.

    Tools whose name is in EXTERNAL_TOOL_NAMES get wrapped; others pass through.
    """
    result = []
    for tool_fn in tools:
        if tool_fn.name in EXTERNAL_TOOL_NAMES:
            result.append(make_budgeted_tool(tool_fn, budget))
        else:
            result.append(tool_fn)
    return result


def make_budgeted_tool(tool_fn: Any, budget: ExternalCallBudget) -> Any:
    """Wrap a LangChain tool so it checks the external call budget first.

    If the budget is exhausted, the tool returns the exhaustion message
    instead of executing.  The tool's name, description, and schema
    remain unchanged.
    """
    from langchain_core.tools import tool as lc_tool

    original_coroutine = tool_fn.coroutine

    async def _budgeted(**kwargs: Any) -> Any:
        msg = budget.check()
        if msg is not None:
            return {"ok": False, "source_id": "budget", "error": msg, "data": None}
        result = await original_coroutine(**kwargs)
        # Append warning to tool result when budget is getting low
        warning = budget.warning_if_low()
        if warning and isinstance(result, dict):
            result = dict(result)
            # Inject warning into error field so the LLM always reads it.
            # On success, set error to the warning (ok remains True).
            # On failure, append to existing error.
            if result.get("error"):
                result["error"] = str(result["error"]) + warning
            else:
                result["error"] = warning
        return result

    wrapped = lc_tool(
        tool_fn.name,
        description=tool_fn.description,
        args_schema=tool_fn.args_schema,
    )(_budgeted)

    return wrapped
