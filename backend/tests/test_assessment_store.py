"""Tests for PostgresAssessmentStore — Postgres-backed srmf AssessmentStore protocol."""
import pytest
import pytest_asyncio
from uuid import uuid4

from tests.conftest import test_session_factory
from app.services.assessment_store import PostgresAssessmentStore
from srmf.models import ScoringOutcome, PipelineInput


def _make_store(run_id: str | None = None) -> PostgresAssessmentStore:
    """Create a PostgresAssessmentStore with a unique run_id."""
    rid = run_id or f"test-{uuid4().hex[:8]}"
    return PostgresAssessmentStore(test_session_factory, rid)


# ── Generic collection operations ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_persist_and_fetch():
    """Persist data under a collection/key and fetch it back."""
    store = _make_store()
    try:
        await store.persist("findings", "f1", {"text": "some finding", "score": 3})
        result = await store.fetch("findings", "f1")
        assert result == {"text": "some finding", "score": 3}
    finally:
        await store.delete_run()


@pytest.mark.asyncio
async def test_fetch_nonexistent():
    """Fetching a key that was never persisted returns None."""
    store = _make_store()
    try:
        result = await store.fetch("findings", "does-not-exist")
        assert result is None
    finally:
        await store.delete_run()


@pytest.mark.asyncio
async def test_fetch_all():
    """Persist multiple keys in a collection, fetch_all returns all of them."""
    store = _make_store()
    try:
        await store.persist("findings", "f1", {"text": "first"})
        await store.persist("findings", "f2", {"text": "second"})
        await store.persist("findings", "f3", {"text": "third"})

        result = await store.fetch_all("findings")
        assert len(result) == 3
        assert result["f1"] == {"text": "first"}
        assert result["f2"] == {"text": "second"}
        assert result["f3"] == {"text": "third"}
    finally:
        await store.delete_run()


@pytest.mark.asyncio
async def test_fetch_all_empty():
    """fetch_all on a collection with no data returns an empty dict."""
    store = _make_store()
    try:
        result = await store.fetch_all("nonexistent_collection")
        assert result == {}
        assert isinstance(result, dict)
    finally:
        await store.delete_run()


@pytest.mark.asyncio
async def test_persist_upsert():
    """Persisting the same collection/key twice overwrites the previous value."""
    store = _make_store()
    try:
        await store.persist("findings", "f1", {"version": 1})
        await store.persist("findings", "f1", {"version": 2, "extra": "field"})

        result = await store.fetch("findings", "f1")
        assert result == {"version": 2, "extra": "field"}

        # fetch_all should still have exactly one entry
        all_results = await store.fetch_all("findings")
        assert len(all_results) == 1
    finally:
        await store.delete_run()


# ── Entity profile (merge semantics) ──────────────────────────────────────


@pytest.mark.asyncio
async def test_entity_profile_save_and_load():
    """Save an entity profile and load it back."""
    store = _make_store()
    try:
        profile = {
            "legal_name": "Test Corp",
            "registered_country": "CN",
            "sector": "Manufacturing",
        }
        await store.save_entity_profile(profile)
        result = await store.entity_profile()
        assert result["legal_name"] == "Test Corp"
        assert result["registered_country"] == "CN"
        assert result["sector"] == "Manufacturing"
    finally:
        await store.delete_run()


@pytest.mark.asyncio
async def test_entity_profile_merge():
    """Saving a partial profile merges with the existing one."""
    store = _make_store()
    try:
        await store.save_entity_profile({"legal_name": "Test Corp", "registered_country": "CN"})
        await store.save_entity_profile({"sector": "Electronics", "registered_country": "US"})

        result = await store.entity_profile()
        # "registered_country" should be overwritten by the second save, "legal_name" preserved,
        # "sector" added from the second save
        assert result["legal_name"] == "Test Corp"
        assert result["registered_country"] == "US"
        assert result["sector"] == "Electronics"
    finally:
        await store.delete_run()


@pytest.mark.asyncio
async def test_entity_profile_none_when_empty():
    """entity_profile returns None when nothing has been saved."""
    store = _make_store()
    try:
        result = await store.entity_profile()
        assert result is None
    finally:
        await store.delete_run()


# ── Scoring outcome ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_scoring_outcome_save_and_load():
    """Save a ScoringOutcome and load it back as a validated Pydantic model."""
    store = _make_store()
    try:
        outcome = ScoringOutcome(
            theme_scores={"T1": 5.0, "T2": 3.0},
            composite_score=4.0,
            traffic_light="amber",
            confidence_grade="B",
        )
        await store.save_scoring_outcome(outcome)
        result = await store.scoring_outcome()

        assert isinstance(result, ScoringOutcome)
        assert result.theme_scores == {"T1": 5.0, "T2": 3.0}
        assert result.composite_score == 4.0
        assert result.traffic_light == "amber"
        assert result.confidence_grade == "B"
    finally:
        await store.delete_run()


@pytest.mark.asyncio
async def test_scoring_outcome_none_when_empty():
    """scoring_outcome returns None when nothing has been saved."""
    store = _make_store()
    try:
        result = await store.scoring_outcome()
        assert result is None
    finally:
        await store.delete_run()


# ── Report ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_report_save_and_load():
    """Save a report dict and load it back."""
    store = _make_store()
    try:
        report = {
            "markdown": "# Risk Report\n\nSupplier is **high risk**.",
            "generated_at": "2026-01-15T12:00:00Z",
            "sections": ["summary", "themes", "recommendations"],
        }
        await store.save_report(report)
        result = await store.report()
        assert result == report
    finally:
        await store.delete_run()


# ── Pipeline input ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_pipeline_input_save_and_load():
    """Save a PipelineInput and load it back as a validated Pydantic model."""
    store = _make_store()
    try:
        inp = PipelineInput(
            supplier_name="Test Corp",
            country="CN",
            sector="Electronics",
        )
        await store.save_pipeline_input(inp)
        result = await store.pipeline_input()

        assert isinstance(result, PipelineInput)
        assert result.supplier_name == "Test Corp"
        assert result.country == "CN"
        assert result.sector == "Electronics"
    finally:
        await store.delete_run()


# ── Cleanup ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_delete_run():
    """delete_run removes all data for the run and returns the row count."""
    store = _make_store()
    try:
        await store.persist("findings", "f1", {"a": 1})
        await store.persist("findings", "f2", {"b": 2})
        await store.persist("other_collection", "x", {"c": 3})
        await store.save_entity_profile({"legal_name": "Test"})

        deleted = await store.delete_run()
        assert deleted == 4

        # All data gone
        assert await store.fetch("findings", "f1") is None
        assert await store.fetch("findings", "f2") is None
        assert await store.fetch("other_collection", "x") is None
        assert await store.entity_profile() is None
    finally:
        # Cleanup already done by delete_run, but be safe
        await store.delete_run()


# ── Run isolation ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_run_isolation():
    """Two stores with different run_ids do not see each other's data."""
    store_a = _make_store()
    store_b = _make_store()
    try:
        await store_a.persist("findings", "f1", {"from": "A"})
        await store_b.persist("findings", "f1", {"from": "B"})
        await store_a.persist("findings", "f2", {"only": "A"})

        # Each store only sees its own data
        assert await store_a.fetch("findings", "f1") == {"from": "A"}
        assert await store_b.fetch("findings", "f1") == {"from": "B"}

        assert await store_a.fetch("findings", "f2") == {"only": "A"}
        assert await store_b.fetch("findings", "f2") is None

        # fetch_all scoped to run
        a_all = await store_a.fetch_all("findings")
        b_all = await store_b.fetch_all("findings")
        assert len(a_all) == 2
        assert len(b_all) == 1

        # Typed objects also isolated
        await store_a.save_entity_profile({"legal_name": "Corp A"})
        result = await store_a.entity_profile()
        assert result["legal_name"] == "Corp A"
        assert await store_b.entity_profile() is None

        # delete_run on A does not affect B
        await store_a.delete_run()
        assert await store_a.fetch("findings", "f1") is None
        assert await store_b.fetch("findings", "f1") == {"from": "B"}
    finally:
        await store_a.delete_run()
        await store_b.delete_run()
