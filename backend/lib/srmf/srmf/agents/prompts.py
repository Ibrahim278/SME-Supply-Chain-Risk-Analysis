"""Agent prompt template loader with variable substitution.

Provides:
    load_prompt()         -- load and render a prompt template from prompts.json or PromptSnapshot
    reset_prompts_cache() -- teardown helper for tests
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from srmf import config

_prompts_cache: dict | None = None


def _load_prompts(config_dir: Path | None = None) -> dict:
    """Load prompts.json and cache the result."""
    global _prompts_cache
    if _prompts_cache is None:
        path = config_dir / "prompts.json" if config_dir else config.PROMPTS_PATH
        _prompts_cache = json.loads(path.read_text())
    return _prompts_cache


def load_prompt(
    agent_name: str,
    variables: dict[str, Any],
    *,
    prompt_snapshot: Any | None = None,
    config_dir: Path | None = None,
) -> str:
    """Load a prompt template and substitute variables.

    Uses format_map with defaultdict so missing variables produce empty
    strings instead of raising KeyError.

    When ``prompt_snapshot`` is provided, the template string is read
    directly from ``prompt_snapshot.prompts[agent_name]`` (already the
    rendered system prompt value). This avoids module-level caching and
    file I/O.

    When ``prompt_snapshot`` is None, falls back to loading from
    prompts.json on disk via ``_load_prompts()``.

    Args:
        agent_name: One of "research", "scoring", "narrative", "identity",
            "adverse_media", "disclosure", "gap_filler".
        variables: Dict of template variables to substitute.
        prompt_snapshot: Optional PromptSnapshot carrying frozen prompts.
        config_dir: Optional config directory for disk-based loading.

    Returns:
        The rendered prompt string.
    """
    if prompt_snapshot is not None:
        template_str = prompt_snapshot.prompts.get(agent_name)
        if template_str is None:
            raise KeyError(
                f"Agent '{agent_name}' not found in prompt snapshot. "
                f"Available: {sorted(prompt_snapshot.prompts.keys())}"
            )
    else:
        prompts = _load_prompts(config_dir)
        template_str = prompts[agent_name]["system"]

    # defaultdict returns "" for any key not in variables
    return template_str.format_map(defaultdict(str, variables))


def reset_prompts_cache() -> None:
    """Reset the prompts cache (for test teardown)."""
    global _prompts_cache
    _prompts_cache = None
