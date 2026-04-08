"""Typed Protocol interfaces for all SRMF external dependencies.

Defines 7 @runtime_checkable Protocol classes and a NullEventSink default:
    ConfigProvider       -- risk framework / source catalog access + snapshot creation
    PromptProvider       -- agent prompt loading + snapshot creation
    ReferenceDataProvider -- typed access to 11 reference data sources + snapshot resolution
    AssessmentStore      -- per-run assessment state persistence
    LlmProvider          -- LLM and embeddings construction
    BrightDataClient     -- web scraping and search
    EventSink            -- pipeline event emission (typed AssessmentEvent)
    NullEventSink        -- silent default implementation of EventSink

Phase 12 additions:
    - ConfigProvider.create_snapshot()       -> AssessmentConfigSnapshot
    - PromptProvider.create_snapshot()       -> PromptSnapshot
    - ReferenceDataProvider.resolve_snapshot() -> ReferenceDataSnapshot
    - AssessmentStore.clear_run_state() removed (D-07: run_id isolation)
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from srmf.models import (
    ChildLaborIndex,
    CpiData,
    EpiIndex,
    GsiIndex,
    IlabData,
    ItucIndex,
    ModernSlaveryUkData,
    PipelineInput,
    RiskFramework,
    ScoringOutcome,
    SourceTrustCatalog,
    TipIndex,
    UflpaData,
    WgiIndex,
)

if TYPE_CHECKING:
    from srmf.events import AssessmentEvent

__all__ = [
    "ConfigProvider",
    "PromptProvider",
    "ReferenceDataProvider",
    "AssessmentStore",
    "LlmProvider",
    "BrightDataClient",
    "EventSink",
    "NullEventSink",
]


# ---------------------------------------------------------------------------
# Config & Prompts
# ---------------------------------------------------------------------------


@runtime_checkable
class ConfigProvider(Protocol):
    """Access to risk framework configuration and source trust catalog."""

    async def risk_framework(self) -> RiskFramework: ...
    async def source_trust_catalog(self) -> SourceTrustCatalog: ...
    async def entity_resolution_config(self) -> dict: ...
    async def create_snapshot(self) -> AssessmentConfigSnapshot: ...


@runtime_checkable
class PromptProvider(Protocol):
    """Access to agent prompt templates."""

    async def load_prompts(self) -> dict[str, str]: ...
    async def create_snapshot(self) -> PromptSnapshot: ...


# ---------------------------------------------------------------------------
# Reference Data
# ---------------------------------------------------------------------------


@runtime_checkable
class ReferenceDataProvider(Protocol):
    """Typed access to all 11 reference data sources."""

    async def cpi(self) -> CpiData: ...
    async def ilab(self) -> IlabData: ...
    async def tip(self) -> TipIndex: ...
    async def uflpa(self) -> UflpaData: ...
    async def wgi(self) -> WgiIndex: ...
    async def epi(self) -> EpiIndex: ...
    async def gsi(self) -> GsiIndex: ...
    async def ituc(self) -> ItucIndex: ...
    async def child_labor(self) -> ChildLaborIndex: ...
    async def sanctions_path(self, list_name: str) -> Path | None: ...
    async def modern_slavery_statements(self) -> ModernSlaveryUkData: ...
    async def resolve_snapshot(self) -> ReferenceDataSnapshot: ...


# ---------------------------------------------------------------------------
# Assessment Store
# ---------------------------------------------------------------------------


@runtime_checkable
class AssessmentStore(Protocol):
    """Per-run assessment state persistence."""

    async def persist(self, collection: str, key: str, data: Any) -> None: ...
    async def fetch(self, collection: str, key: str) -> Any | None: ...
    async def fetch_all(self, collection: str) -> dict[str, Any]: ...
    async def save_entity_profile(self, profile: dict) -> None: ...
    async def entity_profile(self) -> dict | None: ...
    async def save_scoring_outcome(self, outcome: ScoringOutcome) -> None: ...
    async def scoring_outcome(self) -> ScoringOutcome | None: ...
    async def save_report(self, report: dict) -> None: ...
    async def report(self) -> dict | None: ...
    async def save_pipeline_input(self, inp: PipelineInput) -> None: ...
    async def pipeline_input(self) -> PipelineInput | None: ...


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------


@runtime_checkable
class LlmProvider(Protocol):
    """LLM and embeddings instance construction."""

    def get_llm(self, model: str | None = None) -> BaseChatModel: ...
    def get_summarize_llm(self) -> BaseChatModel: ...
    def get_embeddings(self) -> Embeddings | None: ...


# ---------------------------------------------------------------------------
# BrightData
# ---------------------------------------------------------------------------


@runtime_checkable
class BrightDataClient(Protocol):
    """Web scraping and search via BrightData MCP."""

    async def scrape(self, url: str) -> str: ...
    async def scrape_html(self, url: str) -> str: ...
    async def scrape_batch(self, urls: list[str]) -> str: ...
    async def search(
        self,
        query: str,
        engine: str = "google",
        geo_location: str | None = None,
    ) -> dict: ...
    async def search_batch(self, queries: list[dict]) -> str: ...


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


@runtime_checkable
class EventSink(Protocol):
    """Pipeline event emission interface. Accepts typed AssessmentEvent instances."""

    async def emit(self, event: AssessmentEvent) -> None: ...


class NullEventSink:
    """Silently discards all events. Default for CLI and tests."""

    async def emit(self, event: AssessmentEvent) -> None:
        pass
