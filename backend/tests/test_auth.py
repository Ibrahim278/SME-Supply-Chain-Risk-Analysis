"""Tests for authentication endpoints."""
import uuid
import pytest


def _unique_email(prefix: str = "test") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"


@pytest.mark.asyncio
async def test_register_user(client):
    email = _unique_email("newuser")
    response = await client.post("/api/auth/register", json={
        "email": email,
        "password": "securepass123",
        "full_name": "New User",
    })
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == email
    assert data["full_name"] == "New User"
    assert data["role"] == "user"


@pytest.mark.asyncio
async def test_register_duplicate_email(client):
    email = _unique_email("dupe")
    await client.post("/api/auth/register", json={
        "email": email,
        "password": "securepass123",
        "full_name": "First User",
    })
    response = await client.post("/api/auth/register", json={
        "email": email,
        "password": "securepass456",
        "full_name": "Second User",
    })
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_register_short_password(client):
    response = await client.post("/api/auth/register", json={
        "email": _unique_email("short"),
        "password": "short",
        "full_name": "Short Pass",
    })
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_success(client):
    email = _unique_email("login")
    await client.post("/api/auth/register", json={
        "email": email,
        "password": "loginpass123",
        "full_name": "Login User",
    })
    response = await client.post("/api/auth/login", json={
        "email": email,
        "password": "loginpass123",
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client):
    email = _unique_email("wrong")
    await client.post("/api/auth/register", json={
        "email": email,
        "password": "correctpass123",
        "full_name": "Wrong Pass",
    })
    response = await client.post("/api/auth/login", json={
        "email": email,
        "password": "incorrectpass123",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_nonexistent_user(client):
    response = await client.post("/api/auth/login", json={
        "email": _unique_email("ghost"),
        "password": "doesnotmatter",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_me_endpoint(client, auth_headers):
    response = await client.get("/api/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "email" in data
    assert data["role"] == "user"


@pytest.mark.asyncio
async def test_me_unauthenticated(client):
    response = await client.get("/api/auth/me")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token(client):
    email = _unique_email("refresh")
    await client.post("/api/auth/register", json={
        "email": email,
        "password": "refreshpass123",
        "full_name": "Refresh User",
    })
    login_resp = await client.post("/api/auth/login", json={
        "email": email,
        "password": "refreshpass123",
    })
    refresh_token = login_resp.json()["refresh_token"]
    response = await client.post("/api/auth/refresh", json={
        "refresh_token": refresh_token,
    })
    assert response.status_code == 200
    assert "access_token" in response.json()
