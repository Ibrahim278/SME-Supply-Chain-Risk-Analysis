"""DefaultLlmProvider -- LlmProvider implementation wrapping srmf.llm helpers.

Caches LLM instances by the full config tuple (model, api_key, base_url)
rather than just model name. This fixes the cache key collision issue
identified in Codex review (D-04) where two different API keys with the
same model name could share a cached instance.
"""
from __future__ import annotations

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from srmf.llm import create_embeddings, create_llm
from srmf.settings import LlmSettings


class DefaultLlmProvider:
    """LlmProvider implementation wrapping srmf.llm helpers with config-keyed cache.

    Does NOT inherit from LlmProvider Protocol -- uses structural subtyping only.
    """

    _settings: LlmSettings

    def __init__(self, settings: LlmSettings) -> None:
        self._settings = settings
        self._llm_cache: dict[tuple[str, str, str], ChatOpenAI] = {}
        self._summarize_llm: ChatOpenAI | None = None
        self._embeddings: OpenAIEmbeddings | None = None

    def get_llm(self, model: str | None = None) -> ChatOpenAI:
        """Return a cached ChatOpenAI instance keyed by (model, api_key, base_url).

        When model is None, uses settings.model as the default.
        """
        s = self._settings
        resolved_model = model or s.model
        cache_key = (resolved_model, s.openrouter_api_key, s.openrouter_base_url)
        if cache_key not in self._llm_cache:
            # Construct LlmSettings with the requested model, keeping
            # api_key, base_url, and reasoning_effort from self._settings
            model_settings = LlmSettings(
                openrouter_api_key=s.openrouter_api_key,
                openrouter_base_url=s.openrouter_base_url,
                model=resolved_model,
                reasoning_effort=s.reasoning_effort,
            )
            self._llm_cache[cache_key] = create_llm(model_settings)
        return self._llm_cache[cache_key]

    def get_summarize_llm(self) -> ChatOpenAI:
        """Return a cached ChatOpenAI for the summarize tool.

        Uses the summarize-specific model, API key, and base URL from settings.
        Falls back to the main settings when summarize-specific values are empty.
        """
        if self._summarize_llm is None:
            s = self._settings
            summarize_settings = LlmSettings(
                openrouter_api_key=s.summarize_api_key or s.openrouter_api_key,
                openrouter_base_url=s.summarize_base_url or s.openrouter_base_url,
                model=s.summarize_model or s.model,
                reasoning_effort=s.summarize_reasoning_effort,
            )
            self._summarize_llm = create_llm(summarize_settings)
        return self._summarize_llm

    def get_embeddings(self) -> OpenAIEmbeddings | None:
        """Return a cached OpenAIEmbeddings instance, or None if embedding_model is empty."""
        if not self._settings.embedding_model:
            return None
        if self._embeddings is None:
            self._embeddings = create_embeddings(self._settings)
        return self._embeddings
