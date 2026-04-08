"""Tests for SRMF config admin endpoints (read-only generic endpoints)."""
import pytest


@pytest.mark.asyncio
async def test_list_configs_requires_admin(client, auth_headers):
    resp = await client.get("/api/admin/srmf-configs/", headers=auth_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_configs(client, admin_headers, seed_srmf_config):
    resp = await client.get("/api/admin/srmf-configs/", headers=admin_headers)
    assert resp.status_code == 200
    keys = [c["key"] for c in resp.json()]
    assert "_test_config" in keys


@pytest.mark.asyncio
async def test_get_config(client, admin_headers, seed_srmf_config):
    resp = await client.get("/api/admin/srmf-configs/_test_config", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["key"] == "_test_config"
    assert body["data"] == {"hello": "world"}


@pytest.mark.asyncio
async def test_get_config_not_found(client, admin_headers):
    resp = await client.get("/api/admin/srmf-configs/nonexistent", headers=admin_headers)
    assert resp.status_code == 404
