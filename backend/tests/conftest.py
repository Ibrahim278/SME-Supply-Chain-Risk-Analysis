"""Pytest configuration — uses real PostgreSQL for integration tests.

Each fixture creates users with unique emails, and cleans them up after the
test completes so the DB stays in a known state.
"""
import os
import uuid
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Set env vars before app import
# sme2 docker-compose: postgres on 5433, redis on 6380
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://sme2:sme2pass@localhost:5433/sme2")
os.environ.setdefault("DATABASE_URL_SYNC", "postgresql://sme2:sme2pass@localhost:5433/sme2")
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/0")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-testing-only")

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.config import get_settings  # noqa: E402

settings = get_settings()

# Dedicated test engine — separate from the app's global singleton.
test_engine = create_async_engine(settings.database_url, echo=False, pool_pre_ping=True)
test_session_factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


async def override_get_db():
    async with test_session_factory() as session:
        try:
            yield session
        finally:
            await session.close()


app.dependency_overrides[get_db] = override_get_db


@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_db():
    """Verify DB is reachable. Schema is managed by Alembic — do not create_all.

    For new databases: ``cd backend && alembic upgrade head`` before running tests.
    """
    try:
        async with test_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as e:
        pytest.skip(f"Database not available: {e}")
    yield
    await test_engine.dispose()


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient):
    """Register a user, return auth headers, and clean up after the test."""
    unique = uuid.uuid4().hex[:8]
    email = f"test-{unique}@example.com"
    await client.post("/api/auth/register", json={
        "email": email,
        "password": "testpassword123",
        "full_name": "Test User",
    })
    response = await client.post("/api/auth/login", json={
        "email": email,
        "password": "testpassword123",
    })
    data = response.json()
    assert "access_token" in data, f"Login failed: {data}"

    yield {"Authorization": f"Bearer {data['access_token']}"}

    # Cleanup
    async with test_session_factory() as db:
        await db.execute(text("DELETE FROM users WHERE email = :email"), {"email": email})
        await db.commit()


@pytest_asyncio.fixture
async def admin_headers(client: AsyncClient):
    """Register an admin user, return auth headers, and clean up after."""
    unique = uuid.uuid4().hex[:8]
    email = f"admin-{unique}@example.com"

    await client.post("/api/auth/register", json={
        "email": email,
        "password": "adminpassword123",
        "full_name": "Admin User",
    })
    # Promote to admin directly in DB
    async with test_session_factory() as db:
        await db.execute(
            text("UPDATE users SET role = 'ADMIN' WHERE email = :email"),
            {"email": email},
        )
        await db.commit()

    response = await client.post("/api/auth/login", json={
        "email": email,
        "password": "adminpassword123",
    })
    data = response.json()
    assert "access_token" in data, f"Admin login failed: {data}"

    yield {"Authorization": f"Bearer {data['access_token']}"}

    # Cleanup — delete test admin and any users they created during the test
    async with test_session_factory() as db:
        await db.execute(
            text("DELETE FROM users WHERE email LIKE :pattern"),
            {"pattern": f"%-{unique}%@example.com"},
        )
        # Also clean up users created via the admin API during tests
        await db.execute(
            text("DELETE FROM users WHERE email LIKE '%@example.com' AND email NOT IN ('admin@sme2.dev', 'user@sme2.dev')"),
        )
        await db.commit()


@pytest_asyncio.fixture
async def seed_srmf_config():
    """Insert a test SRMF config row and clean up after."""
    async with test_session_factory() as db:
        await db.execute(
            text("INSERT INTO srmf_configs (key, data) VALUES (:key, :data) ON CONFLICT (key) DO UPDATE SET data = :data"),
            {"key": "_test_config", "data": '{"hello": "world"}'},
        )
        await db.commit()

    yield

    async with test_session_factory() as db:
        await db.execute(text("DELETE FROM srmf_configs WHERE key = '_test_config'"))
        await db.commit()
