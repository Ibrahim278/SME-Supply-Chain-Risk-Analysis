"""Tests for srmf.llm -- LLM factory helpers (no singletons)."""
from __future__ import annotations

import pytest
from langchain_openai import ChatOpenAI

from srmf.settings import LlmSettings
from srmf.llm import create_llm, create_embeddings


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def llm_settings() -> LlmSettings:
    """Test LLM settings with dummy key."""
    return LlmSettings(
        openrouter_api_key="test-key",
        openrouter_base_url="https://openrouter.ai/api/v1",
        model="test/model",
    )


# ---------------------------------------------------------------------------
# create_llm tests
# ---------------------------------------------------------------------------

class TestCreateLlm:
    def test_returns_chat_openai(self, llm_settings, show_output):
        llm = create_llm(llm_settings)

        if show_output:
            print(f"\n--- test_returns_chat_openai ---")
            print(f"llm type: {type(llm).__name__}")
            print(f"model_name: {llm.model_name}")

        assert isinstance(llm, ChatOpenAI)

    def test_uses_config_model(self, llm_settings, show_output):
        llm = create_llm(llm_settings)

        if show_output:
            print(f"\n--- test_uses_config_model ---")
            print(f"llm.model_name: {llm.model_name}")
            print(f"llm_settings.model: {llm_settings.model}")

        assert llm.model_name == llm_settings.model

    def test_each_call_returns_new_instance(self, llm_settings, show_output):
        """create_llm returns fresh instances (no caching)."""
        llm1 = create_llm(llm_settings)
        llm2 = create_llm(llm_settings)

        if show_output:
            print(f"\n--- test_each_call_returns_new_instance ---")
            print(f"llm1 id: {id(llm1)}")
            print(f"llm2 id: {id(llm2)}")
            print(f"different instances: {llm1 is not llm2}")

        assert llm1 is not llm2
