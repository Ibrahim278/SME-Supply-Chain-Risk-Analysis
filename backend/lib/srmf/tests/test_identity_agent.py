"""Tests for the identity sub-agent wrapper."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from srmf.agents.identity_agent import run_identity, _screen_subsidiaries, _upgrade_screening_matches
from srmf.agents.state import initial_state
from srmf.tools.base import ToolResult
from srmf.tools.entity_config import EntityResolutionConfig
from srmf.tools.models import OpenSanctionsMatch, OpenSanctionsMatchData
from srmf.tools.registry import Toolsets


def _make_toolsets():
    return Toolsets(
        identity=[], adverse_media=[], disclosure=[], gap_filler=[],
        scoring=[], narrative=[], research=[],
    )


def _make_store():
    store = AsyncMock()
    store.entity_profile.return_value = {
        "legal_name": "Acme Corp",
        "lei": "ABC123",
        "resolution_depth": "lei",
    }
    store.fetch_all.return_value = {
        "p1": {"name": "John Doe", "role": "director"},
    }
    return store


class TestIdentityAgent:

    @patch("srmf.agents.identity_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_identity_happy_path(self, mock_runner_run, show_output):
        """Verify run_identity calls AgentRunner.run with correct spec and returns expected dict."""
        state = initial_state("Acme Corp", "US", "tech")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        result = await run_identity(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        if show_output:
            print(f"\n--- test_identity_happy_path ---")
            print(f"AgentRunner.run called: {mock_runner_run.called}")
            print(f"Spec name: {mock_runner_run.call_args[0][0].name}")
            print(f"Result keys: {sorted(result.keys())}")
            print(f"Entity profile: {result['entity_profile']}")
            print(f"Identified persons: {result['identified_persons']}")

        assert mock_runner_run.called
        spec = mock_runner_run.call_args[0][0]
        assert spec.name == "identity"
        assert "entity_profile" in result
        assert "identified_persons" in result
        assert "metadata" in result
        assert "identity_timing" in result["metadata"]
        assert result["entity_profile"]["legal_name"] == "Acme Corp"

    @patch("srmf.agents.identity_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_identity_reads_from_store(self, mock_runner_run, show_output):
        """Verify identity agent reads entity_profile and identified_persons from store after run."""
        state = initial_state("Store Corp", "DE", "automotive")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        result = await run_identity(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        if show_output:
            print(f"\n--- test_identity_reads_from_store ---")
            print(f"store.entity_profile called: {store.entity_profile.called}")
            print(f"store.all called with: {[c.args for c in store.all.call_args_list]}")
            print(f"Result entity_profile: {result['entity_profile']}")
            print(f"Result identified_persons: {result['identified_persons']}")

        # After AgentRunner.run, identity reads results from store
        store.entity_profile.assert_called()
        store.fetch_all.assert_called_with("identified_persons")
        assert result["entity_profile"]["lei"] == "ABC123"
        assert "p1" in result["identified_persons"]

    @patch("srmf.agents.identity_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_identity_spec_has_fallback(self, mock_runner_run, show_output):
        """Verify identity spec includes fallback model configuration."""
        state = initial_state("Fallback Corp", "JP", "manufacturing")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        await run_identity(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        spec = mock_runner_run.call_args[0][0]

        if show_output:
            print(f"\n--- test_identity_spec_has_fallback ---")
            print(f"Spec fallback_model set: {bool(spec.fallback_model)}")
            print(f"Spec has build_fallback: {spec.build_fallback is not None}")

        assert spec.build_fallback is not None

    @patch("srmf.agents.identity_agent.AgentRunner.run", new_callable=AsyncMock)
    async def test_identity_returns_timing(self, mock_runner_run, show_output):
        """Verify identity agent tracks timing in metadata."""
        state = initial_state("Timed Corp", "GB", "finance")
        store = _make_store()
        toolsets = _make_toolsets()
        llm_factory = MagicMock()

        result = await run_identity(
            state, toolsets=toolsets, assessment_store=store, llm_factory=llm_factory,
        )

        timing = result["metadata"]["identity_timing"]

        if show_output:
            print(f"\n--- test_identity_returns_timing ---")
            print(f"Identity timing: {timing}")

        assert isinstance(timing, float)
        assert timing >= 0


def _make_catalog():
    """Build a minimal SourceTrustCatalog for testing."""
    from srmf.models import SourceTrustCatalog
    return SourceTrustCatalog({
        "trust_tiers": {"1": {"name": "Official"}, "2": {"name": "Reputable"}},
        "sources": {
            "opensanctions": {"tier": 2, "kind": "domain_source"},
        },
        "domain_trust": {},
    })


class TestSubsidiaryScreening:
    """Tests for _screen_subsidiaries post-identity step."""

    @patch("srmf.agents.identity_agent.OpenSanctionsMatchTool")
    async def test_screens_subsidiary_and_persists_finding(self, mock_tool_cls, show_output):
        """Subsidiary with UFLPA dataset gets screened and finding persisted with T3_UFLPA."""
        mock_tool = AsyncMock()
        mock_tool_cls.return_value = mock_tool
        mock_tool.run.return_value = ToolResult(
            ok=True, source_id="opensanctions",
            data=OpenSanctionsMatchData(
                matches=[OpenSanctionsMatch(
                    opensanctions_id="NK-test123",
                    name="Hoshine Silicon (Shanshan) Co., Ltd.",
                    score=0.99,
                    score_basis=["name_match"],
                    topics=["sanction", "export.control"],
                    datasets=["us_dhs_uflpa", "us_cbp_forced_labor", "us_trade_csl"],
                )],
                total_matches=1,
            ),
        )

        store = AsyncMock()
        catalog = _make_catalog()
        er_config = EntityResolutionConfig()
        http_client = AsyncMock()

        subsidiaries = [
            {"name": "Hoshine Silicon (Shanshan) Co., Ltd.", "country": "CN"},
        ]

        upgrades = await _screen_subsidiaries(
            subsidiaries, "CN", http_client, store, catalog, er_config,
        )

        if show_output:
            print(f"\n--- test_screens_subsidiary_and_persists_finding ---")
            print(f"OpenSanctionsMatchTool.run called: {mock_tool.run.called}")
            print(f"store.persist calls: {store.persist.call_count}")
            for call in store.persist.call_args_list:
                args = call[0]
                print(f"  persisted: {args[1]} -> indicators={args[2].get('indicator_ids', [])}")
            print(f"upgrades: {upgrades}")

        assert store.persist.called
        finding_dict = store.persist.call_args[0][2]
        assert "T3_UFLPA" in finding_dict["indicator_ids"]
        assert "subsidiary_name" in finding_dict["raw_data"]
        assert "Subsidiary screening:" in finding_dict["summary"]

        # Returns upgrade entry for the matched entity
        assert "NK-test123" in upgrades
        assert upgrades["NK-test123"]["score"] == 0.99
        assert upgrades["NK-test123"]["match_status"] == "confirmed"  # 99.0 >= 99 threshold

    @patch("srmf.agents.identity_agent.OpenSanctionsMatchTool")
    async def test_skips_empty_subsidiary_name(self, mock_tool_cls, show_output):
        """Subsidiaries with empty names are skipped."""
        mock_tool = AsyncMock()
        mock_tool_cls.return_value = mock_tool

        store = AsyncMock()
        catalog = _make_catalog()
        er_config = EntityResolutionConfig()
        http_client = AsyncMock()

        subsidiaries = [{"name": "", "country": "CN"}, {"name": "  ", "country": "CN"}]

        upgrades = await _screen_subsidiaries(
            subsidiaries, "CN", http_client, store, catalog, er_config,
        )

        if show_output:
            print(f"\n--- test_skips_empty_subsidiary_name ---")
            print(f"OpenSanctions tool called: {mock_tool.run.called}")

        assert not mock_tool.run.called
        assert not store.persist.called
        assert upgrades == {}

    @patch("srmf.agents.identity_agent.OpenSanctionsMatchTool")
    async def test_no_matches_no_finding(self, mock_tool_cls, show_output):
        """No findings persisted when subsidiary has no OpenSanctions matches."""
        mock_tool = AsyncMock()
        mock_tool_cls.return_value = mock_tool
        mock_tool.run.return_value = ToolResult(
            ok=True, source_id="opensanctions",
            data=OpenSanctionsMatchData(matches=[], total_matches=0),
        )

        store = AsyncMock()
        catalog = _make_catalog()
        er_config = EntityResolutionConfig()
        http_client = AsyncMock()

        subsidiaries = [{"name": "Clean Sub Corp", "country": "US"}]

        upgrades = await _screen_subsidiaries(
            subsidiaries, "US", http_client, store, catalog, er_config,
        )

        if show_output:
            print(f"\n--- test_no_matches_no_finding ---")
            print(f"OpenSanctions tool called: {mock_tool.run.called}")
            print(f"store.persist called: {store.persist.called}")

        assert mock_tool.run.called
        assert not store.persist.called
        assert upgrades == {}

    @patch("srmf.agents.identity_agent.OpenSanctionsMatchTool")
    async def test_screening_failure_continues(self, mock_tool_cls, show_output):
        """API failure for one subsidiary doesn't block others."""
        mock_tool = AsyncMock()
        mock_tool_cls.return_value = mock_tool
        mock_tool.run.side_effect = [
            Exception("API timeout"),
            ToolResult(
                ok=True, source_id="opensanctions",
                data=OpenSanctionsMatchData(
                    matches=[OpenSanctionsMatch(
                        opensanctions_id="NK-abc",
                        name="Sub Two Match",
                        score=0.95,
                        score_basis=["name_match"],
                        topics=["sanction"],
                        datasets=["us_ofac_sdn"],
                    )],
                    total_matches=1,
                ),
            ),
        ]

        store = AsyncMock()
        catalog = _make_catalog()
        er_config = EntityResolutionConfig()
        http_client = AsyncMock()

        subsidiaries = [
            {"name": "Failing Sub", "country": "CN"},
            {"name": "Working Sub", "country": "CN"},
        ]

        upgrades = await _screen_subsidiaries(
            subsidiaries, "CN", http_client, store, catalog, er_config,
        )

        if show_output:
            print(f"\n--- test_screening_failure_continues ---")
            print(f"OpenSanctions calls: {mock_tool.run.call_count}")
            print(f"Findings persisted: {store.persist.call_count}")
            print(f"upgrades: {upgrades}")

        assert mock_tool.run.call_count == 2
        assert store.persist.call_count == 1
        assert "NK-abc" in upgrades

    @patch("srmf.agents.identity_agent.OpenSanctionsMatchTool")
    async def test_uses_subsidiary_country_when_available(self, mock_tool_cls, show_output):
        """Subsidiary's own country is used for screening, not parent's."""
        mock_tool = AsyncMock()
        mock_tool_cls.return_value = mock_tool
        mock_tool.run.return_value = ToolResult(
            ok=True, source_id="opensanctions",
            data=OpenSanctionsMatchData(matches=[], total_matches=0),
        )

        store = AsyncMock()
        catalog = _make_catalog()
        er_config = EntityResolutionConfig()
        http_client = AsyncMock()

        subsidiaries = [{"name": "German Sub GmbH", "country": "DE"}]

        upgrades = await _screen_subsidiaries(
            subsidiaries, "CN", http_client, store, catalog, er_config,
        )

        call_input = mock_tool.run.call_args[0][0]

        if show_output:
            print(f"\n--- test_uses_subsidiary_country_when_available ---")
            print(f"Screening country: {call_input.country}")

        assert call_input.country == "DE"
        assert upgrades == {}

    @patch("srmf.agents.identity_agent.OpenSanctionsMatchTool")
    async def test_falls_back_to_parent_country(self, mock_tool_cls, show_output):
        """When subsidiary has no country, parent country is used."""
        mock_tool = AsyncMock()
        mock_tool_cls.return_value = mock_tool
        mock_tool.run.return_value = ToolResult(
            ok=True, source_id="opensanctions",
            data=OpenSanctionsMatchData(matches=[], total_matches=0),
        )

        store = AsyncMock()
        catalog = _make_catalog()
        er_config = EntityResolutionConfig()
        http_client = AsyncMock()

        subsidiaries = [{"name": "No Country Sub"}]

        upgrades = await _screen_subsidiaries(
            subsidiaries, "CN", http_client, store, catalog, er_config,
        )

        call_input = mock_tool.run.call_args[0][0]

        if show_output:
            print(f"\n--- test_falls_back_to_parent_country ---")
            print(f"Screening country: {call_input.country}")

        assert call_input.country == "CN"
        assert upgrades == {}


class TestUpgradeScreeningMatches:
    """Tests for _upgrade_screening_matches — replaces/appends screening matches."""

    def _make_er_config(self):
        return EntityResolutionConfig()

    def test_replaces_existing_match_by_entity_id(self, show_output):
        """Existing needs_review match replaced entirely by confirmed subsidiary hit."""
        entity_profile = {
            "screening": {
                "matches": [
                    {
                        "opensanctions_id": "NK-abc",
                        "name": "Fuzzy Match Name",
                        "score": 0.953,
                        "score_basis": ["name_match"],
                        "match_status": "needs_review",
                        "topics": ["sanction"],
                        "datasets": ["us_trade_csl"],
                    },
                ],
                "confirmed_count": 0,
                "review_count": 1,
                "needs_human_review": True,
            },
        }
        upgrades = {
            "NK-abc": {
                "opensanctions_id": "NK-abc",
                "name": "Exact Subsidiary Name",
                "score": 1.0,
                "score_basis": ["name_match"],
                "match_status": "confirmed",
                "topics": ["sanction", "export.control"],
                "datasets": ["us_trade_csl", "us_dhs_uflpa"],
            },
        }

        _upgrade_screening_matches(entity_profile, upgrades, self._make_er_config())
        match = entity_profile["screening"]["matches"][0]

        if show_output:
            print(f"\n--- test_replaces_existing_match_by_entity_id ---")
            print(f"match: {match}")
            print(f"counts: confirmed={entity_profile['screening']['confirmed_count']}, review={entity_profile['screening']['review_count']}")

        assert match["name"] == "Exact Subsidiary Name"
        assert match["score"] == 1.0
        assert match["match_status"] == "confirmed"
        assert match["datasets"] == ["us_trade_csl", "us_dhs_uflpa"]
        assert entity_profile["screening"]["confirmed_count"] == 1
        assert entity_profile["screening"]["review_count"] == 0
        assert entity_profile["screening"]["needs_human_review"] is False

    def test_appends_new_entity_not_in_screening(self, show_output):
        """New entity discovered by subsidiary screening is appended."""
        entity_profile = {
            "screening": {
                "matches": [
                    {
                        "opensanctions_id": "NK-parent",
                        "name": "Parent Corp",
                        "score": 1.0,
                        "score_basis": ["name_match"],
                        "match_status": "confirmed",
                        "topics": ["corp.public"],
                        "datasets": ["permid"],
                    },
                ],
                "confirmed_count": 1,
                "review_count": 0,
                "needs_human_review": False,
            },
        }
        upgrades = {
            "NK-new-sub": {
                "opensanctions_id": "NK-new-sub",
                "name": "Newly Discovered Sanctioned Sub",
                "score": 0.95,
                "score_basis": ["name_match"],
                "match_status": "needs_review",
                "topics": ["sanction"],
                "datasets": ["us_ofac_sdn"],
            },
        }

        _upgrade_screening_matches(entity_profile, upgrades, self._make_er_config())

        if show_output:
            print(f"\n--- test_appends_new_entity_not_in_screening ---")
            print(f"matches count: {len(entity_profile['screening']['matches'])}")
            for m in entity_profile["screening"]["matches"]:
                print(f"  {m['opensanctions_id']}: {m['name']} ({m['match_status']})")

        assert len(entity_profile["screening"]["matches"]) == 2
        new_match = entity_profile["screening"]["matches"][1]
        assert new_match["opensanctions_id"] == "NK-new-sub"
        assert new_match["name"] == "Newly Discovered Sanctioned Sub"
        assert entity_profile["screening"]["confirmed_count"] == 1
        assert entity_profile["screening"]["review_count"] == 1
        assert entity_profile["screening"]["needs_human_review"] is True

    def test_no_screening_section_is_noop(self, show_output):
        """Profile without screening section — no crash."""
        entity_profile = {"legal_name": "Test Corp"}
        upgrades = {"NK-abc": {"opensanctions_id": "NK-abc", "name": "X", "score": 1.0,
                               "score_basis": [], "match_status": "confirmed",
                               "topics": [], "datasets": []}}

        _upgrade_screening_matches(entity_profile, upgrades, self._make_er_config())

        if show_output:
            print(f"\n--- test_no_screening_section_is_noop ---")
            print(f"profile unchanged: {'screening' not in entity_profile}")

        assert "screening" not in entity_profile

    def test_empty_upgrades_is_noop(self, show_output):
        """Empty upgrades dict doesn't modify screening."""
        entity_profile = {
            "screening": {
                "matches": [
                    {"opensanctions_id": "NK-x", "name": "X", "score": 0.8,
                     "score_basis": [], "match_status": "needs_review",
                     "topics": [], "datasets": []},
                ],
                "confirmed_count": 0,
                "review_count": 1,
                "needs_human_review": True,
            },
        }

        _upgrade_screening_matches(entity_profile, {}, self._make_er_config())

        if show_output:
            print(f"\n--- test_empty_upgrades_is_noop ---")
            print(f"matches unchanged: {entity_profile['screening']['matches']}")

        # Note: counts get recomputed but values stay the same
        assert len(entity_profile["screening"]["matches"]) == 1
        assert entity_profile["screening"]["review_count"] == 1

    def test_multiple_upgrades_mixed(self, show_output):
        """Multiple upgrades: one replaces existing, one appends new."""
        entity_profile = {
            "screening": {
                "matches": [
                    {"opensanctions_id": "NK-existing", "name": "Old Name", "score": 0.85,
                     "score_basis": ["name_match"], "match_status": "needs_review",
                     "topics": ["sanction"], "datasets": ["us_ofac_sdn"]},
                ],
                "confirmed_count": 0,
                "review_count": 1,
                "needs_human_review": True,
            },
        }
        upgrades = {
            "NK-existing": {
                "opensanctions_id": "NK-existing", "name": "Direct Name", "score": 1.0,
                "score_basis": ["name_match"], "match_status": "confirmed",
                "topics": ["sanction"], "datasets": ["us_ofac_sdn"],
            },
            "NK-brand-new": {
                "opensanctions_id": "NK-brand-new", "name": "Brand New Entity", "score": 0.92,
                "score_basis": ["name_match"], "match_status": "needs_review",
                "topics": ["export.control"], "datasets": ["us_trade_csl"],
            },
        }

        _upgrade_screening_matches(entity_profile, upgrades, self._make_er_config())

        if show_output:
            print(f"\n--- test_multiple_upgrades_mixed ---")
            for m in entity_profile["screening"]["matches"]:
                print(f"  {m['opensanctions_id']}: score={m['score']}, status={m['match_status']}")

        assert len(entity_profile["screening"]["matches"]) == 2
        assert entity_profile["screening"]["matches"][0]["score"] == 1.0
        assert entity_profile["screening"]["matches"][0]["match_status"] == "confirmed"
        assert entity_profile["screening"]["matches"][1]["opensanctions_id"] == "NK-brand-new"
        assert entity_profile["screening"]["confirmed_count"] == 1
        assert entity_profile["screening"]["review_count"] == 1
