"""Tests for assessment API endpoints."""
import uuid
import pytest
from unittest.mock import AsyncMock, patch

from sqlalchemy import text

from tests.conftest import test_session_factory


VALID_PAYLOAD = {
    "supplier_name": "Acme Corp",
    "country_code": "US",
    "sector": "Manufacturing",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _create_assessment(client, auth_headers, payload=None):
    """Create an assessment via the API. Returns the response JSON."""
    payload = payload or VALID_PAYLOAD
    with patch("app.api.assessments.create_pool") as mock_create_pool:
        mock_pool = AsyncMock()
        mock_create_pool.return_value = mock_pool
        resp = await client.post("/api/assessments/", json=payload, headers=auth_headers)
    return resp


async def _cleanup_assessment(assessment_id: str):
    """Delete an assessment and its store entries from the DB."""
    async with test_session_factory() as db:
        await db.execute(
            text("DELETE FROM assessment_store WHERE run_id IN (SELECT run_id FROM assessments WHERE id = :id)"),
            {"id": assessment_id},
        )
        await db.execute(
            text("DELETE FROM assessments WHERE id = :id"),
            {"id": assessment_id},
        )
        await db.commit()


async def _set_assessment_status(assessment_id: str, status: str):
    """Directly update assessment status in the DB."""
    async with test_session_factory() as db:
        await db.execute(
            text("UPDATE assessments SET status = :status WHERE id = :id"),
            {"id": assessment_id, "status": status},
        )
        await db.commit()


# ---------------------------------------------------------------------------
# POST /api/assessments/ — Create
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@patch("app.api.assessments.create_pool")
async def test_create_assessment(mock_create_pool, client, auth_headers):
    """POST with valid data returns 201 and the correct fields."""
    mock_pool = AsyncMock()
    mock_create_pool.return_value = mock_pool

    resp = await client.post("/api/assessments/", json=VALID_PAYLOAD, headers=auth_headers)
    assert resp.status_code == 201, resp.text

    data = resp.json()
    assert data["supplier_name"] == "Acme Corp"
    assert data["country_code"] == "US"
    assert data["sector"] == "Manufacturing"
    assert data["status"] == "pending"
    assert "id" in data
    assert "run_id" in data
    assert "created_at" in data
    assert "updated_at" in data
    assert data["scoring_outcome"] is None
    assert data["report_markdown"] is None
    assert data["error_message"] is None

    # Verify ARQ job was enqueued
    mock_pool.enqueue_job.assert_awaited_once()
    call_args = mock_pool.enqueue_job.call_args
    assert call_args[0][0] == "run_assessment"
    assert call_args[0][1] == str(data["id"])
    assert call_args[0][2] == data["run_id"]

    mock_pool.aclose.assert_awaited_once()

    await _cleanup_assessment(data["id"])


@pytest.mark.asyncio
async def test_create_assessment_invalid_country(client, auth_headers):
    """country_code longer than 3 chars should return 422."""
    payload = {
        "supplier_name": "Acme Corp",
        "country_code": "TOOLONG",
        "sector": "Manufacturing",
    }
    resp = await _create_assessment(client, auth_headers, payload)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_create_assessment_missing_supplier(client, auth_headers):
    """Empty supplier_name should return 422."""
    payload = {
        "supplier_name": "",
        "country_code": "US",
        "sector": "Manufacturing",
    }
    resp = await _create_assessment(client, auth_headers, payload)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_create_assessment_country_code_too_short(client, auth_headers):
    """country_code shorter than 2 chars should return 422."""
    payload = {
        "supplier_name": "Acme Corp",
        "country_code": "X",
        "sector": "Manufacturing",
    }
    resp = await _create_assessment(client, auth_headers, payload)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_create_assessment_unauthenticated(client):
    """POST without auth token should return 401."""
    resp = await client.post("/api/assessments/", json=VALID_PAYLOAD)
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# GET /api/assessments/ — List
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_assessments_empty(client, auth_headers):
    """A new user with no assessments gets an empty list."""
    resp = await client.get("/api/assessments/", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_list_assessments(client, auth_headers):
    """Create 2 assessments, list returns both, newest first."""
    resp1 = await _create_assessment(client, auth_headers, {
        "supplier_name": "First Supplier",
        "country_code": "GB",
        "sector": "Mining",
    })
    assert resp1.status_code == 201
    id1 = resp1.json()["id"]

    resp2 = await _create_assessment(client, auth_headers, {
        "supplier_name": "Second Supplier",
        "country_code": "DE",
        "sector": "Tech",
    })
    assert resp2.status_code == 201
    id2 = resp2.json()["id"]

    list_resp = await client.get("/api/assessments/", headers=auth_headers)
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) >= 2

    # Newest first — second created should be at index 0
    ids = [item["id"] for item in items]
    assert ids.index(id2) < ids.index(id1)

    # Verify list items have expected fields but not full detail fields
    for item in items:
        assert "id" in item
        assert "run_id" in item
        assert "supplier_name" in item
        assert "country_code" in item
        assert "status" in item
        assert "created_at" in item

    await _cleanup_assessment(id1)
    await _cleanup_assessment(id2)


@pytest.mark.asyncio
async def test_list_assessments_unauthenticated(client):
    """GET list without auth token should return 401."""
    resp = await client.get("/api/assessments/")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# GET /api/assessments/{id} — Get single
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_assessment(client, auth_headers):
    """Create then GET by id returns the full assessment."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    get_resp = await client.get(f"/api/assessments/{assessment_id}", headers=auth_headers)
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["id"] == assessment_id
    assert data["supplier_name"] == "Acme Corp"
    assert data["country_code"] == "US"
    assert data["status"] == "pending"

    await _cleanup_assessment(assessment_id)


@pytest.mark.asyncio
async def test_get_assessment_not_found(client, auth_headers):
    """GET with a random UUID returns 404."""
    random_id = str(uuid.uuid4())
    resp = await client.get(f"/api/assessments/{random_id}", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_assessment_wrong_user(client, auth_headers, admin_headers):
    """User A creates an assessment, user B cannot see it (404)."""
    # Create as regular user
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    # Try to GET as admin (different user)
    get_resp = await client.get(f"/api/assessments/{assessment_id}", headers=admin_headers)
    assert get_resp.status_code == 404

    await _cleanup_assessment(assessment_id)


@pytest.mark.asyncio
async def test_get_assessment_unauthenticated(client):
    """GET without auth token should return 401."""
    random_id = str(uuid.uuid4())
    resp = await client.get(f"/api/assessments/{random_id}")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# DELETE /api/assessments/{id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_assessment(client, auth_headers):
    """Create then DELETE returns 204, and the assessment is gone."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    del_resp = await client.delete(f"/api/assessments/{assessment_id}", headers=auth_headers)
    assert del_resp.status_code == 204

    # Confirm it's gone
    get_resp = await client.get(f"/api/assessments/{assessment_id}", headers=auth_headers)
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_running_assessment(client, auth_headers):
    """Cannot delete an assessment with status RUNNING (409)."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    # Set status to RUNNING directly in DB
    await _set_assessment_status(assessment_id, "RUNNING")

    del_resp = await client.delete(f"/api/assessments/{assessment_id}", headers=auth_headers)
    assert del_resp.status_code == 409
    assert "running" in del_resp.json()["detail"].lower()

    # Cleanup: set back to pending so we can delete
    await _set_assessment_status(assessment_id, "PENDING")
    await _cleanup_assessment(assessment_id)


@pytest.mark.asyncio
async def test_delete_assessment_not_found(client, auth_headers):
    """DELETE with a random UUID returns 404."""
    random_id = str(uuid.uuid4())
    resp = await client.delete(f"/api/assessments/{random_id}", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_completed_assessment(client, auth_headers):
    """Can delete a COMPLETED assessment (only RUNNING is blocked)."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    await _set_assessment_status(assessment_id, "COMPLETED")

    del_resp = await client.delete(f"/api/assessments/{assessment_id}", headers=auth_headers)
    assert del_resp.status_code == 204


@pytest.mark.asyncio
async def test_delete_assessment_wrong_user(client, auth_headers, admin_headers):
    """User B cannot delete user A's assessment (404)."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    del_resp = await client.delete(f"/api/assessments/{assessment_id}", headers=admin_headers)
    assert del_resp.status_code == 404

    await _cleanup_assessment(assessment_id)


# ---------------------------------------------------------------------------
# POST /api/assessments/{id}/cancel
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_cancel_pending_assessment(client, auth_headers):
    """Cancel a PENDING assessment -> status becomes CANCELLED."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]
    assert create_resp.json()["status"] == "pending"

    cancel_resp = await client.post(
        f"/api/assessments/{assessment_id}/cancel", headers=auth_headers
    )
    assert cancel_resp.status_code == 200
    data = cancel_resp.json()
    assert data["status"] == "cancelled"
    assert data["id"] == assessment_id

    await _cleanup_assessment(assessment_id)


@pytest.mark.asyncio
async def test_cancel_running_assessment(client, auth_headers):
    """Cancel a RUNNING assessment -> status becomes CANCELLED."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    await _set_assessment_status(assessment_id, "RUNNING")

    cancel_resp = await client.post(
        f"/api/assessments/{assessment_id}/cancel", headers=auth_headers
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"

    await _cleanup_assessment(assessment_id)


@pytest.mark.asyncio
async def test_cancel_completed_assessment(client, auth_headers):
    """Cannot cancel a COMPLETED assessment (409)."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    await _set_assessment_status(assessment_id, "COMPLETED")

    cancel_resp = await client.post(
        f"/api/assessments/{assessment_id}/cancel", headers=auth_headers
    )
    assert cancel_resp.status_code == 409
    assert "completed" in cancel_resp.json()["detail"].lower()

    await _cleanup_assessment(assessment_id)


@pytest.mark.asyncio
async def test_cancel_failed_assessment(client, auth_headers):
    """Cannot cancel a FAILED assessment (409)."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    await _set_assessment_status(assessment_id, "FAILED")

    cancel_resp = await client.post(
        f"/api/assessments/{assessment_id}/cancel", headers=auth_headers
    )
    assert cancel_resp.status_code == 409
    assert "failed" in cancel_resp.json()["detail"].lower()

    await _cleanup_assessment(assessment_id)


@pytest.mark.asyncio
async def test_cancel_already_cancelled_assessment(client, auth_headers):
    """Cannot cancel an already CANCELLED assessment (409)."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    await _set_assessment_status(assessment_id, "CANCELLED")

    cancel_resp = await client.post(
        f"/api/assessments/{assessment_id}/cancel", headers=auth_headers
    )
    assert cancel_resp.status_code == 409

    await _cleanup_assessment(assessment_id)


@pytest.mark.asyncio
async def test_cancel_assessment_not_found(client, auth_headers):
    """Cancel with a random UUID returns 404."""
    random_id = str(uuid.uuid4())
    resp = await client.post(f"/api/assessments/{random_id}/cancel", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_cancel_assessment_wrong_user(client, auth_headers, admin_headers):
    """User B cannot cancel user A's assessment (404)."""
    create_resp = await _create_assessment(client, auth_headers)
    assert create_resp.status_code == 201
    assessment_id = create_resp.json()["id"]

    cancel_resp = await client.post(
        f"/api/assessments/{assessment_id}/cancel", headers=admin_headers
    )
    assert cancel_resp.status_code == 404

    await _cleanup_assessment(assessment_id)
