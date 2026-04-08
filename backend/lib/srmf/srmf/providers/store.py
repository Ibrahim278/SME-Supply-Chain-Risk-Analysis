"""File-based AssessmentStore implementation.

Each run gets an isolated directory under data_dir/assessments/{run_id}/.
Run isolation is structural -- no clear_run_state() needed.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from srmf.snapshots import generate_run_id
from srmf.models import EntityProfile, PipelineInput, ScoringOutcome


class FileAssessmentStore:
    """In-memory + file-backed per-run assessment store with run_id isolation.

    Satisfies the AssessmentStore Protocol via structural subtyping.
    Each run writes to data_dir/assessments/{run_id}/ for full isolation.
    """

    def __init__(self, data_dir: Path, run_id: str | None = None) -> None:
        self._data_dir = data_dir
        self._run_id = run_id if run_id is not None else generate_run_id()
        self._objects: dict[str, dict[str, Any]] = {}
        self._cache: dict[str, Any] = {}

    @property
    def run_id(self) -> str:
        return self._run_id

    def _assessments_dir(self) -> Path:
        return self._data_dir / "assessments" / self._run_id

    async def _load_json(self, path: Path) -> dict | list:
        text = await asyncio.to_thread(path.read_text)
        return json.loads(text)

    async def _write_json(self, path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_text, json.dumps(data, indent=2))

    # --- Generic collection persistence ---

    async def persist(self, collection: str, key: str, data: Any) -> None:
        self._objects.setdefault(collection, {})[key] = data

    async def fetch(self, collection: str, key: str) -> Any | None:
        return self._objects.get(collection, {}).get(key)

    async def fetch_all(self, collection: str) -> dict[str, Any]:
        return dict(self._objects.get(collection, {}))

    # --- Entity profile ---

    async def save_entity_profile(self, profile: dict) -> None:
        path = self._assessments_dir() / "entity_profile.json"
        # Merge with existing profile to preserve orchestrator-set fields
        if path.exists():
            existing = json.loads(await asyncio.to_thread(path.read_text))
            existing.update(profile)
            profile = existing
        # Validate merged profile against EntityProfile schema
        EntityProfile.model_validate(profile)
        await self._write_json(path, profile)
        self._cache.pop("entity_profile", None)

    async def entity_profile(self) -> dict | None:
        if "entity_profile" in self._cache:
            return self._cache["entity_profile"]
        path = self._assessments_dir() / "entity_profile.json"
        if not path.exists():
            return None
        result = await self._load_json(path)
        self._cache["entity_profile"] = result
        return result

    # --- Scoring outcome ---

    async def save_scoring_outcome(self, outcome: ScoringOutcome) -> None:
        path = self._assessments_dir() / "scoring_outcome.json"
        await self._write_json(path, outcome.model_dump())
        self._cache.pop("scoring_outcome", None)

    async def scoring_outcome(self) -> ScoringOutcome | None:
        if "scoring_outcome" in self._cache:
            return self._cache["scoring_outcome"]
        path = self._assessments_dir() / "scoring_outcome.json"
        if not path.exists():
            return None
        data = await self._load_json(path)
        result = ScoringOutcome.model_validate(data)
        self._cache["scoring_outcome"] = result
        return result

    # --- Report ---

    async def save_report(self, report: dict) -> None:
        path = self._assessments_dir() / "report.json"
        await self._write_json(path, report)
        self._cache.pop("report", None)

    async def report(self) -> dict | None:
        if "report" in self._cache:
            return self._cache["report"]
        path = self._assessments_dir() / "report.json"
        if not path.exists():
            return None
        result = await self._load_json(path)
        self._cache["report"] = result
        return result

    # --- Pipeline input ---

    async def save_pipeline_input(self, inp: PipelineInput) -> None:
        path = self._assessments_dir() / "pipeline_input.json"
        await self._write_json(path, inp.model_dump())
        self._cache.pop("pipeline_input", None)

    async def pipeline_input(self) -> PipelineInput | None:
        if "pipeline_input" in self._cache:
            return self._cache["pipeline_input"]
        path = self._assessments_dir() / "pipeline_input.json"
        if not path.exists():
            return None
        data = await self._load_json(path)
        result = PipelineInput.model_validate(data)
        self._cache["pipeline_input"] = result
        return result

