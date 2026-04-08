"""Build SrmfSettings and pipeline dependencies from app Settings."""
from __future__ import annotations

from pathlib import Path

from app.config import Settings

from srmf.settings import (
    SrmfSettings,
    LlmSettings,
    HttpSettings,
    AgentSettings,
    BrightDataSettings,
    PathSettings,
    ServiceUrls,
)


# srmf subtree's config and data directories
# __file__ = .../backend/app/services/srmf_adapter.py → 3 parents up = backend/
_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
_SRMF_ROOT = _BACKEND_ROOT / "lib" / "srmf"
_CONFIG_DIR = _SRMF_ROOT / "srmf" / "conf"
_DATA_DIR = _SRMF_ROOT / "data"


def build_srmf_settings(app: Settings) -> SrmfSettings:
    """Construct a frozen SrmfSettings tree from the app's Settings."""
    return SrmfSettings(
        llm=LlmSettings(
            openrouter_api_key=app.openrouter_api_key,
            openrouter_base_url=app.openrouter_base_url,
            model=app.llm_model,
            reasoning_effort=app.llm_reasoning_effort,
            fallback_model=app.llm_fallback_model,
            summarize_model=app.summarize_model,
            summarize_base_url=app.summarize_base_url,
            summarize_api_key=app.summarize_api_key,
            summarize_reasoning_effort=app.summarize_reasoning_effort,
            embedding_model=app.embedding_model,
            embedding_base_url=app.embedding_base_url,
            embedding_api_key=app.embedding_api_key,
        ),
        http=HttpSettings(),
        agents=AgentSettings(
            graph_max_iterations=app.graph_max_iterations,
            research_max_steps=app.research_max_steps,
            scoring_max_steps=app.scoring_max_steps,
            narrative_max_steps=app.narrative_max_steps,
            identity_max_steps=app.identity_max_steps,
            adverse_media_max_steps=app.adverse_media_max_steps,
            disclosure_max_steps=app.disclosure_max_steps,
            gap_filler_max_steps=app.gap_filler_max_steps,
            research_llm_model=app.research_llm_model,
            scoring_llm_model=app.scoring_llm_model,
            narrative_llm_model=app.narrative_llm_model,
            identity_llm_model=app.identity_llm_model,
            adverse_media_llm_model=app.adverse_media_llm_model,
            disclosure_llm_model=app.disclosure_llm_model,
            gap_filler_llm_model=app.gap_filler_llm_model,
            identity_external_budget=app.identity_external_budget,
            adverse_media_external_budget=app.adverse_media_external_budget,
            disclosure_external_budget=app.disclosure_external_budget,
            gap_filler_external_budget=app.gap_filler_external_budget,
            pre_compute_timeout=app.pre_compute_timeout,
        ),
        brightdata=BrightDataSettings(
            mcp_url=app.brightdata_mcp_url,
            max_connect_failures=app.brightdata_max_connect_failures,
        ),
        paths=PathSettings(
            config_dir=_CONFIG_DIR,
            data_dir=_DATA_DIR,
        ),
        services=ServiceUrls(
            opensanctions_base_url=app.opensanctions_base_url,
        ),
        companies_house_api_key=app.companies_house_api_key,
        evidence_max_sections=app.evidence_max_sections,
        evidence_max_links=app.evidence_max_links,
        evidence_max_section_chars=app.evidence_max_section_chars,
        summarize_short_threshold=app.summarize_short_threshold,
        scrape_timeout=app.scrape_timeout,
        scrape_fallback_max_content_length=app.scrape_fallback_max_content_length,
    )
