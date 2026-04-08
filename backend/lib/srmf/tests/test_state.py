"""Tests for PipelineState TypedDict, initial_state(), and route_after_scoring()."""
from __future__ import annotations

import pytest

from srmf.agents.state import PipelineState, initial_state, route_after_scoring


class TestInitialState:
    """Tests for initial_state() factory function."""

    def test_creates_state_with_supplier_inputs(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")

        if show_output:
            print(f"\n--- test_creates_state_with_supplier_inputs ---")
            print(f"supplier_name: {state['supplier_name']}")
            print(f"supplier_country: {state['supplier_country']}")
            print(f"supplier_sector: {state['supplier_sector']}")

        assert state["supplier_name"] == "Acme Corp"
        assert state["supplier_country"] == "BD"
        assert state["supplier_sector"] == "textiles"

    def test_creates_state_with_empty_collections(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")

        if show_output:
            print(f"\n--- test_creates_state_with_empty_collections ---")
            print(f"findings: {state['findings']}")
            print(f"entity_profile: {state['entity_profile']}")
            print(f"identified_persons: {state['identified_persons']}")
            print(f"theme_scores: {state['theme_scores']}")
            print(f"red_flags: {state['red_flags']}")
            print(f"research_gaps: {state['research_gaps']}")

        assert state["findings"] == {}
        assert state["entity_profile"] == {}
        assert state["identified_persons"] == {}
        assert state["theme_scores"] == {}
        assert state["red_flags"] == []
        assert state["research_gaps"] == []

    def test_creates_state_with_zero_defaults(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")

        if show_output:
            print(f"\n--- test_creates_state_with_zero_defaults ---")
            print(f"composite_score: {state['composite_score']}")
            print(f"confidence_grade: {state['confidence_grade']!r}")
            print(f"loop_count: {state['loop_count']}")
            print(f"report_markdown: {state['report_markdown']!r}")
            print(f"report_json: {state['report_json']}")

        assert state["composite_score"] == 0.0
        assert state["confidence_grade"] == ""
        assert state["loop_count"] == 0
        assert state["report_markdown"] == ""
        assert state["report_json"] == {}

    def test_creates_state_with_metadata(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")

        if show_output:
            print(f"\n--- test_creates_state_with_metadata ---")
            print(f"metadata: {state['metadata']}")

        assert state["metadata"] == {"failed_sources": [], "timing": {}}


class TestRouteAfterScoring:
    """Tests for route_after_scoring() conditional router."""

    def test_low_confidence_fillable_gaps_returns_gap_filler(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "C"
        state["loop_count"] = 0
        state["research_gaps"] = ["T4_INCIDENT: no environmental data"]
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_low_confidence_fillable_gaps_returns_gap_filler ---")
            print(f"confidence_grade: {state['confidence_grade']}, loop_count: {state['loop_count']}")
            print(f"research_gaps: {state['research_gaps']}")
            print(f"route: {route}")

        assert route == "gap_filler"

    def test_low_confidence_no_gaps_returns_narrative(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "C"
        state["loop_count"] = 0
        state["research_gaps"] = []
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_low_confidence_no_gaps_returns_narrative ---")
            print(f"confidence_grade: {state['confidence_grade']}, loop_count: {state['loop_count']}")
            print(f"route: {route}")

        assert route == "narrative"

    def test_low_confidence_t1_only_gaps_returns_narrative(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "C"
        state["loop_count"] = 0
        state["research_gaps"] = ["T1_NO_BO: missing beneficial owners"]
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_low_confidence_t1_only_gaps_returns_narrative ---")
            print(f"confidence_grade: {state['confidence_grade']}, loop_count: {state['loop_count']}")
            print(f"research_gaps: {state['research_gaps']}")
            print(f"route: {route}")

        assert route == "narrative"

    def test_low_confidence_below_max_fillable_returns_gap_filler(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "C"
        state["loop_count"] = 1
        state["research_gaps"] = ["T7_NO_POLICY: missing policies"]
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_low_confidence_below_max_fillable_returns_gap_filler ---")
            print(f"confidence_grade: {state['confidence_grade']}, loop_count: {state['loop_count']}")
            print(f"route: {route}")

        assert route == "gap_filler"

    def test_low_confidence_at_max_returns_narrative(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "C"
        state["loop_count"] = 2  # GRAPH_MAX_ITERATIONS = 2
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_low_confidence_at_max_returns_narrative ---")
            print(f"confidence_grade: {state['confidence_grade']}, loop_count: {state['loop_count']}")
            print(f"route: {route}")

        assert route == "narrative"

    def test_medium_confidence_returns_narrative(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "B"
        state["loop_count"] = 0
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_medium_confidence_returns_narrative ---")
            print(f"confidence_grade: {state['confidence_grade']}, loop_count: {state['loop_count']}")
            print(f"route: {route}")

        assert route == "narrative"

    def test_high_confidence_returns_narrative(self, show_output):
        state = initial_state("Acme Corp", "BD", "textiles")
        state["confidence_grade"] = "A"
        state["loop_count"] = 0
        route = route_after_scoring(state)

        if show_output:
            print(f"\n--- test_high_confidence_returns_narrative ---")
            print(f"confidence_grade: {state['confidence_grade']}, loop_count: {state['loop_count']}")
            print(f"route: {route}")

        assert route == "narrative"


class TestAsyncSupport:
    """Verify pytest async tests run with asyncio_mode = auto."""

    async def test_async_test_runs(self):
        """This test verifies async tests run without @pytest.mark.asyncio."""
        state = initial_state("Test", "US", "tech")
        assert state["supplier_name"] == "Test"
