"""ARQ worker settings — run with: arq app.workers.settings.WorkerSettings"""
from __future__ import annotations

import logging

from arq.connections import RedisSettings
from sqlalchemy import update
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.config import get_settings
from app.models.assessment import Assessment, AssessmentStatus
from app.workers.assessment_job import run_assessment

logger = logging.getLogger(__name__)


async def _fail_orphaned_assessments(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Fail assessments stuck in PENDING/RUNNING from a previous worker lifecycle."""
    async with session_factory() as session:
        result = await session.execute(
            update(Assessment)
            .where(Assessment.status.in_([AssessmentStatus.PENDING, AssessmentStatus.RUNNING]))
            .values(
                status=AssessmentStatus.FAILED,
                error_message="Assessment interrupted by worker restart. Please re-run.",
            )
        )
        await session.commit()
        return result.rowcount


async def startup(ctx: dict) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, echo=False, pool_pre_ping=True)
    ctx["session_factory"] = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    ctx["engine"] = engine

    failed = await _fail_orphaned_assessments(ctx["session_factory"])
    if failed:
        logger.warning("Failed %d orphaned assessment(s) from previous worker lifecycle", failed)

    logger.info("ARQ worker started")


async def shutdown(ctx: dict) -> None:
    engine = ctx.get("engine")
    if engine:
        await engine.dispose()
    logger.info("ARQ worker shut down")


def _redis_settings() -> RedisSettings:
    """Parse the app's REDIS_URL into ARQ RedisSettings."""
    url = get_settings().redis_url
    # redis://host:port/db
    from urllib.parse import urlparse
    parsed = urlparse(url)
    return RedisSettings(
        host=parsed.hostname or "localhost",
        port=parsed.port or 6379,
        database=int(parsed.path.lstrip("/") or 0),
        password=parsed.password,
    )


class WorkerSettings:
    functions = [run_assessment]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = _redis_settings()
    max_jobs = 1  # One assessment per worker process (BrightData set_client safety)
    job_timeout = 3600  # 1 hour max
    allow_abort_jobs = True
