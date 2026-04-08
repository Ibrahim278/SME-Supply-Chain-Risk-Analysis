"""Tests for srmf.service -- API dataclasses and SrmfService orchestration.

Validates:
- AssessmentRequest frozen dataclass shape
- AssessmentResult frozen dataclass with schema_version, audit trail fields
- AssessmentOptions with include_findings default
- RunMetadata frozen dataclass with empty container defaults
- SrmfService constructor, run_assessment orchestration, error boundaries
- Lifecycle event emission (AssessmentStarted, RunCompleted, RunFailed, RunCancelled)
"""
import asyncio
import dataclasses
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from srmf.errors import (
    AssessmentExecutionError,
    ConfigurationError,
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
from srmf.service import (
    AssessmentOptions,
    AssessmentRequest,
    AssessmentResult,
    RunMetadata,
    SrmfService,
)


class TestApiModels:
    """All API models are frozen stdlib dataclasses."""

    def test_assessment_request_fields(self, show_output):
        req = AssessmentRequest(
            supplier_name="Acme Corp",
            country_code="US",
            run_id="run-001",
        )
        assert req.supplier_name == "Acme Corp"
        assert req.country_code == "US"
        assert req.run_id == "run-001"
        assert req.sector == ""
        assert req.options is None
        if show_output:
            print(f"AssessmentRequest: {req}")

    def test_assessment_request_frozen(self, show_output):
        req = AssessmentRequest(
            supplier_name="Acme",
            country_code="US",
            run_id="run-001",
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            req.supplier_name = "Changed"
        if show_output:
            print("AssessmentRequest is frozen: True")

    def test_assessment_request_with_options(self, show_output):
        opts = AssessmentOptions(include_findings=True)
        req = AssessmentRequest(
            supplier_name="Acme",
            country_code="US",
            run_id="run-001",
            sector="Manufacturing",
            options=opts,
        )
        assert req.sector == "Manufacturing"
        assert req.options is not None
        assert req.options.include_findings is True
        if show_output:
            print(f"sector={req.sector} include_findings={req.options.include_findings}")

    def test_assessment_options_default(self, show_output):
        opts = AssessmentOptions()
        assert opts.include_findings is False
        if show_output:
            print(f"AssessmentOptions default: include_findings={opts.include_findings}")

    def test_assessment_options_include_findings_true(self, show_output):
        opts = AssessmentOptions(include_findings=True)
        assert opts.include_findings is True
        if show_output:
            print(f"AssessmentOptions explicit: include_findings={opts.include_findings}")

    def test_assessment_result_defaults(self, show_output):
        result = AssessmentResult(run_id="run-001")
        assert result.run_id == "run-001"
        assert result.schema_version == "1"
        assert result.report_markdown == ""
        assert result.report_json == {}
        assert result.scoring_outcome is None
        assert result.entity_profile == {}
        assert result.findings_count == 0
        assert result.findings == []
        assert result.warnings == []
        assert result.run_metadata is None
        assert result.config_snapshot_id == ""
        assert result.reference_data_versions == {}
        if show_output:
            print(f"AssessmentResult defaults: schema_version={result.schema_version}")

    def test_assessment_result_frozen(self, show_output):
        result = AssessmentResult(run_id="run-001")
        with pytest.raises(dataclasses.FrozenInstanceError):
            result.run_id = "changed"
        if show_output:
            print("AssessmentResult is frozen: True")

    def test_assessment_result_audit_trail(self, show_output):
        result = AssessmentResult(
            run_id="run-001",
            config_snapshot_id="snap-abc123",
            reference_data_versions={"cpi": "2025-01", "wgi": "2024-12"},
        )
        assert result.config_snapshot_id == "snap-abc123"
        assert result.reference_data_versions == {"cpi": "2025-01", "wgi": "2024-12"}
        if show_output:
            print(f"audit: snapshot={result.config_snapshot_id} ref_versions={result.reference_data_versions}")

    def test_assessment_result_findings_fields(self, show_output):
        result = AssessmentResult(
            run_id="run-001",
            findings_count=5,
            findings=[{"theme": "T1", "content": "test"}],
        )
        assert result.findings_count == 5
        assert len(result.findings) == 1
        if show_output:
            print(f"findings_count={result.findings_count} findings_len={len(result.findings)}")

    def test_assessment_result_warnings(self, show_output):
        result = AssessmentResult(
            run_id="run-001",
            warnings=["BrightData unavailable", "Fallback model used"],
        )
        assert result.warnings == ["BrightData unavailable", "Fallback model used"]
        if show_output:
            print(f"warnings={result.warnings}")

    def test_run_metadata_required_and_defaults(self, show_output):
        meta = RunMetadata(duration_seconds=12.5)
        assert meta.duration_seconds == 12.5
        assert meta.token_usage == {}
        assert meta.tool_call_counts == {}
        assert meta.nodes_executed == []
        assert meta.failed_sources == []
        if show_output:
            print(f"RunMetadata: duration={meta.duration_seconds} defaults empty")

    def test_run_metadata_frozen(self, show_output):
        meta = RunMetadata(duration_seconds=1.0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            meta.duration_seconds = 99.0
        if show_output:
            print("RunMetadata is frozen: True")

    def test_run_metadata_populated(self, show_output):
        meta = RunMetadata(
            duration_seconds=45.2,
            token_usage={"prompt": 1000, "completion": 500},
            tool_call_counts={"search": 3, "scrape": 2},
            nodes_executed=["pre_compute", "identity", "scoring", "narrative"],
            failed_sources=["brightdata"],
        )
        assert meta.token_usage["prompt"] == 1000
        assert meta.tool_call_counts["search"] == 3
        assert meta.nodes_executed == ["pre_compute", "identity", "scoring", "narrative"]
        assert meta.failed_sources == ["brightdata"]
        if show_output:
            print(f"RunMetadata populated: {meta}")

    def test_all_are_dataclasses(self, show_output):
        """Confirm all four types are stdlib dataclasses."""
        for cls in (AssessmentOptions, AssessmentRequest, AssessmentResult, RunMetadata):
            assert dataclasses.is_dataclass(cls), f"{cls.__name__} is not a dataclass"
        if show_output:
            print("All 4 types are dataclasses: True")

    def test_mutable_defaults_independent(self, show_output):
        """Each instance gets its own mutable default containers."""
        r1 = AssessmentResult(run_id="a")
        r2 = AssessmentResult(run_id="b")
        assert r1.findings is not r2.findings
        assert r1.warnings is not r2.warnings
        assert r1.report_json is not r2.report_json
        assert r1.reference_data_versions is not r2.reference_data_versions
        if show_output:
            print("Mutable defaults are independent across instances: True")


# ---------------------------------------------------------------------------
# Helpers for SrmfService tests
# ---------------------------------------------------------------------------


def _mock_settings():
    """Build a mock SrmfSettings with agent model config."""
    s = MagicMock()
    s.agents.identity_llm_model = "mock-identity"
    s.agents.adverse_media_llm_model = "mock-adv"
    s.agents.disclosure_llm_model = "mock-disc"
    s.agents.gap_filler_llm_model = "mock-gap"
    s.agents.scoring_llm_model = "mock-score"
    s.agents.narrative_llm_model = "mock-narr"
    s.agents.graph_max_iterations = 2
    return s


def _mock_providers():
    """Build mock provider objects for SrmfService constructor."""
    config_provider = AsyncMock()
    config_snapshot = MagicMock()
    config_snapshot.snapshot_id = "snap-abc123"
    config_provider.create_snapshot.return_value = config_snapshot

    prompt_provider = AsyncMock()
    prompt_snapshot = MagicMock()
    prompt_snapshot.snapshot_id = "prompt-xyz"
    prompt_provider.create_snapshot.return_value = prompt_snapshot

    ref_provider = AsyncMock()
    ref_snapshot = MagicMock()
    ref_snapshot.curated_version = "2025-01"
    ref_snapshot.sanctions_version = "2025-01"
    ref_snapshot.modern_slavery_version = "2025-01"
    ref_snapshot.snapshot_id = "ref-456"
    ref_provider.resolve_snapshot.return_value = ref_snapshot

    llm_provider = MagicMock()
    llm_provider.get_llm.return_value = MagicMock()
    llm_provider.get_summarize_llm.return_value = MagicMock()
    llm_provider.get_embeddings.return_value = MagicMock()

    assessment_store = AsyncMock()
    assessment_store.report.return_value = {"summary": {}}
    assessment_store.scoring_outcome.return_value = MagicMock()
    assessment_store.entity_profile.return_value = {"name": "Acme Corp"}
    assessment_store.fetch_all.return_value = {}
    assessment_store.fetch.return_value = "# Test Report"

    http_client = MagicMock(spec=httpx.AsyncClient)
    brightdata_client = MagicMock()

    return {
        "settings": _mock_settings(),
        "config_provider": config_provider,
        "prompt_provider": prompt_provider,
        "reference_data_provider": ref_provider,
        "llm_provider": llm_provider,
        "assessment_store": assessment_store,
        "http_client": http_client,
        "brightdata_client": brightdata_client,
        "config_snapshot": config_snapshot,
        "prompt_snapshot": prompt_snapshot,
        "ref_snapshot": ref_snapshot,
    }


async def _empty_astream(*_args, **_kwargs):
    """Empty async generator to mock graph.astream."""
    return
    yield  # noqa: unreachable -- makes this an async generator


def _make_service(providers):
    """Build SrmfService from mock providers dict."""
    return SrmfService(
        settings=providers["settings"],
        assessment_store=providers["assessment_store"],
        config_provider=providers["config_provider"],
        prompt_provider=providers["prompt_provider"],
        reference_data_provider=providers["reference_data_provider"],
        llm_provider=providers["llm_provider"],
        http_client=providers["http_client"],
        brightdata_client=providers["brightdata_client"],
    )


# ---------------------------------------------------------------------------
# SrmfService tests
# ---------------------------------------------------------------------------


class TestSrmfService:
    """SrmfService constructor, run_assessment orchestration, error boundary."""

    def test_constructor_accepts_individual_providers(self, show_output):
        """D-01: Constructor takes individual provider params, not RuntimeServices."""
        providers = _mock_providers()
        svc = _make_service(providers)
        assert svc._settings is providers["settings"]
        assert svc._assessment_store is providers["assessment_store"]
        assert svc._config_provider is providers["config_provider"]
        assert svc._prompt_provider is providers["prompt_provider"]
        assert svc._reference_data_provider is providers["reference_data_provider"]
        assert svc._llm_provider is providers["llm_provider"]
        assert svc._http_client is providers["http_client"]
        assert svc._brightdata_client is providers["brightdata_client"]
        if show_output:
            print("SrmfService accepts 8 individual provider params: True")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_assessment_returns_result(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """run_assessment returns AssessmentResult with correct run_id."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme Corp", country_code="US", run_id="run-001",
        )
        result = await svc.run_assessment(req)
        assert isinstance(result, AssessmentResult)
        assert result.run_id == "run-001"
        if show_output:
            print(f"run_assessment returned: run_id={result.run_id}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_assessment_null_event_sink(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """event_sink=None uses NullEventSink internally without error."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-002",
        )
        result = await svc.run_assessment(req, event_sink=None)
        assert result.run_id == "run-002"
        if show_output:
            print("event_sink=None works without error: True")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_assessment_creates_snapshots_and_context(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """run_assessment creates snapshots, builds RunContext, calls build_toolsets + build_graph."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-003",
        )
        await svc.run_assessment(req)

        providers["config_provider"].create_snapshot.assert_awaited_once()
        providers["prompt_provider"].create_snapshot.assert_awaited_once()
        providers["reference_data_provider"].resolve_snapshot.assert_awaited_once()
        mock_build_toolsets.assert_called_once()
        mock_build_graph.assert_called_once()
        if show_output:
            print("Snapshots created, build_toolsets + build_graph called: True")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_assessment_reads_store_results(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """run_assessment reads report and scoring_outcome from store."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-004",
        )
        result = await svc.run_assessment(req)

        providers["assessment_store"].report.assert_awaited_once()
        providers["assessment_store"].scoring_outcome.assert_awaited_once()
        assert result.report_markdown == "# Test Report"
        if show_output:
            print(f"Store results read: markdown starts with '# Test': {result.report_markdown.startswith('# Test')}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_assessment_config_snapshot_id(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """AssessmentResult.config_snapshot_id set from config snapshot."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-005",
        )
        result = await svc.run_assessment(req)
        assert result.config_snapshot_id == "snap-abc123"
        if show_output:
            print(f"config_snapshot_id={result.config_snapshot_id}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_assessment_reference_versions(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """AssessmentResult.reference_data_versions from ref snapshot."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-006",
        )
        result = await svc.run_assessment(req)
        assert "curated" in result.reference_data_versions
        assert result.reference_data_versions["curated"] == "2025-01"
        if show_output:
            print(f"ref_versions={result.reference_data_versions}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_assessment_wraps_unknown_exception(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """Unknown exceptions wrapped into AssessmentExecutionError with __cause__."""
        providers = _mock_providers()
        svc = _make_service(providers)
        original = RuntimeError("unexpected boom")
        mock_build_graph.side_effect = original
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-007",
        )
        with pytest.raises(AssessmentExecutionError) as exc_info:
            await svc.run_assessment(req)
        assert exc_info.value.__cause__ is original
        if show_output:
            print(f"Unknown exception wrapped: {exc_info.value}, cause={exc_info.value.__cause__}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_assessment_reraises_srmf_error(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """SrmfError subclasses re-raised without wrapping."""
        providers = _mock_providers()
        svc = _make_service(providers)
        original = ConfigurationError("bad config")
        mock_build_graph.side_effect = original
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-008",
        )
        with pytest.raises(ConfigurationError):
            await svc.run_assessment(req)
        if show_output:
            print("SrmfError re-raised without wrapping: True")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_assessment_reraises_cancelled_error(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """asyncio.CancelledError not swallowed."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_build_graph.side_effect = asyncio.CancelledError()
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-009",
        )
        with pytest.raises(asyncio.CancelledError):
            await svc.run_assessment(req)
        if show_output:
            print("CancelledError re-raised: True")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_brightdata_bridge_set_and_reset(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """D-10: BrightData bridge set before graph, reset in finally."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-010",
        )
        await svc.run_assessment(req)

        mock_set.assert_called_once_with(providers["brightdata_client"])
        mock_reset.assert_called_once()
        if show_output:
            print("set_client called with brightdata_client, reset_client called: True")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_brightdata_reset_on_error(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """D-10: reset_client called even when graph raises."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_build_graph.side_effect = RuntimeError("boom")
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-010b",
        )
        with pytest.raises(AssessmentExecutionError):
            await svc.run_assessment(req)
        mock_reset.assert_called_once()
        if show_output:
            print("reset_client called in finally on error: True")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_findings_populated_when_include_findings(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """Findings populated when options.include_findings=True."""
        providers = _mock_providers()
        providers["assessment_store"].fetch_all.return_value = {
            "f1": {"theme": "T1", "content": "a"},
            "f2": {"theme": "T2", "content": "b"},
        }
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-011",
            options=AssessmentOptions(include_findings=True),
        )
        result = await svc.run_assessment(req)
        assert result.findings_count == 2
        assert len(result.findings) == 2
        if show_output:
            print(f"findings_count={result.findings_count}, findings={result.findings}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_findings_count_without_include(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """findings_count set even when include_findings=False."""
        providers = _mock_providers()
        providers["assessment_store"].fetch_all.return_value = {
            "f1": {"theme": "T1"}, "f2": {"theme": "T2"}, "f3": {"theme": "T3"},
        }
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-012",
        )
        result = await svc.run_assessment(req)
        assert result.findings_count == 3
        assert result.findings == []
        if show_output:
            print(f"findings_count={result.findings_count}, findings empty: {result.findings == []}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_metadata_populated(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """RunMetadata.duration_seconds > 0."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-013",
        )
        result = await svc.run_assessment(req)
        assert result.run_metadata is not None
        assert result.run_metadata.duration_seconds > 0
        if show_output:
            print(f"RunMetadata: duration={result.run_metadata.duration_seconds:.4f}s")

    def test_from_services_classmethod(self, show_output):
        """from_services constructs SrmfService from RuntimeServices."""
        providers = _mock_providers()
        services = MagicMock()
        services.settings = providers["settings"]
        services.config_provider = providers["config_provider"]
        services.prompt_provider = providers["prompt_provider"]
        services.reference_data_provider = providers["reference_data_provider"]
        services.llm_provider = providers["llm_provider"]
        services.http_client = providers["http_client"]
        services.brightdata_client = providers["brightdata_client"]

        svc = SrmfService.from_services(services, providers["assessment_store"])
        assert svc._settings is providers["settings"]
        assert svc._assessment_store is providers["assessment_store"]
        assert svc._config_provider is providers["config_provider"]
        if show_output:
            print("from_services constructs SrmfService correctly: True")


class TestErrorTaxonomy:
    """Error boundary classification in SrmfService.run_assessment."""

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_httpx_timeout_wrapped(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """httpx.TimeoutException -> ExternalServiceError(retriable=True)."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_build_graph.side_effect = httpx.ReadTimeout("read timeout")
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-e1",
        )
        with pytest.raises(ExternalServiceError) as exc_info:
            await svc.run_assessment(req)
        assert exc_info.value.retriable is True
        if show_output:
            print(f"httpx.ReadTimeout -> ExternalServiceError(retriable={exc_info.value.retriable})")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_httpx_connect_error_wrapped(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """httpx.ConnectError -> ExternalServiceError(retriable=True)."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_build_graph.side_effect = httpx.ConnectError("connection refused")
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-e2",
        )
        with pytest.raises(ExternalServiceError) as exc_info:
            await svc.run_assessment(req)
        assert exc_info.value.retriable is True
        if show_output:
            print(f"httpx.ConnectError -> ExternalServiceError(retriable={exc_info.value.retriable})")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_generic_exception_wrapped(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """Generic Exception -> AssessmentExecutionError with __cause__."""
        providers = _mock_providers()
        svc = _make_service(providers)
        original = ValueError("bad value")
        mock_build_graph.side_effect = original
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-e3",
        )
        with pytest.raises(AssessmentExecutionError) as exc_info:
            await svc.run_assessment(req)
        assert exc_info.value.__cause__ is original
        if show_output:
            print(f"ValueError -> AssessmentExecutionError, cause={exc_info.value.__cause__}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_configuration_error_passes_through(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """ConfigurationError (SrmfError subclass) passes through unwrapped."""
        providers = _mock_providers()
        svc = _make_service(providers)
        original = ConfigurationError("missing key")
        mock_build_graph.side_effect = original
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-e4",
        )
        with pytest.raises(ConfigurationError) as exc_info:
            await svc.run_assessment(req)
        assert exc_info.value is original
        if show_output:
            print(f"ConfigurationError passes through: {exc_info.value}")


class TestLifecycleEvents:
    """Event emission in SrmfService.run_assessment."""

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_assessment_started_emitted(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output, collector_sink,
    ):
        """AssessmentStarted emitted at run start with supplier info."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme Corp", country_code="US", run_id="run-evt-1",
        )
        await svc.run_assessment(req, event_sink=collector_sink)

        started_events = collector_sink.of_type(AssessmentStarted)
        assert len(started_events) == 1
        assert started_events[0].supplier_name == "Acme Corp"
        assert started_events[0].country_code == "US"
        assert started_events[0].run_id == "run-evt-1"
        if show_output:
            print(f"AssessmentStarted emitted: supplier={started_events[0].supplier_name}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_completed_emitted(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output, collector_sink,
    ):
        """RunCompleted emitted after successful run."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-evt-2",
        )
        await svc.run_assessment(req, event_sink=collector_sink)

        completed_events = collector_sink.of_type(RunCompleted)
        assert len(completed_events) == 1
        assert completed_events[0].run_id == "run-evt-2"
        assert completed_events[0].duration_seconds >= 0
        if show_output:
            print(f"RunCompleted emitted: duration={completed_events[0].duration_seconds}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_failed_on_exception(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output, collector_sink,
    ):
        """RunFailed emitted when pipeline raises RuntimeError."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_build_graph.side_effect = RuntimeError("unexpected boom")
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-evt-3",
        )
        with pytest.raises(AssessmentExecutionError):
            await svc.run_assessment(req, event_sink=collector_sink)

        failed_events = collector_sink.of_type(RunFailed)
        assert len(failed_events) == 1
        assert failed_events[0].run_id == "run-evt-3"
        assert failed_events[0].error_type == "RuntimeError"
        assert "unexpected boom" in failed_events[0].error_message
        if show_output:
            print(f"RunFailed emitted: type={failed_events[0].error_type} msg={failed_events[0].error_message}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_cancelled_on_cancelled_error(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output, collector_sink,
    ):
        """RunCancelled emitted on CancelledError, then re-raised."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_build_graph.side_effect = asyncio.CancelledError()
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-evt-4",
        )
        with pytest.raises(asyncio.CancelledError):
            await svc.run_assessment(req, event_sink=collector_sink)

        cancelled_events = collector_sink.of_type(RunCancelled)
        assert len(cancelled_events) == 1
        assert cancelled_events[0].run_id == "run-evt-4"
        assert cancelled_events[0].reason == "unknown"
        if show_output:
            print(f"RunCancelled emitted: reason={cancelled_events[0].reason}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_failed_on_srmf_error(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output, collector_sink,
    ):
        """RunFailed emitted when SrmfError subclass raised."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_build_graph.side_effect = ConfigurationError("bad config")
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-evt-5",
        )
        with pytest.raises(ConfigurationError):
            await svc.run_assessment(req, event_sink=collector_sink)

        failed_events = collector_sink.of_type(RunFailed)
        assert len(failed_events) == 1
        assert failed_events[0].error_type == "ConfigurationError"
        assert "bad config" in failed_events[0].error_message
        if show_output:
            print(f"RunFailed on SrmfError: type={failed_events[0].error_type}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_run_failed_on_httpx_error(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output, collector_sink,
    ):
        """RunFailed emitted on httpx timeout before ExternalServiceError wrap."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_build_graph.side_effect = httpx.ReadTimeout("read timeout")
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-evt-6",
        )
        with pytest.raises(ExternalServiceError):
            await svc.run_assessment(req, event_sink=collector_sink)

        failed_events = collector_sink.of_type(RunFailed)
        assert len(failed_events) == 1
        assert failed_events[0].error_type == "ExternalServiceError"
        if show_output:
            print(f"RunFailed on httpx: type={failed_events[0].error_type}")

    def test_on_stream_chunk_not_accepted(self, show_output):
        """Confirm on_stream_chunk parameter no longer exists."""
        import inspect
        sig = inspect.signature(SrmfService.run_assessment)
        param_names = list(sig.parameters.keys())
        assert "on_stream_chunk" not in param_names
        if show_output:
            print(f"run_assessment params: {param_names}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_stream_mode_is_updates_only(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """stream_mode is ['updates'] (not ['updates', 'custom'])."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Acme", country_code="US", run_id="run-evt-7",
        )
        await svc.run_assessment(req)

        # Verify astream was called -- cannot inspect stream_mode directly
        # since _empty_astream is used. Check service source instead.
        import inspect
        src = inspect.getsource(SrmfService.run_assessment)
        assert '["updates"]' in src or "['updates']" in src
        assert '"custom"' not in src
        if show_output:
            print("stream_mode is ['updates'] only: True")
