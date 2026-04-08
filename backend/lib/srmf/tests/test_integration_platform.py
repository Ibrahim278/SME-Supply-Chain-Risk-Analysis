"""Integration test: mock platform adapter exercises SrmfService end-to-end.

Proves QUAL-01: A platform can import srmf, construct custom providers,
call SrmfService.run_assessment(), and receive a valid AssessmentResult
with correct typed events.
"""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from srmf.events import (
    AssessmentEvent,
    AssessmentStarted,
    NodeCompleted,
    RunCompleted,
)
from srmf.models import ScoringOutcome
from srmf.service import (
    AssessmentRequest,
    AssessmentResult,
    SrmfService,
)
from tests.conftest import CollectorEventSink


# ---------------------------------------------------------------------------
# Mock provider helpers (reusable across tests)
# ---------------------------------------------------------------------------


def _mock_settings():
    """Build mock SrmfSettings with agent model config."""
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
    config_snapshot.snapshot_id = "snap-integration-001"
    config_provider.create_snapshot.return_value = config_snapshot

    prompt_provider = AsyncMock()
    prompt_snapshot = MagicMock()
    prompt_snapshot.snapshot_id = "prompt-integration-001"
    prompt_provider.create_snapshot.return_value = prompt_snapshot

    ref_provider = AsyncMock()
    ref_snapshot = MagicMock()
    ref_snapshot.curated_version = "2025-01"
    ref_snapshot.sanctions_version = "2025-01"
    ref_snapshot.modern_slavery_version = "2025-01"
    ref_snapshot.snapshot_id = "ref-integration-001"
    ref_provider.resolve_snapshot.return_value = ref_snapshot

    llm_provider = MagicMock()
    llm_provider.get_llm.return_value = MagicMock()
    llm_provider.get_summarize_llm.return_value = MagicMock()
    llm_provider.get_embeddings.return_value = MagicMock()

    scoring_outcome = ScoringOutcome(
        theme_scores={"T1": 12.0, "T2": 8.0, "T3": 5.0, "T4": 10.0, "T5": 6.0, "T6": 4.0, "T7": 3.0},
        composite_score=48,
        traffic_light="AMBER",
        confidence_grade="B",
        red_flags=[],
    )

    assessment_store = AsyncMock()
    assessment_store.report.return_value = {
        "summary": {"score": 48, "grade": "B"},
    }
    assessment_store.fetch.return_value = (
        "# Risk Assessment Report\n\n## Executive Summary\n\nTest supplier assessed."
    )
    assessment_store.scoring_outcome.return_value = scoring_outcome
    assessment_store.entity_profile.return_value = {"legal_name": "Test Corp"}
    assessment_store.fetch_all.return_value = {
        "f1": {"theme": "T1", "content": "sanctions clear"},
        "f2": {"theme": "T3", "content": "forced labor risk low"},
    }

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
    }


async def _empty_astream(*_args, **_kwargs):
    """Empty async generator to mock graph.astream."""
    return
    yield  # noqa: unreachable -- makes this an async generator


async def _node_astream(*_args, **_kwargs):
    """Async generator yielding node update chunks for realistic event emission."""
    for node_name in ("pre_compute", "identity", "scoring", "narrative"):
        yield ("updates", {node_name: {"done": True}})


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


# Standard decorator stack for patching service internals
_SERVICE_PATCHES = [
    "srmf.service.set_client",
    "srmf.service.reset_client",
    "srmf.service.reset_failed_domains",
    "srmf.service.build_toolsets",
    "srmf.service.build_graph",
]


# ---------------------------------------------------------------------------
# Integration tests (QUAL-01)
# ---------------------------------------------------------------------------


class TestMockPlatformIntegration:
    """QUAL-01: Mock platform adapter exercises SrmfService end-to-end."""

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_mock_platform_integration(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """Platform constructs SrmfService, runs assessment, gets valid result."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        collector = CollectorEventSink()
        req = AssessmentRequest(
            supplier_name="Platform Test Corp",
            country_code="DE",
            run_id="platform-run-001",
            sector="Manufacturing",
        )
        result = await svc.run_assessment(req, event_sink=collector)

        # Result shape
        assert isinstance(result, AssessmentResult)
        assert result.run_id == "platform-run-001"
        assert result.scoring_outcome is not None
        assert result.report_markdown != ""
        assert result.config_snapshot_id == "snap-integration-001"
        assert result.findings_count == 2

        if show_output:
            print(f"run_id={result.run_id}")
            print(f"scoring_outcome.composite_score={result.scoring_outcome.composite_score}")
            print(f"report_markdown length={len(result.report_markdown)}")
            print(f"config_snapshot_id={result.config_snapshot_id}")
            print(f"findings_count={result.findings_count}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_event_sequence(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """Event sequence: AssessmentStarted first, NodeCompleted pairs, RunCompleted last."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _node_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        collector = CollectorEventSink()
        req = AssessmentRequest(
            supplier_name="Event Seq Corp",
            country_code="US",
            run_id="evt-seq-001",
        )
        await svc.run_assessment(req, event_sink=collector)

        # First event must be AssessmentStarted
        assert len(collector.events) >= 2
        assert isinstance(collector.events[0], AssessmentStarted)
        assert collector.events[0].supplier_name == "Event Seq Corp"
        assert collector.events[0].country_code == "US"

        # Last event must be RunCompleted
        assert isinstance(collector.events[-1], RunCompleted)
        assert collector.events[-1].duration_seconds >= 0

        # NodeCompleted events must exist for streamed nodes
        completed_nodes = collector.of_type(NodeCompleted)
        completed_names = [e.node_name for e in completed_nodes]
        assert "pre_compute" in completed_names
        assert "identity" in completed_names
        assert "scoring" in completed_names
        assert "narrative" in completed_names
        for evt in completed_nodes:
            assert evt.duration_seconds >= 0

        if show_output:
            print(f"Total events: {len(collector.events)}")
            for i, evt in enumerate(collector.events):
                print(f"  [{i}] {type(evt).__name__}: {evt.event_type}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_concurrent_isolation(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """Two concurrent SrmfService instances with different run_ids produce isolated results."""
        # Build two independent provider sets with separate stores
        providers_a = _mock_providers()
        providers_b = _mock_providers()

        # Differentiate store contents
        scoring_a = ScoringOutcome(
            theme_scores={"T1": 10.0, "T2": 5.0, "T3": 3.0, "T4": 8.0, "T5": 4.0, "T6": 2.0, "T7": 1.0},
            composite_score=33,
            traffic_light="GREEN",
            confidence_grade="A",
            red_flags=[],
        )
        scoring_b = ScoringOutcome(
            theme_scores={"T1": 20.0, "T2": 15.0, "T3": 12.0, "T4": 18.0, "T5": 10.0, "T6": 8.0, "T7": 7.0},
            composite_score=90,
            traffic_light="RED",
            confidence_grade="B",
            red_flags=[{"id": "RF-01", "trigger": "sanctions"}],
        )
        providers_a["assessment_store"].scoring_outcome.return_value = scoring_a
        providers_a["assessment_store"].report.return_value = {"summary": {}}
        providers_a["assessment_store"].fetch.return_value = "# Report A"
        providers_a["assessment_store"].fetch_all.return_value = {"f1": {"theme": "T1"}}

        providers_b["assessment_store"].scoring_outcome.return_value = scoring_b
        providers_b["assessment_store"].report.return_value = {"summary": {}}
        providers_b["assessment_store"].fetch.return_value = "# Report B"
        providers_b["assessment_store"].fetch_all.return_value = {"f1": {"theme": "T2"}, "f2": {"theme": "T3"}}

        svc_a = _make_service(providers_a)
        svc_b = _make_service(providers_b)

        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req_a = AssessmentRequest(
            supplier_name="Supplier Alpha",
            country_code="US",
            run_id="run-A",
            sector="Mining",
        )
        req_b = AssessmentRequest(
            supplier_name="Supplier Beta",
            country_code="CN",
            run_id="run-B",
            sector="Electronics",
        )

        collector_a = CollectorEventSink()
        collector_b = CollectorEventSink()

        result_a, result_b = await asyncio.gather(
            svc_a.run_assessment(req_a, event_sink=collector_a),
            svc_b.run_assessment(req_b, event_sink=collector_b),
        )

        # Run IDs are isolated
        assert result_a.run_id == "run-A"
        assert result_b.run_id == "run-B"

        # Scoring outcomes are different
        assert result_a.scoring_outcome is not None
        assert result_b.scoring_outcome is not None
        assert result_a.scoring_outcome.composite_score == 33
        assert result_b.scoring_outcome.composite_score == 90
        assert result_a.scoring_outcome.traffic_light == "GREEN"
        assert result_b.scoring_outcome.traffic_light == "RED"

        # Reports are different
        assert result_a.report_markdown == "# Report A"
        assert result_b.report_markdown == "# Report B"

        # Events are isolated
        started_a = collector_a.of_type(AssessmentStarted)
        started_b = collector_b.of_type(AssessmentStarted)
        assert len(started_a) == 1
        assert len(started_b) == 1
        assert started_a[0].supplier_name == "Supplier Alpha"
        assert started_b[0].supplier_name == "Supplier Beta"

        if show_output:
            print(f"Result A: run_id={result_a.run_id}, score={result_a.scoring_outcome.composite_score}, light={result_a.scoring_outcome.traffic_light}")
            print(f"Result B: run_id={result_b.run_id}, score={result_b.scoring_outcome.composite_score}, light={result_b.scoring_outcome.traffic_light}")
            print(f"Events A: {len(collector_a.events)} events, started supplier={started_a[0].supplier_name}")
            print(f"Events B: {len(collector_b.events)} events, started supplier={started_b[0].supplier_name}")
            print("Isolation verified: stores A and B are independent")
