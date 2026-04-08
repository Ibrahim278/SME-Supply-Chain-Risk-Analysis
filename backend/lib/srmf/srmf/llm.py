"""LLM helpers for OpenRouter via ChatOpenAI.

Pure functions only -- no module-level mutable singletons.

Provides:
    create_llm()             -- create a new ChatOpenAI instance with settings
    create_embeddings()      -- create a new OpenAIEmbeddings instance
    cosine_similarity_top_k  -- top-k cosine similarity search
"""
from __future__ import annotations

import numpy as np
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from srmf.settings import LlmSettings


def _model_kwargs(settings: LlmSettings) -> dict:
    """Build model_kwargs for pass-through parameters.

    Sends reasoning_effort as a top-level Chat Completions parameter
    (not the nested reasoning= kwarg which triggers the Responses API).
    """
    kwargs: dict = {"parallel_tool_calls": False}
    if settings.reasoning_effort:
        kwargs["reasoning_effort"] = settings.reasoning_effort
    return kwargs


def _sampling_kwargs(settings: LlmSettings) -> dict:
    """Build kwargs for sampling parameters (temperature, top_p, top_k).

    Unset values are omitted entirely so the provider uses its default.
    """
    kwargs: dict = {}
    if settings.temperature is not None:
        kwargs["temperature"] = settings.temperature
    if settings.top_p is not None:
        kwargs["top_p"] = settings.top_p
    if settings.top_k is not None:
        kwargs["extra_body"] = {"top_k": settings.top_k}
    return kwargs


def create_llm(llm_settings: LlmSettings) -> ChatOpenAI:
    """Create a ChatOpenAI instance configured for OpenRouter."""
    return ChatOpenAI(
        model=llm_settings.model,
        openai_api_key=llm_settings.openrouter_api_key,
        openai_api_base=llm_settings.openrouter_base_url,
        timeout=llm_settings.request_timeout,
        model_kwargs=_model_kwargs(llm_settings),
        **_sampling_kwargs(llm_settings),
    )


def create_embeddings(llm_settings: LlmSettings) -> OpenAIEmbeddings:
    """Create an OpenAIEmbeddings instance configured for OpenRouter."""
    return OpenAIEmbeddings(
        model=llm_settings.embedding_model,
        openai_api_base=llm_settings.embedding_base_url or llm_settings.openrouter_base_url,
        openai_api_key=llm_settings.embedding_api_key or llm_settings.openrouter_api_key,
        tiktoken_enabled=False,
        check_embedding_ctx_length=False,
    )


# ---------------------------------------------------------------------------
# Similarity helpers
# ---------------------------------------------------------------------------


def cosine_similarity_top_k(
    query_embedding: np.ndarray,
    chunk_embeddings: np.ndarray,
    k: int,
) -> list[int]:
    """Return indices of top-k most similar chunks by cosine similarity."""
    norms = np.linalg.norm(chunk_embeddings, axis=1) * np.linalg.norm(query_embedding)
    norms = np.where(norms == 0, 1e-10, norms)
    sims = chunk_embeddings @ query_embedding / norms
    return np.argsort(sims)[-k:][::-1].tolist()
