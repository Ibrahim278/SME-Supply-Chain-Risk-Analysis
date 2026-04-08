"""Audit log for admin changes to SRMF pipeline configuration."""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SrmfConfigAudit(Base):
    """One row per config change — tracks who changed what and the delta."""

    __tablename__ = "srmf_config_audit"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    config_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    patch: Mapped[dict] = mapped_column(JSONB, nullable=False)
    snapshot_before: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_after: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
