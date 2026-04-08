"""Tests for the disclosure sub-agent wrapper."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from srmf.agents.disclosure_agent import run_disclosure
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


class TestDisclosureAgent:

    @patch("srmf.agents.disclosure_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_disclosure_happy_path(self, mock_runner_run, show_output):
        """Verify run_disclosure calls AgentRunner and returns correct dict."""
        state = initial_state("Test Corp", "BD", "textiles")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        result = await run_disclosure(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        if show_output:
            print(f"\n--- test_disclosure_happy_path ---")
            print(f"AgentRunner.run called: {mock_runner_run.called}")
            print(f"Spec name: {mock_runner_run.call_args[0][0].name}")
            print(f"Result: {result}")

        assert mock_runner_run.called
        spec = mock_runner_run.call_args[0][0]
        assert spec.name == "disclosure"
        assert result["disclosure_done"] is True
        assert isinstance(result["disclosure_timing"], float)

    @patch("srmf.agents.disclosure_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_disclosure_returns_only_unique_keys(self, mock_runner_run, show_output):
        """Verify disclosure returns ONLY its unique state keys -- no shared keys."""
        state = initial_state("Unique Corp", "TW", "electronics")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        result = await run_disclosure(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        allowed_keys = {"disclosure_done", "disclosure_timing"}
        actual_keys = set(result.keys())

        if show_output:
            print(f"\n--- test_disclosure_returns_only_unique_keys ---")
            print(f"Allowed keys: {sorted(allowed_keys)}")
            print(f"Actual keys: {sorted(actual_keys)}")
            print(f"Extra keys: {actual_keys - allowed_keys}")

        assert actual_keys == allowed_keys, (
            f"disclosure returned unexpected keys: {actual_keys - allowed_keys}"
        )

    @patch("srmf.agents.disclosure_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_disclosure_reads_from_store(self, mock_runner_run, show_output):
        """Verify disclosure build_initial reads findings summary from store."""
        state = initial_state("Store Corp", "GB", "finance")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        # Make AgentRunner.run call build_initial to exercise store reads
        async def call_build_initial(spec, ctx):
            await spec.build_initial(ctx)

        mock_runner_run.side_effect = call_build_initial

        await run_disclosure(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        if show_output:
            print(f"\n--- test_disclosure_reads_from_store ---")
            print(f"store.all called: {store.all.called}")
            print(f"store.entity_profile called: {store.entity_profile.called}")

        store.fetch_all.assert_called()
        store.entity_profile.assert_called()
