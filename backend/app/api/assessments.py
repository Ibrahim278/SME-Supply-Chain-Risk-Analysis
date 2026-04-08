"""Assessment endpoints — create, list, get, cancel, delete, SSE stream."""
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sse_starlette.sse import EventSourceResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from arq import create_pool
from arq.connections import RedisSettings
from arq.jobs import Job

from app.config import get_settings
from app.database import get_db
from app.middleware.auth import get_current_user, get_current_user_from_token
from app.models.assessment import Assessment, AssessmentStatus
from app.models.user import User
from app.schemas import AssessmentCreate, AssessmentOut, AssessmentListOut, AssessmentResultsOut
from app.services.event_sink import subscribe_events
from srmf.snapshots import generate_run_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/assessments", tags=["assessments"])


@router.post("/", response_model=AssessmentOut, status_code=201)
async def create_assessment(
    body: AssessmentCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new assessment and enqueue the pipeline job."""
    run_id = generate_run_id()
    assessment = Assessment(
        user_id=current_user.id,
        run_id=run_id,
        supplier_name=body.supplier_name,
        country_code=body.country_code.upper(),
        sector=body.sector,
        status=AssessmentStatus.PENDING,
    )
    db.add(assessment)
    await db.commit()
    await db.refresh(assessment)

    # Enqueue ARQ worker job
    settings = get_settings()
    pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    try:
        await pool.enqueue_job("run_assessment", str(assessment.id), run_id, _job_id=run_id)
    finally:
        await pool.aclose()

    return assessment


@router.get("/", response_model=list[AssessmentListOut])
async def list_assessments(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = 50,
    offset: int = 0,
):
    """List the current user's assessments, newest first."""
    result = await db.execute(
        select(Assessment)
        .where(Assessment.user_id == current_user.id)
        .order_by(Assessment.created_at.desc())
        .limit(min(limit, 100))
        .offset(offset)
    )
    return result.scalars().all()


@router.get("/{assessment_id}", response_model=AssessmentOut)
async def get_assessment(
    assessment_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a single assessment with full results."""
    assessment = await _get_user_assessment(assessment_id, current_user, db)
    return assessment


@router.get("/{assessment_id}/results", response_model=AssessmentResultsOut)
async def get_assessment_results(
    assessment_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return structured results for a completed assessment."""
    assessment = await _get_user_assessment(assessment_id, current_user, db)
    if assessment.status != AssessmentStatus.COMPLETED:
        raise HTTPException(
            status_code=409,
            detail=f"Assessment is not completed (current status: {assessment.status.value}).",
        )

    scoring = assessment.scoring_outcome or {}

    return AssessmentResultsOut(
        report=assessment.report_json,
        entity_profile=assessment.entity_profile,
        judgement_reasoning=scoring.get("judgement_reasoning", {}),
        indicators_fired=scoring.get("indicators_fired", {}),
        research_gaps=scoring.get("research_gaps", []),
    )


@router.delete("/{assessment_id}", status_code=204)
async def delete_assessment(
    assessment_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete an assessment. Cannot delete a running assessment."""
    assessment = await _get_user_assessment(assessment_id, current_user, db)
    if assessment.status == AssessmentStatus.RUNNING:
        raise HTTPException(status_code=409, detail="Cannot delete a running assessment. Cancel it first.")
    await db.delete(assessment)
    await db.commit()


@router.post("/{assessment_id}/cancel", response_model=AssessmentOut)
async def cancel_assessment(
    assessment_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a pending or running assessment."""
    assessment = await _get_user_assessment(assessment_id, current_user, db)
    if assessment.status not in (AssessmentStatus.PENDING, AssessmentStatus.RUNNING):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot cancel assessment in '{assessment.status.value}' state.",
        )
    was_running = assessment.status == AssessmentStatus.RUNNING
    assessment.status = AssessmentStatus.CANCELLED
    await db.commit()
    await db.refresh(assessment)

    # Abort the ARQ job so the worker stops and frees the queue
    if was_running:
        settings = get_settings()
        pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            job = Job(assessment.run_id, pool)
            await job.abort(timeout=5)
        except Exception:
            logger.warning("Could not abort ARQ job for assessment %s", assessment_id)
        finally:
            await pool.aclose()

    return assessment


@router.get("/{assessment_id}/status-stream")
async def assessment_status_stream(
    assessment_id: str,
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """SSE stream of pipeline events for a running assessment.

    Auth via query param token (since EventSource can't set headers).
    """
    current_user = await get_current_user_from_token(token, db)
    assessment = await _get_user_assessment(assessment_id, current_user, db)

    if assessment.status == AssessmentStatus.PENDING:
        raise HTTPException(status_code=409, detail="Assessment has not started yet")

    settings = get_settings()

    async def event_generator():
        async for event_data in subscribe_events(settings.redis_url, assessment.run_id):
            yield {
                "event": event_data.get("event_type", "message"),
                "data": json.dumps(event_data),
            }

    return EventSourceResponse(event_generator())


async def _get_user_assessment(
    assessment_id: str, user: User, db: AsyncSession
) -> Assessment:
    """Load assessment by UUID, enforce ownership."""
    result = await db.execute(
        select(Assessment).where(
            Assessment.id == assessment_id,
            Assessment.user_id == user.id,
        )
    )
    assessment = result.scalar_one_or_none()
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return assessment
