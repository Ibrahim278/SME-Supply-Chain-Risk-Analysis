"""SRMF service API -- public entry point and typed request/response models.

Phase 14-01: API dataclasses (AssessmentRequest, AssessmentResult, etc.).
Phase 14-02: SrmfService class -- single public entry point for assessments.

SrmfService.run_assessment() is the sole orchestration entry point.
Platform callers construct it with their own providers; CLI constructs
via from_services() convenience method.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from srmf.agents.graph import build_graph
from srmf.agents.state import initial_state
from srmf.errors import (
    AssessmentExecutionError,
    ExternalServiceError,
    SrmfError,
)
from srmf.events import (
    AssessmentStarted,
    NodeCompleted,
    RunCancelled,
    RunCompleted,
    RunFailed,
)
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
from srmf.models import ScoringOutcome
from srmf.observability import UsageTracker
from srmf.settings import SrmfSettings
from srmf.snapshots import RunContext
from srmf.tools.brightdata_mcp import reset_client, set_client
from srmf.tools.deps import ToolDeps
from srmf.tools.registry import build_toolsets
from srmf.tools.scrape import reset_failed_domains

logger = logging.getLogger(__name__)

__all__ = [
    "AssessmentOptions",
    "AssessmentRequest",
    "AssessmentResult",
    "RunMetadata",
    "SrmfService",
]


# ---------------------------------------------------------------------------
# API dataclasses (frozen, stdlib-only)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AssessmentOptions:
    """Controls optional behavior for an assessment run."""

    include_findings: bool = False


@dataclass(frozen=True)
class AssessmentRequest:
    """Immutable input for a single supplier assessment."""

    supplier_name: str
    country_code: str
    run_id: str
    sector: str = ""
    options: AssessmentOptions | None = None


@dataclass(frozen=True)
class RunMetadata:
    """Execution metrics captured during an assessment run."""

    duration_seconds: float
    token_usage: dict[str, int] = field(default_factory=dict)
    tool_call_counts: dict[str, int] = field(default_factory=dict)
    nodes_executed: list[str] = field(default_factory=list)
    failed_sources: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AssessmentResult:
    """Immutable output of a completed assessment run."""

    run_id: str
    schema_version: str = "1"
    report_markdown: str = ""
    report_json: dict = field(default_factory=dict)
    scoring_outcome: ScoringOutcome | None = None
    entity_profile: dict = field(default_factory=dict)
    findings_count: int = 0
    findings: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    run_metadata: RunMetadata | None = None
    config_snapshot_id: str = ""
    reference_data_versions: dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# SrmfService -- single public entry point
# ---------------------------------------------------------------------------


class SrmfService:
    """Single public entry point for SRMF supplier risk assessments.

    Constructed per-run (D-02). Lightweight coordinator that assembles
    per-run resources (snapshots, RunContext, ToolDeps, toolsets), builds
    the LangGraph pipeline, streams execution, reads results from the
    AssessmentStore, and packages them into an AssessmentResult.
    """

    def __init__(
        self,
        settings: SrmfSettings,
        assessment_store: AssessmentStore,
        config_provider: ConfigProvider,
        prompt_provider: PromptProvider,
        reference_data_provider: ReferenceDataProvider,
        llm_provider: LlmProvider,
        http_client: httpx.AsyncClient,
        brightdata_client: BrightDataClient | None = None,
    ) -> None:
        self._settings = settings
        self._assessment_store = assessment_store
        self._config_provider = config_provider
        self._prompt_provider = prompt_provider
        self._reference_data_provider = reference_data_provider
        self._llm_provider = llm_provider
        self._http_client = http_client
        self._brightdata_client = brightdata_client
        self._tracker: UsageTracker | None = None

    @property
    def tracker(self) -> UsageTracker | None:
        """Usage tracker from the most recent run_assessment() call.

        CLI reads this after run_assessment() to render the usage table.
        """
        return self._tracker

    @classmethod
    def from_services(
        cls,
        services: Any,
        assessment_store: AssessmentStore,
    ) -> SrmfService:
        """Construct SrmfService from a RuntimeServices container.

        Convenience for CLI and test code. Platform callers construct
        SrmfService directly with their own providers.

        Args:
            services: RuntimeServices instance (or duck-typed equivalent).
            assessment_store: Per-run store. Separate because CLI constructs
                a FileAssessmentStore with a specific run_id, while
                RuntimeServices.assessment_store is a generic default.
        """
        return cls(
            settings=services.settings,
            assessment_store=assessment_store,
            config_provider=services.config_provider,
            prompt_provider=services.prompt_provider,
            reference_data_provider=services.reference_data_provider,
            llm_provider=services.llm_provider,
            http_client=services.http_client,
            brightdata_client=services.brightdata_client,
        )

    async def run_assessment(
        self,
        request: AssessmentRequest,
        event_sink: EventSink | None = None,
    ) -> AssessmentResult:
        """Run a full supplier risk assessment.

        Orchestrates: snapshot creation -> RunContext assembly -> ToolDeps +
        toolsets + graph construction -> graph streaming -> result reading ->
        AssessmentResult packaging.

        Args:
            request: Immutable assessment input.
            event_sink: Pipeline event receiver. Defaults to NullEventSink.

        Returns:
            Frozen AssessmentResult with report, scoring, metadata.

        Raises:
            ConfigurationError: Invalid or missing configuration.
            ExternalServiceError: External API failure (retriable metadata).
            AssessmentExecutionError: Unexpected pipeline error.
        """
        sink = event_sink or NullEventSink()
        t0 = time.monotonic()
        warnings: list[str] = []
        tracker = UsageTracker()
        self._tracker = tracker

        try:
            # D-10: Set BrightData module bridge before graph execution
            set_client(self._brightdata_client)
            reset_failed_domains()

            # Emit lifecycle start event
            await sink.emit(AssessmentStarted(
                run_id=request.run_id,
                supplier_name=request.supplier_name,
                country_code=request.country_code,
            ))

            # --- Create snapshots ---
            config_snapshot = await self._config_provider.create_snapshot()
            prompt_snapshot = await self._prompt_provider.create_snapshot()
            ref_snapshot = await self._reference_data_provider.resolve_snapshot()

            # --- Build RunContext ---
            run_context = RunContext(
                run_id=request.run_id,
                config_snapshot=config_snapshot,
                prompt_snapshot=prompt_snapshot,
                reference_snapshot=ref_snapshot,
            )

            # --- Build ToolDeps ---
            deps = ToolDeps(
                run_context=run_context,
                assessment_store=self._assessment_store,
                http_client=self._http_client,
                llm=self._llm_provider.get_llm(),
                summarize_llm=self._llm_provider.get_summarize_llm(),
                embeddings=self._llm_provider.get_embeddings(),
                supplier_country=request.country_code,
                settings=self._settings,
                reference_data_provider=self._reference_data_provider,
                usage_tracker=tracker,
            )

            # --- Build toolsets ---
            toolsets = build_toolsets(deps, settings=self._settings)

            # --- Build llm_factory closure ---
            def llm_factory(agent_name: str):
                model_map = {
                    "identity": self._settings.agents.identity_llm_model,
                    "adverse_media": self._settings.agents.adverse_media_llm_model,
                    "disclosure": self._settings.agents.disclosure_llm_model,
                    "gap_filler": self._settings.agents.gap_filler_llm_model,
                    "scoring": self._settings.agents.scoring_llm_model,
                    "narrative": self._settings.agents.narrative_llm_model,
                }
                return self._llm_provider.get_llm(model_map.get(agent_name) or None)

            # --- Build graph ---
            graph = build_graph(
                toolsets=toolsets,
                llm_factory=llm_factory,
                http_client=self._http_client,
                settings=self._settings,
                run_context=run_context,
                assessment_store=self._assessment_store,
                reference_data_provider=self._reference_data_provider,
                event_sink=sink,
            )

            # --- Build initial state ---
            state = initial_state(
                name=request.supplier_name,
                country=request.country_code,
                sector=request.sector,
                max_iterations=self._settings.agents.graph_max_iterations,
            )
            state["metadata"]["usage_tracker"] = tracker
            state["metadata"]["run_id"] = request.run_id

            # --- Stream graph execution ---
            last_node_end = t0
            async for chunk in graph.astream(
                state, stream_mode=["updates"],
            ):
                mode, data = chunk
                if mode == "updates" and isinstance(data, dict):
                    node_name = next(iter(data), None)
                    if node_name and not node_name.startswith("__"):
                        end_time = time.monotonic()
                        start_time = last_node_end
                        duration = end_time - start_time
                        last_node_end = end_time
                        await sink.emit(NodeCompleted(
                            run_id=request.run_id,
                            node_name=node_name,
                            duration_seconds=round(duration, 2),
                        ))
                        tracker.record_node(
                            node=node_name,
                            start=start_time,
                            end=end_time,
                            status="completed",
                        )

            # --- Persist execution trace ---
            if tracker.execution_trace:
                await self._assessment_store.persist(
                    "execution_trace", "pipeline", {
                        "trace": tracker.execution_trace,
                        "total_duration": sum(
                            e["duration"] for e in tracker.execution_trace
                        ),
                        "short_circuited": any(
                            "short_circuit" in e.get("events", [])
                            for e in tracker.execution_trace
                        ),
                    },
                )

            # --- Emit RunCompleted ---
            all_findings_for_count = await self._assessment_store.fetch_all("findings")
            await sink.emit(RunCompleted(
                run_id=request.run_id,
                duration_seconds=round(time.monotonic() - t0, 2),
                findings_count=len(all_findings_for_count),
            ))

            # --- Read results from store ---
            report_data = await self._assessment_store.report()
            report_markdown = await self._assessment_store.fetch("report", "markdown") or ""
            outcome = await self._assessment_store.scoring_outcome()
            entity = await self._assessment_store.entity_profile()

            # --- Handle findings opt-in ---
            options = request.options
            findings_list: list[dict] = []
            findings_count = 0
            all_findings_raw = await self._assessment_store.fetch_all("findings")
            if options and options.include_findings:
                findings_list = list(all_findings_raw.values())
                findings_count = len(findings_list)
            else:
                findings_count = len(all_findings_raw)

            # --- Build RunMetadata ---
            failed_sources_raw = await self._assessment_store.fetch_all(
                "failed_sources",
            )
            metadata = RunMetadata(
                duration_seconds=time.monotonic() - t0,
                token_usage={
                    "input_tokens": tracker.input_tokens,
                    "output_tokens": tracker.output_tokens,
                    "llm_calls": tracker.llm_calls,
                },
                tool_call_counts={"total": tracker.tool_calls},
                nodes_executed=[
                    e["node"] for e in tracker.execution_trace
                ] if tracker.execution_trace else [],
                failed_sources=list(failed_sources_raw.keys()),
            )

            # --- Build reference_data_versions ---
            ref_versions: dict[str, str] = {}
            if ref_snapshot:
                ref_versions = {
                    "curated": getattr(ref_snapshot, "curated_version", "dev"),
                    "sanctions": getattr(ref_snapshot, "sanctions_version", "dev"),
                    "modern_slavery": getattr(
                        ref_snapshot, "modern_slavery_version", "dev",
                    ),
                }

            # --- Package and return ---
            return AssessmentResult(
                run_id=request.run_id,
                report_markdown=report_markdown,
                report_json=report_data if report_data else {},
                scoring_outcome=outcome,
                entity_profile=entity if isinstance(entity, dict) else {},
                findings_count=findings_count,
                findings=findings_list,
                warnings=warnings,
                run_metadata=metadata,
                config_snapshot_id=config_snapshot.snapshot_id,
                reference_data_versions=ref_versions,
            )

        except SrmfError as exc:
            try:
                await sink.emit(RunFailed(
                    run_id=request.run_id,
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                ))
            except Exception:
                logger.warning("Failed to emit RunFailed event", exc_info=True)
            raise
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            try:
                await sink.emit(RunFailed(
                    run_id=request.run_id,
                    error_type="ExternalServiceError",
                    error_message=str(exc),
                ))
            except Exception:
                logger.warning("Failed to emit RunFailed event", exc_info=True)
            raise ExternalServiceError(
                str(exc), service="http", retriable=True,
            ) from exc
        except asyncio.CancelledError:
            try:
                await sink.emit(RunCancelled(
                    run_id=request.run_id,
                    reason="unknown",
                ))
            except Exception:
                logger.warning("Failed to emit RunCancelled event", exc_info=True)
            if tracker.execution_trace:
                try:
                    await self._assessment_store.persist(
                        "execution_trace", "pipeline",
                        {"trace": tracker.execution_trace, "cancelled": True},
                    )
                except Exception:
                    logger.warning("Failed to persist execution trace on cancel", exc_info=True)
            raise
        except Exception as exc:
            try:
                await sink.emit(RunFailed(
                    run_id=request.run_id,
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                ))
            except Exception:
                logger.warning("Failed to emit RunFailed event", exc_info=True)
            raise AssessmentExecutionError(
                f"Pipeline execution failed: {exc}",
            ) from exc
        finally:
            reset_client()  # D-10: Always clean up BrightData bridge
