"""Patch schema for prompts.json — admin-editable fields only."""
from __future__ import annotations

from pydantic import BaseModel


class PromptsPatch(BaseModel):
    """Top-level patch for prompts config.

    Keys are agent names (research, scoring, identity, etc.).
    Values are the new system prompt text.
    """

    prompts: dict[str, str]
