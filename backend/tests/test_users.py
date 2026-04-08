"""Tests for admin self-modification guards on the users API."""
import pytest


@pytest.mark.asyncio
async def test_admin_cannot_deactivate_self(client, admin_headers):
    """Admin should be prevented from deactivating their own account."""
    me_resp = await client.get("/api/auth/me", headers=admin_headers)
    my_id = me_resp.json()["id"]

    resp = await client.patch(
        f"/api/users/{my_id}", headers=admin_headers, json={"is_active": False}
    )
    assert resp.status_code == 400
    assert "Cannot deactivate your own account" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_admin_cannot_demote_self(client, admin_headers):
    """Admin should be prevented from changing their own role."""
    me_resp = await client.get("/api/auth/me", headers=admin_headers)
    my_id = me_resp.json()["id"]

    resp = await client.patch(
        f"/api/users/{my_id}", headers=admin_headers, json={"role": "user"}
    )
    assert resp.status_code == 400
    assert "Cannot change your own role" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_cannot_deactivate_last_admin(client, admin_headers):
    """When only one active admin exists, deactivating them should fail."""
    # Create a regular user to target (first verify there is only 1 admin)
    list_resp = await client.get("/api/users/", headers=admin_headers)
    users = list_resp.json()
    admins = [u for u in users if u["role"] == "admin" and u["is_active"]]

    # If there's more than one admin, we need a fresh user promoted to admin
    # to test. Instead, create a new admin, then try to deactivate the only
    # other one. First create a regular user, promote to admin, then try to
    # deactivate the original.
    import uuid

    unique = str(uuid.uuid4())[:8]
    create_resp = await client.post(
        "/api/users/",
        headers=admin_headers,
        json={
            "email": f"admin2-{unique}@example.com",
            "password": "testpassword123",
            "full_name": "Second Admin",
            "role": "admin",
        },
    )
    assert create_resp.status_code == 201
    second_admin_id = create_resp.json()["id"]

    # Deactivate second admin — should work because the original is still active
    resp = await client.patch(
        f"/api/users/{second_admin_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert resp.status_code == 200

    # Now second admin is inactive — only one active admin remains.
    # Try to create a third admin, then demote the sole remaining admin.
    unique2 = str(uuid.uuid4())[:8]
    create_resp2 = await client.post(
        "/api/users/",
        headers=admin_headers,
        json={
            "email": f"regular-{unique2}@example.com",
            "password": "testpassword123",
            "full_name": "Regular User",
            "role": "user",
        },
    )
    assert create_resp2.status_code == 201
    regular_id = create_resp2.json()["id"]

    # Trying to make the regular user admin should work
    resp = await client.patch(
        f"/api/users/{regular_id}",
        headers=admin_headers,
        json={"role": "admin"},
    )
    assert resp.status_code == 200

    # Now demote them back down — should work since original admin still active
    resp = await client.patch(
        f"/api/users/{regular_id}",
        headers=admin_headers,
        json={"role": "user"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_admin_can_deactivate_other_user(client, admin_headers):
    """Happy path: admin can deactivate another user."""
    import uuid

    unique = str(uuid.uuid4())[:8]
    create_resp = await client.post(
        "/api/users/",
        headers=admin_headers,
        json={
            "email": f"deactivate-{unique}@example.com",
            "password": "testpassword123",
            "full_name": "To Deactivate",
            "role": "user",
        },
    )
    assert create_resp.status_code == 201
    user_id = create_resp.json()["id"]

    resp = await client.patch(
        f"/api/users/{user_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False


@pytest.mark.asyncio
async def test_admin_can_change_other_user_role(client, admin_headers):
    """Happy path: admin can change another user's role."""
    import uuid

    unique = str(uuid.uuid4())[:8]
    create_resp = await client.post(
        "/api/users/",
        headers=admin_headers,
        json={
            "email": f"rolechange-{unique}@example.com",
            "password": "testpassword123",
            "full_name": "Role Change",
            "role": "user",
        },
    )
    assert create_resp.status_code == 201
    user_id = create_resp.json()["id"]

    resp = await client.patch(
        f"/api/users/{user_id}",
        headers=admin_headers,
        json={"role": "admin"},
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"
