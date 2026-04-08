"""Tests for pre-compute node -- deterministic lookups before LLM agents."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from srmf.agents.pre_compute import run_pre_compute
from srmf.agents.state import initial_state


def _make_run_context():
    """Build a mock RunContext with a source catalog for build_finding_record."""
    catalog = MagicMock()
    catalog.source.return_value = {"kind": "local_snapshot", "tier": 1}
    catalog.source_tier.return_value = 1
    config_snapshot = MagicMock()
    config_snapshot.source_catalog = catalog
    run_context = MagicMock()
    run_context.config_snapshot = config_snapshot
    return run_context


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_assessment_store():
    """Build a mock AssessmentStore with all required methods."""
    store = AsyncMock()

    # Pipeline input
    store.save_pipeline_input = AsyncMock()

    # Entity profile
    store.save_entity_profile = AsyncMock()
    store.entity_profile = AsyncMock(return_value=None)

    # Persist / fetch
    store.persist = AsyncMock()
    store.fetch_all = AsyncMock(return_value={})
    store.fetch = AsyncMock(return_value=None)

    return store


def _make_ref_data():
    """Build a mock ReferenceDataProvider with country data indexes."""
    ref_data = AsyncMock()

    cpi_data = MagicMock()
    cpi_data.latest.return_value = {"score": 35, "rank": 150, "year": 2023}
    ref_data.cpi = AsyncMock(return_value=cpi_data)

    epi_idx = MagicMock()
    epi_idx.score.return_value = 40.5
    ref_data.epi = AsyncMock(return_value=epi_idx)

    ituc_idx = MagicMock()
    ituc_idx.rating.return_value = 4
    ref_data.ituc = AsyncMock(return_value=ituc_idx)

    gsi_idx = MagicMock()
    gsi_idx.prevalence.return_value = 7.2
    ref_data.gsi = AsyncMock(return_value=gsi_idx)

    tip_idx = MagicMock()
    tip_idx.tier.return_value = "Tier 2"
    ref_data.tip = AsyncMock(return_value=tip_idx)

    wgi_idx = MagicMock()
    wgi_idx.wgi_avg.return_value = -0.35
    ref_data.wgi = AsyncMock(return_value=wgi_idx)

    cl_idx = MagicMock()
    cl_idx.rate.return_value = 12.5
    ref_data.child_labor = AsyncMock(return_value=cl_idx)

    return ref_data


def _make_resolution_result(
    *,
    lei: str = "549300ABC123",
    legal_name: str = "TestCo Ltd",
    matches: list | None = None,
    failed_sources: list | None = None,
):
    """Build a mock EntityResolutionResult."""
    result = MagicMock()
    result.profile.lei = lei
    result.profile.legal_name = legal_name
    result.profile.resolution_depth = "lei" if lei else "name_only"
    result.profile.model_dump.return_value = {
        "lei": lei,
        "legal_name": legal_name,
        "resolution_depth": "lei" if lei else "name_only",
        "screening": None,
    }
    result.failed_sources = failed_sources or []

    if matches is not None:
        screening = MagicMock()
        screening.matches = matches
        result.profile.screening = screening
    else:
        result.profile.screening = None

    return result


def _make_opensanctions_match(
    *,
    name: str = "TestCo Sanctioned",
    score: float = 0.85,
    match_status: str = "confirmed",
    topics: list[str] | None = None,
    datasets: list[str] | None = None,
    opensanctions_id: str = "abc123",
):
    """Build a mock OpenSanctions screening match."""
    m = MagicMock()
    m.name = name
    m.score = score
    m.match_status = match_status
    m.topics = topics or ["sanction"]
    m.datasets = datasets or ["us_ofac_sdn"]
    m.opensanctions_id = opensanctions_id
    return m


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestPreCompute:

    @pytest.mark.asyncio
    async def test_pre_compute_normal_path(self, show_output):
        """Normal path: entity resolved, country data persisted, no short-circuit."""
        store = _make_assessment_store()
        ref_data = _make_ref_data()
        state = initial_state("TestCo", "BD", "textiles")
        resolution = _make_resolution_result()

        with patch("srmf.agents.pre_compute.resolve_entity", new_callable=AsyncMock) as mock_resolve, \
             patch("srmf.agents.pre_compute.load_entity_resolution_config") as mock_config:
            mock_config.return_value = MagicMock(orchestration_mode="orchestrator")
            mock_resolve.return_value = resolution

            result = await run_pre_compute(state, assessment_store=store, reference_data=ref_data, http_client=AsyncMock(), run_context=_make_run_context())

        if show_output:
            print(f"\n--- test_pre_compute_normal_path ---")
            print(f"short_circuit: {result['short_circuit']}")
            print(f"entity_profile lei: {result['entity_profile'].get('lei')}")
            print(f"persist calls: {store.persist.call_count}")

        assert result["short_circuit"] is False
        assert result["entity_profile"]["lei"] == "549300ABC123"
        # Pipeline input + GLEIF finding + 3 country findings = 4+ persist calls
        assert store.persist.call_count >= 4
        assert store.save_entity_profile.call_count == 1

    @pytest.mark.asyncio
    async def test_pre_compute_short_circuit(self, show_output):
        """Single exact sanctions match (score >= 99) triggers short-circuit."""
        store = _make_assessment_store()
        ref_data = _make_ref_data()
        state = initial_state("Sanctioned Corp", "IR", "oil")
        match = _make_opensanctions_match(score=0.99, match_status="confirmed", topics=["sanction"])
        resolution = _make_resolution_result(matches=[match])

        with patch("srmf.agents.pre_compute.resolve_entity", new_callable=AsyncMock) as mock_resolve, \
             patch("srmf.agents.pre_compute.load_entity_resolution_config") as mock_config:
            mock_config.return_value = MagicMock(orchestration_mode="orchestrator")
            mock_resolve.return_value = resolution

            result = await run_pre_compute(state, assessment_store=store, reference_data=ref_data, http_client=AsyncMock(), run_context=_make_run_context())

        if show_output:
            print(f"\n--- test_pre_compute_short_circuit ---")
            print(f"short_circuit: {result['short_circuit']}")

        assert result["short_circuit"] is True

    @pytest.mark.asyncio
    async def test_pre_compute_opensanctions_down(self, show_output):
        """OpenSanctions unreachable: failed_sources includes 'opensanctions', pipeline continues."""
        store = _make_assessment_store()
        ref_data = _make_ref_data()
        state = initial_state("TestCo", "US", "tech")
        resolution = _make_resolution_result(
            lei="549300XYZ789",
            failed_sources=["opensanctions"],
        )

        with patch("srmf.agents.pre_compute.resolve_entity", new_callable=AsyncMock) as mock_resolve, \
             patch("srmf.agents.pre_compute.load_entity_resolution_config") as mock_config:
            mock_config.return_value = MagicMock(orchestration_mode="orchestrator")
            mock_resolve.return_value = resolution

            result = await run_pre_compute(state, assessment_store=store, reference_data=ref_data, http_client=AsyncMock(), run_context=_make_run_context())

        if show_output:
            print(f"\n--- test_pre_compute_opensanctions_down ---")
            print(f"failed_sources: {result['metadata']['failed_sources']}")
            print(f"short_circuit: {result['short_circuit']}")

        assert "opensanctions" in result["metadata"]["failed_sources"]
        assert result["short_circuit"] is False
        # Verify failed_sources persisted to store
        store.persist.assert_any_call("failed_sources", "opensanctions", {
            "source": "opensanctions",
            "reason": "unreachable",
        })

    @pytest.mark.asyncio
    async def test_pre_compute_country_data_missing(self, show_output):
        """Country data missing: skipped gracefully, no error."""
        store = _make_assessment_store()
        ref_data = _make_ref_data()
        # Make all country fetchers return None
        ref_data.cpi.return_value = MagicMock(latest=MagicMock(return_value=None))
        ref_data.epi.return_value = MagicMock(score=MagicMock(return_value=None))
        ref_data.ituc.return_value = MagicMock(rating=MagicMock(return_value=None))
        ref_data.gsi.return_value = MagicMock(prevalence=MagicMock(return_value=None))
        ref_data.tip.return_value = MagicMock(tier=MagicMock(return_value=None))
        ref_data.wgi.return_value = MagicMock(wgi_avg=MagicMock(return_value=None))
        ref_data.child_labor.return_value = MagicMock(rate=MagicMock(return_value=None))

        state = initial_state("TestCo", "XX", "tech")

        with patch("srmf.agents.pre_compute.resolve_entity", new_callable=AsyncMock) as mock_resolve, \
             patch("srmf.agents.pre_compute.load_entity_resolution_config") as mock_config:
            mock_config.return_value = MagicMock(orchestration_mode="orchestrator")
            mock_resolve.return_value = _make_resolution_result()

            result = await run_pre_compute(state, assessment_store=store, reference_data=ref_data, http_client=AsyncMock(), run_context=_make_run_context())

        if show_output:
            print(f"\n--- test_pre_compute_country_data_missing ---")
            print(f"country_count: {result['metadata']['pre_compute_country_count']}")

        assert result["metadata"]["pre_compute_country_count"] == 0

    @pytest.mark.asyncio
    async def test_pre_compute_persists_entity_profile(self, show_output):
        """Entity profile persisted via store.save_entity_profile."""
        store = _make_assessment_store()
        ref_data = _make_ref_data()
        state = initial_state("TestCo", "US", "tech")
        resolution = _make_resolution_result(lei="549300ABC123", legal_name="TestCo Ltd")

        with patch("srmf.agents.pre_compute.resolve_entity", new_callable=AsyncMock) as mock_resolve, \
             patch("srmf.agents.pre_compute.load_entity_resolution_config") as mock_config:
            mock_config.return_value = MagicMock(orchestration_mode="orchestrator")
            mock_resolve.return_value = resolution

            await run_pre_compute(state, assessment_store=store, reference_data=ref_data, http_client=AsyncMock(), run_context=_make_run_context())

        if show_output:
            print(f"\n--- test_pre_compute_persists_entity_profile ---")
            print(f"save_entity_profile called: {store.save_entity_profile.call_count}")
            print(f"Profile: {store.save_entity_profile.call_args}")

        assert store.save_entity_profile.call_count == 1
        saved_profile = store.save_entity_profile.call_args[0][0]
        assert saved_profile["lei"] == "549300ABC123"

    @pytest.mark.asyncio
    async def test_pre_compute_persists_gleif_finding(self, show_output):
        """GLEIF LEI finding persisted to store."""
        store = _make_assessment_store()
        ref_data = _make_ref_data()
        state = initial_state("TestCo", "US", "tech")
        resolution = _make_resolution_result(lei="549300ABC123")

        with patch("srmf.agents.pre_compute.resolve_entity", new_callable=AsyncMock) as mock_resolve, \
             patch("srmf.agents.pre_compute.load_entity_resolution_config") as mock_config:
            mock_config.return_value = MagicMock(orchestration_mode="orchestrator")
            mock_resolve.return_value = resolution

            await run_pre_compute(state, assessment_store=store, reference_data=ref_data, http_client=AsyncMock(), run_context=_make_run_context())

        if show_output:
            print(f"\n--- test_pre_compute_persists_gleif_finding ---")
            gleif_calls = [
                c for c in store.persist.call_args_list
                if len(c[0]) >= 2 and c[0][1] == "gleif_lei"
            ]
            print(f"GLEIF persist calls: {len(gleif_calls)}")

        # Check gleif_lei finding persisted
        gleif_calls = [
            c for c in store.persist.call_args_list
            if len(c[0]) >= 2 and c[0][1] == "gleif_lei"
        ]
        assert len(gleif_calls) == 1

    @pytest.mark.asyncio
    async def test_pre_compute_persists_opensanctions_findings(self, show_output):
        """OpenSanctions screening findings persisted to store for each match."""
        store = _make_assessment_store()
        ref_data = _make_ref_data()
        state = initial_state("TestCo", "US", "tech")
        matches = [
            _make_opensanctions_match(name="TestCo SDN", score=0.85, topics=["sanction"]),
            _make_opensanctions_match(name="TestCo PEP", score=0.72, topics=["role.pep"]),
        ]
        resolution = _make_resolution_result(matches=matches)

        with patch("srmf.agents.pre_compute.resolve_entity", new_callable=AsyncMock) as mock_resolve, \
             patch("srmf.agents.pre_compute.load_entity_resolution_config") as mock_config:
            mock_config.return_value = MagicMock(orchestration_mode="orchestrator")
            mock_resolve.return_value = resolution

            await run_pre_compute(state, assessment_store=store, reference_data=ref_data, http_client=AsyncMock(), run_context=_make_run_context())

        if show_output:
            print(f"\n--- test_pre_compute_persists_opensanctions_findings ---")
            opensanctions_calls = [
                c for c in store.persist.call_args_list
                if len(c[0]) >= 2 and str(c[0][1]).startswith("opensanctions_")
            ]
            print(f"OpenSanctions persist calls: {len(opensanctions_calls)}")
            for c in opensanctions_calls:
                print(f"  {c[0][1]}")

        opensanctions_calls = [
            c for c in store.persist.call_args_list
            if len(c[0]) >= 2 and str(c[0][1]).startswith("opensanctions_")
        ]
        assert len(opensanctions_calls) == 2

    @pytest.mark.asyncio
    async def test_pre_compute_entity_resolution_total_failure(self, show_output):
        """Total entity resolution failure: pipeline continues with failed_sources."""
        store = _make_assessment_store()
        ref_data = _make_ref_data()
        state = initial_state("TestCo", "US", "tech")

        with patch("srmf.agents.pre_compute.resolve_entity", new_callable=AsyncMock) as mock_resolve, \
             patch("srmf.agents.pre_compute.load_entity_resolution_config") as mock_config:
            mock_config.return_value = MagicMock(orchestration_mode="orchestrator")
            mock_resolve.side_effect = httpx.ConnectError("connection refused")

            result = await run_pre_compute(state, assessment_store=store, reference_data=ref_data, http_client=AsyncMock(), run_context=_make_run_context())

        if show_output:
            print(f"\n--- test_pre_compute_entity_resolution_total_failure ---")
            print(f"failed_sources: {result['metadata']['failed_sources']}")
            print(f"short_circuit: {result['short_circuit']}")

        assert "gleif" in result["metadata"]["failed_sources"]
        assert "opensanctions" in result["metadata"]["failed_sources"]
        assert result["short_circuit"] is False
        # Should still have persisted failed_sources to store
        store.persist.assert_any_call("failed_sources", "opensanctions", {
            "source": "opensanctions",
            "reason": "resolution_failed",
        })

    @pytest.mark.asyncio
    async def test_pre_compute_no_short_circuit_multiple_matches(self, show_output):
        """Multiple matches even with high scores: no short-circuit."""
        store = _make_assessment_store()
        ref_data = _make_ref_data()
        state = initial_state("Ambiguous Corp", "US", "finance")
        matches = [
            _make_opensanctions_match(name="Ambiguous Corp A", score=0.99, match_status="confirmed", topics=["sanction"]),
            _make_opensanctions_match(name="Ambiguous Corp B", score=0.95, match_status="confirmed", topics=["sanction"]),
        ]
        resolution = _make_resolution_result(matches=matches)

        with patch("srmf.agents.pre_compute.resolve_entity", new_callable=AsyncMock) as mock_resolve, \
             patch("srmf.agents.pre_compute.load_entity_resolution_config") as mock_config:
            mock_config.return_value = MagicMock(orchestration_mode="orchestrator")
            mock_resolve.return_value = resolution

            result = await run_pre_compute(state, assessment_store=store, reference_data=ref_data, http_client=AsyncMock(), run_context=_make_run_context())

        if show_output:
            print(f"\n--- test_pre_compute_no_short_circuit_multiple_matches ---")
            print(f"short_circuit: {result['short_circuit']}")

        # Multiple matches = no short-circuit (needs disambiguation)
        assert result["short_circuit"] is False
