"""Tests for screening match disposition tool and verification gate."""
from __future__ import annotations

import pytest

from srmf.providers.store import FileAssessmentStore
from srmf.tools.screening_disposition import ResolveScreeningMatchTool
from srmf.tools.models import ResolveScreeningMatchInput
from srmf.agents.context import build_identity_task_list, build_scoring_task_list
from srmf.agents.identity_agent import _verify_dispositions

DATA_DIR = __import__("pathlib").Path(__file__).parent.parent / "data"


def _make_store() -> FileAssessmentStore:
    return FileAssessmentStore(data_dir=DATA_DIR, run_id="test-disposition")


PROFILE_WITH_REVIEW = {
    "legal_name": "Test Corp",
    "hq_country": "CN",
    "subsidiaries": [],
    "screening": {
        "matches": [
            {
                "opensanctions_id": "NK-abc123",
                "name": "Test Sub Corp",
                "score": 0.95,
                "score_basis": ["name_match"],
                "match_status": "needs_review",
                "topics": ["sanction", "export.control"],
                "datasets": ["us_dhs_uflpa", "us_cbp_forced_labor"],
            },
            {
                "opensanctions_id": "NK-def456",
                "name": "Test Corp",
                "score": 1.0,
                "score_basis": ["name_match"],
                "match_status": "confirmed",
                "topics": ["corp.public"],
                "datasets": ["permid"],
            },
        ],
        "confirmed_count": 1,
        "review_count": 1,
        "needs_human_review": True,
    },
}

OPENSANCTIONS_FINDING = {
    "finding_id": "opensanctions_0",
    "source_id": "opensanctions",
    "source_url": "https://opensanctions.org/entities/NK-abc123/",
    "source_domain": None,
    "source_tier": 2,
    "source_type": "api",
    "theme_tags": ["T2"],
    "indicator_ids": ["T2_FUZZY_HIGH"],
    "category": "sanctions",
    "summary": "OpenSanctions match: Test Sub Corp (score=0.95, status=needs_review)",
    "raw_data": {
        "opensanctions_id": "NK-abc123",
        "name": "Test Sub Corp",
        "score": 0.95,
        "match_status": "needs_review",
        "topics": ["sanction", "export.control"],
        "datasets": ["us_dhs_uflpa", "us_cbp_forced_labor"],
    },
    "confidence": 0.95,
    "timestamp": "2026-04-04T00:00:00Z",
    "status": "needs_review",
}


class TestResolveScreeningMatch:
    @pytest.fixture(autouse=True)
    async def setup(self, tmp_path):
        self.store = FileAssessmentStore(data_dir=tmp_path, run_id="test-disp")
        await self.store.save_entity_profile(PROFILE_WITH_REVIEW)
        await self.store.persist("findings", "opensanctions_0", OPENSANCTIONS_FINDING)
        self.tool = ResolveScreeningMatchTool(store=self.store, supplier_country="CN")

    @pytest.mark.asyncio
    async def test_confirmed_subsidiary_adds_subsidiary(self, show_output):
        """confirmed_subsidiary adds the subsidiary using the exact OpenSanctions name."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="confirmed_subsidiary",
            reasoning="Confirmed via web research",
        )
        result = await self.tool.run(inp)

        if show_output:
            print(f"\n--- confirmed_subsidiary ---")
            print(f"resolved: {result.data.resolved}")
            print(f"subsidiary_added: {result.data.subsidiary_added}")
            print(f"finding_updated: {result.data.finding_updated}")

        assert result.ok
        assert result.data.resolved
        assert result.data.subsidiary_added
        assert result.data.finding_updated

        # Check the subsidiary was added with the OpenSanctions name
        profile = await self.store.entity_profile()
        subs = profile["subsidiaries"]
        assert len(subs) == 1
        assert subs[0]["name"] == "Test Sub Corp"
        assert subs[0]["source"] == "opensanctions_disposition"

        if show_output:
            print(f"subsidiary name: {subs[0]['name']}")

    @pytest.mark.asyncio
    async def test_confirmed_subsidiary_upgrades_match_status(self, show_output):
        """confirmed_subsidiary sets match_status to confirmed."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="confirmed_subsidiary",
            reasoning="Web evidence confirms subsidiary",
        )
        await self.tool.run(inp)

        profile = await self.store.entity_profile()
        screening = profile["screening"]
        match = next(
            m for m in screening["matches"]
            if m["opensanctions_id"] == "NK-abc123"
        )

        if show_output:
            print(f"\n--- match status after disposition ---")
            print(f"match_status: {match['match_status']}")
            print(f"confirmed_count: {screening['confirmed_count']}")
            print(f"review_count: {screening['review_count']}")

        assert match["match_status"] == "confirmed"
        assert screening["confirmed_count"] == 2
        assert screening["review_count"] == 0
        assert screening["needs_human_review"] is False

    @pytest.mark.asyncio
    async def test_confirmed_subsidiary_updates_finding(self, show_output):
        """confirmed_subsidiary updates the opensanctions finding status."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="confirmed_subsidiary",
            reasoning="Confirmed",
        )
        await self.tool.run(inp)

        findings = await self.store.fetch_all("findings")
        finding = findings["opensanctions_0"]

        if show_output:
            print(f"\n--- finding status after disposition ---")
            print(f"status: {finding['status']}")

        assert finding["status"] == "confirmed"

    @pytest.mark.asyncio
    async def test_rejected_marks_match_rejected(self, show_output):
        """rejected disposition sets match_status to rejected."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="rejected",
            reasoning="Different entity, no connection",
        )
        result = await self.tool.run(inp)

        if show_output:
            print(f"\n--- rejected ---")
            print(f"resolved: {result.data.resolved}")
            print(f"subsidiary_added: {result.data.subsidiary_added}")

        assert result.ok
        assert result.data.resolved
        assert not result.data.subsidiary_added

        profile = await self.store.entity_profile()
        match = next(
            m for m in profile["screening"]["matches"]
            if m["opensanctions_id"] == "NK-abc123"
        )
        assert match["match_status"] == "rejected"

    @pytest.mark.asyncio
    async def test_rejected_updates_finding_to_rejected(self, show_output):
        """rejected disposition updates the finding status to rejected."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="rejected",
            reasoning="Unrelated entity",
        )
        await self.tool.run(inp)

        findings = await self.store.fetch_all("findings")
        finding = findings["opensanctions_0"]

        if show_output:
            print(f"\n--- finding after rejection ---")
            print(f"status: {finding['status']}")

        assert finding["status"] == "rejected"

    @pytest.mark.asyncio
    async def test_unresolved_leaves_match_unchanged(self, show_output):
        """unresolved disposition leaves match_status as needs_review."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="unresolved",
            reasoning="Insufficient evidence to determine",
        )
        result = await self.tool.run(inp)

        if show_output:
            print(f"\n--- unresolved ---")
            print(f"resolved: {result.data.resolved}")

        assert result.ok
        assert result.data.resolved
        assert not result.data.subsidiary_added

        profile = await self.store.entity_profile()
        match = next(
            m for m in profile["screening"]["matches"]
            if m["opensanctions_id"] == "NK-abc123"
        )
        assert match["match_status"] == "needs_review"

    @pytest.mark.asyncio
    async def test_confirmed_same_entity_upgrades_without_subsidiary(self, show_output):
        """confirmed_same_entity upgrades match but does not add subsidiary."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="confirmed_same_entity",
            reasoning="This IS the assessed entity under an alternate name",
        )
        result = await self.tool.run(inp)

        if show_output:
            print(f"\n--- confirmed_same_entity ---")
            print(f"subsidiary_added: {result.data.subsidiary_added}")
            print(f"finding_updated: {result.data.finding_updated}")

        assert result.ok
        assert not result.data.subsidiary_added
        assert result.data.finding_updated

        profile = await self.store.entity_profile()
        match = next(
            m for m in profile["screening"]["matches"]
            if m["opensanctions_id"] == "NK-abc123"
        )
        assert match["match_status"] == "confirmed"
        assert len(profile["subsidiaries"]) == 0

    @pytest.mark.asyncio
    async def test_invalid_opensanctions_id_returns_failure(self, show_output):
        """Invalid opensanctions_id returns a failure result."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-nonexistent",
            disposition="rejected",
            reasoning="Not found",
        )
        result = await self.tool.run(inp)

        if show_output:
            print(f"\n--- invalid ID ---")
            print(f"ok: {result.ok}")
            print(f"error: {result.error}")

        assert not result.ok
        assert "NK-nonexistent" in result.error

    @pytest.mark.asyncio
    async def test_disposition_persisted_for_audit_trail(self, show_output):
        """Disposition record is persisted for audit trail."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="confirmed_subsidiary",
            reasoning="Confirmed via shuforcedlabour.org",
        )
        await self.tool.run(inp)

        dispositions = await self.store.fetch_all("screening_dispositions")

        if show_output:
            print(f"\n--- audit trail ---")
            print(f"dispositions: {list(dispositions.keys())}")
            print(f"record: {dispositions.get('NK-abc123')}")

        assert "NK-abc123" in dispositions
        record = dispositions["NK-abc123"]
        assert record["disposition"] == "confirmed_subsidiary"
        assert record["reasoning"] == "Confirmed via shuforcedlabour.org"
        assert record["matched_name"] == "Test Sub Corp"

    @pytest.mark.asyncio
    async def test_duplicate_subsidiary_not_added_twice(self, show_output):
        """Calling confirmed_subsidiary twice doesn't duplicate the subsidiary."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="confirmed_subsidiary",
            reasoning="First call",
        )
        await self.tool.run(inp)

        # Reset match to needs_review so the tool processes it again
        profile = await self.store.entity_profile()
        for m in profile["screening"]["matches"]:
            if m["opensanctions_id"] == "NK-abc123":
                m["match_status"] = "needs_review"
        await self.store.save_entity_profile(profile)

        result = await self.tool.run(inp)

        profile = await self.store.entity_profile()

        if show_output:
            print(f"\n--- duplicate check ---")
            print(f"subsidiary_added: {result.data.subsidiary_added}")
            print(f"subsidiaries count: {len(profile['subsidiaries'])}")

        assert not result.data.subsidiary_added
        assert len(profile["subsidiaries"]) == 1

    @pytest.mark.asyncio
    async def test_already_confirmed_match_is_noop(self, show_output):
        """Resolving an already-confirmed match is a no-op."""
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-def456",
            disposition="confirmed_same_entity",
            reasoning="Already confirmed",
        )
        result = await self.tool.run(inp)

        if show_output:
            print(f"\n--- already confirmed ---")
            print(f"resolved: {result.data.resolved}")
            print(f"subsidiary_added: {result.data.subsidiary_added}")

        assert result.ok
        assert result.data.resolved
        assert not result.data.subsidiary_added

    @pytest.mark.asyncio
    async def test_subsidiary_uses_supplier_country_not_hq(self, show_output):
        """confirmed_subsidiary uses supplier_country, not hq_country."""
        # Profile has hq_country=CN, but tool was constructed with supplier_country=CN
        # Create a tool with a different supplier_country to verify
        tool_vn = ResolveScreeningMatchTool(store=self.store, supplier_country="VN")
        inp = ResolveScreeningMatchInput(
            opensanctions_id="NK-abc123",
            disposition="confirmed_subsidiary",
            reasoning="Subsidiary in Vietnam",
        )
        await tool_vn.run(inp)

        profile = await self.store.entity_profile()
        sub = profile["subsidiaries"][0]

        if show_output:
            print(f"\n--- supplier country ---")
            print(f"subsidiary country: {sub['country']}")
            print(f"hq_country: {profile.get('hq_country')}")

        assert sub["country"] == "VN"
        assert profile.get("hq_country") == "CN"


class TestUpgradeScreeningMatchesProtection:
    """Tests that _upgrade_screening_matches does not downgrade disposition-confirmed matches."""

    def test_confirmed_not_downgraded_by_lower_score(self, show_output):
        """A confirmed match at 1.0 is not replaced by a rescreen at 0.78."""
        from srmf.agents.identity_agent import _upgrade_screening_matches
        from srmf.tools.entity_config import load_entity_resolution_config

        er_config = load_entity_resolution_config()
        profile = {
            "screening": {
                "matches": [
                    {
                        "opensanctions_id": "NK-abc",
                        "name": "Sub Corp",
                        "score": 1.0,
                        "score_basis": ["name_match"],
                        "match_status": "confirmed",
                        "topics": ["sanction"],
                        "datasets": ["us_dhs_uflpa"],
                    },
                ],
                "confirmed_count": 1,
                "review_count": 0,
                "needs_human_review": False,
            },
        }
        upgrades = {
            "NK-abc": {
                "opensanctions_id": "NK-abc",
                "name": "Sub Corp",
                "score": 0.78,
                "score_basis": ["name_match"],
                "match_status": "needs_review",
                "topics": ["sanction"],
                "datasets": ["us_dhs_uflpa"],
            },
        }
        _upgrade_screening_matches(profile, upgrades, er_config)

        match = profile["screening"]["matches"][0]

        if show_output:
            print(f"\n--- downgrade protection ---")
            print(f"score: {match['score']}")
            print(f"status: {match['match_status']}")

        assert match["score"] == 1.0
        assert match["match_status"] == "confirmed"

    def test_higher_score_upgrade_still_applies(self, show_output):
        """A needs_review match at 0.95 IS upgraded by a rescreen at 1.0."""
        from srmf.agents.identity_agent import _upgrade_screening_matches
        from srmf.tools.entity_config import load_entity_resolution_config

        er_config = load_entity_resolution_config()
        profile = {
            "screening": {
                "matches": [
                    {
                        "opensanctions_id": "NK-abc",
                        "name": "Sub Corp",
                        "score": 0.95,
                        "score_basis": ["name_match"],
                        "match_status": "needs_review",
                        "topics": ["sanction"],
                        "datasets": ["us_dhs_uflpa"],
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
                "name": "Sub Corp",
                "score": 1.0,
                "score_basis": ["name_match"],
                "match_status": "confirmed",
                "topics": ["sanction"],
                "datasets": ["us_dhs_uflpa"],
            },
        }
        _upgrade_screening_matches(profile, upgrades, er_config)

        match = profile["screening"]["matches"][0]

        if show_output:
            print(f"\n--- legitimate upgrade ---")
            print(f"score: {match['score']}")
            print(f"status: {match['match_status']}")

        assert match["score"] == 1.0
        assert match["match_status"] == "confirmed"


class TestUpdateFindingMultiple:
    """Tests that _update_finding updates all findings for the same entity."""

    @pytest.fixture(autouse=True)
    async def setup(self, tmp_path):
        self.store = FileAssessmentStore(data_dir=tmp_path, run_id="test-multi-find")
        self.tool = ResolveScreeningMatchTool(store=self.store, supplier_country="CN")

    @pytest.mark.asyncio
    async def test_multiple_findings_same_entity_all_updated(self, show_output):
        """When two findings share the same opensanctions_id, both are updated."""
        finding_1 = {**OPENSANCTIONS_FINDING, "finding_id": "opensanctions_0"}
        finding_2 = {
            **OPENSANCTIONS_FINDING,
            "finding_id": "subsidiary_screen_0_0",
            "summary": "Subsidiary screening match",
        }
        await self.store.persist("findings", "opensanctions_0", finding_1)
        await self.store.persist("findings", "subsidiary_screen_0_0", finding_2)

        updated = await self.tool._update_finding("NK-abc123", "confirmed")

        findings = await self.store.fetch_all("findings")

        if show_output:
            print(f"\n--- multiple findings update ---")
            for fid, f in findings.items():
                print(f"  {fid}: status={f['status']}")

        assert updated
        assert findings["opensanctions_0"]["status"] == "confirmed"
        assert findings["subsidiary_screen_0_0"]["status"] == "confirmed"


def _match(eid: str, name: str, score: float, status: str, **extra) -> dict:
    """Build a minimal valid screening match dict."""
    m = {
        "opensanctions_id": eid,
        "name": name,
        "score": score,
        "score_basis": ["name_match"],
        "match_status": status,
        "topics": extra.get("topics", []),
        "datasets": extra.get("datasets", []),
    }
    return m


class TestVerifyDispositions:
    @pytest.fixture(autouse=True)
    async def setup(self, tmp_path):
        self.store = FileAssessmentStore(data_dir=tmp_path, run_id="test-verify")

    @pytest.mark.asyncio
    async def test_no_review_ids_passes_silently(self, show_output):
        """Empty original_review_ids means verification passes."""
        await _verify_dispositions(self.store, frozenset())

        if show_output:
            print("\n--- no review IDs: passed ---")

    @pytest.mark.asyncio
    async def test_dispositioned_match_passes(self, show_output):
        """A needs_review ID that was dispositioned passes verification."""
        await self.store.persist("screening_dispositions", "NK-1", {
            "opensanctions_id": "NK-1",
            "disposition": "rejected",
            "reasoning": "Unrelated",
        })

        await _verify_dispositions(self.store, frozenset({"NK-1"}))

        if show_output:
            print("\n--- dispositioned match: passed ---")

    @pytest.mark.asyncio
    async def test_undispositioned_match_logs_warning(self, show_output, caplog):
        """An undispositioned needs_review ID triggers a warning."""
        import logging

        with caplog.at_level(logging.WARNING, logger="srmf.agents.identity_agent"):
            await _verify_dispositions(self.store, frozenset({"NK-missed"}))

        if show_output:
            print(f"\n--- undispositioned match ---")
            print(f"warnings: {[r.message for r in caplog.records]}")

        assert any("UNDISPOSITIONED" in r.message for r in caplog.records)
        assert any("NK-missed" in r.message for r in caplog.records)

    @pytest.mark.asyncio
    async def test_multiple_review_ids_partial_disposition(self, show_output, caplog):
        """Only undispositioned IDs trigger warnings."""
        import logging
        await self.store.persist("screening_dispositions", "NK-done", {
            "opensanctions_id": "NK-done",
            "disposition": "rejected",
        })

        with caplog.at_level(logging.WARNING, logger="srmf.agents.identity_agent"):
            await _verify_dispositions(
                self.store, frozenset({"NK-done", "NK-skipped"}),
            )

        if show_output:
            print(f"\n--- partial disposition ---")
            print(f"warnings: {[r.message for r in caplog.records]}")

        warning_messages = [r.message for r in caplog.records]
        assert any("NK-skipped" in msg for msg in warning_messages)
        assert not any("NK-done" in msg for msg in warning_messages)

    @pytest.mark.asyncio
    async def test_agent_mutated_profile_still_catches_missing(self, show_output, caplog):
        """Verification uses original IDs even if agent removed the match from profile."""
        import logging
        # Agent rewrote profile with no screening matches
        await self.store.save_entity_profile({"screening": {"matches": []}})

        with caplog.at_level(logging.WARNING, logger="srmf.agents.identity_agent"):
            await _verify_dispositions(
                self.store, frozenset({"NK-originally-review"}),
            )

        if show_output:
            print(f"\n--- mutated profile ---")
            print(f"warnings: {[r.message for r in caplog.records]}")

        assert any("NK-originally-review" in r.message for r in caplog.records)


class TestBuildIdentityTaskList:
    @pytest.fixture(autouse=True)
    async def setup(self, tmp_path):
        self.store = FileAssessmentStore(data_dir=tmp_path, run_id="test-tasklist")

    @pytest.mark.asyncio
    async def test_task_list_with_review_matches(self, show_output):
        """Task list includes numbered items for needs_review matches."""
        await self.store.save_entity_profile(PROFILE_WITH_REVIEW)
        result = await build_identity_task_list(self.store, "Test Corp")

        if show_output:
            print(f"\n--- task list ---")
            print(result)

        assert "RESOLVE SCREENING MATCH" in result
        assert "NK-abc123" in result
        assert "Test Sub Corp" in result
        assert "us_dhs_uflpa" in result
        assert "DISCOVER DIRECTORS" in result
        assert "SCREEN ALL DISCOVERED PERSONS" in result
        assert "SAVE ENTITY PROFILE" in result

    @pytest.mark.asyncio
    async def test_task_list_without_review_matches(self, show_output):
        """Task list without review matches still has standard tasks."""
        profile = {
            "screening": {
                "matches": [
                    _match("NK-1", "Test Corp", 1.0, "confirmed"),
                ],
                "confirmed_count": 1,
                "review_count": 0,
            },
        }
        await self.store.save_entity_profile(profile)
        result = await build_identity_task_list(self.store, "Test Corp")

        if show_output:
            print(f"\n--- task list (no review) ---")
            print(result)

        assert "RESOLVE SCREENING MATCH" not in result
        assert "DISCOVER DIRECTORS" in result
        assert "3 total" in result

    @pytest.mark.asyncio
    async def test_task_list_numbering_with_multiple_review(self, show_output):
        """Multiple review matches get individual numbered tasks."""
        profile = {
            "screening": {
                "matches": [
                    {
                        "opensanctions_id": "NK-1",
                        "name": "Sub A",
                        "score": 0.95,
                        "match_status": "needs_review",
                        "topics": ["sanction"],
                        "datasets": ["us_dhs_uflpa"],
                    },
                    {
                        "opensanctions_id": "NK-2",
                        "name": "Sub B",
                        "score": 0.91,
                        "match_status": "needs_review",
                        "topics": ["export.control"],
                        "datasets": ["us_trade_csl"],
                    },
                ],
                "review_count": 2,
            },
        }
        await self.store.save_entity_profile(profile)
        result = await build_identity_task_list(self.store, "Test Corp")

        if show_output:
            print(f"\n--- task list (2 reviews) ---")
            print(result)

        assert "NK-1" in result
        assert "NK-2" in result
        assert "Sub A" in result
        assert "Sub B" in result
        assert "5 total" in result

    @pytest.mark.asyncio
    async def test_task_list_with_empty_profile(self, show_output):
        """Empty profile still generates standard tasks."""
        await self.store.save_entity_profile({})
        result = await build_identity_task_list(self.store, "Test Corp")

        if show_output:
            print(f"\n--- task list (empty profile) ---")
            print(result)

        assert "3 total" in result
        assert "DISCOVER DIRECTORS" in result


class TestBuildScoringTaskList:
    @pytest.fixture(autouse=True)
    async def setup(self, tmp_path):
        self.store = FileAssessmentStore(data_dir=tmp_path, run_id="test-scoring-tl")

    @pytest.mark.asyncio
    async def test_scoring_task_list_has_all_steps(self, show_output):
        """Scoring task list includes all 6 mandatory steps."""
        await self.store.save_entity_profile({})
        result = await build_scoring_task_list(self.store, "Acme Corp")

        if show_output:
            print(f"\n--- scoring task list ---")
            print(result)

        assert "REVIEW FINDINGS" in result
        assert "SCORE ALL THEMES" in result
        assert "APPLY JUDGMENT OVERRIDES" in result
        assert "ASSESS CONFIDENCE" in result
        assert "CHECK RED FLAGS" in result
        assert "SAVE SCORING OUTCOME" in result
        assert "6 steps" in result
        assert "Acme Corp" in result

    @pytest.mark.asyncio
    async def test_scoring_task_list_step5_explains_red_flag_flow(self, show_output):
        """Step 5 explains needs_judgment re-call flow."""
        await self.store.save_entity_profile({})
        result = await build_scoring_task_list(self.store, "Test Corp")

        if show_output:
            print(f"\n--- step 5 detail ---")
            for line in result.split("\n"):
                if "CHECK RED FLAGS" in line or line.strip().startswith("->"):
                    print(line)

        assert "needs_judgment" in result
        assert "re-call" in result.lower()
        assert "judgement_overrides" in result

    @pytest.mark.asyncio
    async def test_scoring_task_list_shows_finding_counts(self, show_output):
        """Task list includes per-theme finding counts."""
        await self.store.save_entity_profile({})
        await self.store.persist("findings", "f1", {
            "finding_id": "f1",
            "source_id": "cpi",
            "source_tier": 2,
            "source_type": "curated",
            "theme_tags": ["T5", "T6"],
            "indicator_ids": [],
            "category": "governance",
            "summary": "CPI score 43",
            "raw_data": {},
            "confidence": 1.0,
            "timestamp": "2026-04-04T00:00:00Z",
            "status": "confirmed",
        })
        await self.store.persist("findings", "f2", {
            "finding_id": "f2",
            "source_id": "opensanctions",
            "source_tier": 2,
            "source_type": "api",
            "theme_tags": ["T2"],
            "indicator_ids": [],
            "category": "sanctions",
            "summary": "Match found",
            "raw_data": {},
            "confidence": 0.95,
            "timestamp": "2026-04-04T00:00:00Z",
            "status": "needs_review",
        })

        result = await build_scoring_task_list(self.store, "Test Corp")

        if show_output:
            print(f"\n--- scoring task list (with findings) ---")
            print(result)

        assert "T2: 1" in result
        assert "T5: 1" in result
        assert "T6: 1" in result
        assert "Total findings: 2" in result

    @pytest.mark.asyncio
    async def test_scoring_task_list_notes_needs_review_findings(self, show_output):
        """Task list highlights findings with needs_review status."""
        await self.store.save_entity_profile({})
        await self.store.persist("findings", "opensanctions_1", {
            "finding_id": "opensanctions_1",
            "source_id": "opensanctions",
            "source_tier": 2,
            "source_type": "api",
            "theme_tags": ["T2"],
            "indicator_ids": ["T2_FUZZY_HIGH"],
            "category": "sanctions",
            "summary": "OpenSanctions match: Shanshan Corp (score=0.95)",
            "raw_data": {},
            "confidence": 0.95,
            "timestamp": "2026-04-04T00:00:00Z",
            "status": "needs_review",
        })

        result = await build_scoring_task_list(self.store, "Test Corp")

        if show_output:
            print(f"\n--- scoring task list (needs_review) ---")
            print(result)

        assert "needs_review" in result.lower() or "NOTE" in result
        assert "opensanctions_1" in result

    @pytest.mark.asyncio
    async def test_scoring_task_list_with_no_findings(self, show_output):
        """Task list works with zero findings."""
        await self.store.save_entity_profile({})
        result = await build_scoring_task_list(self.store, "Empty Corp")

        if show_output:
            print(f"\n--- scoring task list (no findings) ---")
            print(result)

        assert "Total findings: 0" in result
        assert "none" in result
        assert "SAVE SCORING OUTCOME" in result
