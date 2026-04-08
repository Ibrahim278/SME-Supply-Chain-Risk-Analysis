"""Service layer for applying admin config patches with audit logging."""
from __future__ import annotations

import copy
import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.srmf_config import SrmfConfig
from app.models.srmf_config_audit import SrmfConfigAudit


def _snapshot_hash(data: dict) -> str:
    """SHA-256 hash of a config dict for audit comparison."""
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def deep_merge(base: dict, patch: dict) -> dict:
    """Recursively merge patch into a deep copy of base.

    - Dict values are merged recursively.
    - Non-dict values in patch overwrite base.
    - Keys not in patch are left unchanged.
    """
    result = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


async def load_config(db: AsyncSession, key: str) -> SrmfConfig | None:
    result = await db.execute(select(SrmfConfig).where(SrmfConfig.key == key))
    return result.scalar_one_or_none()


async def apply_patch(
    db: AsyncSession,
    config: SrmfConfig,
    patch_data: dict[str, Any],
    user_id: uuid.UUID,
) -> SrmfConfig:
    """Deep-merge a patch into a config row, write an audit log entry, and commit."""
    snapshot_before = _snapshot_hash(config.data)
    merged = deep_merge(config.data, patch_data)
    snapshot_after = _snapshot_hash(merged)

    config.data = merged

    audit = SrmfConfigAudit(
        config_key=config.key,
        patch=patch_data,
        snapshot_before=snapshot_before,
        snapshot_after=snapshot_after,
        changed_by=user_id,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(config)
    return config


async def get_audit_log(
    db: AsyncSession, config_key: str, limit: int = 50, offset: int = 0
) -> list[SrmfConfigAudit]:
    result = await db.execute(
        select(SrmfConfigAudit)
        .where(SrmfConfigAudit.config_key == config_key)
        .order_by(SrmfConfigAudit.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


async def reset_config(
    db: AsyncSession,
    config: SrmfConfig,
    defaults: dict,
    user_id: uuid.UUID,
) -> SrmfConfig:
    """Full replacement of config data with defaults (not a merge)."""
    snapshot_before = _snapshot_hash(config.data)
    snapshot_after = _snapshot_hash(defaults)

    config.data = copy.deepcopy(defaults)

    audit = SrmfConfigAudit(
        config_key=config.key,
        patch={"__reset__": True},
        snapshot_before=snapshot_before,
        snapshot_after=snapshot_after,
        changed_by=user_id,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(config)
    return config
