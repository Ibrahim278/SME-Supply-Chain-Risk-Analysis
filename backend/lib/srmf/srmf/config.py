"""Static URL constants and non-configurable values.

All environment-derived settings live in srmf.settings.SrmfSettings.
This module contains only truly static constants that never change
per deployment.

Backward-compatibility shims are provided at the bottom of this module
so that consumers not yet migrated to SrmfSettings can still import
from config. These shims lazy-load from SrmfSettings.from_env() on
first access and will be removed as Plans 03/04 migrate each consumer.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from srmf.errors import ConfigurationError

# --- Static API URL templates (never change per deployment) ---
GLEIF_API_URL = "https://api.gleif.org/api/v1/lei-records"
WORLDBANK_WGI_URL = "https://api.worldbank.org/v2/country/{code}/indicator/{indicators}?source=3&format=json&mrnev=1"
WORLDBANK_URL = "https://api.worldbank.org/v2/country/{code}/indicator/{indicators}?format=json&mrnev=1"
CPI_API_URL = "https://www.transparency.org/en/api/latest/cpi"

# --- Non-configurable constants ---
SCRAPE_FALLBACK_USER_AGENT = "Mozilla/5.0 (compatible; SRMF/1.0; +https://github.com/srmf)"


# ---------------------------------------------------------------------------
# Backward-compatibility shims (transitional -- removed in Plans 03/04)
# ---------------------------------------------------------------------------
# These provide the same module-level attributes that the old config.py
# exported, but lazy-load from SrmfSettings so that there are zero
# import-time side effects. Each consumer migration in Plans 03/04 will
# remove one more reference, and then these shims are deleted.


class _SettingsShim:
    """Lazy-loading proxy that defers SrmfSettings.from_env() until first attribute access."""

    _instance: Any = None

    @classmethod
    def _get(cls) -> Any:
        if cls._instance is None:
            from srmf.settings import SrmfSettings
            try:
                cls._instance = SrmfSettings.from_env()
            except ConfigurationError:
                # Fallback for import-time access when env is not set (e.g. tests)
                cls._instance = SrmfSettings()
        return cls._instance


def _settings() -> Any:
    return _SettingsShim._get()


def _reset_settings_shim() -> None:
    """Reset the cached settings (for test teardown)."""
    _SettingsShim._instance = None


def __getattr__(name: str) -> Any:
    """Module-level __getattr__ for backward-compatible lazy attribute access."""
    # Path attributes
    if name == "CONFIG_DIR":
        return _settings().paths.config_dir
    if name == "DATA_DIR":
        return _settings().paths.data_dir
    if name == "PROMPTS_PATH":
        return _settings().paths.config_dir / "prompts.json"
    if name == "SOURCE_CATALOG_PATH":
        return _settings().paths.config_dir / "source_catalog.json"

    # LLM attributes
    if name == "OPENROUTER_API_KEY":
        return _settings().llm.openrouter_api_key
    if name == "OPENROUTER_BASE_URL":
        return _settings().llm.openrouter_base_url
    if name == "LLM_MODEL":
        return _settings().llm.model
    if name == "LLM_REASONING_EFFORT":
        return _settings().llm.reasoning_effort
    if name == "LLM_FALLBACK_MODEL":
        return _settings().llm.fallback_model
    if name == "SUMMARIZE_MODEL":
        return _settings().llm.summarize_model
    if name == "SUMMARIZE_BASE_URL":
        return _settings().llm.summarize_base_url
    if name == "SUMMARIZE_API_KEY":
        return _settings().llm.summarize_api_key
    if name == "SUMMARIZE_REASONING_EFFORT":
        return _settings().llm.summarize_reasoning_effort
    if name == "EMBEDDING_MODEL":
        return _settings().llm.embedding_model
    if name == "EMBEDDING_BASE_URL":
        return _settings().llm.embedding_base_url
    if name == "EMBEDDING_API_KEY":
        return _settings().llm.embedding_api_key

    # Agent attributes
    if name == "GRAPH_MAX_ITERATIONS":
        return _settings().agents.graph_max_iterations
    if name == "RESEARCH_MAX_STEPS":
        return _settings().agents.research_max_steps
    if name == "SCORING_MAX_STEPS":
        return _settings().agents.scoring_max_steps
    if name == "NARRATIVE_MAX_STEPS":
        return _settings().agents.narrative_max_steps
    if name == "IDENTITY_MAX_STEPS":
        return _settings().agents.identity_max_steps
    if name == "ADVERSE_MEDIA_MAX_STEPS":
        return _settings().agents.adverse_media_max_steps
    if name == "DISCLOSURE_MAX_STEPS":
        return _settings().agents.disclosure_max_steps
    if name == "GAP_FILLER_MAX_STEPS":
        return _settings().agents.gap_filler_max_steps
    if name == "IDENTITY_EXTERNAL_BUDGET":
        return _settings().agents.identity_external_budget
    if name == "ADVERSE_MEDIA_EXTERNAL_BUDGET":
        return _settings().agents.adverse_media_external_budget
    if name == "DISCLOSURE_EXTERNAL_BUDGET":
        return _settings().agents.disclosure_external_budget
    if name == "GAP_FILLER_EXTERNAL_BUDGET":
        return _settings().agents.gap_filler_external_budget
    if name == "PRE_COMPUTE_TIMEOUT":
        return _settings().agents.pre_compute_timeout
    if name == "CONTEXT_TRIM_THRESHOLD":
        return _settings().agents.context_trim_threshold
    if name == "CONTEXT_TRIM_PROTECTED_TAIL":
        return _settings().agents.context_trim_protected_tail

    # Agent LLM model overrides
    if name == "RESEARCH_LLM_MODEL":
        return _settings().agents.research_llm_model
    if name == "SCORING_LLM_MODEL":
        return _settings().agents.scoring_llm_model
    if name == "NARRATIVE_LLM_MODEL":
        return _settings().agents.narrative_llm_model
    if name == "IDENTITY_LLM_MODEL":
        return _settings().agents.identity_llm_model
    if name == "ADVERSE_MEDIA_LLM_MODEL":
        return _settings().agents.adverse_media_llm_model
    if name == "DISCLOSURE_LLM_MODEL":
        return _settings().agents.disclosure_llm_model
    if name == "GAP_FILLER_LLM_MODEL":
        return _settings().agents.gap_filler_llm_model

    # BrightData attributes
    if name == "BRIGHTDATA_MCP_URL":
        return _settings().brightdata.mcp_url
    if name == "BRIGHTDATA_ENABLED":
        return _settings().brightdata.enabled
    if name == "BRIGHTDATA_DISABLED":
        return not _settings().brightdata.enabled
    if name == "BRIGHTDATA_MAX_CONNECT_FAILURES":
        return _settings().brightdata.max_connect_failures

    # Service URLs
    if name == "OPENSANCTIONS_BASE_URL":
        return _settings().services.opensanctions_base_url
    if name == "OPENSANCTIONS_MATCH_URL":
        return _settings().services.opensanctions_match_url

    # HTTP settings
    if name == "HTTPX_MAX_CONNECTIONS":
        return _settings().http.max_connections
    if name == "HTTPX_MAX_KEEPALIVE_CONNECTIONS":
        return _settings().http.max_keepalive_connections
    if name == "HTTPX_CONNECT_TIMEOUT":
        return _settings().http.connect_timeout
    if name == "HTTPX_READ_TIMEOUT":
        return _settings().http.read_timeout
    if name == "HTTPX_WRITE_TIMEOUT":
        return _settings().http.write_timeout
    if name == "HTTPX_POOL_TIMEOUT":
        return _settings().http.pool_timeout

    # Misc
    if name == "COMPANIES_HOUSE_API_KEY":
        return _settings().companies_house_api_key
    if name == "EVIDENCE_MAX_SECTIONS":
        return _settings().evidence_max_sections
    if name == "EVIDENCE_MAX_LINKS":
        return _settings().evidence_max_links
    if name == "EVIDENCE_MAX_SECTION_CHARS":
        return _settings().evidence_max_section_chars
    if name == "SUMMARIZE_SHORT_THRESHOLD":
        return _settings().summarize_short_threshold
    if name == "SCRAPE_TIMEOUT":
        return _settings().scrape_timeout
    if name == "SCRAPE_FALLBACK_MAX_CONTENT_LENGTH":
        return _settings().scrape_fallback_max_content_length

    # Legacy path aliases
    if name == "PKG_DIR":
        return Path(__file__).resolve().parent
    if name == "ROOT_DIR":
        return Path(__file__).resolve().parent.parent

    raise AttributeError(f"module 'srmf.config' has no attribute {name!r}")
