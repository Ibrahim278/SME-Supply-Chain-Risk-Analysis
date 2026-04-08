"""Postgres-backed AssessmentStore implementing the srmf AssessmentStore protocol."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select, delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.assessment import AssessmentStoreEntry

# Lazy imports to avoid hard dependency on srmf at module level
_ScoringOutcome = None
_PipelineInput = None


def _get_scoring_outcome():
    global _ScoringOutcome
    if _ScoringOutcome is None:
        from srmf.models import ScoringOutcome
        _ScoringOutcome = ScoringOutcome
    return _ScoringOutcome


def _get_pipeline_input():
    global _PipelineInput
    if _PipelineInput is None:
        from srmf.models import PipelineInput
        _PipelineInput = PipelineInput
    return _PipelineInput


# Collection names for typed objects (single-key collections)
_ENTITY_PROFILE = "entity_profile"
_SCORING_OUTCOME = "scoring_outcome"
_REPORT = "report"
_PIPELINE_INPUT = "pipeline_input"
_SINGLETON_KEY = "_"


class PostgresAssessmentStore:
    """Per-run assessment store backed by the assessment_store Postgres table.

    Satisfies the srmf.interfaces.AssessmentStore protocol via structural subtyping.
    Each instance is scoped to a single run_id.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession], run_id: str) -> None:
        self._session_factory = session_factory
        self._run_id = run_id
        self._cache: dict[str, Any] = {}

    @property
    def run_id(self) -> str:
        return self._run_id

    # ── Generic collection operations ───────────────────────────────

    async def persist(self, collection: str, key: str, data: Any) -> None:
        async with self._session_factory() as session:
            stmt = pg_insert(AssessmentStoreEntry).values(
                run_id=self._run_id, collection=collection, key=key, data=data
            ).on_conflict_do_update(
                index_elements=["run_id", "collection", "key"],
                set_={"data": data},
            )
            await session.execute(stmt)
            await session.commit()

    async def fetch(self, collection: str, key: str) -> Any | None:
        async with self._session_factory() as session:
            result = await session.execute(
                select(AssessmentStoreEntry.data).where(
                    AssessmentStoreEntry.run_id == self._run_id,
                    AssessmentStoreEntry.collection == collection,
                    AssessmentStoreEntry.key == key,
                )
            )
            row = result.scalar_one_or_none()
            return row

    async def fetch_all(self, collection: str) -> dict[str, Any]:
        async with self._session_factory() as session:
            result = await session.execute(
                select(AssessmentStoreEntry.key, AssessmentStoreEntry.data).where(
                    AssessmentStoreEntry.run_id == self._run_id,
                    AssessmentStoreEntry.collection == collection,
                )
            )
            return {row.key: row.data for row in result.all()}

    # ── Typed object helpers ────────────────────────────────────────

    async def _save_object(self, collection: str, data: Any) -> None:
        self._cache.pop(collection, None)
        await self.persist(collection, _SINGLETON_KEY, data)

    async def _load_object(self, collection: str) -> Any | None:
        if collection in self._cache:
            return self._cache[collection]
        result = await self.fetch(collection, _SINGLETON_KEY)
        if result is not None:
            self._cache[collection] = result
        return result

    # ── Entity profile (merge semantics) ────────────────────────────

    async def save_entity_profile(self, profile: dict) -> None:
        from srmf.models import EntityProfile

        self._cache.pop(_ENTITY_PROFILE, None)
        existing = await self.fetch(_ENTITY_PROFILE, _SINGLETON_KEY)
        if existing:
            existing.update(profile)
            merged = existing
        else:
            merged = profile
        # Strip to only EntityProfile model fields (agent may produce extra fields)
        known_fields = set(EntityProfile.model_fields.keys())
        cleaned = {k: v for k, v in merged.items() if k in known_fields}
        await self.persist(_ENTITY_PROFILE, _SINGLETON_KEY, cleaned)

    async def entity_profile(self) -> dict | None:
        return await self._load_object(_ENTITY_PROFILE)

    # ── Scoring outcome ─────────────────────────────────────────────

    async def save_scoring_outcome(self, outcome) -> None:
        self._cache.pop(_SCORING_OUTCOME, None)
        await self.persist(_SCORING_OUTCOME, _SINGLETON_KEY, outcome.model_dump())

    async def scoring_outcome(self):
        data = await self._load_object(_SCORING_OUTCOME)
        if data is None:
            return None
        return _get_scoring_outcome().model_validate(data)

    # ── Report ──────────────────────────────────────────────────────

    async def save_report(self, report: dict) -> None:
        await self._save_object(_REPORT, report)

    async def report(self) -> dict | None:
        return await self._load_object(_REPORT)

    # ── Pipeline input ──────────────────────────────────────────────

    async def save_pipeline_input(self, inp) -> None:
        self._cache.pop(_PIPELINE_INPUT, None)
        await self.persist(_PIPELINE_INPUT, _SINGLETON_KEY, inp.model_dump())

    async def pipeline_input(self):
        data = await self._load_object(_PIPELINE_INPUT)
        if data is None:
            return None
        return _get_pipeline_input().model_validate(data)

    # ── Cleanup ─────────────────────────────────────────────────────

    async def delete_run(self) -> int:
        """Delete all store entries for this run_id. Returns number of rows deleted."""
        async with self._session_factory() as session:
            result = await session.execute(
                delete(AssessmentStoreEntry).where(
                    AssessmentStoreEntry.run_id == self._run_id
                )
            )
            await session.commit()
            self._cache.clear()
            return result.rowcount
