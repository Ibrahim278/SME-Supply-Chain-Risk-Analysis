"""Tests for DB-backed SRMF ConfigProvider and PromptProvider."""
import pytest
import pytest_asyncio
from sqlalchemy import text

from tests.conftest import test_session_factory


@pytest_asyncio.fixture(autouse=True)
async def ensure_srmf_configs():
    """Verify srmf_configs are seeded (seed.py must run before tests)."""
    async with test_session_factory() as db:
        result = await db.execute(text("SELECT count(*) FROM srmf_configs"))
        count = result.scalar()
        if count < 5:
            pytest.skip("srmf_configs not seeded — run seed.py first")


@pytest.mark.asyncio
async def test_db_config_provider_risk_framework():
    from app.services.srmf_providers import DbConfigProvider
    from srmf.models import RiskFramework

    provider = DbConfigProvider(test_session_factory)
    rf = await provider.risk_framework()
    assert isinstance(rf, RiskFramework)
    # Should have all 7 themes
    assert set(rf._data["themes"].keys()) == {"T1", "T2", "T3", "T4", "T5", "T6", "T7"}


@pytest.mark.asyncio
async def test_db_config_provider_source_catalog():
    from app.services.srmf_providers import DbConfigProvider
    from srmf.models import SourceTrustCatalog

    provider = DbConfigProvider(test_session_factory)
    sc = await provider.source_trust_catalog()
    assert isinstance(sc, SourceTrustCatalog)
    assert "trust_tiers" in sc._data


@pytest.mark.asyncio
async def test_db_config_provider_entity_resolution():
    from app.services.srmf_providers import DbConfigProvider

    provider = DbConfigProvider(test_session_factory)
    er = await provider.entity_resolution_config()
    assert isinstance(er, dict)
    assert "thresholds" in er


@pytest.mark.asyncio
async def test_db_config_provider_create_snapshot():
    from app.services.srmf_providers import DbConfigProvider
    from srmf.snapshots import AssessmentConfigSnapshot

    provider = DbConfigProvider(test_session_factory)
    snap = await provider.create_snapshot()
    assert isinstance(snap, AssessmentConfigSnapshot)
    assert len(snap.snapshot_id) == 12
    assert snap.risk_framework is not None
    assert snap.source_catalog is not None
    assert isinstance(snap.entity_resolution_config, dict)


@pytest.mark.asyncio
async def test_db_config_provider_snapshot_deterministic():
    from app.services.srmf_providers import DbConfigProvider

    p1 = DbConfigProvider(test_session_factory)
    p2 = DbConfigProvider(test_session_factory)
    s1 = await p1.create_snapshot()
    s2 = await p2.create_snapshot()
    assert s1.snapshot_id == s2.snapshot_id


@pytest.mark.asyncio
async def test_db_config_provider_caching():
    from app.services.srmf_providers import DbConfigProvider

    provider = DbConfigProvider(test_session_factory)
    rf1 = await provider.risk_framework()
    rf2 = await provider.risk_framework()
    # Same dict object from cache
    assert rf1._data is rf2._data


@pytest.mark.asyncio
async def test_db_config_provider_missing_key():
    from app.services.srmf_providers import DbConfigProvider
    from app.models.srmf_config import SrmfConfig
    from sqlalchemy import select, text

    # Save original data, delete row, test error, restore
    async with test_session_factory() as db:
        result = await db.execute(select(SrmfConfig).where(SrmfConfig.key == "entity_resolution"))
        original = result.scalar_one()
        original_data = original.data
        await db.execute(text("DELETE FROM srmf_configs WHERE key = 'entity_resolution'"))
        await db.commit()

    provider = DbConfigProvider(test_session_factory)
    try:
        with pytest.raises(RuntimeError, match="not found"):
            await provider.entity_resolution_config()
    finally:
        async with test_session_factory() as db:
            db.add(SrmfConfig(key="entity_resolution", data=original_data))
            await db.commit()


@pytest.mark.asyncio
async def test_db_prompt_provider_load_prompts():
    from app.services.srmf_providers import DbPromptProvider

    provider = DbPromptProvider(test_session_factory)
    prompts = await provider.load_prompts()
    assert isinstance(prompts, dict)
    # Should have the 7 agent prompts
    expected_agents = {"research", "scoring", "narrative", "identity", "adverse_media", "disclosure", "gap_filler"}
    assert expected_agents.issubset(set(prompts.keys()))
    # Each value is a string (system prompt text)
    for agent, text in prompts.items():
        assert isinstance(text, str)
        assert len(text) > 0


@pytest.mark.asyncio
async def test_db_prompt_provider_create_snapshot():
    from app.services.srmf_providers import DbPromptProvider
    from srmf.snapshots import PromptSnapshot

    provider = DbPromptProvider(test_session_factory)
    snap = await provider.create_snapshot()
    assert isinstance(snap, PromptSnapshot)
    assert len(snap.snapshot_id) == 12
    assert len(snap.prompt_hashes) >= 7
    # Hashes are 12-char hex
    for h in snap.prompt_hashes.values():
        assert len(h) == 12


@pytest.mark.asyncio
async def test_db_prompt_provider_snapshot_deterministic():
    from app.services.srmf_providers import DbPromptProvider

    p1 = DbPromptProvider(test_session_factory)
    p2 = DbPromptProvider(test_session_factory)
    s1 = await p1.create_snapshot()
    s2 = await p2.create_snapshot()
    assert s1.snapshot_id == s2.snapshot_id


@pytest.mark.asyncio
async def test_snapshot_ids_match_file_provider():
    """DB provider should produce the same snapshot_id as FileConfigProvider
    when the data is identical (seeded from the same JSON files)."""
    from app.services.srmf_providers import DbConfigProvider, DbPromptProvider
    from srmf.providers.config import FileConfigProvider
    from srmf.providers.prompts import FilePromptProvider
    from pathlib import Path

    conf_dir = Path(__file__).parent.parent / "lib" / "srmf" / "srmf" / "conf"

    db_config = DbConfigProvider(test_session_factory)
    file_config = FileConfigProvider(conf_dir)
    db_snap = await db_config.create_snapshot()
    file_snap = await file_config.create_snapshot()
    assert db_snap.snapshot_id == file_snap.snapshot_id

    db_prompts = DbPromptProvider(test_session_factory)
    file_prompts = FilePromptProvider(conf_dir)
    db_psnap = await db_prompts.create_snapshot()
    file_psnap = await file_prompts.create_snapshot()
    assert db_psnap.snapshot_id == file_psnap.snapshot_id
