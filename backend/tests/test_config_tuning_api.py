"""Integration tests for typed SRMF config tuning endpoints."""
import json
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import text

from tests.conftest import test_session_factory

_CONF_DIR = Path(__file__).resolve().parents[1] / "lib" / "srmf" / "srmf" / "conf"


@pytest.fixture(autouse=True)
async def seed_all_configs():
    """Seed all SRMF configs to defaults before each test."""
    keys = ["risk_framework", "entity_resolution", "source_catalog", "prompts"]
    async with test_session_factory() as db:
        for key in keys:
            data = json.loads((_CONF_DIR / f"{key}.json").read_text())
            await db.execute(
                text(
                    "INSERT INTO srmf_configs (key, data) "
                    "VALUES (:key, :data) "
                    "ON CONFLICT (key) DO UPDATE SET data = :data"
                ),
                {"key": key, "data": json.dumps(data)},
            )
        await db.commit()

    yield

    # Clean up audit entries (must happen before admin user deletion)
    async with test_session_factory() as db:
        await db.execute(text("DELETE FROM srmf_config_audit"))
        await db.commit()


# ── Risk Framework ──


class TestRiskFrameworkPatch:
    @pytest.mark.asyncio
    async def test_change_theme_name(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/risk-framework",
            headers=admin_headers,
            json={"themes": {"T1": {"name": "Entity Verification"}}},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["themes"]["T1"]["name"] == "Entity Verification"
        # Other themes unchanged
        assert data["themes"]["T2"]["name"] == "Sanctions & Watchlists"

    @pytest.mark.asyncio
    async def test_change_indicator_points(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/risk-framework",
            headers=admin_headers,
            json={
                "themes": {
                    "T1": {
                        "indicators": {"T1_NO_BO": {"scoring": {"points": 40}}}
                    }
                }
            },
        )
        assert resp.status_code == 200
        indicators = resp.json()["data"]["themes"]["T1"]["indicators"]
        no_bo = next(i for i in indicators if i["id"] == "T1_NO_BO")
        assert no_bo["scoring"]["points"] == 40
        # Type must be unchanged
        assert no_bo["scoring"]["type"] == "fixed"

    @pytest.mark.asyncio
    async def test_change_traffic_light(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/risk-framework",
            headers=admin_headers,
            json={
                "traffic_light": {
                    "green": {"min": 0, "max": 30},
                    "amber": {"min": 31, "max": 70},
                    "red": {"min": 71, "max": 100},
                }
            },
        )
        assert resp.status_code == 200
        tl = resp.json()["data"]["traffic_light"]
        assert tl["amber"]["max"] == 70

    @pytest.mark.asyncio
    async def test_reject_bad_weights(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/risk-framework",
            headers=admin_headers,
            json={"themes": {"T1": {"weight": 0.90}}},
        )
        assert resp.status_code == 422
        assert any("sum to 1.0" in e for e in resp.json()["detail"])

    @pytest.mark.asyncio
    async def test_reject_unknown_theme(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/risk-framework",
            headers=admin_headers,
            json={"themes": {"T99": {"name": "Fake"}}},
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_reject_unknown_indicator(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/risk-framework",
            headers=admin_headers,
            json={
                "themes": {
                    "T1": {"indicators": {"FAKE": {"description": "x"}}}
                }
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_requires_admin(self, client, auth_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/risk-framework",
            headers=auth_headers,
            json={"themes": {"T1": {"name": "x"}}},
        )
        assert resp.status_code == 403


# ── Entity Resolution ──


class TestEntityResolutionPatch:
    @pytest.mark.asyncio
    async def test_change_thresholds(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/entity-resolution",
            headers=admin_headers,
            json={"thresholds": {"confirmed": 97}},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["thresholds"]["confirmed"] == 97
        # discard_below unchanged
        assert resp.json()["data"]["thresholds"]["discard_below"] == 90

    @pytest.mark.asyncio
    async def test_change_max_candidates(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/entity-resolution",
            headers=admin_headers,
            json={"max_candidates_per_source": 10},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["max_candidates_per_source"] == 10

    @pytest.mark.asyncio
    async def test_reject_inverted_thresholds(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/entity-resolution",
            headers=admin_headers,
            json={"thresholds": {"confirmed": 80, "discard_below": 95}},
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_change_xml_fuzzy_threshold(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/entity-resolution",
            headers=admin_headers,
            json={"screening": {"xml_fuzzy_threshold": 75}},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["screening"]["xml_fuzzy_threshold"] == 75

    @pytest.mark.asyncio
    async def test_pydantic_rejects_out_of_range(self, client, admin_headers):
        """Pydantic should reject values outside Field constraints."""
        resp = await client.patch(
            "/api/admin/srmf-configs/entity-resolution",
            headers=admin_headers,
            json={"max_candidates_per_source": 0},
        )
        assert resp.status_code == 422


# ── Source Catalog ──


class TestSourceCatalogPatch:
    @pytest.mark.asyncio
    async def test_change_domain_tier(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/source-catalog",
            headers=admin_headers,
            json={"domain_trust_domains": {"reuters.com": {"tier": 2}}},
        )
        assert resp.status_code == 200
        domains = resp.json()["data"]["domain_trust"]["domains"]
        assert domains["reuters.com"]["tier"] == 2

    @pytest.mark.asyncio
    async def test_change_multiplier(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/source-catalog",
            headers=admin_headers,
            json={"trust_tier_multipliers": {"4": {"entity_multiplier": 0.75}}},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["trust_tiers"]["4"]["entity_multiplier"] == 0.75
        # Label should remain unchanged
        assert resp.json()["data"]["trust_tiers"]["4"]["label"] == "Unstructured Web"

    @pytest.mark.asyncio
    async def test_reject_invalid_tier_key(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/source-catalog",
            headers=admin_headers,
            json={"trust_tier_multipliers": {"5": {"entity_multiplier": 0.5}}},
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_add_new_domain(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/source-catalog",
            headers=admin_headers,
            json={"domain_trust_domains": {"example.com": {"tier": 3}}},
        )
        assert resp.status_code == 200
        domains = resp.json()["data"]["domain_trust"]["domains"]
        assert domains["example.com"]["tier"] == 3

    @pytest.mark.asyncio
    async def test_add_new_domain_with_label(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/source-catalog",
            headers=admin_headers,
            json={
                "domain_trust_domains": {
                    "customs.gov": {"tier": 1, "label": "US Customs & Border Protection"}
                }
            },
        )
        assert resp.status_code == 200
        domains = resp.json()["data"]["domain_trust"]["domains"]
        assert domains["customs.gov"]["tier"] == 1
        assert domains["customs.gov"]["label"] == "US Customs & Border Protection"

    @pytest.mark.asyncio
    async def test_update_existing_domain_label(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/source-catalog",
            headers=admin_headers,
            json={
                "domain_trust_domains": {
                    "reuters.com": {"tier": 3, "label": "Reuters News Agency"}
                }
            },
        )
        assert resp.status_code == 200
        domains = resp.json()["data"]["domain_trust"]["domains"]
        assert domains["reuters.com"]["label"] == "Reuters News Agency"

    @pytest.mark.asyncio
    async def test_reject_empty_label(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/source-catalog",
            headers=admin_headers,
            json={
                "domain_trust_domains": {
                    "example.com": {"tier": 2, "label": ""}
                }
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_domain_normalized_on_save(self, client, admin_headers):
        """Domains should be normalized (lowercase, no www., no trailing /)."""
        resp = await client.patch(
            "/api/admin/srmf-configs/source-catalog",
            headers=admin_headers,
            json={"domain_trust_domains": {"WWW.Example.COM/": {"tier": 2}}},
        )
        assert resp.status_code == 200
        domains = resp.json()["data"]["domain_trust"]["domains"]
        assert "example.com" in domains
        assert domains["example.com"]["tier"] == 2
        # Original unnormalized key should not exist
        assert "WWW.Example.COM/" not in domains


# ── Prompts ──


class TestPromptsPatch:
    @pytest.mark.asyncio
    async def test_change_narrative_prompt(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/prompts",
            headers=admin_headers,
            json={"prompts": {"narrative": "Write a professional risk report."}},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["narrative"]["system"] == "Write a professional risk report."

    @pytest.mark.asyncio
    async def test_reject_missing_placeholder(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/prompts",
            headers=admin_headers,
            json={"prompts": {"scoring": "Score it."}},
        )
        assert resp.status_code == 422
        assert any("supplier_name" in e for e in resp.json()["detail"])

    @pytest.mark.asyncio
    async def test_reject_unknown_agent(self, client, admin_headers):
        resp = await client.patch(
            "/api/admin/srmf-configs/prompts",
            headers=admin_headers,
            json={"prompts": {"fake_agent": "hello"}},
        )
        assert resp.status_code == 422


# ── Audit Log ──


class TestAuditLog:
    @pytest.mark.asyncio
    async def test_audit_log_created(self, client, admin_headers):
        """A patch should create an audit log entry."""
        await client.patch(
            "/api/admin/srmf-configs/entity-resolution",
            headers=admin_headers,
            json={"max_candidates_per_source": 8},
        )
        resp = await client.get(
            "/api/admin/srmf-configs/entity_resolution/history",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        entries = resp.json()
        assert len(entries) >= 1
        latest = entries[0]
        assert latest["config_key"] == "entity_resolution"
        assert latest["patch"]["max_candidates_per_source"] == 8
        assert latest["snapshot_before"] != latest["snapshot_after"]

    @pytest.mark.asyncio
    async def test_audit_log_empty_for_clean_key(self, client, admin_headers):
        resp = await client.get(
            "/api/admin/srmf-configs/risk_framework/history",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json() == []


# ── Reset ──


class TestReset:
    @pytest.mark.asyncio
    async def test_reset_restores_defaults(self, client, admin_headers):
        # Change, verify, then reset
        patch_resp = await client.patch(
            "/api/admin/srmf-configs/entity-resolution",
            headers=admin_headers,
            json={"max_candidates_per_source": 42},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["data"]["max_candidates_per_source"] == 42

        # Reset
        resp = await client.post(
            "/api/admin/srmf-configs/entity_resolution/reset",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["max_candidates_per_source"] == 5

    @pytest.mark.asyncio
    async def test_reset_creates_audit_entry(self, client, admin_headers):
        await client.post(
            "/api/admin/srmf-configs/prompts/reset",
            headers=admin_headers,
        )
        resp = await client.get(
            "/api/admin/srmf-configs/prompts/history",
            headers=admin_headers,
        )
        assert len(resp.json()) >= 1

    @pytest.mark.asyncio
    async def test_reset_removes_added_keys(self, client, admin_headers):
        """Reset must fully replace, not deep-merge — admin-added keys must disappear."""
        # Add a new domain that doesn't exist in defaults
        await client.patch(
            "/api/admin/srmf-configs/source-catalog",
            headers=admin_headers,
            json={"domain_trust_domains": {"admin-added-domain.test": {"tier": 3}}},
        )
        # Verify it was added
        resp = await client.get(
            "/api/admin/srmf-configs/source_catalog", headers=admin_headers
        )
        assert "admin-added-domain.test" in resp.json()["data"]["domain_trust"]["domains"]

        # Reset
        resp = await client.post(
            "/api/admin/srmf-configs/source_catalog/reset", headers=admin_headers
        )
        assert resp.status_code == 200
        # The added domain must be gone
        assert "admin-added-domain.test" not in resp.json()["data"]["domain_trust"]["domains"]

    @pytest.mark.asyncio
    async def test_reset_rejects_non_editable_key(self, client, admin_headers):
        resp = await client.post(
            "/api/admin/srmf-configs/sector_goods_mapping/reset",
            headers=admin_headers,
        )
        assert resp.status_code == 400
        assert "sector_goods_mapping" in resp.json()["detail"]
