import uuid
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


# ── Auth ──
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=1, max_length=255)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


# ── Users ──
class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=1, max_length=255)
    role: str = "user"


class UserUpdate(BaseModel):
    full_name: str | None = None
    is_active: bool | None = None
    role: str | None = None


# ── Assessments ──
class AssessmentCreate(BaseModel):
    supplier_name: str = Field(min_length=1, max_length=500)
    country_code: str = Field(min_length=2, max_length=3)
    sector: str = Field(default="", max_length=200)


class AssessmentOut(BaseModel):
    id: uuid.UUID
    run_id: str
    supplier_name: str
    country_code: str
    sector: str
    status: str
    scoring_outcome: dict | None = None
    report_markdown: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AssessmentListOut(BaseModel):
    id: uuid.UUID
    run_id: str
    supplier_name: str
    country_code: str
    sector: str
    status: str
    traffic_light: str | None = None
    confidence_grade: str | None = None
    composite_score: float | None = None
    theme_scores: dict | None = None
    red_flag_count: int = 0
    edd_required: bool | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AssessmentResultsOut(BaseModel):
    report: dict | None = None
    entity_profile: dict | None = None
    judgement_reasoning: dict = {}
    indicators_fired: dict = {}
    research_gaps: list[str] = []
