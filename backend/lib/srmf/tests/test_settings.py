"""Tests for SrmfSettings frozen dataclass tree and from_env() bootstrap."""
from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest


def test_direct_construction(show_output):
    """SrmfSettings can be constructed with all explicit field values."""
    from srmf.settings import (
        AgentSettings,
        BrightDataSettings,
        HttpSettings,
        LlmSettings,
        PathSettings,
        ServiceUrls,
        SrmfSettings,
    )

    settings = SrmfSettings(
        llm=LlmSettings(openrouter_api_key="test-key-123"),
        http=HttpSettings(),
        agents=AgentSettings(),
        brightdata=BrightDataSettings(),
        paths=PathSettings(),
        services=ServiceUrls(),
    )

    assert settings.llm.openrouter_api_key == "test-key-123"
    assert settings.llm.model == "minimax/minimax-m2.7"
    assert settings.http.max_connections == 10
    assert settings.agents.research_max_steps == 40
    assert settings.brightdata.mcp_url == ""
    assert isinstance(settings.paths.config_dir, Path)
    assert settings.services.opensanctions_base_url == "http://192.168.144.47:8002"

    if show_output:
        print(f"llm.model: {settings.llm.model}")
        print(f"http.max_connections: {settings.http.max_connections}")
        print(f"agents.research_max_steps: {settings.agents.research_max_steps}")
        print(f"paths.config_dir: {settings.paths.config_dir}")
        print(f"services.opensanctions_base_url: {settings.services.opensanctions_base_url}")


def test_frozen_instances(show_output):
    """All nested dataclasses are frozen — assignment raises."""
    from srmf.settings import LlmSettings, SrmfSettings

    settings = SrmfSettings(
        llm=LlmSettings(openrouter_api_key="test-key"),
    )

    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.llm = LlmSettings(openrouter_api_key="changed")  # type: ignore[misc]

    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.evidence_max_sections = 999  # type: ignore[misc]

    if show_output:
        print("Frozen check passed: assignment raises FrozenInstanceError")


def test_from_env_success(monkeypatch, show_output):
    """from_env() with OPENROUTER_API_KEY set returns valid settings."""
    from srmf.settings import SrmfSettings

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-from-env")
    monkeypatch.setenv("LLM_MODEL", "test/model-v1")

    settings = SrmfSettings.from_env()

    assert settings.llm.openrouter_api_key == "sk-test-from-env"
    assert settings.llm.model == "test/model-v1"

    if show_output:
        print(f"from_env() llm.openrouter_api_key: {settings.llm.openrouter_api_key}")
        print(f"from_env() llm.model: {settings.llm.model}")


def test_missing_api_key(monkeypatch):
    """from_env() without OPENROUTER_API_KEY raises ConfigurationError."""
    from unittest.mock import patch

    from srmf.errors import ConfigurationError
    from srmf.settings import SrmfSettings

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    # Patch load_dotenv so it doesn't re-read .env and restore the key
    with patch("dotenv.load_dotenv"):
        with pytest.raises(ConfigurationError, match="OPENROUTER_API_KEY"):
            SrmfSettings.from_env()


def test_derived_defaults(monkeypatch, show_output):
    """Derived defaults work — summarize_model defaults to llm.model."""
    from unittest.mock import patch

    from srmf.settings import SrmfSettings

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_MODEL", "custom/model-x")
    # Do NOT set SUMMARIZE_MODEL — it should derive from LLM_MODEL
    monkeypatch.delenv("SUMMARIZE_MODEL", raising=False)
    monkeypatch.delenv("SUMMARIZE_BASE_URL", raising=False)
    monkeypatch.delenv("SUMMARIZE_API_KEY", raising=False)

    # Prevent load_dotenv from re-reading .env and restoring deleted vars
    with patch("dotenv.load_dotenv"):
        settings = SrmfSettings.from_env()

    assert settings.llm.summarize_model == "custom/model-x"
    assert settings.llm.summarize_base_url == settings.llm.openrouter_base_url
    assert settings.llm.summarize_api_key == "sk-test"

    if show_output:
        print(f"llm.model: {settings.llm.model}")
        print(f"llm.summarize_model (derived): {settings.llm.summarize_model}")
        print(f"llm.summarize_base_url (derived): {settings.llm.summarize_base_url}")
        print(f"llm.summarize_api_key (derived): {settings.llm.summarize_api_key}")


def test_embedding_derived_defaults(monkeypatch, show_output):
    """Embedding base_url and api_key derive from OpenRouter defaults."""
    from unittest.mock import patch

    from srmf.settings import SrmfSettings

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-embed-test")
    monkeypatch.delenv("EMBEDDING_BASE_URL", raising=False)
    monkeypatch.delenv("EMBEDDING_API_KEY", raising=False)

    # Prevent load_dotenv from re-reading .env and restoring deleted vars
    with patch("dotenv.load_dotenv"):
        settings = SrmfSettings.from_env()

    assert settings.llm.embedding_base_url == settings.llm.openrouter_base_url
    assert settings.llm.embedding_api_key == "sk-embed-test"

    if show_output:
        print(f"llm.embedding_base_url (derived): {settings.llm.embedding_base_url}")
        print(f"llm.embedding_api_key (derived): {settings.llm.embedding_api_key}")


def test_config_dir_resolves(show_output):
    """paths.config_dir points to a real directory containing risk_framework.json."""
    from srmf.settings import PathSettings

    paths = PathSettings()
    assert paths.config_dir.is_dir(), f"config_dir is not a directory: {paths.config_dir}"
    assert (paths.config_dir / "risk_framework.json").exists()
    assert (paths.config_dir / "source_catalog.json").exists()

    if show_output:
        print(f"config_dir: {paths.config_dir}")
        print(f"config_dir contents: {sorted(f.name for f in paths.config_dir.iterdir())}")


def test_brightdata_enabled_property(show_output):
    """BrightDataSettings.enabled returns True when mcp_url is non-empty."""
    from srmf.settings import BrightDataSettings

    enabled = BrightDataSettings(mcp_url="http://localhost:1234")
    assert enabled.enabled is True

    disabled = BrightDataSettings(mcp_url="")
    assert disabled.enabled is False

    if show_output:
        print(f"mcp_url='http://localhost:1234' -> enabled={enabled.enabled}")
        print(f"mcp_url='' -> enabled={disabled.enabled}")


def test_opensanctions_match_url_property(show_output):
    """ServiceUrls.opensanctions_match_url derives from base_url."""
    from srmf.settings import ServiceUrls

    urls = ServiceUrls(opensanctions_base_url="http://custom:9999")
    assert urls.opensanctions_match_url == "http://custom:9999/match/default"

    default_urls = ServiceUrls()
    assert default_urls.opensanctions_match_url == "http://192.168.144.47:8002/match/default"

    if show_output:
        print(f"custom base -> match_url: {urls.opensanctions_match_url}")
        print(f"default base -> match_url: {default_urls.opensanctions_match_url}")


def test_default_construction_no_env(show_output):
    """SrmfSettings() with defaults works without any env vars."""
    from srmf.settings import SrmfSettings

    # Direct construction with only required field
    settings = SrmfSettings()
    assert settings.llm.openrouter_api_key == ""
    assert settings.evidence_max_sections == 10
    assert settings.evidence_max_links == 15
    assert settings.evidence_max_section_chars == 5000
    assert settings.summarize_short_threshold == 10000
    assert settings.scrape_timeout == 180.0
    assert settings.scrape_fallback_max_content_length == 50000

    if show_output:
        print(f"evidence_max_sections: {settings.evidence_max_sections}")
        print(f"scrape_timeout: {settings.scrape_timeout}")


def test_agent_settings_per_agent_fields(show_output):
    """AgentSettings has per-agent max_steps, llm_model, and external_budget."""
    from srmf.settings import AgentSettings

    agents = AgentSettings()

    assert agents.identity_max_steps == 80
    assert agents.adverse_media_max_steps == 60
    assert agents.disclosure_max_steps == 50
    assert agents.gap_filler_max_steps == 30
    assert agents.scoring_max_steps == 20
    assert agents.narrative_max_steps == 15
    assert agents.research_max_steps == 40

    assert agents.identity_external_budget == 12
    assert agents.adverse_media_external_budget == 10
    assert agents.disclosure_external_budget == 8
    assert agents.gap_filler_external_budget == 5

    assert agents.pre_compute_timeout == 30.0

    if show_output:
        print(f"identity_max_steps: {agents.identity_max_steps}")
        print(f"identity_external_budget: {agents.identity_external_budget}")
        print(f"pre_compute_timeout: {agents.pre_compute_timeout}")


def test_from_env_agent_overrides(monkeypatch, show_output):
    """Per-agent env var overrides are read by from_env()."""
    from srmf.settings import SrmfSettings

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setenv("IDENTITY_MAX_STEPS", "100")
    monkeypatch.setenv("IDENTITY_EXTERNAL_BUDGET", "20")
    monkeypatch.setenv("IDENTITY_LLM_MODEL", "custom/identity-model")

    settings = SrmfSettings.from_env()

    assert settings.agents.identity_max_steps == 100
    assert settings.agents.identity_external_budget == 20
    assert settings.agents.identity_llm_model == "custom/identity-model"

    if show_output:
        print(f"identity_max_steps: {settings.agents.identity_max_steps}")
        print(f"identity_external_budget: {settings.agents.identity_external_budget}")
        print(f"identity_llm_model: {settings.agents.identity_llm_model}")
