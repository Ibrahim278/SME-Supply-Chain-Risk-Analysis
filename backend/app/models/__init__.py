"""Import all models so Alembic and SQLAlchemy can discover them."""

from app.models.user import User, UserRole  # noqa: F401
from app.models.password_reset_token import PasswordResetToken  # noqa: F401
from app.models.srmf_config import SrmfConfig  # noqa: F401
from app.models.srmf_config_audit import SrmfConfigAudit  # noqa: F401
from app.models.assessment import Assessment, AssessmentStatus, AssessmentStoreEntry  # noqa: F401
