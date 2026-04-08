"""Tests for the gap-filler sub-agent wrapper."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from srmf.agents.gap_filler_agent import run_gap_filler, _translate_gaps
from srmf.agents.state import initial_state
from srmf.tools.registry import Toolsets


def _make_toolsets():
    return Toolsets(
        identity=[], adverse_media=[], disclosure=[], gap_filler=[],
        scoring=[], narrative=[], research=[],
    )


_RF_DATA = {
    "themes": {
        "T3": {
            "name": "Labour & Human Rights",
            "description": "DOL ILAB lists, TIP tier, forced/child labour",
            "indicators": [
                {"id": "T3_ALLEGATION", "description": "Credible forced/child labour allegation"},
                {"id": "T3_MITIGATING", "description": "Has policy + supplier code + grievance channel"},
            ],
        },
        "T4": {
            "name": "Environment",
            "description": "Sector base risk, environmental permits, incidents, EPI",
            "indicators": [
                {"id": "T4_INCIDENT", "description": "Credible environmental incident"},
                {"id": "T4_SECTOR_BASE", "description": "High-risk sector base"},
            ],
        },
        "T7": {
            "name": "Disclosure & Transparency",
            "description": "Policies, certifications, modern slavery statements",
            "indicators": [
                {"id": "T7_NO_POLICY", "description": "Missing formal policies"},
            ],
        },
    },
}


def _make_store():
    store = AsyncMock()
    store.fetch_all.return_value = {}
    store.entity_profile.return_value = {"legal_name": "Test Corp"}
    return store


def _make_run_context():
    """Build a mock run_context with risk_framework for gap translation."""
    rf_mock = MagicMock()
    rf_mock._data = _RF_DATA
    config_snapshot = MagicMock()
    config_snapshot.risk_framework = rf_mock
    run_context = MagicMock()
    run_context.config_snapshot = config_snapshot
    run_context.prompt_snapshot = None
    return run_context


class TestGapFillerAgent:

    @patch("srmf.agents.gap_filler_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_gap_filler_happy_path(self, mock_runner_run, show_output):
        """Verify run_gap_filler calls AgentRunner and returns correct dict."""
        state = initial_state("Gap Corp", "BD", "textiles")
        state["research_gaps"] = ["T4_INCIDENT: no environmental data"]
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        result = await run_gap_filler(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        if show_output:
            print(f"\n--- test_gap_filler_happy_path ---")
            print(f"AgentRunner.run called: {mock_runner_run.called}")
            print(f"Spec name: {mock_runner_run.call_args[0][0].name}")
            print(f"Result keys: {sorted(result.keys())}")
            print(f"Loop count: {result['loop_count']}")

        assert mock_runner_run.called
        spec = mock_runner_run.call_args[0][0]
        assert spec.name == "gap_filler"
        assert "metadata" in result
        assert "gap_filler_timing" in result["metadata"]
        assert result["loop_count"] == 1  # state starts at 0

    @patch("srmf.agents.gap_filler_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_gap_filler_reads_from_store(self, mock_runner_run, show_output):
        """Verify gap_filler uses run_context for risk_framework and build_initial reads findings."""
        state = initial_state("Store Corp", "US", "tech")
        state["research_gaps"] = ["T7_NO_POLICY: missing policies"]
        store = _make_store()
        run_context = _make_run_context()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        # Make AgentRunner.run call build_initial to exercise store reads
        async def call_build_initial(spec, ctx):
            await spec.build_initial(ctx)

        mock_runner_run.side_effect = call_build_initial

        await run_gap_filler(
            state, toolsets=toolsets, assessment_store=store,
            llm_factory=llm_factory, run_context=run_context,
        )

        if show_output:
            print(f"\n--- test_gap_filler_reads_from_store ---")
            print(f"store.fetch_all called: {store.fetch_all.called}")
            print(f"store.entity_profile called: {store.entity_profile.called}")

        store.fetch_all.assert_called()
        store.entity_profile.assert_called()

    def test_gap_filler_translates_theme_ids(self, show_output):
        """Verify _translate_gaps converts indicator IDs to natural language."""
        framework_data = {
            "themes": {
                "T3": {
                    "name": "Labour & Human Rights",
                    "description": "DOL ILAB lists, TIP tier",
                    "indicators": [
                        {"id": "T3_ALLEGATION", "description": "Credible forced/child labour allegation"},
                    ],
                },
                "T4": {
                    "name": "Environment",
                    "description": "Environmental risk",
                    "indicators": [
                        {"id": "T4_INCIDENT", "description": "Credible environmental incident"},
                    ],
                },
                "T7": {
                    "name": "Disclosure & Transparency",
                    "description": "Policies, certifications",
                    "indicators": [
                        {"id": "T7_NO_POLICY", "description": "Missing formal policies"},
                    ],
                },
            },
        }

        gaps = [
            "T4_INCIDENT: no entity-level environmental data",
            "T7_NO_POLICY: missing policies",
            "unknown_gap: something else",
        ]
        translated = _translate_gaps(gaps, framework_data)

        if show_output:
            print(f"\n--- test_gap_filler_translates_theme_ids ---")
            for orig, trans in zip(gaps, translated):
                print(f"  {orig} -> {trans}")

        assert "Credible environmental incident" in translated[0]
        assert "T4_INCIDENT" in translated[0]
        assert "no entity-level environmental data" in translated[0]

        assert "Missing formal policies" in translated[1]
        assert "T7_NO_POLICY" in translated[1]

        # Unknown gap preserved as-is
        assert translated[2] == "unknown_gap: something else"

    @patch("srmf.agents.gap_filler_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_gap_filler_increments_loop_count(self, mock_runner_run, show_output):
        """Verify gap_filler increments loop_count."""
        state = initial_state("Loop Corp", "CN", "mining")
        state["loop_count"] = 1
        state["research_gaps"] = ["T3_ALLEGATION: missing data"]
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        result = await run_gap_filler(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        if show_output:
            print(f"\n--- test_gap_filler_increments_loop_count ---")
            print(f"Input loop_count: 1")
            print(f"Output loop_count: {result['loop_count']}")

        assert result["loop_count"] == 2
