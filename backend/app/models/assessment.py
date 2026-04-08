"""Assessment and AssessmentStore models."""
import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class AssessmentStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    run_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    supplier_name: Mapped[str] = mapped_column(String(500))
    country_code: Mapped[str] = mapped_column(String(3))
    sector: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[AssessmentStatus] = mapped_column(
        Enum(AssessmentStatus, native_enum=False, length=20),
        default=AssessmentStatus.PENDING,
    )
    scoring_outcome: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    report_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    entity_profile: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    report_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="assessments")  # noqa: F821

    @hybrid_property
    def traffic_light(self) -> str | None:
        if self.scoring_outcome:
            return self.scoring_outcome.get("traffic_light")
        return None

    @hybrid_property
    def confidence_grade(self) -> str | None:
        if self.scoring_outcome:
            return self.scoring_outcome.get("confidence_grade")
        return None

    @hybrid_property
    def composite_score(self) -> float | None:
        if self.scoring_outcome:
            return self.scoring_outcome.get("composite_score")
        return None

    @hybrid_property
    def theme_scores(self) -> dict | None:
        if self.scoring_outcome:
            return self.scoring_outcome.get("theme_scores")
        return None

    @hybrid_property
    def red_flag_count(self) -> int:
        if self.scoring_outcome:
            flags = self.scoring_outcome.get("red_flags", [])
            return sum(1 for f in flags if f.get("fired"))
        return 0

    @hybrid_property
    def edd_required(self) -> bool | None:
        if self.report_json:
            return self.report_json.get("edd_required")
        return None


class AssessmentStoreEntry(Base):
    """Per-run key-value store for SRMF pipeline state.

    Used by PostgresAssessmentStore to satisfy the srmf AssessmentStore protocol.
    Generic collections (findings, identified_persons, etc.) and typed objects
    (entity_profile, scoring_outcome, report, pipeline_input) all live here.
    """

    __tablename__ = "assessment_store"

    run_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    collection: Mapped[str] = mapped_column(String(100), primary_key=True)
    key: Mapped[str] = mapped_column(String(500), primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        Index("ix_assessment_store_run_id", "run_id"),
    )
