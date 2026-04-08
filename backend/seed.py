"""Seed demo data — creates demo accounts and loads SRMF config into DB."""
import asyncio
import json
import sys
import os
from pathlib import Path

# Add the backend directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import select
from app.database import async_session
from app.models.user import User, UserRole
from app.models.srmf_config import SrmfConfig
from app.middleware.auth import hash_password

SRMF_CONF_DIR = Path(__file__).parent / "lib" / "srmf" / "srmf" / "conf"


async def _seed_users(db):
    """Seed demo user accounts (idempotent — skips if admin already exists)."""
    existing = await db.execute(select(User).where(User.email == "admin@sme2.dev"))
    if existing.scalar_one_or_none():
        print("  Users already exist — skipping")
        return

    admin = User(
        email="admin@sme2.dev",
        hashed_password=hash_password("admin123!"),
        full_name="Admin User",
        role=UserRole.ADMIN,
        is_active=True,
    )
    user = User(
        email="user@sme2.dev",
        hashed_password=hash_password("user123!"),
        full_name="Demo User",
        role=UserRole.USER,
        is_active=True,
    )
    db.add_all([admin, user])
    await db.flush()
    print("  Created demo accounts: admin@sme2.dev / user@sme2.dev")


async def _seed_srmf_configs(db):
    """Load SRMF JSON config files into srmf_configs table (upsert)."""
    configs = [
        "risk_framework",
        "source_catalog",
        "entity_resolution",
        "prompts",
        "sector_goods_mapping",
    ]
    loaded = 0
    for key in configs:
        path = SRMF_CONF_DIR / f"{key}.json"
        if not path.exists():
            print(f"  {key}.json not found — skipping")
            continue
        data = json.loads(path.read_text())
        existing = await db.execute(select(SrmfConfig).where(SrmfConfig.key == key))
        row = existing.scalar_one_or_none()
        if row:
            row.data = data
        else:
            db.add(SrmfConfig(key=key, data=data))
        loaded += 1
    await db.flush()
    print(f"  Loaded {loaded} SRMF configs into DB")


async def seed():
    """Run all seed functions in a single transaction."""
    async with async_session() as db:
        print("Seeding demo accounts...")
        await _seed_users(db)

        print("Seeding SRMF configs...")
        await _seed_srmf_configs(db)

        await db.commit()
        print("\nSeed complete!")


if __name__ == "__main__":
    asyncio.run(seed())
