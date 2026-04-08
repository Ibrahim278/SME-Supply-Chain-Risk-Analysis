"""Admin endpoints for SRMF pipeline configuration (JSONB)."""
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth import require_admin
from app.models.user import User
from app.schemas.srmf_config import (
    AuditLogEntry,
    ConfigResponse,
    EntityResolutionPatch,
    PromptsPatch,
    RiskFrameworkPatch,
    SourceCatalogPatch,
)
from app.services import config_service
from app.services.config_patch_builder import (
    build_entity_resolution_patch,
    build_prompts_patch,
    build_risk_framework_patch,
    build_source_catalog_patch,
)
from app.services.config_validators import (
    validate_entity_resolution_patch,
    validate_prompts_patch,
    validate_risk_framework_patch,
    validate_source_catalog_patch,
)

router = APIRouter(prefix="/api/admin/srmf-configs", tags=["srmf-configs"])

_SRMF_CONF_DIR = Path(__file__).resolve().parents[2] / "lib" / "srmf" / "srmf" / "conf"

_EDITABLE_KEYS = {"risk_framework", "entity_resolution", "source_catalog", "prompts"}


# ── Generic read endpoints ──


@router.get("/")
async def list_configs(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all SRMF config keys with metadata (without full data blobs)."""
    from sqlalchemy import select
    from app.models.srmf_config import SrmfConfig

    result = await db.execute(select(SrmfConfig.key, SrmfConfig.updated_at))
    return [{"key": row.key, "updated_at": row.updated_at} for row in result.all()]


@router.get("/{key}")
async def get_config(
    key: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ConfigResponse:
    """Get a single SRMF config by key."""
    cfg = await config_service.load_config(db, key)
    if not cfg:
        raise HTTPException(status_code=404, detail=f"Config '{key}' not found")
    return ConfigResponse(key=cfg.key, data=cfg.data, updated_at=cfg.updated_at)


# ── Typed patch endpoints ──


@router.patch("/risk-framework")
async def patch_risk_framework(
    body: RiskFrameworkPatch,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ConfigResponse:
    """Apply a validated partial update to risk_framework config."""
    cfg = await config_service.load_config(db, "risk_framework")
    if not cfg:
        raise HTTPException(status_code=404, detail="risk_framework config not found")

    errors = validate_risk_framework_patch(cfg.data, body)
    if errors:
        raise HTTPException(status_code=422, detail=errors)

    patch_data = build_risk_framework_patch(body, cfg.data)
    cfg = await config_service.apply_patch(db, cfg, patch_data, admin.id)
    return ConfigResponse(key=cfg.key, data=cfg.data, updated_at=cfg.updated_at)


@router.patch("/entity-resolution")
async def patch_entity_resolution(
    body: EntityResolutionPatch,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ConfigResponse:
    """Apply a validated partial update to entity_resolution config."""
    cfg = await config_service.load_config(db, "entity_resolution")
    if not cfg:
        raise HTTPException(status_code=404, detail="entity_resolution config not found")

    errors = validate_entity_resolution_patch(cfg.data, body)
    if errors:
        raise HTTPException(status_code=422, detail=errors)

    patch_data = build_entity_resolution_patch(body)
    cfg = await config_service.apply_patch(db, cfg, patch_data, admin.id)
    return ConfigResponse(key=cfg.key, data=cfg.data, updated_at=cfg.updated_at)


@router.patch("/source-catalog")
async def patch_source_catalog(
    body: SourceCatalogPatch,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ConfigResponse:
    """Apply a validated partial update to source_catalog config."""
    cfg = await config_service.load_config(db, "source_catalog")
    if not cfg:
        raise HTTPException(status_code=404, detail="source_catalog config not found")

    errors = validate_source_catalog_patch(cfg.data, body)
    if errors:
        raise HTTPException(status_code=422, detail=errors)

    patch_data = build_source_catalog_patch(body)
    cfg = await config_service.apply_patch(db, cfg, patch_data, admin.id)
    return ConfigResponse(key=cfg.key, data=cfg.data, updated_at=cfg.updated_at)


@router.patch("/prompts")
async def patch_prompts(
    body: PromptsPatch,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ConfigResponse:
    """Apply a validated partial update to prompts config."""
    cfg = await config_service.load_config(db, "prompts")
    if not cfg:
        raise HTTPException(status_code=404, detail="prompts config not found")

    errors = validate_prompts_patch(cfg.data, body)
    if errors:
        raise HTTPException(status_code=422, detail=errors)

    patch_data = build_prompts_patch(body)
    cfg = await config_service.apply_patch(db, cfg, patch_data, admin.id)
    return ConfigResponse(key=cfg.key, data=cfg.data, updated_at=cfg.updated_at)


# ── Audit log ──


@router.get("/{key}/history")
async def get_config_history(
    key: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogEntry]:
    """Get the audit log for a specific config key."""
    entries = await config_service.get_audit_log(db, key, limit=limit, offset=offset)
    return [AuditLogEntry.model_validate(e) for e in entries]


# ── Reset to defaults ──


@router.post("/{key}/reset")
async def reset_config(
    key: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ConfigResponse:
    """Reset a config to SRMF library defaults."""
    if key not in _EDITABLE_KEYS:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot reset '{key}'. Resettable keys: {sorted(_EDITABLE_KEYS)}",
        )

    cfg = await config_service.load_config(db, key)
    if not cfg:
        raise HTTPException(status_code=404, detail=f"Config '{key}' not found")

    defaults_path = _SRMF_CONF_DIR / f"{key}.json"
    if not defaults_path.exists():
        raise HTTPException(
            status_code=500,
            detail=f"Default config file not found: {defaults_path}",
        )

    defaults = json.loads(defaults_path.read_text())
    cfg = await config_service.reset_config(db, cfg, defaults, admin.id)
    return ConfigResponse(key=cfg.key, data=cfg.data, updated_at=cfg.updated_at)
