"""File-based PromptProvider implementation.

Loads agent prompt templates from prompts.json in a config directory.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

from srmf.snapshots import PromptSnapshot, compute_snapshot_id


class FilePromptProvider:
    """Loads prompt templates from a JSON file on disk.

    Satisfies the PromptProvider Protocol via structural subtyping.
    The prompts file maps agent names to prompt template dicts; this provider
    extracts the 'system' key from each entry to return agent_name -> prompt_text.
    Results are cached after first load.
    """

    def __init__(self, config_dir: Path) -> None:
        self._config_dir = config_dir
        self._cache: dict[str, Any] = {}

    async def load_prompts(self) -> dict[str, str]:
        if "prompts" not in self._cache:
            text = await asyncio.to_thread(
                (self._config_dir / "prompts.json").read_text
            )
            raw = json.loads(text)
            # prompts.json maps agent_name -> {"system": "prompt text", ...}
            # Extract the system prompt for each agent.
            prompts: dict[str, str] = {}
            for agent_name, entry in raw.items():
                if isinstance(entry, dict):
                    prompts[agent_name] = entry.get("system", "")
                else:
                    prompts[agent_name] = str(entry)
            self._cache["prompts"] = prompts
        return self._cache["prompts"]

    async def create_snapshot(self) -> PromptSnapshot:
        """Load prompts, compute per-agent SHA-256 hashes, and return a frozen snapshot."""
        prompts = await self.load_prompts()

        prompt_hashes = {
            agent: hashlib.sha256(text.encode()).hexdigest()[:12]
            for agent, text in prompts.items()
        }

        snapshot_id = compute_snapshot_id({"prompts": prompts})

        return PromptSnapshot(
            prompts=prompts,
            prompt_hashes=prompt_hashes,
            snapshot_id=snapshot_id,
        )
