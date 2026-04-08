"""ARQ job: run a single SRMF assessment pipeline."""
from __future__ import annotations

import asyncio
import logging
import tempfile
import uuid
from pathlib import Path

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.config import get_settings
from app.models.assessment import Assessment, AssessmentStatus
from app.services.event_sink import RedisEventSink
from app.services.srmf_adapter import build_srmf_settings
from app.services.srmf_providers import DbConfigProvider, DbPromptProvider

from srmf.http import create_http_client
from srmf.providers.brightdata import DefaultBrightDataClient, NullBrightDataClient
from srmf.providers.llm import DefaultLlmProvider
from srmf.providers.reference_data import FileReferenceDataProvider
from srmf.providers.store import FileAssessmentStore
from srmf.service import SrmfService, AssessmentRequest

logger = logging.getLogger(__name__)


async def run_assessment(ctx: dict, assessment_id: str, run_id: str) -> None:
    """Execute the SRMF pipeline for a single assessment.

    Called by ARQ worker. One assessment per worker process to avoid
    BrightData set_client() concurrency issues.
    """
    settings = get_settings()
    srmf_settings = build_srmf_settings(settings)
    session_factory: async_sessionmaker[AsyncSession] = ctx["session_factory"]

    # Mark as running
    async with session_factory() as session:
        result = await session.execute(
            select(Assessment).where(Assessment.id == uuid.UUID(assessment_id))
        )
        assessment = result.scalar_one_or_none()
        if not assessment:
            logger.error("Assessment %s not found", assessment_id)
            return
        if assessment.status == AssessmentStatus.CANCELLED:
            logger.info("Assessment %s was cancelled before start", assessment_id)
            return
        assessment.status = AssessmentStatus.RUNNING
        await session.commit()

    # Build pipeline dependencies — use temp dir for assessment store (in-memory/file, not DB)
    tmp_dir = Path(tempfile.mkdtemp(prefix=f"srmf-{run_id}-"))
    store = FileAssessmentStore(tmp_dir, run_id)
    config_provider = DbConfigProvider(session_factory)
    prompt_provider = DbPromptProvider(session_factory)
    ref_data_provider = FileReferenceDataProvider(srmf_settings.paths.data_dir)
    llm_provider = DefaultLlmProvider(srmf_settings.llm)
    http_client = create_http_client(srmf_settings.http)

    if srmf_settings.brightdata.enabled:
        brightdata_client = DefaultBrightDataClient(srmf_settings.brightdata)
    else:
        brightdata_client = NullBrightDataClient()

    redis_client = aioredis.from_url(settings.redis_url)
    event_sink = RedisEventSink(redis_client, run_id)

    service = SrmfService(
        settings=srmf_settings,
        assessment_store=store,
        config_provider=config_provider,
        prompt_provider=prompt_provider,
        reference_data_provider=ref_data_provider,
        llm_provider=llm_provider,
        http_client=http_client,
        brightdata_client=brightdata_client,
    )

    request = AssessmentRequest(
        supplier_name=assessment.supplier_name,
        country_code=assessment.country_code,
        run_id=run_id,
        sector=assessment.sector,
    )

    try:
        result = await service.run_assessment(request, event_sink=event_sink)

        # Persist final outputs to the assessments table
        async with session_factory() as session:
            db_result = await session.execute(
                select(Assessment).where(Assessment.id == uuid.UUID(assessment_id))
            )
            assessment = db_result.scalar_one()
            assessment.status = AssessmentStatus.COMPLETED
            assessment.report_json = result.report_json
            assessment.report_markdown = result.report_markdown
            assessment.entity_profile = result.entity_profile
            if result.scoring_outcome:
                assessment.scoring_outcome = result.scoring_outcome.model_dump()
            await session.commit()

        logger.info("Assessment %s completed (run_id=%s)", assessment_id, run_id)

    except asyncio.CancelledError:
        async with session_factory() as session:
            db_result = await session.execute(
                select(Assessment).where(Assessment.id == uuid.UUID(assessment_id))
            )
            assessment = db_result.scalar_one_or_none()
            if assessment and assessment.status == AssessmentStatus.CANCELLED:
                logger.info("Assessment %s cancelled by user (run_id=%s)", assessment_id, run_id)
                await event_sink.emit_dict({"event_type": "run_cancelled", "run_id": run_id, "reason": "User cancelled"})
            elif assessment:
                logger.warning("Assessment %s timed out or interrupted (run_id=%s)", assessment_id, run_id)
                assessment.status = AssessmentStatus.FAILED
                assessment.error_message = "Assessment timed out. Please re-run."
                await session.commit()
                await event_sink.emit_dict({"event_type": "run_failed", "run_id": run_id, "error_message": "Assessment timed out"})

    except Exception as exc:
        logger.exception("Assessment %s failed: %s", assessment_id, exc)
        async with session_factory() as session:
            db_result = await session.execute(
                select(Assessment).where(Assessment.id == uuid.UUID(assessment_id))
            )
            assessment = db_result.scalar_one_or_none()
            if assessment:
                assessment.status = AssessmentStatus.FAILED
                assessment.error_message = str(exc)[:2000]
                await session.commit()

    finally:
        await http_client.aclose()
        await redis_client.aclose()
        # Clean up temp dir
        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)
