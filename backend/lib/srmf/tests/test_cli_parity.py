"""Scoring parity test: structural comparison of SrmfService output.

Proves QUAL-02: SrmfService.run_assessment() produces structurally valid
ScoringOutcome and report output. Uses mocked LLM for CI determinism.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from srmf.models import ScoringOutcome
from srmf.service import (
    AssessmentRequest,
    AssessmentResult,
    SrmfService,
)


# ---------------------------------------------------------------------------
# Mock helpers (same pattern as test_service.py)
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
    config_snapshot.snapshot_id = "snap-parity-001"
    config_provider.create_snapshot.return_value = config_snapshot

    prompt_provider = AsyncMock()
    prompt_snapshot = MagicMock()
    prompt_snapshot.snapshot_id = "prompt-parity-001"
    prompt_provider.create_snapshot.return_value = prompt_snapshot

    ref_provider = AsyncMock()
    ref_snapshot = MagicMock()
    ref_snapshot.curated_version = "2025-01"
    ref_snapshot.sanctions_version = "2025-01"
    ref_snapshot.modern_slavery_version = "2025-01"
    ref_snapshot.snapshot_id = "ref-parity-001"
    ref_provider.resolve_snapshot.return_value = ref_snapshot

    llm_provider = MagicMock()
    llm_provider.get_llm.return_value = MagicMock()
    llm_provider.get_summarize_llm.return_value = MagicMock()
    llm_provider.get_embeddings.return_value = MagicMock()

    scoring_outcome = ScoringOutcome(
        theme_scores={
            "T1": 12.0, "T2": 8.0, "T3": 5.0,
            "T4": 10.0, "T5": 6.0, "T6": 4.0, "T7": 3.0,
        },
        composite_score=48,
        traffic_light="AMBER",
        confidence_grade="B",
        red_flags=[{"id": "RF-07", "trigger": "sanctions_match_fuzzy"}],
    )

    assessment_store = AsyncMock()
    assessment_store.report.return_value = {
        "summary": {"composite_score": 48, "traffic_light": "AMBER"},
        "entity": {"legal_name": "Parity Test Corp"},
    }
    assessment_store.fetch.return_value = (
        "# Risk Assessment Report\n\n"
        "## Executive Summary\n\n"
        "The supplier has been assessed across 7 risk themes.\n\n"
        "## Theme Scores\n\n"
        "| Theme | Score |\n|---|---|\n"
        "| T1 | 12.0 |\n| T2 | 8.0 |\n"
    )
    assessment_store.scoring_outcome.return_value = scoring_outcome
    assessment_store.entity_profile.return_value = {"legal_name": "Parity Test Corp"}
    assessment_store.fetch_all.return_value = {
        "f1": {"theme": "T1", "content": "test finding"},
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
    yield  # noqa: unreachable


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
# CLI parity tests (QUAL-02)
# ---------------------------------------------------------------------------


class TestCliParity:
    """QUAL-02: Scoring output structure matches expected shape."""

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_scoring_structural_parity(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """ScoringOutcome has the expected structure: composite_score, traffic_light, etc."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Parity Test Corp",
            country_code="US",
            run_id="parity-001",
            sector="Manufacturing",
        )
        result = await svc.run_assessment(req)

        outcome = result.scoring_outcome
        assert outcome is not None

        # composite_score is numeric 0-100
        assert isinstance(outcome.composite_score, (int, float))
        assert 0 <= outcome.composite_score <= 100

        # traffic_light is one of GREEN/AMBER/RED
        assert outcome.traffic_light in ("GREEN", "AMBER", "RED")

        # confidence_grade is one of A/B/C
        assert outcome.confidence_grade in ("A", "B", "C")

        # red_flags is a list
        assert isinstance(outcome.red_flags, list)

        # theme_scores has 7 keys (T1-T7)
        assert isinstance(outcome.theme_scores, dict)
        expected_themes = {"T1", "T2", "T3", "T4", "T5", "T6", "T7"}
        assert set(outcome.theme_scores.keys()) == expected_themes

        if show_output:
            print(f"composite_score={outcome.composite_score}")
            print(f"traffic_light={outcome.traffic_light}")
            print(f"confidence_grade={outcome.confidence_grade}")
            print(f"red_flags={outcome.red_flags}")
            print(f"theme_scores keys={sorted(outcome.theme_scores.keys())}")
            for t, s in sorted(outcome.theme_scores.items()):
                print(f"  {t}: {s}")

    @pytest.mark.asyncio
    @patch("srmf.service.build_graph")
    @patch("srmf.service.build_toolsets")
    @patch("srmf.service.reset_failed_domains")
    @patch("srmf.service.reset_client")
    @patch("srmf.service.set_client")
    async def test_report_section_presence(
        self, mock_set, mock_reset, mock_reset_domains,
        mock_build_toolsets, mock_build_graph, show_output,
    ):
        """Report markdown contains headings; report_json is non-empty."""
        providers = _mock_providers()
        svc = _make_service(providers)
        mock_graph = MagicMock()
        mock_graph.astream = _empty_astream
        mock_build_graph.return_value = mock_graph
        mock_build_toolsets.return_value = MagicMock()

        req = AssessmentRequest(
            supplier_name="Parity Test Corp",
            country_code="US",
            run_id="parity-002",
            sector="Manufacturing",
        )
        result = await svc.run_assessment(req)

        # Report markdown is non-empty and contains headings
        assert result.report_markdown != ""
        assert "# " in result.report_markdown  # has at least one heading
        assert "Executive Summary" in result.report_markdown

        # Report JSON is a non-empty dict
        assert isinstance(result.report_json, dict)
        assert len(result.report_json) > 0

        if show_output:
            print(f"report_markdown length={len(result.report_markdown)}")
            print(f"report_markdown starts with: {result.report_markdown[:80]}...")
            print(f"report_json keys={sorted(result.report_json.keys())}")
            print(f"has 'Executive Summary': {'Executive Summary' in result.report_markdown}")
