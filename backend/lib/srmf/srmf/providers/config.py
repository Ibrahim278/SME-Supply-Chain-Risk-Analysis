"""File-based ConfigProvider implementation.

Loads risk_framework.json, source_catalog.json, and entity_resolution.json
from a config directory on disk (typically srmf/conf/).
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from srmf.snapshots import (
    AssessmentConfigSnapshot,
    compute_snapshot_id,
    validate_framework_structure,
)
from srmf.models import RiskFramework, SourceTrustCatalog


class FileConfigProvider:
    """Loads configuration from JSON files in a config directory.

    Satisfies the ConfigProvider Protocol via structural subtyping.
    Results are cached after first load.
    """

    def __init__(self, config_dir: Path) -> None:
        self._config_dir = config_dir
        self._cache: dict[str, Any] = {}

    async def _load_json(self, path: Path) -> dict | list:
        text = await asyncio.to_thread(path.read_text)
        return json.loads(text)

    async def _acached(self, key: str, factory) -> Any:
        if key not in self._cache:
            self._cache[key] = await factory()
        return self._cache[key]

    async def risk_framework(self) -> RiskFramework:
        async def _factory() -> RiskFramework:
            data = await self._load_json(self._config_dir / "risk_framework.json")
            return RiskFramework(data)

        return await self._acached("risk_framework", _factory)

    async def source_trust_catalog(self) -> SourceTrustCatalog:
        async def _factory() -> SourceTrustCatalog:
            data = await self._load_json(self._config_dir / "source_catalog.json")
            return SourceTrustCatalog(data)

        return await self._acached("source_trust_catalog", _factory)

    async def entity_resolution_config(self) -> dict:
        async def _factory() -> dict:
            return await self._load_json(
                self._config_dir / "entity_resolution.json"
            )

        return await self._acached("entity_resolution_config", _factory)

    async def create_snapshot(self) -> AssessmentConfigSnapshot:
        """Load raw config JSON, validate structure, and return a frozen snapshot.

        Hashes raw dicts BEFORE wrapping in accessor classes (RiskFramework /
        SourceTrustCatalog are not JSON-serializable).
        """
        rf_data = await self._load_json(self._config_dir / "risk_framework.json")
        sc_data = await self._load_json(self._config_dir / "source_catalog.json")
        er_data = await self._load_json(self._config_dir / "entity_resolution.json")

        validate_framework_structure(rf_data)

        snapshot_id = compute_snapshot_id({
            "risk_framework": rf_data,
            "source_catalog": sc_data,
            "entity_resolution": er_data,
        })

        return AssessmentConfigSnapshot(
            risk_framework=RiskFramework(rf_data),
            source_catalog=SourceTrustCatalog(sc_data),
            entity_resolution_config=er_data,
            snapshot_id=snapshot_id,
        )
