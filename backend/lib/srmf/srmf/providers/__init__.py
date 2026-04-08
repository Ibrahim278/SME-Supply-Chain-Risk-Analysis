"""SRMF provider implementations -- default DI bindings for all Protocol interfaces.

Exports:
    FileConfigProvider       -- risk framework, source catalog, entity resolution config
    FilePromptProvider       -- agent prompt templates
    FileReferenceDataProvider -- all 11 reference data sources
    FileAssessmentStore      -- per-run assessment state persistence
    DefaultLlmProvider       -- LlmProvider with config-keyed caching
    DefaultBrightDataClient  -- BrightDataClient wrapping MCP with instance state
    NullBrightDataClient     -- BrightDataClient that raises on all calls
    NullEventSink            -- silent event sink (from srmf.interfaces)
    RuntimeServices          -- frozen DI container for all providers
    build_default_services   -- factory constructing RuntimeServices from SrmfSettings
"""
from __future__ import annotations

from dataclasses import dataclass

import httpx

from srmf.http import create_http_client
from srmf.interfaces import (
    AssessmentStore,
    BrightDataClient,
    ConfigProvider,
    EventSink,
    LlmProvider,
    NullEventSink,
    PromptProvider,
    ReferenceDataProvider,
)
from srmf.providers.brightdata import DefaultBrightDataClient, NullBrightDataClient
from srmf.providers.config import FileConfigProvider
from srmf.providers.llm import DefaultLlmProvider
from srmf.providers.prompts import FilePromptProvider
from srmf.providers.reference_data import FileReferenceDataProvider
from srmf.providers.store import FileAssessmentStore
from srmf.settings import SrmfSettings


@dataclass(frozen=True)
class RuntimeServices:
    """Frozen DI container holding all provider instances for a pipeline run.

    Constructed by build_default_services() for CLI, or directly by
    platform consumers with their own provider implementations.
    """

    config_provider: ConfigProvider
    prompt_provider: PromptProvider
    reference_data_provider: ReferenceDataProvider
    assessment_store: AssessmentStore
    llm_provider: LlmProvider
    brightdata_client: BrightDataClient
    event_sink: EventSink
    http_client: httpx.AsyncClient
    settings: SrmfSettings


def build_default_services(settings: SrmfSettings) -> RuntimeServices:
    """Construct all default providers from SrmfSettings.

    This is the CLI bootstrap path. Platform consumers construct
    RuntimeServices directly with their own provider implementations.
    """
    # HTTP client -- delegates to srmf.http.create_http_client
    http_client = create_http_client(settings.http)

    # BrightData client -- enabled vs null
    brightdata_client: BrightDataClient
    if settings.brightdata.enabled:
        brightdata_client = DefaultBrightDataClient(settings.brightdata)
    else:
        brightdata_client = NullBrightDataClient()

    return RuntimeServices(
        config_provider=FileConfigProvider(settings.paths.config_dir),
        prompt_provider=FilePromptProvider(settings.paths.config_dir),
        reference_data_provider=FileReferenceDataProvider(settings.paths.data_dir),
        assessment_store=FileAssessmentStore(settings.paths.data_dir),
        llm_provider=DefaultLlmProvider(settings.llm),
        brightdata_client=brightdata_client,
        event_sink=NullEventSink(),
        http_client=http_client,
        settings=settings,
    )


__all__ = [
    "FileConfigProvider",
    "FilePromptProvider",
    "FileReferenceDataProvider",
    "FileAssessmentStore",
    "DefaultLlmProvider",
    "DefaultBrightDataClient",
    "NullBrightDataClient",
    "NullEventSink",
    "RuntimeServices",
    "build_default_services",
]
