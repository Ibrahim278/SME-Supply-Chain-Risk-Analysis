"""Validation for prompts config patches."""
from __future__ import annotations

import re

from app.schemas.srmf_config.prompts import PromptsPatch

_PLACEHOLDER_RE = re.compile(r"\{(\w+)\}")


def validate_prompts_patch(current: dict, patch: PromptsPatch) -> list[str]:
    """Return a list of validation errors (empty = valid)."""
    errors: list[str] = []

    for agent_name, new_text in patch.prompts.items():
        if agent_name not in current:
            errors.append(
                f"Unknown agent '{agent_name}'. "
                f"Valid: {sorted(current.keys())}"
            )
            continue

        # Get original placeholders from current prompt
        existing_entry = current[agent_name]
        if isinstance(existing_entry, dict):
            original_text = existing_entry.get("system", "")
        else:
            original_text = str(existing_entry)

        original_placeholders = set(_PLACEHOLDER_RE.findall(original_text))
        new_placeholders = set(_PLACEHOLDER_RE.findall(new_text))

        missing = original_placeholders - new_placeholders
        if missing:
            errors.append(
                f"Prompt '{agent_name}' is missing required placeholders: "
                f"{sorted(missing)}. These are substituted at runtime and must "
                f"be preserved."
            )

    return errors
