"""Tests for wrapper provider implementations and RuntimeServices.

Covers PROV-03: cache-by-config for LLM provider, null object pattern for BrightData,
isinstance checks against Protocol interfaces, RuntimeServices frozen dataclass,
and build_default_services factory.
"""
from __future__ import annotations

import dataclasses
from unittest.mock import MagicMock

import pytest
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from srmf.interfaces import BrightDataClient, EventSink, LlmProvider, NullEventSink
from srmf.providers import RuntimeServices
from srmf.settings import BrightDataSettings, LlmSettings, SrmfSettings
from srmf.tools.brightdata_mcp import BrightDataError


# ---------------------------------------------------------------------------
# DefaultLlmProvider tests
# ---------------------------------------------------------------------------


def test_llm_provider_isinstance(show_output):
    """DefaultLlmProvider satisfies LlmProvider protocol via structural subtyping."""
    from srmf.providers.llm import DefaultLlmProvider

    settings = LlmSettings(openrouter_api_key="test-key", model="test-model")
    provider = DefaultLlmProvider(settings)
    result = isinstance(provider, LlmProvider)
    if show_output:
        print(f"isinstance(DefaultLlmProvider, LlmProvider) = {result}")
    assert result is True


def test_llm_get_llm_returns_chatmodel(show_output):
    """get_llm() returns a ChatOpenAI instance."""
    from srmf.providers.llm import DefaultLlmProvider

    settings = LlmSettings(openrouter_api_key="test-key", model="test-model")
    provider = DefaultLlmProvider(settings)
    llm = provider.get_llm()
    if show_output:
        print(f"get_llm() type: {type(llm).__name__}, model: {llm.model_name}")
    assert isinstance(llm, ChatOpenAI)


def test_llm_get_llm_default_model(show_output):
    """get_llm(model=None) uses settings.model as default."""
    from srmf.providers.llm import DefaultLlmProvider

    settings = LlmSettings(openrouter_api_key="test-key", model="default-model")
    provider = DefaultLlmProvider(settings)
    llm = provider.get_llm()
    if show_output:
        print(f"Default model: {llm.model_name}")
    assert llm.model_name == "default-model"


def test_llm_cache_same_config(show_output):
    """Same (model, api_key, base_url) returns cached instance (same object id)."""
    from srmf.providers.llm import DefaultLlmProvider

    settings = LlmSettings(openrouter_api_key="key-1", model="model-a")
    provider = DefaultLlmProvider(settings)
    llm1 = provider.get_llm("model-a")
    llm2 = provider.get_llm("model-a")
    if show_output:
        print(f"llm1 id: {id(llm1)}, llm2 id: {id(llm2)}, same: {llm1 is llm2}")
    assert llm1 is llm2


def test_llm_cache_by_config(show_output):
    """Different api_key for same model returns different instance (D-04 fix)."""
    from srmf.providers.llm import DefaultLlmProvider

    s1 = LlmSettings(openrouter_api_key="key-1", model="model-a")
    s2 = LlmSettings(openrouter_api_key="key-2", model="model-a")
    p1 = DefaultLlmProvider(s1)
    p2 = DefaultLlmProvider(s2)
    llm1 = p1.get_llm("model-a")
    llm2 = p2.get_llm("model-a")
    if show_output:
        print(f"key-1 llm id: {id(llm1)}, key-2 llm id: {id(llm2)}, different: {llm1 is not llm2}")
    assert llm1 is not llm2
    # Verify cache still works within same provider
    llm1_again = p1.get_llm("model-a")
    assert llm1 is llm1_again


def test_llm_get_summarize_llm(show_output):
    """get_summarize_llm() returns ChatOpenAI configured with summarize settings."""
    from srmf.providers.llm import DefaultLlmProvider

    settings = LlmSettings(
        openrouter_api_key="test-key",
        model="main-model",
        summarize_model="summarize-model",
        summarize_api_key="sum-key",
        summarize_base_url="https://summarize.example.com",
    )
    provider = DefaultLlmProvider(settings)
    llm = provider.get_summarize_llm()
    if show_output:
        print(f"Summarize LLM type: {type(llm).__name__}, model: {llm.model_name}")
    assert isinstance(llm, ChatOpenAI)
    assert llm.model_name == "summarize-model"


def test_llm_get_embeddings(show_output):
    """get_embeddings() returns OpenAIEmbeddings when embedding_model is set."""
    from srmf.providers.llm import DefaultLlmProvider

    settings = LlmSettings(
        openrouter_api_key="test-key",
        embedding_model="test-embed-model",
        embedding_api_key="embed-key",
    )
    provider = DefaultLlmProvider(settings)
    emb = provider.get_embeddings()
    if show_output:
        print(f"Embeddings type: {type(emb).__name__}, model: {emb.model}")
    assert isinstance(emb, OpenAIEmbeddings)


def test_llm_get_embeddings_none_when_empty(show_output):
    """get_embeddings() returns None when embedding_model is empty."""
    from srmf.providers.llm import DefaultLlmProvider

    settings = LlmSettings(openrouter_api_key="test-key", embedding_model="")
    provider = DefaultLlmProvider(settings)
    result = provider.get_embeddings()
    if show_output:
        print(f"Embeddings with empty model: {result}")
    assert result is None


# ---------------------------------------------------------------------------
# DefaultBrightDataClient tests
# ---------------------------------------------------------------------------


def test_brightdata_client_isinstance(show_output):
    """DefaultBrightDataClient satisfies BrightDataClient protocol."""
    from srmf.providers.brightdata import DefaultBrightDataClient

    settings = BrightDataSettings(mcp_url="http://test:8080")
    client = DefaultBrightDataClient(settings)
    result = isinstance(client, BrightDataClient)
    if show_output:
        print(f"isinstance(DefaultBrightDataClient, BrightDataClient) = {result}")
    assert result is True


# ---------------------------------------------------------------------------
# NullBrightDataClient tests
# ---------------------------------------------------------------------------


def test_null_brightdata_isinstance(show_output):
    """NullBrightDataClient satisfies BrightDataClient protocol."""
    from srmf.providers.brightdata import NullBrightDataClient

    client = NullBrightDataClient()
    result = isinstance(client, BrightDataClient)
    if show_output:
        print(f"isinstance(NullBrightDataClient, BrightDataClient) = {result}")
    assert result is True


@pytest.mark.asyncio
async def test_null_brightdata_scrape_raises(show_output):
    """NullBrightDataClient.scrape() raises BrightDataError."""
    from srmf.providers.brightdata import NullBrightDataClient

    client = NullBrightDataClient()
    with pytest.raises(BrightDataError, match="not configured"):
        await client.scrape("http://example.com")
    if show_output:
        print("NullBrightDataClient.scrape() raised BrightDataError as expected")


@pytest.mark.asyncio
async def test_null_brightdata_search_raises(show_output):
    """NullBrightDataClient.search() raises BrightDataError."""
    from srmf.providers.brightdata import NullBrightDataClient

    client = NullBrightDataClient()
    with pytest.raises(BrightDataError, match="not configured"):
        await client.search("test query")
    if show_output:
        print("NullBrightDataClient.search() raised BrightDataError as expected")


@pytest.mark.asyncio
async def test_null_brightdata_scrape_batch_raises(show_output):
    """NullBrightDataClient.scrape_batch() raises BrightDataError."""
    from srmf.providers.brightdata import NullBrightDataClient

    client = NullBrightDataClient()
    with pytest.raises(BrightDataError, match="not configured"):
        await client.scrape_batch(["http://example.com"])
    if show_output:
        print("NullBrightDataClient.scrape_batch() raised BrightDataError as expected")


@pytest.mark.asyncio
async def test_null_brightdata_search_batch_raises(show_output):
    """NullBrightDataClient.search_batch() raises BrightDataError."""
    from srmf.providers.brightdata import NullBrightDataClient

    client = NullBrightDataClient()
    with pytest.raises(BrightDataError, match="not configured"):
        await client.search_batch([{"query": "test"}])
    if show_output:
        print("NullBrightDataClient.search_batch() raised BrightDataError as expected")


# ---------------------------------------------------------------------------
# RuntimeServices tests
# ---------------------------------------------------------------------------


def test_runtime_services_frozen(show_output):
    """RuntimeServices is frozen -- assigning a field raises FrozenInstanceError."""
    import httpx
    from srmf.providers.brightdata import NullBrightDataClient
    from srmf.providers.llm import DefaultLlmProvider

    settings = SrmfSettings(llm=LlmSettings(openrouter_api_key="test-key"))
    services = RuntimeServices(
        config_provider=MagicMock(),
        prompt_provider=MagicMock(),
        reference_data_provider=MagicMock(),
        assessment_store=MagicMock(),
        llm_provider=DefaultLlmProvider(settings.llm),
        brightdata_client=NullBrightDataClient(),
        event_sink=NullEventSink(),
        http_client=httpx.AsyncClient(),
        settings=settings,
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        services.settings = settings  # type: ignore[misc]
    if show_output:
        print("RuntimeServices correctly raises FrozenInstanceError on assignment")


def test_runtime_services_field_count(show_output):
    """RuntimeServices has exactly 9 fields."""
    fields = [f.name for f in dataclasses.fields(RuntimeServices)]
    if show_output:
        print(f"RuntimeServices fields ({len(fields)}): {fields}")
    assert len(fields) == 9


def test_runtime_services_direct_construction(show_output):
    """RuntimeServices can be constructed directly with all providers."""
    import httpx
    from srmf.providers.brightdata import NullBrightDataClient
    from srmf.providers.llm import DefaultLlmProvider

    settings = SrmfSettings(llm=LlmSettings(openrouter_api_key="test-key"))
    services = RuntimeServices(
        config_provider=MagicMock(),
        prompt_provider=MagicMock(),
        reference_data_provider=MagicMock(),
        assessment_store=MagicMock(),
        llm_provider=DefaultLlmProvider(settings.llm),
        brightdata_client=NullBrightDataClient(),
        event_sink=NullEventSink(),
        http_client=httpx.AsyncClient(),
        settings=settings,
    )
    assert services.config_provider is not None
    assert services.prompt_provider is not None
    assert services.reference_data_provider is not None
    assert services.assessment_store is not None
    assert isinstance(services.llm_provider, LlmProvider)
    assert isinstance(services.brightdata_client, BrightDataClient)
    assert isinstance(services.event_sink, EventSink)
    assert isinstance(services.http_client, httpx.AsyncClient)
    assert services.settings is settings
    if show_output:
        print(f"RuntimeServices constructed: all {len(dataclasses.fields(RuntimeServices))} fields populated")


def test_build_default_services_disabled_brightdata(show_output):
    """build_default_services with empty mcp_url creates NullBrightDataClient."""
    from srmf.providers import build_default_services
    from srmf.providers.brightdata import NullBrightDataClient

    settings = SrmfSettings(
        llm=LlmSettings(openrouter_api_key="test-key"),
        brightdata=BrightDataSettings(mcp_url=""),
    )
    services = build_default_services(settings)

    assert isinstance(services, RuntimeServices)
    assert isinstance(services.brightdata_client, NullBrightDataClient)
    assert isinstance(services.llm_provider, LlmProvider)
    assert isinstance(services.event_sink, EventSink)
    assert services.settings is settings
    if show_output:
        print(f"build_default_services: NullBrightDataClient={type(services.brightdata_client).__name__}")
        print(f"  llm_provider: {type(services.llm_provider).__name__}")
        print(f"  event_sink: {type(services.event_sink).__name__}")


def test_build_default_services_enabled_brightdata(show_output):
    """build_default_services with mcp_url set creates DefaultBrightDataClient."""
    from srmf.providers import build_default_services
    from srmf.providers.brightdata import DefaultBrightDataClient

    settings = SrmfSettings(
        llm=LlmSettings(openrouter_api_key="test-key"),
        brightdata=BrightDataSettings(mcp_url="http://brightdata:8080"),
    )
    services = build_default_services(settings)

    assert isinstance(services, RuntimeServices)
    assert isinstance(services.brightdata_client, DefaultBrightDataClient)
    if show_output:
        print(f"build_default_services: brightdata_client={type(services.brightdata_client).__name__}")
