"""Tests for srmf.providers file-based implementations (PROV-02, DATA-01..04).

Validates:
    - All 4 file-based providers pass isinstance checks against their Protocols
    - FileConfigProvider loads real config files and returns correct accessor types
    - FilePromptProvider loads real prompts with expected agent keys
    - FileReferenceDataProvider loads curated data correctly
    - FileAssessmentStore round-trip persistence works
    - Caching behavior: repeated calls return same object identity
    - FileConfigProvider.create_snapshot() returns frozen AssessmentConfigSnapshot (DATA-01)
    - FilePromptProvider.create_snapshot() returns frozen PromptSnapshot (DATA-01)
    - FileReferenceDataProvider.resolve_snapshot() returns frozen ReferenceDataSnapshot (DATA-04)
    - FileAssessmentStore run_id isolation (DATA-03)
"""
from __future__ import annotations

import importlib.resources
import json
import re
from pathlib import Path

import pytest

from srmf.errors import ConfigurationError
from srmf.interfaces import (
    AssessmentStore,
    ConfigProvider,
    PromptProvider,
    ReferenceDataProvider,
)
from srmf.providers import (
    FileAssessmentStore,
    FileConfigProvider,
    FilePromptProvider,
    FileReferenceDataProvider,
)
from srmf.snapshots import AssessmentConfigSnapshot, PromptSnapshot, ReferenceDataSnapshot
from srmf.models import (
    CpiData,
    PipelineInput,
    RiskFramework,
    ScoringOutcome,
    SourceTrustCatalog,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def config_dir() -> Path:
    """Config directory with real srmf/conf/ files."""
    return Path(str(importlib.resources.files("srmf.conf")))


@pytest.fixture
def data_dir() -> Path:
    """Project data directory."""
    return Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def config_provider(config_dir: Path) -> FileConfigProvider:
    return FileConfigProvider(config_dir)


@pytest.fixture
def prompt_provider(config_dir: Path) -> FilePromptProvider:
    return FilePromptProvider(config_dir)


@pytest.fixture
def reference_data_provider(data_dir: Path) -> FileReferenceDataProvider:
    return FileReferenceDataProvider(data_dir)


@pytest.fixture
def assessment_store(tmp_path: Path) -> FileAssessmentStore:
    return FileAssessmentStore(tmp_path)


# ---------------------------------------------------------------------------
# isinstance checks
# ---------------------------------------------------------------------------


def test_config_isinstance(config_provider, show_output):
    """FileConfigProvider satisfies ConfigProvider Protocol."""
    result = isinstance(config_provider, ConfigProvider)
    assert result, "FileConfigProvider does not satisfy ConfigProvider Protocol"
    if show_output:
        print(f"isinstance(FileConfigProvider, ConfigProvider) = {result}")


def test_prompts_isinstance(prompt_provider, show_output):
    """FilePromptProvider satisfies PromptProvider Protocol."""
    result = isinstance(prompt_provider, PromptProvider)
    assert result, "FilePromptProvider does not satisfy PromptProvider Protocol"
    if show_output:
        print(f"isinstance(FilePromptProvider, PromptProvider) = {result}")


def test_reference_data_isinstance(reference_data_provider, show_output):
    """FileReferenceDataProvider satisfies ReferenceDataProvider Protocol."""
    result = isinstance(reference_data_provider, ReferenceDataProvider)
    assert result, "FileReferenceDataProvider does not satisfy ReferenceDataProvider Protocol"
    if show_output:
        print(f"isinstance(FileReferenceDataProvider, ReferenceDataProvider) = {result}")


def test_assessment_store_isinstance(assessment_store, show_output):
    """FileAssessmentStore satisfies AssessmentStore Protocol."""
    result = isinstance(assessment_store, AssessmentStore)
    assert result, "FileAssessmentStore does not satisfy AssessmentStore Protocol"
    if show_output:
        print(f"isinstance(FileAssessmentStore, AssessmentStore) = {result}")


# ---------------------------------------------------------------------------
# FileConfigProvider behavioral tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_config_risk_framework(config_provider, show_output):
    """FileConfigProvider.risk_framework() returns a RiskFramework with 7 themes."""
    rf = await config_provider.risk_framework()
    assert isinstance(rf, RiskFramework)
    themes = rf.theme_ids()
    assert len(themes) == 7
    if show_output:
        print(f"Loaded {len(themes)} themes: {themes}")


@pytest.mark.asyncio
async def test_config_source_trust_catalog(config_provider, show_output):
    """FileConfigProvider.source_trust_catalog() returns a SourceTrustCatalog with domain_tier()."""
    stc = await config_provider.source_trust_catalog()
    assert isinstance(stc, SourceTrustCatalog)
    # Verify a well-known domain resolves to a tier
    tier = stc.domain_tier("opensanctions.org")
    assert isinstance(tier, int)
    assert tier >= 1
    if show_output:
        print(f"SourceTrustCatalog loaded, opensanctions.org tier = {tier}")


@pytest.mark.asyncio
async def test_config_entity_resolution_config(config_provider, show_output):
    """FileConfigProvider.entity_resolution_config() returns dict with 'disambiguation' key."""
    erc = await config_provider.entity_resolution_config()
    assert isinstance(erc, dict)
    assert "disambiguation" in erc
    if show_output:
        print(f"Entity resolution config keys: {list(erc.keys())}")


@pytest.mark.asyncio
async def test_config_caches_across_calls(config_provider, show_output):
    """FileConfigProvider returns same object identity on repeated calls."""
    rf1 = await config_provider.risk_framework()
    rf2 = await config_provider.risk_framework()
    assert rf1 is rf2, "risk_framework() should return cached object"
    stc1 = await config_provider.source_trust_catalog()
    stc2 = await config_provider.source_trust_catalog()
    assert stc1 is stc2, "source_trust_catalog() should return cached object"
    if show_output:
        print(f"Caching verified: rf1 is rf2 = {rf1 is rf2}, stc1 is stc2 = {stc1 is stc2}")


# ---------------------------------------------------------------------------
# FilePromptProvider behavioral tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_prompts_load_prompts(prompt_provider, show_output):
    """FilePromptProvider.load_prompts() returns dict with agent name keys."""
    prompts = await prompt_provider.load_prompts()
    assert isinstance(prompts, dict)
    expected_agents = {"identity", "scoring", "narrative"}
    for agent in expected_agents:
        assert agent in prompts, f"Missing agent '{agent}' in prompts"
        assert isinstance(prompts[agent], str)
        assert len(prompts[agent]) > 0
    if show_output:
        print(f"Loaded {len(prompts)} prompts: {sorted(prompts.keys())}")
        for name, text in sorted(prompts.items()):
            print(f"  {name}: {len(text)} chars")


# ---------------------------------------------------------------------------
# FileConfigProvider snapshot tests (DATA-01)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_config_create_snapshot(config_provider, show_output):
    """FileConfigProvider.create_snapshot() returns AssessmentConfigSnapshot with valid fields."""
    snap = await config_provider.create_snapshot()
    assert isinstance(snap, AssessmentConfigSnapshot)
    assert isinstance(snap.risk_framework, RiskFramework)
    assert isinstance(snap.source_catalog, SourceTrustCatalog)
    assert isinstance(snap.entity_resolution_config, dict)
    assert re.fullmatch(r"[0-9a-f]{12}", snap.snapshot_id), (
        f"snapshot_id should be 12 hex chars, got: {snap.snapshot_id!r}"
    )
    if show_output:
        print(f"AssessmentConfigSnapshot:")
        print(f"  snapshot_id = {snap.snapshot_id}")
        print(f"  risk_framework themes = {snap.risk_framework.theme_ids()}")
        print(f"  entity_resolution keys = {list(snap.entity_resolution_config.keys())}")


@pytest.mark.asyncio
async def test_config_create_snapshot_deterministic(config_provider, show_output):
    """FileConfigProvider.create_snapshot() produces identical snapshot_id on repeated calls."""
    snap1 = await config_provider.create_snapshot()
    snap2 = await config_provider.create_snapshot()
    assert snap1.snapshot_id == snap2.snapshot_id, (
        f"Expected deterministic IDs: {snap1.snapshot_id} != {snap2.snapshot_id}"
    )
    if show_output:
        print(f"Deterministic: snap1.id={snap1.snapshot_id} == snap2.id={snap2.snapshot_id}")


@pytest.mark.asyncio
async def test_config_create_snapshot_validates(tmp_path, show_output):
    """FileConfigProvider.create_snapshot() raises ConfigurationError for invalid framework."""
    # Create a config dir with an invalid risk_framework.json (missing T3 theme)
    config_dir = tmp_path / "conf"
    config_dir.mkdir()
    invalid_rf = {
        "themes": {
            "T1": {"name": "Identity", "weight": 10, "indicators": []},
            "T2": {"name": "Sanctions", "weight": 20, "indicators": []},
            # T3 missing
            "T4": {"name": "Country", "weight": 15, "indicators": []},
            "T5": {"name": "ESG", "weight": 10, "indicators": []},
            "T6": {"name": "Cyber", "weight": 10, "indicators": []},
            "T7": {"name": "Financial", "weight": 10, "indicators": []},
        },
        "confidence_grades": {"A": {}, "B": {}, "C": {}},
    }
    (config_dir / "risk_framework.json").write_text(json.dumps(invalid_rf))
    (config_dir / "source_catalog.json").write_text(json.dumps({}))
    (config_dir / "entity_resolution.json").write_text(json.dumps({}))

    provider = FileConfigProvider(config_dir)
    with pytest.raises(ConfigurationError, match="Missing required themes"):
        await provider.create_snapshot()
    if show_output:
        print("ConfigurationError raised for missing T3 theme: PASS")


# ---------------------------------------------------------------------------
# FilePromptProvider snapshot tests (DATA-01)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_prompt_create_snapshot(prompt_provider, show_output):
    """FilePromptProvider.create_snapshot() returns PromptSnapshot with valid fields."""
    snap = await prompt_provider.create_snapshot()
    assert isinstance(snap, PromptSnapshot)
    assert isinstance(snap.prompts, dict)
    assert isinstance(snap.prompt_hashes, dict)
    assert set(snap.prompt_hashes.keys()) == set(snap.prompts.keys()), (
        f"prompt_hashes keys {set(snap.prompt_hashes.keys())} != prompts keys {set(snap.prompts.keys())}"
    )
    assert re.fullmatch(r"[0-9a-f]{12}", snap.snapshot_id), (
        f"snapshot_id should be 12 hex chars, got: {snap.snapshot_id!r}"
    )
    # Each per-agent hash should also be a hex string
    for agent, h in snap.prompt_hashes.items():
        assert re.fullmatch(r"[0-9a-f]{12}", h), (
            f"prompt_hash for {agent} should be 12 hex chars, got: {h!r}"
        )
    if show_output:
        print(f"PromptSnapshot:")
        print(f"  snapshot_id = {snap.snapshot_id}")
        print(f"  prompts keys = {sorted(snap.prompts.keys())}")
        print(f"  prompt_hashes = {snap.prompt_hashes}")


@pytest.mark.asyncio
async def test_prompt_create_snapshot_deterministic(prompt_provider, show_output):
    """FilePromptProvider.create_snapshot() produces identical snapshot_id on repeated calls."""
    snap1 = await prompt_provider.create_snapshot()
    snap2 = await prompt_provider.create_snapshot()
    assert snap1.snapshot_id == snap2.snapshot_id, (
        f"Expected deterministic IDs: {snap1.snapshot_id} != {snap2.snapshot_id}"
    )
    if show_output:
        print(f"Deterministic: snap1.id={snap1.snapshot_id} == snap2.id={snap2.snapshot_id}")


# ---------------------------------------------------------------------------
# FileReferenceDataProvider behavioral tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reference_data_cpi(reference_data_provider, show_output):
    """FileReferenceDataProvider.cpi() returns CpiData instance."""
    cpi = await reference_data_provider.cpi()
    assert isinstance(cpi, CpiData)
    assert len(cpi.all_records) > 0
    if show_output:
        print(f"CPI data loaded: {len(cpi.all_records)} records")


@pytest.mark.asyncio
async def test_reference_data_sanctions_path(reference_data_provider, show_output):
    """FileReferenceDataProvider.sanctions_path('ofac') returns a Path or None."""
    result = await reference_data_provider.sanctions_path("ofac")
    assert result is None or isinstance(result, Path)
    # Unknown list returns None
    result_unknown = await reference_data_provider.sanctions_path("nonexistent")
    assert result_unknown is None
    if show_output:
        print(f"sanctions_path('ofac') = {result}")
        print(f"sanctions_path('nonexistent') = {result_unknown}")


# ---------------------------------------------------------------------------
# FileReferenceDataProvider snapshot tests (DATA-04)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reference_resolve_snapshot(reference_data_provider, show_output):
    """FileReferenceDataProvider.resolve_snapshot() returns ReferenceDataSnapshot with valid fields."""
    snap = await reference_data_provider.resolve_snapshot()
    assert isinstance(snap, ReferenceDataSnapshot)
    assert snap.curated_version == "dev"
    assert isinstance(snap.curated_dir, Path)
    assert isinstance(snap.sanctions_dir, Path)
    assert isinstance(snap.modern_slavery_dir, Path)
    assert re.fullmatch(r"[0-9a-f]{12}", snap.snapshot_id), (
        f"snapshot_id should be 12 hex chars, got: {snap.snapshot_id!r}"
    )
    if show_output:
        print(f"ReferenceDataSnapshot:")
        print(f"  snapshot_id = {snap.snapshot_id}")
        print(f"  curated_version = {snap.curated_version}")
        print(f"  curated_dir = {snap.curated_dir}")
        print(f"  sanctions_dir = {snap.sanctions_dir}")
        print(f"  modern_slavery_dir = {snap.modern_slavery_dir}")


@pytest.mark.asyncio
async def test_reference_resolve_snapshot_symlink_isolation(tmp_path, show_output):
    """Symlink swap after resolve_snapshot() does not affect resolved paths."""
    import os

    # Create two target directories
    target_a = tmp_path / "target_a" / "curated"
    target_b = tmp_path / "target_b" / "curated"
    target_a.mkdir(parents=True)
    target_b.mkdir(parents=True)

    # Create data_dir with symlink pointing to target_a
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    link = data_dir / "curated"
    os.symlink(target_a, link)
    # Also create cache and uk_modern_slavery dirs
    (data_dir / "cache").mkdir()
    (data_dir / "uk_modern_slavery").mkdir()

    provider = FileReferenceDataProvider(data_dir)
    snap = await provider.resolve_snapshot()

    # Snapshot should have resolved to target_a (not the symlink path)
    assert snap.curated_dir == target_a

    # Now swap the symlink to target_b
    link.unlink()
    os.symlink(target_b, link)

    # The snapshot's resolved path should STILL point to target_a
    assert snap.curated_dir == target_a, (
        f"Symlink swap should not affect snapshot: expected {target_a}, got {snap.curated_dir}"
    )
    if show_output:
        print(f"Before swap: curated_dir = {snap.curated_dir}")
        print(f"After swap: curated_dir still = {snap.curated_dir} (target_a)")


# ---------------------------------------------------------------------------
# FileAssessmentStore behavioral tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_store_persist_fetch_roundtrip(assessment_store, show_output):
    """FileAssessmentStore round-trip: persist then fetch returns same data."""
    data = {"key": "value", "nested": {"a": 1}}
    await assessment_store.persist("findings", "f1", data)
    result = await assessment_store.fetch("findings", "f1")
    assert result == data
    if show_output:
        print(f"Persisted: {data}")
        print(f"Fetched:   {result}")


@pytest.mark.asyncio
async def test_store_fetch_all(assessment_store, show_output):
    """FileAssessmentStore.fetch_all returns all items in a collection."""
    await assessment_store.persist("findings", "f1", {"a": 1})
    await assessment_store.persist("findings", "f2", {"b": 2})
    all_items = await assessment_store.fetch_all("findings")
    assert len(all_items) == 2
    assert "f1" in all_items
    assert "f2" in all_items
    if show_output:
        print(f"fetch_all returned {len(all_items)} items: {list(all_items.keys())}")


@pytest.mark.asyncio
async def test_store_no_clear_run_state(show_output):
    """FileAssessmentStore does NOT have a clear_run_state method (D-07)."""
    store = FileAssessmentStore(Path("/tmp/fake"))
    assert not hasattr(store, "clear_run_state"), (
        "FileAssessmentStore should not have clear_run_state (removed per D-07)"
    )
    if show_output:
        print("clear_run_state absent from FileAssessmentStore: True")


@pytest.mark.asyncio
async def test_store_scoring_outcome_roundtrip(assessment_store, show_output):
    """FileAssessmentStore.save_scoring_outcome + scoring_outcome round-trip."""
    outcome = ScoringOutcome(
        theme_scores={"T1": 15.0, "T2": 0.0},
        composite_score=7.5,
        traffic_light="green",
        confidence_grade="B",
    )
    await assessment_store.save_scoring_outcome(outcome)
    loaded = await assessment_store.scoring_outcome()
    assert loaded is not None
    assert loaded.composite_score == 7.5
    assert loaded.theme_scores == {"T1": 15.0, "T2": 0.0}
    assert loaded.traffic_light == "green"
    assert loaded.confidence_grade == "B"
    if show_output:
        print(f"Saved ScoringOutcome: composite={outcome.composite_score}")
        print(f"Loaded ScoringOutcome: composite={loaded.composite_score}")


@pytest.mark.asyncio
async def test_store_entity_profile_roundtrip(assessment_store, show_output):
    """FileAssessmentStore entity profile save/load with merge behavior."""
    # Save initial profile
    await assessment_store.save_entity_profile({"legal_name": "Acme Corp", "registered_country": "US"})
    profile = await assessment_store.entity_profile()
    assert profile is not None
    assert profile["legal_name"] == "Acme Corp"

    # Save update -- should merge with existing
    await assessment_store.save_entity_profile({"lei": "ABC123"})
    # Clear cache to force reload from disk
    assessment_store._cache.clear()
    profile2 = await assessment_store.entity_profile()
    assert profile2 is not None
    assert profile2["legal_name"] == "Acme Corp"  # preserved from first save
    assert profile2["lei"] == "ABC123"  # added from second save
    if show_output:
        print(f"Profile after merge: {profile2}")


@pytest.mark.asyncio
async def test_store_entity_profile_rejects_unknown_fields(assessment_store, show_output):
    """FileAssessmentStore rejects entity profiles with fields not on the EntityProfile model."""
    from pydantic import ValidationError
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        await assessment_store.save_entity_profile({"vietnam_entity_name": "Bad Field"})
    if show_output:
        print("Correctly rejected unknown field 'vietnam_entity_name'")


@pytest.mark.asyncio
async def test_store_entity_profile_rejects_after_merge(assessment_store, show_output):
    """Store validates the MERGED profile, not just the partial update."""
    # First save is valid
    await assessment_store.save_entity_profile({"legal_name": "Acme"})
    # Second save introduces an invalid field -- merged result should fail
    from pydantic import ValidationError
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        await assessment_store.save_entity_profile({"unknown_key": "bad"})
    if show_output:
        print("Correctly rejected unknown field in merge")


@pytest.mark.asyncio
async def test_store_entity_profile_accepts_enrichment_fields(assessment_store, show_output):
    """Store accepts valid enrichment fields (entity_type, subsidiaries, etc.)."""
    await assessment_store.save_entity_profile({
        "legal_name": "Nike Inc",
        "entity_type": "Public Company",
        "ticker": "NKE",
        "hq_country": "US",
        "subsidiaries": [
            {"name": "Nike Vietnam LLC", "country": "VN", "officers": ["Jane Doe"]},
        ],
        "board_size": 13,
    })
    profile = await assessment_store.entity_profile()
    assert profile is not None
    assert profile["entity_type"] == "Public Company"
    assert profile["ticker"] == "NKE"
    assert len(profile["subsidiaries"]) == 1
    assert profile["subsidiaries"][0]["name"] == "Nike Vietnam LLC"
    if show_output:
        print(f"Profile with enrichment: {profile}")


@pytest.mark.asyncio
async def test_store_pipeline_input_roundtrip(assessment_store, show_output):
    """FileAssessmentStore pipeline_input save/load round-trip."""
    inp = PipelineInput(supplier_name="Test Co", country="DE", sector="Automotive")
    await assessment_store.save_pipeline_input(inp)
    loaded = await assessment_store.pipeline_input()
    assert loaded is not None
    assert loaded.supplier_name == "Test Co"
    assert loaded.country == "DE"
    assert loaded.sector == "Automotive"
    if show_output:
        print(f"Pipeline input round-trip: {loaded.model_dump()}")


@pytest.mark.asyncio
async def test_store_report_roundtrip(assessment_store, show_output):
    """FileAssessmentStore report save/load round-trip."""
    report = {"markdown": "# Risk Report", "supplier": "Test Corp"}
    await assessment_store.save_report(report)
    loaded = await assessment_store.report()
    assert loaded is not None
    assert loaded["markdown"] == "# Risk Report"
    if show_output:
        print(f"Report round-trip: {loaded}")


# ---------------------------------------------------------------------------
# FileAssessmentStore run_id isolation tests (DATA-03)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_store_run_id_explicit(tmp_path, show_output):
    """FileAssessmentStore with explicit run_id writes to run_id-keyed directory."""
    store = FileAssessmentStore(tmp_path, run_id="my-run-01")
    assert store.run_id == "my-run-01"
    await store.save_entity_profile({"legal_name": "Acme"})
    expected = tmp_path / "assessments" / "my-run-01" / "entity_profile.json"
    assert expected.exists(), f"Expected file at {expected}"
    if show_output:
        print(f"run_id = {store.run_id}")
        print(f"entity_profile.json at: {expected}")
        print(f"exists: {expected.exists()}")


@pytest.mark.asyncio
async def test_store_run_id_default(tmp_path, show_output):
    """FileAssessmentStore with no run_id generates one automatically."""
    store = FileAssessmentStore(tmp_path)
    rid = store.run_id
    assert isinstance(rid, str)
    assert len(rid) > 0
    # Should match the timestamp-uuid format: YYYYMMDDTHHMMSS-8hex
    assert re.fullmatch(r"\d{8}T\d{6}-[0-9a-f]{8}", rid), (
        f"run_id should match YYYYMMDDTHHMMSS-8hex format, got: {rid!r}"
    )
    if show_output:
        print(f"Auto-generated run_id: {rid}")


@pytest.mark.asyncio
async def test_store_concurrent_isolation(tmp_path, show_output):
    """Two FileAssessmentStore instances with different run_ids are fully isolated."""
    store_a = FileAssessmentStore(tmp_path, run_id="run-a")
    store_b = FileAssessmentStore(tmp_path, run_id="run-b")

    await store_a.save_entity_profile({"legal_name": "Supplier A"})
    await store_b.save_entity_profile({"legal_name": "Supplier B"})

    # Each store sees only its own data
    profile_a = await store_a.entity_profile()
    profile_b = await store_b.entity_profile()
    assert profile_a is not None
    assert profile_b is not None
    assert profile_a["legal_name"] == "Supplier A"
    assert profile_b["legal_name"] == "Supplier B"

    # Files exist in separate directories
    file_a = tmp_path / "assessments" / "run-a" / "entity_profile.json"
    file_b = tmp_path / "assessments" / "run-b" / "entity_profile.json"
    assert file_a.exists()
    assert file_b.exists()
    if show_output:
        print(f"Store A (run-a): {profile_a}")
        print(f"Store B (run-b): {profile_b}")
        print(f"File A: {file_a} exists={file_a.exists()}")
        print(f"File B: {file_b} exists={file_b.exists()}")
