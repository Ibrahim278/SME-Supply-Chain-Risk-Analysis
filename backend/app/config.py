from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Database
    database_url: str = "postgresql+asyncpg://sme2:sme2pass@localhost:5433/sme2"
    database_url_sync: str = "postgresql://sme2:sme2pass@localhost:5433/sme2"

    # Redis
    redis_url: str = "redis://localhost:6380/0"

    # JWT
    jwt_secret_key: str = "change-me-to-a-random-secret-key-at-least-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    # App
    backend_url: str = "http://localhost:8100"
    frontend_url: str = "http://localhost:5100"
    environment: str = "development"

    # Email / SMTP (password reset)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@sme2.local"
    smtp_tls: bool = True

    # ── SRMF Pipeline ──────────────────────────────────────────────

    # LLM (required for pipeline)
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "z-ai/glm-5-turbo"
    llm_reasoning_effort: str = ""
    llm_fallback_model: str = ""

    # Summarize LLM (web page extraction — can use cheaper model)
    summarize_model: str = ""
    summarize_base_url: str = ""
    summarize_api_key: str = ""
    summarize_reasoning_effort: str = ""

    # Embeddings
    embedding_model: str = "qwen/qwen3-embedding-8b"
    embedding_base_url: str = ""
    embedding_api_key: str = ""

    # External services
    opensanctions_base_url: str = "http://192.168.144.47:8002"
    brightdata_mcp_url: str = ""
    brightdata_max_connect_failures: int = 3
    companies_house_api_key: str = ""

    # Graph / agent step budgets
    graph_max_iterations: int = 2
    research_max_steps: int = 40
    scoring_max_steps: int = 20
    narrative_max_steps: int = 15
    identity_max_steps: int = 80
    adverse_media_max_steps: int = 60
    disclosure_max_steps: int = 50
    gap_filler_max_steps: int = 30
    pre_compute_timeout: float = 30.0

    # Per-agent external call budgets
    identity_external_budget: int = 12
    adverse_media_external_budget: int = 10
    disclosure_external_budget: int = 8
    gap_filler_external_budget: int = 5

    # Per-agent LLM model overrides (empty = use main model)
    research_llm_model: str = ""
    scoring_llm_model: str = ""
    narrative_llm_model: str = ""
    identity_llm_model: str = ""
    adverse_media_llm_model: str = ""
    disclosure_llm_model: str = ""
    gap_filler_llm_model: str = ""

    # Evidence / scraping
    evidence_max_sections: int = 10
    evidence_max_links: int = 15
    evidence_max_section_chars: int = 5000
    summarize_short_threshold: int = 10000
    scrape_timeout: float = 180.0
    scrape_fallback_max_content_length: int = 50000

    model_config = {"env_file": "../.env", "env_file_encoding": "utf-8", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
