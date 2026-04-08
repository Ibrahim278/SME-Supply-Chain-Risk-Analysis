from app.api.auth import router as auth_router
from app.api.users import router as users_router
from app.api.srmf_configs import router as srmf_configs_router
from app.api.assessments import router as assessments_router

__all__ = ["auth_router", "users_router", "srmf_configs_router", "assessments_router"]
