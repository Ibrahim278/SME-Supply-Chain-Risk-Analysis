from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import get_settings
from app.database import engine, Base
from app.api import auth_router, users_router, srmf_configs_router, assessments_router

settings = get_settings()
logger = logging.getLogger("backend.main")


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Initialize and dispose application resources."""
    import app.models  # noqa: F401
    yield
    await engine.dispose()


app = FastAPI(
    title="SME Supply Chain Risk Analysis",
    description="AI-powered due diligence platform for ESG and modern slavery risk assessment",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow any localhost or IP origin in development
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|\d+\.\d+\.\d+\.\d+)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routes
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(srmf_configs_router)
app.include_router(assessments_router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Return a user-friendly JSON error payload for unhandled exceptions."""
    logger.exception("Unhandled application error", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected error occurred. Please try again later.",
            "error_code": "internal_server_error",
        },
    )


@app.get("/api/health")
async def health_check():
    """Return API health status."""
    return {"status": "healthy", "version": "0.1.0"}
