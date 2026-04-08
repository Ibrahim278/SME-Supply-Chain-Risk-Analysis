"""Tests for parent pipeline graph compilation and structure."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from langgraph.graph.state import CompiledStateGraph

from srmf.agents.graph import build_graph
from srmf.agents.state import (
    initial_state,
    route_after_precompute,
    route_after_scoring,
)
from srmf.tools.registry import Toolsets


def _make_graph():
    """Build graph with minimal mock dependencies."""
    toolsets = Toolsets(
        identity=[], adverse_media=[], disclosure=[], gap_filler=[],
        scoring=[], narrative=[], research=[],
    )
    services = MagicMock()
    services.assessment_store = MagicMock()
    services.reference_data_provider = MagicMock()
    llm_factory = MagicMock()
    return build_graph(
        toolsets=toolsets, llm_factory=llm_factory,
        http_client=MagicMock(), services=services,
    )


class TestGraphCompilation:
    """Tests for build_graph() compilation and structure."""

    def test_graph_compiles(self, show_output):
        graph = _make_graph()

        if show_output:
            print(f"\n--- test_graph_compiles ---")
            print(f"Graph type: {type(graph).__name__}")
            print(f"Is CompiledStateGraph: {isinstance(graph, CompiledStateGraph)}")

        assert graph is not None
        assert isinstance(graph, CompiledStateGraph)

    def test_graph_has_all_nodes(self, show_output):
        """Verify all 7 nodes exist: pre_compute, identity, adverse_media, disclosure, scoring, gap_filler, narrative."""
        graph = _make_graph()
        draw = graph.get_graph()
        node_names = list(draw.nodes.keys())

        if show_output:
            print(f"\n--- test_graph_has_all_nodes ---")
            print(f"All nodes: {node_names}")

        expected = ["pre_compute", "identity", "adverse_media", "disclosure", "scoring", "gap_filler", "narrative"]
        for n in expected:
            assert n in node_names, f"Missing node: {n}"

        # Old monolithic research node should NOT be present
        assert "research" not in node_names

    def test_graph_pre_compute_is_entry(self, show_output):
        """Verify START -> pre_compute edge (pre_compute is entry point)."""
        graph = _make_graph()
        draw = graph.get_graph()
        edges = draw.edges
        edge_map = {(e.source, e.target): e.conditional for e in edges}

        if show_output:
            print(f"\n--- test_graph_pre_compute_is_entry ---")
            for e in edges:
                cond_str = " [conditional]" if e.conditional else ""
                print(f"  {e.source} -> {e.target}{cond_str}")

        # START -> pre_compute (non-conditional)
        assert ("__start__", "pre_compute") in edge_map
        assert edge_map[("__start__", "pre_compute")] is False

    def test_graph_edges_structure(self, show_output):
        """Verify the full edge structure of the new pipeline graph."""
        graph = _make_graph()
        draw = graph.get_graph()
        edges = draw.edges

        # Build lookup: (source, target) -> conditional
        edge_map = {(e.source, e.target): e.conditional for e in edges}

        if show_output:
            print(f"\n--- test_graph_edges_structure ---")
            for e in edges:
                cond_str = " [conditional]" if e.conditional else ""
                print(f"  {e.source} -> {e.target}{cond_str}")

        # START -> pre_compute (non-conditional)
        assert ("__start__", "pre_compute") in edge_map
        assert edge_map[("__start__", "pre_compute")] is False

        # pre_compute -> identity (conditional, normal path)
        assert ("pre_compute", "identity") in edge_map
        assert edge_map[("pre_compute", "identity")] is True

        # pre_compute -> scoring (conditional, short-circuit path)
        assert ("pre_compute", "scoring") in edge_map
        assert edge_map[("pre_compute", "scoring")] is True

        # Fan-out: identity -> [adverse_media, disclosure]
        assert ("identity", "adverse_media") in edge_map
        assert edge_map[("identity", "adverse_media")] is False
        assert ("identity", "disclosure") in edge_map
        assert edge_map[("identity", "disclosure")] is False

        # Fan-in: [adverse_media, disclosure] -> scoring
        assert ("adverse_media", "scoring") in edge_map
        assert edge_map[("adverse_media", "scoring")] is False
        assert ("disclosure", "scoring") in edge_map
        assert edge_map[("disclosure", "scoring")] is False

        # scoring -> gap_filler (conditional)
        assert ("scoring", "gap_filler") in edge_map
        assert edge_map[("scoring", "gap_filler")] is True

        # scoring -> narrative (conditional)
        assert ("scoring", "narrative") in edge_map
        assert edge_map[("scoring", "narrative")] is True

        # gap_filler -> scoring (feedback loop)
        assert ("gap_filler", "scoring") in edge_map
        assert edge_map[("gap_filler", "scoring")] is False

        # narrative -> END (non-conditional)
        assert ("narrative", "__end__") in edge_map
        assert edge_map[("narrative", "__end__")] is False

        # Old edges should NOT exist
        assert ("pre_compute", "research") not in edge_map
        assert ("research", "scoring") not in edge_map
        assert ("scoring", "research") not in edge_map

    def test_route_after_precompute_normal(self, show_output):
        """Verify route_after_precompute routes to identity normally."""
        state = initial_state("Acme Corp", "BD", "textiles")
        route = route_after_precompute(state)

        if show_output:
            print(f"\n--- test_route_after_precompute_normal ---")
            print(f"short_circuit=False -> {route}")

        assert route == "identity"

    def test_route_after_precompute_short_circuit(self, show_output):
        """Verify route_after_precompute routes to scoring on short-circuit."""
        state = initial_state("Sanctioned Corp", "IR", "oil")
        state["short_circuit"] = True
        route = route_after_precompute(state)

        if show_output:
            print(f"\n--- test_route_after_precompute_short_circuit ---")
            print(f"short_circuit=True -> {route}")

        assert route == "scoring"

    def test_route_after_scoring_grade_c_fillable(self, show_output):
        """C + fillable gaps -> gap_filler."""
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "C"
        state["loop_count"] = 0
        state["research_gaps"] = ["T4_INCIDENT: no environmental data"]
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_route_after_scoring_grade_c_fillable ---")
            print(f"C + T4 gaps + loop_count=0 -> {route}")

        assert route == "gap_filler"

    def test_route_after_scoring_grade_b(self, show_output):
        """B grade -> narrative."""
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "B"
        state["loop_count"] = 0
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_route_after_scoring_grade_b ---")
            print(f"B + loop_count=0 -> {route}")

        assert route == "narrative"

    def test_route_after_scoring_budget_exhausted(self, show_output):
        """C but budget exhausted -> narrative."""
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "C"
        state["loop_count"] = 2  # GRAPH_MAX_ITERATIONS
        state["research_gaps"] = ["T4_INCIDENT: gaps"]
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_route_after_scoring_budget_exhausted ---")
            print(f"C + loop_count=2 (max) -> {route}")

        assert route == "narrative"

    def test_route_after_scoring_t1_only_gaps(self, show_output):
        """C + T1-only gaps -> narrative (gap-filler can't help with identity)."""
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "C"
        state["loop_count"] = 0
        state["research_gaps"] = ["T1_NO_BO: missing beneficial owners"]
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_route_after_scoring_t1_only_gaps ---")
            print(f"C + T1-only gaps + loop_count=0 -> {route}")

        assert route == "narrative"

    def test_route_after_scoring_no_gaps(self, show_output):
        """C + no gaps -> narrative."""
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "C"
        state["loop_count"] = 0
        state["research_gaps"] = []
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_route_after_scoring_no_gaps ---")
            print(f"C + no gaps + loop_count=0 -> {route}")

        assert route == "narrative"
