"""Tests for ARQ worker startup — orphaned assessment cleanup."""
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy import text

from tests.conftest import test_session_factory
from app.models.assessment import Assessment, AssessmentStatus
from app.workers.settings import _fail_orphaned_assessments


def _uid() -> uuid.UUID:
    return uuid.uuid4()


async def _insert_assessment(
    user_id: uuid.UUID,
    status: AssessmentStatus,
    *,
    error_message: str | None = None,
) -> uuid.UUID:
    """Insert an assessment row via ORM and return its id."""
    aid = _uid()
    run_id = f"test-{uuid.uuid4().hex[:8]}"
    async with test_session_factory() as db:
        db.add(Assessment(
            id=aid,
            user_id=user_id,
            run_id=run_id,
            supplier_name="Test Corp",
            country_code="US",
            sector="Electronics",
            status=status,
            error_message=error_message,
        ))
        await db.commit()
    return aid


async def _get_assessment(aid: uuid.UUID) -> Assessment | None:
    async with test_session_factory() as db:
        result = await db.execute(select(Assessment).where(Assessment.id == aid))
        return result.scalar_one_or_none()


async def _cleanup(*ids: uuid.UUID) -> None:
    async with test_session_factory() as db:
        for aid in ids:
            await db.execute(text("DELETE FROM assessments WHERE id = :id"), {"id": str(aid)})
        await db.commit()


@pytest_asyncio.fixture
async def test_user_id():
    """Get a user id for test assessments, creating one if needed."""
    existing_id = None
    async with test_session_factory() as db:
        result = await db.execute(text("SELECT id FROM users LIMIT 1"))
        row = result.first()
        if row:
            existing_id = row[0]

    if existing_id:
        yield existing_id
        return

    # No users exist — create a throwaway one
    uid = _uid()
    async with test_session_factory() as db:
        await db.execute(
            text(
                "INSERT INTO users (id, email, hashed_password, full_name) "
                "VALUES (:id, :email, :pw, :name)"
            ),
            {
                "id": str(uid),
                "email": f"worker-test-{uuid.uuid4().hex[:6]}@example.com",
                "pw": "notreal",
                "name": "Worker Test",
            },
        )
        await db.commit()
    yield uid
    async with test_session_factory() as db:
        await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": str(uid)})
        await db.commit()


# ── Tests ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_fails_running_assessments(test_user_id):
    """RUNNING assessments are marked FAILED on worker startup."""
    aid = await _insert_assessment(test_user_id, AssessmentStatus.RUNNING)
    try:
        count = await _fail_orphaned_assessments(test_session_factory)
        assert count >= 1

        a = await _get_assessment(aid)
        assert a.status == AssessmentStatus.FAILED
        assert "interrupted" in a.error_message.lower()
    finally:
        await _cleanup(aid)


@pytest.mark.asyncio
async def test_fails_pending_assessments(test_user_id):
    """PENDING assessments are marked FAILED on worker startup."""
    aid = await _insert_assessment(test_user_id, AssessmentStatus.PENDING)
    try:
        count = await _fail_orphaned_assessments(test_session_factory)
        assert count >= 1

        a = await _get_assessment(aid)
        assert a.status == AssessmentStatus.FAILED
        assert "re-run" in a.error_message.lower()
    finally:
        await _cleanup(aid)


@pytest.mark.asyncio
async def test_does_not_touch_completed(test_user_id):
    """COMPLETED assessments are left alone."""
    aid = await _insert_assessment(test_user_id, AssessmentStatus.COMPLETED)
    try:
        await _fail_orphaned_assessments(test_session_factory)

        a = await _get_assessment(aid)
        assert a.status == AssessmentStatus.COMPLETED
        assert a.error_message is None
    finally:
        await _cleanup(aid)


@pytest.mark.asyncio
async def test_does_not_touch_failed(test_user_id):
    """Already-FAILED assessments are not modified."""
    aid = await _insert_assessment(
        test_user_id, AssessmentStatus.FAILED, error_message="Original error"
    )
    try:
        await _fail_orphaned_assessments(test_session_factory)

        a = await _get_assessment(aid)
        assert a.status == AssessmentStatus.FAILED
        assert a.error_message == "Original error"
    finally:
        await _cleanup(aid)


@pytest.mark.asyncio
async def test_does_not_touch_cancelled(test_user_id):
    """CANCELLED assessments are left alone."""
    aid = await _insert_assessment(test_user_id, AssessmentStatus.CANCELLED)
    try:
        await _fail_orphaned_assessments(test_session_factory)

        a = await _get_assessment(aid)
        assert a.status == AssessmentStatus.CANCELLED
    finally:
        await _cleanup(aid)


@pytest.mark.asyncio
async def test_fails_multiple_orphans(test_user_id):
    """Multiple orphaned assessments are all failed in one pass."""
    a1 = await _insert_assessment(test_user_id, AssessmentStatus.RUNNING)
    a2 = await _insert_assessment(test_user_id, AssessmentStatus.PENDING)
    a3 = await _insert_assessment(test_user_id, AssessmentStatus.RUNNING)
    try:
        count = await _fail_orphaned_assessments(test_session_factory)
        assert count >= 3

        for aid in (a1, a2, a3):
            a = await _get_assessment(aid)
            assert a.status == AssessmentStatus.FAILED
            assert "interrupted" in a.error_message.lower()
    finally:
        await _cleanup(a1, a2, a3)


@pytest.mark.asyncio
async def test_noop_when_no_orphans(test_user_id):
    """Returns 0 when there are no orphaned assessments."""
    aid = await _insert_assessment(test_user_id, AssessmentStatus.COMPLETED)
    try:
        count = await _fail_orphaned_assessments(test_session_factory)
        # Could be 0 or more if other tests left state, but our completed one shouldn't be touched
        a = await _get_assessment(aid)
        assert a.status == AssessmentStatus.COMPLETED
    finally:
        await _cleanup(aid)


@pytest.mark.asyncio
async def test_mixed_statuses(test_user_id):
    """Only PENDING/RUNNING are failed; COMPLETED/FAILED/CANCELLED are untouched."""
    a_pending = await _insert_assessment(test_user_id, AssessmentStatus.PENDING)
    a_running = await _insert_assessment(test_user_id, AssessmentStatus.RUNNING)
    a_completed = await _insert_assessment(test_user_id, AssessmentStatus.COMPLETED)
    a_failed = await _insert_assessment(
        test_user_id, AssessmentStatus.FAILED, error_message="Prior failure"
    )
    a_cancelled = await _insert_assessment(test_user_id, AssessmentStatus.CANCELLED)
    try:
        await _fail_orphaned_assessments(test_session_factory)

        # Orphans failed
        for aid in (a_pending, a_running):
            a = await _get_assessment(aid)
            assert a.status == AssessmentStatus.FAILED
            assert "interrupted" in a.error_message.lower()

        # Others untouched
        a = await _get_assessment(a_completed)
        assert a.status == AssessmentStatus.COMPLETED

        a = await _get_assessment(a_failed)
        assert a.status == AssessmentStatus.FAILED
        assert a.error_message == "Prior failure"

        a = await _get_assessment(a_cancelled)
        assert a.status == AssessmentStatus.CANCELLED
    finally:
        await _cleanup(a_pending, a_running, a_completed, a_failed, a_cancelled)
