"""Centralized settings for SRMF -- all env-derived config in one place.

SrmfSettings is a tree of frozen dataclasses. Construction paths:
  - SrmfSettings.from_env()  -- reads os.environ + .env file (CLI bootstrap)
  - SrmfSettings(llm=LlmSettings(...), ...)  -- explicit (tests, platform DI)

No module-level side effects. Importing this module reads nothing.
"""
from __future__ import annotations

import importlib.resources
import os
from dataclasses import dataclass, field
from pathlib import Path

from srmf.errors import ConfigurationError


def _default_config_dir() -> Path:
    """Resolve srmf/conf/ via importlib.resources (works editable + installed)."""
    return Path(str(importlib.resources.files("srmf.conf")))


def _default_data_dir() -> Path:
    """Fall back to project-relative data/ when SRMF_DATA_DIR is not set."""
    return Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class LlmSettings:
    """LLM provider configuration."""

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    model: str = "minimax/minimax-m2.7"
    reasoning_effort: str = "none"
    fallback_model: str = ""
    summarize_model: str = ""
    summarize_base_url: str = ""
    summarize_api_key: str = ""
    summarize_reasoning_effort: str = "none"
    request_timeout: float = 300.0
    temperature: float = 0.2
    top_p: float | None = 0.8
    top_k: int | None = None
    embedding_model: str = "qwen/qwen3-embedding-8b"
    embedding_base_url: str = ""
    embedding_api_key: str = ""


@dataclass(frozen=True)
class HttpSettings:
    """HTTP client pool configuration."""

    max_connections: int = 10
    max_keepalive_connections: int = 5
    connect_timeout: float = 5.0
    read_timeout: float = 15.0
    write_timeout: float = 5.0
    pool_timeout: float = 10.0


@dataclass(frozen=True)
class AgentSettings:
    """Per-agent recursion limits, model overrides, and external call budgets."""

    graph_max_iterations: int = 2
    research_max_steps: int = 40
    scoring_max_steps: int = 20
    narrative_max_steps: int = 15
    identity_max_steps: int = 80
    adverse_media_max_steps: int = 60
    disclosure_max_steps: int = 50
    gap_filler_max_steps: int = 30
    research_llm_model: str = ""
    scoring_llm_model: str = ""
    narrative_llm_model: str = ""
    identity_llm_model: str = ""
    adverse_media_llm_model: str = ""
    disclosure_llm_model: str = ""
    gap_filler_llm_model: str = ""
    identity_external_budget: int = 12
    adverse_media_external_budget: int = 10
    disclosure_external_budget: int = 8
    gap_filler_external_budget: int = 5
    pre_compute_timeout: float = 30.0
    context_trim_threshold: int = 0  # 0 = disabled; set 20000-30000 for cost-aware trimming
    context_trim_protected_tail: int = 6  # recent messages protected from trimming


@dataclass(frozen=True)
class BrightDataSettings:
    """BrightData MCP connection settings."""

    mcp_url: str = ""
    max_connect_failures: int = 3
    search_timeout: float = 30.0
    search_batch_timeout: float = 60.0
    scrape_timeout: float = 180.0
    scrape_batch_timeout: float = 180.0

    @property
    def enabled(self) -> bool:
        """True when a BrightData MCP URL is configured."""
        return bool(self.mcp_url)


@dataclass(frozen=True)
class PathSettings:
    """File system paths for config and data directories."""

    config_dir: Path = field(default_factory=_default_config_dir)
    data_dir: Path = field(default_factory=_default_data_dir)


@dataclass(frozen=True)
class ServiceUrls:
    """Deployment-specific service base URLs."""

    opensanctions_base_url: str = "http://192.168.144.47:8002"

    @property
    def opensanctions_match_url(self) -> str:
        """Derived match endpoint URL."""
        return f"{self.opensanctions_base_url}/match/default"


@dataclass(frozen=True)
class SrmfSettings:
    """Root settings tree -- all SRMF configuration in one frozen snapshot."""

    llm: LlmSettings = field(default_factory=LlmSettings)
    http: HttpSettings = field(default_factory=HttpSettings)
    agents: AgentSettings = field(default_factory=AgentSettings)
    brightdata: BrightDataSettings = field(default_factory=BrightDataSettings)
    paths: PathSettings = field(default_factory=PathSettings)
    services: ServiceUrls = field(default_factory=ServiceUrls)
    companies_house_api_key: str = ""
    evidence_max_sections: int = 10
    evidence_max_links: int = 15
    evidence_max_section_chars: int = 5000
    summarize_short_threshold: int = 10000
    scrape_timeout: float = 180.0
    scrape_fallback_max_content_length: int = 50000

    @classmethod
    def from_env(cls) -> SrmfSettings:
        """Read all settings from os.environ (+ .env file) and return a frozen tree.

        This is the ONLY code path that reads environment variables.
        Raises ConfigurationError if OPENROUTER_API_KEY is missing.
        """
        from dotenv import load_dotenv

        load_dotenv()

        env = os.environ.get

        # --- LLM ---
        api_key = env("OPENROUTER_API_KEY", "")
        if not api_key:
            raise ConfigurationError(
                "OPENROUTER_API_KEY is required but not set"
            )

        base_url = env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
        model = env("LLM_MODEL", "minimax/minimax-m2.7")

        _top_p = env("LLM_TOP_P", "")
        _top_k = env("LLM_TOP_K", "")

        llm = LlmSettings(
            openrouter_api_key=api_key,
            openrouter_base_url=base_url,
            model=model,
            reasoning_effort=env("LLM_REASONING_EFFORT", "none"),
            request_timeout=float(env("LLM_REQUEST_TIMEOUT", "300.0")),
            temperature=float(env("LLM_TEMPERATURE", "0.2")),
            top_p=float(_top_p) if _top_p else 0.8,
            top_k=int(_top_k) if _top_k else None,
            fallback_model=env("LLM_FALLBACK_MODEL", ""),
            summarize_model=env("SUMMARIZE_MODEL", "") or model,
            summarize_base_url=env("SUMMARIZE_BASE_URL", "") or base_url,
            summarize_api_key=env("SUMMARIZE_API_KEY", "") or api_key,
            summarize_reasoning_effort=env("SUMMARIZE_REASONING_EFFORT", "none"),
            embedding_model=env("EMBEDDING_MODEL", "qwen/qwen3-embedding-8b"),
            embedding_base_url=env("EMBEDDING_BASE_URL", "") or base_url,
            embedding_api_key=env("EMBEDDING_API_KEY", "") or api_key,
        )

        # --- HTTP ---
        http = HttpSettings(
            max_connections=int(env("HTTPX_MAX_CONNECTIONS", "10")),
            max_keepalive_connections=int(env("HTTPX_MAX_KEEPALIVE_CONNECTIONS", "5")),
            connect_timeout=float(env("HTTPX_CONNECT_TIMEOUT", "5.0")),
            read_timeout=float(env("HTTPX_READ_TIMEOUT", "15.0")),
            write_timeout=float(env("HTTPX_WRITE_TIMEOUT", "5.0")),
            pool_timeout=float(env("HTTPX_POOL_TIMEOUT", "10.0")),
        )

        # --- Agents ---
        agents = AgentSettings(
            graph_max_iterations=int(env("GRAPH_MAX_ITERATIONS", "2")),
            research_max_steps=int(env("RESEARCH_MAX_STEPS", "40")),
            scoring_max_steps=int(env("SCORING_MAX_STEPS", "20")),
            narrative_max_steps=int(env("NARRATIVE_MAX_STEPS", "15")),
            identity_max_steps=int(env("IDENTITY_MAX_STEPS", "80")),
            adverse_media_max_steps=int(env("ADVERSE_MEDIA_MAX_STEPS", "60")),
            disclosure_max_steps=int(env("DISCLOSURE_MAX_STEPS", "50")),
            gap_filler_max_steps=int(env("GAP_FILLER_MAX_STEPS", "30")),
            research_llm_model=env("RESEARCH_LLM_MODEL", "") or model,
            scoring_llm_model=env("SCORING_LLM_MODEL", "") or model,
            narrative_llm_model=env("NARRATIVE_LLM_MODEL", "") or model,
            identity_llm_model=env("IDENTITY_LLM_MODEL", "") or model,
            adverse_media_llm_model=env("ADVERSE_MEDIA_LLM_MODEL", "") or model,
            disclosure_llm_model=env("DISCLOSURE_LLM_MODEL", "") or model,
            gap_filler_llm_model=env("GAP_FILLER_LLM_MODEL", "") or model,
            identity_external_budget=int(env("IDENTITY_EXTERNAL_BUDGET", "12")),
            adverse_media_external_budget=int(env("ADVERSE_MEDIA_EXTERNAL_BUDGET", "10")),
            disclosure_external_budget=int(env("DISCLOSURE_EXTERNAL_BUDGET", "8")),
            gap_filler_external_budget=int(env("GAP_FILLER_EXTERNAL_BUDGET", "5")),
            pre_compute_timeout=float(env("PRE_COMPUTE_TIMEOUT", "30.0")),
            context_trim_threshold=int(env("CONTEXT_TRIM_THRESHOLD", "0")),
            context_trim_protected_tail=int(env("CONTEXT_TRIM_PROTECTED_TAIL", "6")),
        )

        # --- Scrape timeout (shared by BrightData + PDF fallback) ---
        scrape_timeout = float(env("SCRAPE_TIMEOUT", "180.0"))

        # --- BrightData ---
        brightdata = BrightDataSettings(
            mcp_url=env("BRIGHTDATA_MCP_URL", ""),
            max_connect_failures=int(env("BRIGHTDATA_MAX_CONNECT_FAILURES", "3")),
            search_timeout=float(env("BRIGHTDATA_SEARCH_TIMEOUT", "30.0")),
            search_batch_timeout=float(env("BRIGHTDATA_SEARCH_BATCH_TIMEOUT", "60.0")),
            scrape_timeout=scrape_timeout,
            scrape_batch_timeout=float(env("BRIGHTDATA_SCRAPE_BATCH_TIMEOUT", "180.0")),
        )

        # --- Paths ---
        data_dir_str = env("SRMF_DATA_DIR", "")
        paths = PathSettings(
            config_dir=_default_config_dir(),
            data_dir=Path(data_dir_str) if data_dir_str else _default_data_dir(),
        )

        # --- Service URLs ---
        services = ServiceUrls(
            opensanctions_base_url=env(
                "OPENSANCTIONS_BASE_URL", "http://192.168.144.47:8002"
            ),
        )

        return cls(
            llm=llm,
            http=http,
            agents=agents,
            brightdata=brightdata,
            paths=paths,
            services=services,
            companies_house_api_key=env("COMPANIES_HOUSE_API_KEY", ""),
            evidence_max_sections=int(env("EVIDENCE_MAX_SECTIONS", "10")),
            evidence_max_links=int(env("EVIDENCE_MAX_LINKS", "15")),
            evidence_max_section_chars=int(env("EVIDENCE_MAX_SECTION_CHARS", "5000")),
            summarize_short_threshold=int(env("SUMMARIZE_SHORT_THRESHOLD", "10000")),
            scrape_timeout=scrape_timeout,
            scrape_fallback_max_content_length=int(
                env("SCRAPE_FALLBACK_MAX_CONTENT_LENGTH", "50000")
            ),
        )
