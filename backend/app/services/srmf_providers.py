"""DB-backed ConfigProvider and PromptProvider for the SRMF pipeline.

These satisfy the srmf library's Protocol interfaces by reading JSONB
config from the srmf_configs table instead of JSON files on disk.
"""
from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from srmf.models import RiskFramework, SourceTrustCatalog
from srmf.snapshots import (
    AssessmentConfigSnapshot,
    PromptSnapshot,
    compute_snapshot_id,
    validate_framework_structure,
)

from app.models.srmf_config import SrmfConfig


class DbConfigProvider:
    """Reads risk_framework, source_catalog, entity_resolution from Postgres JSONB.

    Satisfies srmf.interfaces.ConfigProvider via structural subtyping.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._cache: dict[str, Any] = {}

    async def _load(self, key: str) -> dict:
        if key not in self._cache:
            async with self._session_factory() as db:
                result = await db.execute(
                    select(SrmfConfig.data).where(SrmfConfig.key == key)
                )
                row = result.scalar_one_or_none()
                if row is None:
                    raise RuntimeError(f"srmf_configs row '{key}' not found — run seed.py")
                self._cache[key] = row
        return self._cache[key]

    async def risk_framework(self) -> RiskFramework:
        data = await self._load("risk_framework")
        return RiskFramework(data)

    async def source_trust_catalog(self) -> SourceTrustCatalog:
        data = await self._load("source_catalog")
        return SourceTrustCatalog(data)

    async def entity_resolution_config(self) -> dict:
        return await self._load("entity_resolution")

    async def create_snapshot(self) -> AssessmentConfigSnapshot:
        rf_data = await self._load("risk_framework")
        sc_data = await self._load("source_catalog")
        er_data = await self._load("entity_resolution")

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


class DbPromptProvider:
    """Reads prompts from Postgres JSONB.

    Satisfies srmf.interfaces.PromptProvider via structural subtyping.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._cache: dict[str, str] | None = None

    async def load_prompts(self) -> dict[str, str]:
        if self._cache is None:
            async with self._session_factory() as db:
                result = await db.execute(
                    select(SrmfConfig.data).where(SrmfConfig.key == "prompts")
                )
                raw = result.scalar_one_or_none()
                if raw is None:
                    raise RuntimeError("srmf_configs row 'prompts' not found — run seed.py")
                prompts: dict[str, str] = {}
                for agent_name, entry in raw.items():
                    if isinstance(entry, dict):
                        prompts[agent_name] = entry.get("system", "")
                    else:
                        prompts[agent_name] = str(entry)
                self._cache = prompts
        return self._cache

    async def create_snapshot(self) -> PromptSnapshot:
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
