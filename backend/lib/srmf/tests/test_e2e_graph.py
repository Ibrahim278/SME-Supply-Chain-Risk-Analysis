"""Mocked end-to-end tests for the parent pipeline graph with fan-out/fan-in and conditional gap-filler.

Uses test-only graph wired with mock async functions to verify routing logic
without needing LLM calls. Also includes one test using the real build_graph
with patched wrappers to verify DI wiring.

Pipeline shape:
    START -> pre_compute -> conditional(scoring|identity)
    identity -> [adverse_media, disclosure] (fan-out)
    [adverse_media, disclosure] -> scoring (fan-in)
    scoring -> conditional(gap_filler|narrative)
    gap_filler -> scoring (feedback loop)
    narrative -> END
"""
from __future__ import annotations

from functools import partial
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langgraph.graph import StateGraph, START, END

from srmf.agents.state import PipelineState, initial_state, route_after_precompute, route_after_scoring
from srmf.agents.graph import build_graph


def _build_test_graph(
    pre_compute_fn, identity_fn, adverse_media_fn, disclosure_fn,
    scoring_fn, gap_filler_fn, narrative_fn,
):
    """Build a test-only graph with injectable node functions (new pipeline shape)."""
    pipeline = StateGraph(PipelineState)
    pipeline.add_node("pre_compute", pre_compute_fn)
    pipeline.add_node("identity", identity_fn)
    pipeline.add_node("adverse_media", adverse_media_fn)
    pipeline.add_node("disclosure", disclosure_fn)
    pipeline.add_node("scoring", scoring_fn)
    pipeline.add_node("gap_filler", gap_filler_fn)
    pipeline.add_node("narrative", narrative_fn)

    pipeline.add_edge(START, "pre_compute")
    pipeline.add_conditional_edges("pre_compute", route_after_precompute, {
        "scoring": "scoring",
        "identity": "identity",
    })

    # Fan-out
    pipeline.add_edge("identity", "adverse_media")
    pipeline.add_edge("identity", "disclosure")

    # Fan-in
    pipeline.add_edge("adverse_media", "scoring")
    pipeline.add_edge("disclosure", "scoring")

    # After scoring: gap_filler or narrative
    pipeline.add_conditional_edges("scoring", route_after_scoring, {
        "gap_filler": "gap_filler",
        "narrative": "narrative",
    })
    pipeline.add_edge("gap_filler", "scoring")
    pipeline.add_edge("narrative", END)

    return pipeline.compile()


class TestE2EPipeline:
    """End-to-end tests verifying graph traversal with mock node functions."""

    async def test_e2e_normal_flow(self, show_output):
        """Normal flow: pre_compute -> identity -> [adverse_media, disclosure] -> scoring (B) -> narrative."""
        call_log: list[str] = []

        async def mock_pre_compute(state):
            call_log.append("pre_compute")
            return {
                "entity_profile": {"legal_name": "Test Corp"},
                "short_circuit": False,
                "loop_count": 0,
                "metadata": {},
            }

        async def mock_identity(state):
            call_log.append("identity")
            return {
                "entity_profile": {"legal_name": "Test Corp", "lei": "ABC"},
                "identified_persons": {"d1": {"name": "J. Doe"}},
                "metadata": {"identity_timing": 2.0},
            }

        async def mock_adverse_media(state):
            call_log.append("adverse_media")
            return {
                "adverse_media_done": True,
                "adverse_media_timing": 5.0,
            }

        async def mock_disclosure(state):
            call_log.append("disclosure")
            return {
                "disclosure_done": True,
                "disclosure_timing": 3.0,
            }

        async def mock_scoring(state):
            call_log.append("scoring")
            return {
                "theme_scores": {"T1": 15.0, "T3": 10.0},
                "composite_score": 12.0,
                "confidence_grade": "B",
                "red_flags": [],
                "research_gaps": [],
            }

        async def mock_gap_filler(state):
            call_log.append("gap_filler")
            return {"metadata": {}, "loop_count": state["loop_count"] + 1}

        async def mock_narrative(state):
            call_log.append("narrative")
            return {
                "report_markdown": "# Risk Report",
                "report_json": {"overall_score": state["composite_score"]},
            }

        graph = _build_test_graph(
            mock_pre_compute, mock_identity, mock_adverse_media, mock_disclosure,
            mock_scoring, mock_gap_filler, mock_narrative,
        )
        state = initial_state("Test Corp", "BD", "textiles")
        result = await graph.ainvoke(state)

        if show_output:
            print(f"\n--- test_e2e_normal_flow ---")
            print(f"Call log: {call_log}")
            print(f"Final confidence: {result['confidence_grade']}")
            print(f"adverse_media_done: {result['adverse_media_done']}")
            print(f"disclosure_done: {result['disclosure_done']}")

        # Both adverse_media and disclosure must complete before scoring
        assert "pre_compute" in call_log
        assert "identity" in call_log
        assert "adverse_media" in call_log
        assert "disclosure" in call_log
        assert "scoring" in call_log
        assert "narrative" in call_log
        assert "gap_filler" not in call_log  # B grade -> no gap filler
        assert result["confidence_grade"] == "B"
        assert result["adverse_media_done"] is True
        assert result["disclosure_done"] is True
        assert result["report_markdown"] == "# Risk Report"

    async def test_e2e_short_circuit(self, show_output):
        """Short-circuit: pre_compute (short_circuit=True) -> scoring -> narrative."""
        call_log: list[str] = []

        async def mock_pre_compute(state):
            call_log.append("pre_compute")
            return {
                "entity_profile": {"legal_name": "Sanctioned Corp"},
                "short_circuit": True,
                "loop_count": 0,
                "metadata": {},
            }

        async def mock_identity(state):
            call_log.append("identity")
            return {}

        async def mock_adverse_media(state):
            call_log.append("adverse_media")
            return {"adverse_media_done": True, "adverse_media_timing": 0.0}

        async def mock_disclosure(state):
            call_log.append("disclosure")
            return {"disclosure_done": True, "disclosure_timing": 0.0}

        async def mock_scoring(state):
            call_log.append("scoring")
            return {
                "theme_scores": {"T2": 50.0},
                "composite_score": 50.0,
                "confidence_grade": "A",
                "red_flags": [{"id": 1}],
                "research_gaps": [],
            }

        async def mock_gap_filler(state):
            call_log.append("gap_filler")
            return {"metadata": {}, "loop_count": state["loop_count"] + 1}

        async def mock_narrative(state):
            call_log.append("narrative")
            return {"report_markdown": "# Sanctions Alert", "report_json": {}}

        graph = _build_test_graph(
            mock_pre_compute, mock_identity, mock_adverse_media, mock_disclosure,
            mock_scoring, mock_gap_filler, mock_narrative,
        )
        state = initial_state("Sanctioned Corp", "IR", "oil")
        result = await graph.ainvoke(state)

        if show_output:
            print(f"\n--- test_e2e_short_circuit ---")
            print(f"Call log: {call_log}")
            print(f"Identity/adverse_media/disclosure skipped: {'identity' not in call_log}")

        assert call_log == ["pre_compute", "scoring", "narrative"]
        assert result["confidence_grade"] == "A"

    async def test_e2e_gap_filler(self, show_output):
        """Gap-filler: scoring returns grade C with T4 gaps -> gap_filler -> scoring -> narrative."""
        call_log: list[str] = []
        scoring_calls = [0]

        async def mock_pre_compute(state):
            call_log.append("pre_compute")
            return {
                "entity_profile": {},
                "short_circuit": False,
                "loop_count": 0,
                "metadata": {},
            }

        async def mock_identity(state):
            call_log.append("identity")
            return {"entity_profile": {}, "identified_persons": {}, "metadata": {}}

        async def mock_adverse_media(state):
            call_log.append("adverse_media")
            return {"adverse_media_done": True, "adverse_media_timing": 2.0}

        async def mock_disclosure(state):
            call_log.append("disclosure")
            return {"disclosure_done": True, "disclosure_timing": 1.0}

        async def mock_scoring(state):
            scoring_calls[0] += 1
            call_log.append(f"scoring_{scoring_calls[0]}")
            if scoring_calls[0] == 1:
                # First scoring: grade C with fillable gap
                return {
                    "theme_scores": {"T1": 20.0},
                    "composite_score": 20.0,
                    "confidence_grade": "C",
                    "red_flags": [],
                    "research_gaps": ["T4_INCIDENT: no environmental data"],
                }
            # Second scoring after gap-filler: grade B
            return {
                "theme_scores": {"T1": 20.0, "T4": 10.0},
                "composite_score": 18.0,
                "confidence_grade": "B",
                "red_flags": [],
                "research_gaps": [],
            }

        async def mock_gap_filler(state):
            call_log.append("gap_filler")
            return {"metadata": {}, "loop_count": state["loop_count"] + 1}

        async def mock_narrative(state):
            call_log.append("narrative")
            return {"report_markdown": "# Full Report", "report_json": {}}

        graph = _build_test_graph(
            mock_pre_compute, mock_identity, mock_adverse_media, mock_disclosure,
            mock_scoring, mock_gap_filler, mock_narrative,
        )
        state = initial_state("Gap Corp", "BD", "textiles")
        result = await graph.ainvoke(state)

        if show_output:
            print(f"\n--- test_e2e_gap_filler ---")
            print(f"Call log: {call_log}")
            print(f"Scoring called {scoring_calls[0]} times")
            print(f"Final confidence: {result['confidence_grade']}")

        assert "gap_filler" in call_log
        assert scoring_calls[0] == 2
        assert result["confidence_grade"] == "B"

    async def test_e2e_gap_filler_skipped_t1_only(self, show_output):
        """T1-only gaps: scoring returns grade C with only T1 gaps -> narrative (gap_filler skipped)."""
        call_log: list[str] = []

        async def mock_pre_compute(state):
            call_log.append("pre_compute")
            return {
                "entity_profile": {},
                "short_circuit": False,
                "loop_count": 0,
                "metadata": {},
            }

        async def mock_identity(state):
            call_log.append("identity")
            return {"entity_profile": {}, "identified_persons": {}, "metadata": {}}

        async def mock_adverse_media(state):
            call_log.append("adverse_media")
            return {"adverse_media_done": True, "adverse_media_timing": 1.0}

        async def mock_disclosure(state):
            call_log.append("disclosure")
            return {"disclosure_done": True, "disclosure_timing": 1.0}

        async def mock_scoring(state):
            call_log.append("scoring")
            return {
                "theme_scores": {"T1": 30.0},
                "composite_score": 30.0,
                "confidence_grade": "C",
                "red_flags": [],
                "research_gaps": ["T1_NO_BO: missing beneficial owners"],
            }

        async def mock_gap_filler(state):
            call_log.append("gap_filler")
            return {"metadata": {}, "loop_count": state["loop_count"] + 1}

        async def mock_narrative(state):
            call_log.append("narrative")
            return {"report_markdown": "# Limited Report", "report_json": {}}

        graph = _build_test_graph(
            mock_pre_compute, mock_identity, mock_adverse_media, mock_disclosure,
            mock_scoring, mock_gap_filler, mock_narrative,
        )
        state = initial_state("T1 Corp", "US", "tech")
        result = await graph.ainvoke(state)

        if show_output:
            print(f"\n--- test_e2e_gap_filler_skipped_t1_only ---")
            print(f"Call log: {call_log}")
            print(f"Gap filler skipped: {'gap_filler' not in call_log}")
            print(f"Final confidence: {result['confidence_grade']}")

        assert "gap_filler" not in call_log
        assert result["confidence_grade"] == "C"
        assert result["research_gaps"] == ["T1_NO_BO: missing beneficial owners"]

    async def test_e2e_parallel_both_complete(self, show_output):
        """Verify both adverse_media and disclosure complete before scoring runs."""
        call_log: list[str] = []
        scoring_state_snapshot: dict = {}

        async def mock_pre_compute(state):
            call_log.append("pre_compute")
            return {
                "entity_profile": {},
                "short_circuit": False,
                "loop_count": 0,
                "metadata": {},
            }

        async def mock_identity(state):
            call_log.append("identity")
            return {"entity_profile": {}, "identified_persons": {}, "metadata": {}}

        async def mock_adverse_media(state):
            call_log.append("adverse_media")
            return {"adverse_media_done": True, "adverse_media_timing": 5.0}

        async def mock_disclosure(state):
            call_log.append("disclosure")
            return {"disclosure_done": True, "disclosure_timing": 3.0}

        async def mock_scoring(state):
            call_log.append("scoring")
            # Capture state at scoring time to verify fan-in
            scoring_state_snapshot.update({
                "adverse_media_done": state.get("adverse_media_done"),
                "disclosure_done": state.get("disclosure_done"),
                "adverse_media_timing": state.get("adverse_media_timing"),
                "disclosure_timing": state.get("disclosure_timing"),
            })
            return {
                "theme_scores": {},
                "composite_score": 10.0,
                "confidence_grade": "A",
                "red_flags": [],
                "research_gaps": [],
            }

        async def mock_gap_filler(state):
            call_log.append("gap_filler")
            return {"metadata": {}, "loop_count": state["loop_count"] + 1}

        async def mock_narrative(state):
            call_log.append("narrative")
            return {"report_markdown": "# Done", "report_json": {}}

        graph = _build_test_graph(
            mock_pre_compute, mock_identity, mock_adverse_media, mock_disclosure,
            mock_scoring, mock_gap_filler, mock_narrative,
        )
        state = initial_state("Parallel Corp", "CN", "electronics")
        result = await graph.ainvoke(state)

        if show_output:
            print(f"\n--- test_e2e_parallel_both_complete ---")
            print(f"Call log: {call_log}")
            print(f"Scoring saw adverse_media_done: {scoring_state_snapshot['adverse_media_done']}")
            print(f"Scoring saw disclosure_done: {scoring_state_snapshot['disclosure_done']}")
            print(f"Scoring saw adverse_media_timing: {scoring_state_snapshot['adverse_media_timing']}")
            print(f"Scoring saw disclosure_timing: {scoring_state_snapshot['disclosure_timing']}")

        # Both parallel agents completed before scoring
        assert scoring_state_snapshot["adverse_media_done"] is True
        assert scoring_state_snapshot["disclosure_done"] is True
        assert scoring_state_snapshot["adverse_media_timing"] == 5.0
        assert scoring_state_snapshot["disclosure_timing"] == 3.0
        # Scoring ran after both
        scoring_idx = call_log.index("scoring")
        assert call_log.index("adverse_media") < scoring_idx
        assert call_log.index("disclosure") < scoring_idx

    async def test_e2e_with_real_build_graph(self, show_output):
        """Verify real build_graph compiles and routes correctly with patched wrappers."""
        call_log: list[str] = []

        async def mock_pre_compute(state, *, assessment_store=None, reference_data=None, http_client=None, run_context=None, event_sink=None):
            call_log.append("pre_compute")
            return {
                "entity_profile": {"legal_name": "Real Graph Corp"},
                "short_circuit": False,
                "loop_count": 0,
                "metadata": {},
            }

        async def mock_identity(state, *, toolsets=None, assessment_store=None, llm_factory=None, http_client=None, run_context=None, event_sink=None):
            call_log.append("identity")
            return {
                "entity_profile": {"legal_name": "Real Graph Corp"},
                "identified_persons": {},
                "metadata": {"identity_timing": 1.0},
            }

        async def mock_adverse_media(state, *, toolsets=None, assessment_store=None, llm_factory=None, run_context=None, event_sink=None):
            call_log.append("adverse_media")
            return {"adverse_media_done": True, "adverse_media_timing": 2.0}

        async def mock_disclosure(state, *, toolsets=None, assessment_store=None, llm_factory=None, run_context=None, event_sink=None):
            call_log.append("disclosure")
            return {"disclosure_done": True, "disclosure_timing": 1.5}

        async def mock_scoring(state, *, toolsets=None, assessment_store=None, llm_factory=None, run_context=None, event_sink=None):
            call_log.append("scoring")
            return {
                "theme_scores": {"T1": 10.0},
                "composite_score": 10.0,
                "confidence_grade": "A",
                "red_flags": [],
                "research_gaps": [],
            }

        async def mock_gap_filler(state, *, toolsets=None, assessment_store=None, llm_factory=None, run_context=None, event_sink=None):
            call_log.append("gap_filler")
            return {"metadata": {}, "loop_count": state["loop_count"] + 1}

        async def mock_narrative(state, *, toolsets=None, assessment_store=None, llm_factory=None, run_context=None, event_sink=None):
            call_log.append("narrative")
            return {"report_markdown": "# Report", "report_json": {}}

        with (
            patch("srmf.agents.graph.run_pre_compute", mock_pre_compute),
            patch("srmf.agents.graph.run_identity", mock_identity),
            patch("srmf.agents.graph.run_adverse_media", mock_adverse_media),
            patch("srmf.agents.graph.run_disclosure", mock_disclosure),
            patch("srmf.agents.graph.run_scoring", mock_scoring),
            patch("srmf.agents.graph.run_gap_filler", mock_gap_filler),
            patch("srmf.agents.graph.run_narrative", mock_narrative),
        ):
            toolsets = MagicMock()
            services = MagicMock()
            services.assessment_store = MagicMock()
            services.reference_data_provider = MagicMock()
            llm_factory = MagicMock()
            graph = build_graph(toolsets=toolsets, llm_factory=llm_factory, services=services)

            state = initial_state("Real Graph Corp", "DE", "automotive")
            result = await graph.ainvoke(state)

        if show_output:
            print(f"\n--- test_e2e_with_real_build_graph ---")
            print(f"Call log: {call_log}")
            print(f"Final confidence: {result['confidence_grade']}")
            print(f"Uses real build_graph with DI wiring")

        assert "pre_compute" in call_log
        assert "identity" in call_log
        assert "adverse_media" in call_log
        assert "disclosure" in call_log
        assert "scoring" in call_log
        assert "narrative" in call_log
        assert result["confidence_grade"] == "A"
        assert result["report_markdown"] == "# Report"
