"""Tests for the adverse media sub-agent wrapper."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from srmf.agents.adverse_media_agent import run_adverse_media
from srmf.agents.state import initial_state
from srmf.tools.registry import Toolsets


def _make_toolsets():
    return Toolsets(
        identity=[], adverse_media=[], disclosure=[], gap_filler=[],
        scoring=[], narrative=[], research=[],
    )


def _make_store():
    store = AsyncMock()
    store.fetch_all.return_value = {}
    store.entity_profile.return_value = {"legal_name": "Test Corp"}
    return store


class TestAdverseMediaAgent:

    @patch("srmf.agents.adverse_media_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_adverse_media_happy_path(self, mock_runner_run, show_output):
        """Verify run_adverse_media calls AgentRunner and returns correct dict."""
        state = initial_state("Test Corp", "BD", "textiles")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        result = await run_adverse_media(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        if show_output:
            print(f"\n--- test_adverse_media_happy_path ---")
            print(f"AgentRunner.run called: {mock_runner_run.called}")
            print(f"Spec name: {mock_runner_run.call_args[0][0].name}")
            print(f"Result: {result}")

        assert mock_runner_run.called
        spec = mock_runner_run.call_args[0][0]
        assert spec.name == "adverse_media"
        assert result["adverse_media_done"] is True
        assert isinstance(result["adverse_media_timing"], float)

    @patch("srmf.agents.adverse_media_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_adverse_media_returns_only_unique_keys(self, mock_runner_run, show_output):
        """Verify adverse_media returns ONLY its unique state keys -- no shared keys."""
        state = initial_state("Unique Corp", "CN", "mining")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        result = await run_adverse_media(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        allowed_keys = {"adverse_media_done", "adverse_media_timing"}
        actual_keys = set(result.keys())

        if show_output:
            print(f"\n--- test_adverse_media_returns_only_unique_keys ---")
            print(f"Allowed keys: {sorted(allowed_keys)}")
            print(f"Actual keys: {sorted(actual_keys)}")
            print(f"Extra keys: {actual_keys - allowed_keys}")

        assert actual_keys == allowed_keys, (
            f"adverse_media returned unexpected keys: {actual_keys - allowed_keys}"
        )

    @patch("srmf.agents.adverse_media_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_adverse_media_reads_from_store(self, mock_runner_run, show_output):
        """Verify adverse_media build_initial reads findings summary from store."""
        state = initial_state("Store Corp", "BR", "agriculture")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        # Make AgentRunner.run call build_initial to exercise store reads
        async def call_build_initial(spec, ctx):
            await spec.build_initial(ctx)

        mock_runner_run.side_effect = call_build_initial

        await run_adverse_media(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        if show_output:
            print(f"\n--- test_adverse_media_reads_from_store ---")
            print(f"store.all called: {store.all.called}")
            print(f"store.entity_profile called: {store.entity_profile.called}")

        # build_findings_summary reads findings and entity_profile from store
        store.fetch_all.assert_called()
        store.entity_profile.assert_called()
