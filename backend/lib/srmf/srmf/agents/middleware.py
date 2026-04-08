"""Context window management middleware for LangGraph agents.

Monitors token count before each LLM call. When approaching the context
window limit, trims old AIMessage+ToolMessage pairs: strips AIMessage
content (keeps tool_calls metadata) and replaces ToolMessage content with
a compact summary. Original tool results are stashed in-memory so the
agent can recall them via the ``recall_tool_result`` tool.

Context window sizes are auto-detected from OpenRouter's public model
metadata API on first use and cached for the process lifetime.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Sequence

import httpx
from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import before_model
from langchain.messages import RemoveMessage
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.messages.utils import count_tokens_approximately
from langchain_core.tools import BaseTool, tool as lc_tool
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.runtime import Runtime

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Context window auto-detection
# ---------------------------------------------------------------------------

_OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
_DEFAULT_CONTEXT_WINDOW = 128_000  # Conservative fallback

# Module-level cache: model_id -> context_length (populated once per process).
_context_window_cache: dict[str, int] = {}
_models_fetched: bool = False


def _fetch_openrouter_models() -> None:
    """Fetch all model context lengths from OpenRouter and populate cache."""
    global _models_fetched
    if _models_fetched:
        return
    try:
        resp = httpx.get(_OPENROUTER_MODELS_URL, timeout=10)
        resp.raise_for_status()
        for model in resp.json().get("data", []):
            model_id = model.get("id", "")
            ctx_len = model.get("context_length")
            if model_id and ctx_len:
                _context_window_cache[model_id] = int(ctx_len)
        logger.debug(
            "Fetched context windows for %d models from OpenRouter",
            len(_context_window_cache),
        )
    except Exception as exc:
        logger.warning("Failed to fetch model context windows: %s", exc)
    _models_fetched = True


def get_model_context_window(model_name: str) -> int:
    """Return the context window (in tokens) for *model_name*.

    Queries OpenRouter's public ``/api/v1/models`` endpoint on first
    call and caches the full model catalogue.  Falls back to
    ``_DEFAULT_CONTEXT_WINDOW`` (128K) when the model is unknown or
    the API is unreachable.
    """
    if model_name not in _context_window_cache:
        _fetch_openrouter_models()
    return _context_window_cache.get(model_name, _DEFAULT_CONTEXT_WINDOW)


def reset_context_window_cache() -> None:
    """Clear the cached model context windows (for tests)."""
    global _models_fetched
    _context_window_cache.clear()
    _models_fetched = False


# ---------------------------------------------------------------------------
# Trimmer internals
# ---------------------------------------------------------------------------

# Trim when token count exceeds this fraction of the context window.
DEFAULT_TRIM_RATIO = 0.8

# Minimum messages to protect at head (system + human) and tail (recent work).
_PROTECTED_HEAD = 2
_DEFAULT_PROTECTED_TAIL = 6

_TRIMMED_PREFIX = "[Trimmed]"


def _find_tool_name(ai_msg: AIMessage, tool_call_id: str) -> str:
    """Find tool name from AIMessage's tool_calls matching *tool_call_id*."""
    for tc in ai_msg.tool_calls:
        if tc.get("id") == tool_call_id:
            return tc.get("name", "unknown_tool")
    return "unknown_tool"


def _summarize_tool_result(tool_msg: ToolMessage, tool_name: str) -> str:
    """Build informative one-line summary for a trimmed ToolMessage."""
    try:
        data = (
            json.loads(tool_msg.content)
            if isinstance(tool_msg.content, str)
            else tool_msg.content
        )
    except (json.JSONDecodeError, TypeError):
        data = {}

    if not isinstance(data, dict):
        data = {}

    ok = data.get("ok", "?")
    source_id = data.get("source_id", "")
    error = data.get("error")

    # Describe the data payload size
    result_data = data.get("data")
    if isinstance(result_data, list):
        count_str = f"{len(result_data)} items"
    elif isinstance(result_data, dict):
        count_str = f"{len(result_data)} fields"
    elif result_data is not None:
        count_str = "1 result"
    else:
        count_str = "no data"

    header = f"{_TRIMMED_PREFIX} {tool_name} returned {count_str} (ok={ok}"
    if source_id:
        header += f", source_id={source_id}"
    header += ")."

    if error:
        header += f" Error: {error[:120]}"

    call_id = tool_msg.tool_call_id
    header += (
        f" If you've already saved what you need, ignore."
        f" Otherwise call recall_tool_result(tool_call_id='{call_id}')."
    )
    return header


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_context_trimmer(
    context_window: int,
    trim_ratio: float = DEFAULT_TRIM_RATIO,
) -> tuple[Any, BaseTool]:
    """Build a (middleware, recall_tool) pair sharing an in-memory stash.

    Args:
        context_window: Model context window size in tokens.
        trim_ratio: Fraction of *context_window* at which trimming triggers.

    Returns:
        Tuple of ``(context_trimmer_middleware, recall_tool_result_tool)``.
        Pass the middleware to ``create_agent(..., middleware=[m])`` and
        append the tool to the agent's tool list.
    """
    stash: dict[str, str] = {}
    budget = int(context_window * trim_ratio)

    from srmf import config as _cfg
    protected_tail = getattr(_cfg, "CONTEXT_TRIM_PROTECTED_TAIL", _DEFAULT_PROTECTED_TAIL)

    @before_model
    def context_trimmer(state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        messages = state["messages"]
        token_count = count_tokens_approximately(messages)

        if token_count <= budget:
            return None

        logger.warning(
            "Context trimmer: %d tokens > %d budget, trimming old messages",
            token_count,
            budget,
        )

        # Determine the compressible range: everything between the
        # protected head (system + human) and the protected tail
        # (the agent's recent working context).
        compressible_end = max(_PROTECTED_HEAD, len(messages) - protected_tail)
        if compressible_end <= _PROTECTED_HEAD:
            return None

        new_messages = list(messages)

        # Track the most recent AIMessage so ToolMessages can resolve
        # their tool name from it.
        last_ai_idx: int | None = None

        for i in range(_PROTECTED_HEAD, compressible_end):
            msg = new_messages[i]

            if isinstance(msg, AIMessage):
                last_ai_idx = i
                # Strip thinking/reasoning content and tool_call args.
                # Tool_call ids/names are kept to maintain AIMessage↔ToolMessage pairing.
                if msg.tool_calls:
                    new_messages[i] = AIMessage(
                        content="",
                        tool_calls=[
                            {"id": tc["id"], "name": tc["name"], "args": {}}
                            for tc in msg.tool_calls
                        ],
                        id=msg.id,
                    )

            elif isinstance(msg, ToolMessage):
                content = msg.content if isinstance(msg.content, str) else str(msg.content)
                # Skip already-trimmed messages.
                if content.startswith(_TRIMMED_PREFIX):
                    continue

                call_id = msg.tool_call_id
                stash[call_id] = content

                tool_name = "unknown_tool"
                if last_ai_idx is not None:
                    tool_name = _find_tool_name(messages[last_ai_idx], call_id)

                summary = _summarize_tool_result(msg, tool_name)
                new_messages[i] = ToolMessage(
                    content=summary,
                    tool_call_id=call_id,
                    id=msg.id,
                )

        trimmed_tokens = count_tokens_approximately(new_messages)
        logger.warning(
            "Context trimmer: %d -> %d tokens (budget %d, stashed %d results)",
            token_count,
            trimmed_tokens,
            budget,
            len(stash),
        )

        return {
            "messages": [
                RemoveMessage(id=REMOVE_ALL_MESSAGES),
                *new_messages,
            ],
        }

    @lc_tool(
        "recall_tool_result",
        description=(
            "Retrieve a tool result that was trimmed to save context. "
            "ONLY call this when you see a message starting with '[Trimmed]' "
            "that contains a tool_call_id. If no messages have been trimmed, "
            "do NOT call this tool — the data is already in your context."
        ),
    )
    def recall_tool_result(tool_call_id: str) -> str:
        """Retrieve stashed tool result by tool_call_id."""
        content = stash.get(tool_call_id)
        if content is None:
            return f"No stashed result for tool_call_id='{tool_call_id}'."
        return content

    return context_trimmer, recall_tool_result


def _resolve_trim_threshold(override: int) -> int:
    """Determine the trim threshold for an agent's context.

    When the accumulated message history exceeds 80% of this value,
    old messages are compressed to reduce per-call token cost.

    Returns 0 if trimming is disabled.
    """
    if override > 0:
        return override

    from srmf import config as _cfg
    return getattr(_cfg, "CONTEXT_TRIM_THRESHOLD", 0)


def create_managed_agent(
    *,
    model: Any,
    tools: Sequence[BaseTool | Any],
    system_prompt: str | None = None,
    name: str | None = None,
    context_window_override: int = 0,
    checkpointer: Any | None = None,
    **kwargs: Any,
) -> Any:
    """Create a LangGraph agent with optional context trimming.

    Wrapper around ``langchain.agents.create_agent`` that injects context
    trimming middleware and the ``recall_tool_result`` tool when a trim
    threshold is configured.  Set ``CONTEXT_TRIM_THRESHOLD`` env var or
    pass *context_window_override* to enable.  0 = disabled (default).

    Args:
        model: LLM instance or model name.
        tools: Agent tool list.
        system_prompt: System prompt string.
        name: Agent name.
        context_window_override: Explicit context window in tokens.
            When 0, trimming is disabled.
        checkpointer: Optional LangGraph checkpointer (e.g. ``InMemorySaver``)
            for checkpoint/replay support.  Forwarded to ``create_agent``.
        **kwargs: Forwarded to ``create_agent``.

    Returns:
        Compiled agent graph.
    """
    threshold = _resolve_trim_threshold(context_window_override)

    tools = list(tools)
    existing_middleware = list(kwargs.pop("middleware", []))

    if threshold > 0:
        trimmer, recall_tool = build_context_trimmer(threshold)
        tools = tools + [recall_tool]
        kwargs["middleware"] = [trimmer] + existing_middleware
    else:
        kwargs["middleware"] = existing_middleware

    return create_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        name=name,
        checkpointer=checkpointer,
        **kwargs,
    )
