"""Tests for srmf.snapshots -- snapshot dataclasses, RunContext, and helpers.

Validates:
    - compute_snapshot_id determinism and sort-key independence
    - generate_run_id format and uniqueness
    - validate_framework_structure catches structural errors
    - All 4 dataclasses are frozen (reject attribute mutation)
    - RunContext carries run_id + all 3 snapshots
"""
from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from srmf.snapshots import (
    AssessmentConfigSnapshot,
    PromptSnapshot,
    ReferenceDataSnapshot,
    RunContext,
    compute_snapshot_id,
    generate_run_id,
    validate_framework_structure,
)
from srmf.errors import ConfigurationError
from srmf.models import RiskFramework, SourceTrustCatalog


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _minimal_valid_framework() -> dict:
    """Return a minimal but structurally valid risk framework dict."""
    themes = {}
    for tid in ("T1", "T2", "T3", "T4", "T5", "T6", "T7"):
        themes[tid] = {
            "name": f"Theme {tid}",
            "weight": 0.1,
            "indicators": [
                {
                    "id": f"{tid}_IND1",
                    "scoring": {"type": "fixed", "points": 10},
                }
            ],
        }
    return {
        "themes": themes,
        "confidence_grades": {
            "A": {"min_tier1_2_sources": 3, "triggers_feedback_loop": False},
            "B": {"min_tier1_2_sources": None, "triggers_feedback_loop": False},
            "C": {"min_tier1_2_sources": None, "triggers_feedback_loop": True},
        },
        "red_flag_triggers": [
            {"id": 1, "trigger": "Test trigger", "themes": ["T1", "T2"]},
        ],
    }


def _make_config_snapshot() -> AssessmentConfigSnapshot:
    """Create a minimal AssessmentConfigSnapshot for testing."""
    rf = RiskFramework(_minimal_valid_framework())
    sc = SourceTrustCatalog({"domain_trust": {"domains": {}, "default_tier": 4}})
    return AssessmentConfigSnapshot(
        risk_framework=rf,
        source_catalog=sc,
        entity_resolution_config={"chain": "gleif"},
        snapshot_id="abc123def456",
    )


def _make_prompt_snapshot() -> PromptSnapshot:
    """Create a minimal PromptSnapshot for testing."""
    return PromptSnapshot(
        prompts={"research": "You are a research agent."},
        prompt_hashes={"research": "aabbccddeeff"},
        snapshot_id="112233445566",
    )


def _make_reference_snapshot() -> ReferenceDataSnapshot:
    """Create a minimal ReferenceDataSnapshot for testing."""
    return ReferenceDataSnapshot(
        curated_version="dev",
        sanctions_version="dev",
        modern_slavery_version="dev",
        curated_dir=Path("/tmp/curated"),
        sanctions_dir=Path("/tmp/sanctions"),
        modern_slavery_dir=Path("/tmp/modern_slavery"),
        snapshot_id="aabb11223344",
    )


# ---------------------------------------------------------------------------
# compute_snapshot_id
# ---------------------------------------------------------------------------


class TestComputeSnapshotId:
    def test_returns_12_char_hex(self, show_output: bool) -> None:
        result = compute_snapshot_id({"a": 1, "b": 2})
        if show_output:
            print(f"snapshot_id: {result}")
        assert len(result) == 12
        assert all(c in "0123456789abcdef" for c in result)

    def test_deterministic(self, show_output: bool) -> None:
        data = {"a": 1, "b": 2}
        r1 = compute_snapshot_id(data)
        r2 = compute_snapshot_id(data)
        if show_output:
            print(f"r1={r1}, r2={r2}")
        assert r1 == r2

    def test_sort_key_independent(self, show_output: bool) -> None:
        r1 = compute_snapshot_id({"a": 1, "b": 2})
        r2 = compute_snapshot_id({"b": 2, "a": 1})
        if show_output:
            print(f"r1={r1}, r2={r2}")
        assert r1 == r2

    def test_different_data_different_hash(self, show_output: bool) -> None:
        r1 = compute_snapshot_id({"a": 1})
        r2 = compute_snapshot_id({"a": 2})
        if show_output:
            print(f"r1={r1}, r2={r2}")
        assert r1 != r2


# ---------------------------------------------------------------------------
# generate_run_id
# ---------------------------------------------------------------------------


class TestGenerateRunId:
    def test_format(self, show_output: bool) -> None:
        run_id = generate_run_id()
        if show_output:
            print(f"run_id: {run_id}")
        assert re.match(r"^\d{8}T\d{6}-[0-9a-f]{8}$", run_id)

    def test_unique(self, show_output: bool) -> None:
        r1 = generate_run_id()
        r2 = generate_run_id()
        if show_output:
            print(f"r1={r1}, r2={r2}")
        assert r1 != r2


# ---------------------------------------------------------------------------
# validate_framework_structure
# ---------------------------------------------------------------------------


class TestValidateFrameworkStructure:
    def test_valid_data_passes(self, show_output: bool) -> None:
        data = _minimal_valid_framework()
        validate_framework_structure(data)
        if show_output:
            print("Valid framework: no error raised")

    def test_missing_themes_key(self, show_output: bool) -> None:
        data = _minimal_valid_framework()
        del data["themes"]
        with pytest.raises(ConfigurationError, match="themes"):
            validate_framework_structure(data)
        if show_output:
            print("Missing themes key: ConfigurationError raised")

    def test_incomplete_themes(self, show_output: bool) -> None:
        data = _minimal_valid_framework()
        del data["themes"]["T7"]
        with pytest.raises(ConfigurationError, match="Missing required themes"):
            validate_framework_structure(data)
        if show_output:
            print("Incomplete themes (T1-T6 only): ConfigurationError raised")

    def test_invalid_scoring_type(self, show_output: bool) -> None:
        data = _minimal_valid_framework()
        data["themes"]["T1"]["indicators"][0]["scoring"]["type"] = "bogus"
        with pytest.raises(ConfigurationError, match="invalid scoring type"):
            validate_framework_structure(data)
        if show_output:
            print("Invalid scoring type 'bogus': ConfigurationError raised")

    def test_red_flag_unknown_theme(self, show_output: bool) -> None:
        data = _minimal_valid_framework()
        data["red_flag_triggers"][0]["themes"] = ["T1", "T99"]
        with pytest.raises(ConfigurationError, match="unknown theme"):
            validate_framework_structure(data)
        if show_output:
            print("Red flag referencing T99: ConfigurationError raised")

    def test_missing_confidence_grade(self, show_output: bool) -> None:
        data = _minimal_valid_framework()
        del data["confidence_grades"]["A"]
        with pytest.raises(ConfigurationError, match="confidence grade"):
            validate_framework_structure(data)
        if show_output:
            print("Missing confidence grade A: ConfigurationError raised")


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------


class TestFrozenDataclasses:
    def test_assessment_config_snapshot_frozen(self, show_output: bool) -> None:
        snap = _make_config_snapshot()
        with pytest.raises(dataclasses.FrozenInstanceError):
            snap.snapshot_id = "changed"  # type: ignore[misc]
        if show_output:
            print(f"AssessmentConfigSnapshot frozen: snapshot_id={snap.snapshot_id}")

    def test_prompt_snapshot_frozen(self, show_output: bool) -> None:
        snap = _make_prompt_snapshot()
        with pytest.raises(dataclasses.FrozenInstanceError):
            snap.snapshot_id = "changed"  # type: ignore[misc]
        if show_output:
            print(f"PromptSnapshot frozen: snapshot_id={snap.snapshot_id}")

    def test_reference_data_snapshot_frozen(self, show_output: bool) -> None:
        snap = _make_reference_snapshot()
        with pytest.raises(dataclasses.FrozenInstanceError):
            snap.snapshot_id = "changed"  # type: ignore[misc]
        if show_output:
            print(f"ReferenceDataSnapshot frozen: snapshot_id={snap.snapshot_id}")

    def test_run_context_frozen(self, show_output: bool) -> None:
        ctx = RunContext(
            run_id="20260325T120000-aabbccdd",
            config_snapshot=_make_config_snapshot(),
            prompt_snapshot=_make_prompt_snapshot(),
            reference_snapshot=_make_reference_snapshot(),
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.run_id = "changed"  # type: ignore[misc]
        if show_output:
            print(f"RunContext frozen: run_id={ctx.run_id}")


# ---------------------------------------------------------------------------
# RunContext assembly
# ---------------------------------------------------------------------------


class TestRunContext:
    def test_carries_all_snapshots(self, show_output: bool) -> None:
        config = _make_config_snapshot()
        prompts = _make_prompt_snapshot()
        ref = _make_reference_snapshot()
        ctx = RunContext(
            run_id="20260325T120000-aabbccdd",
            config_snapshot=config,
            prompt_snapshot=prompts,
            reference_snapshot=ref,
        )
        assert ctx.run_id == "20260325T120000-aabbccdd"
        assert ctx.config_snapshot is config
        assert ctx.prompt_snapshot is prompts
        assert ctx.reference_snapshot is ref
        if show_output:
            print(f"RunContext: run_id={ctx.run_id}")
            print(f"  config_snapshot.snapshot_id={ctx.config_snapshot.snapshot_id}")
            print(f"  prompt_snapshot.snapshot_id={ctx.prompt_snapshot.snapshot_id}")
            print(f"  reference_snapshot.snapshot_id={ctx.reference_snapshot.snapshot_id}")


# ---------------------------------------------------------------------------
# ToolDeps with run_context
# ---------------------------------------------------------------------------


class TestToolDepsRunContext:
    def test_run_context_required(self, show_output: bool) -> None:
        """ToolDeps requires run_context and assessment_store (no store field)."""
        from srmf.tools.deps import ToolDeps
        from unittest.mock import MagicMock

        ctx = RunContext(
            run_id="20260325T120000-aabbccdd",
            config_snapshot=_make_config_snapshot(),
            prompt_snapshot=_make_prompt_snapshot(),
            reference_snapshot=_make_reference_snapshot(),
        )
        deps = ToolDeps(
            run_context=ctx,
            assessment_store=MagicMock(),
            http_client=MagicMock(),
        )
        assert deps.run_context is ctx
        assert not hasattr(deps, "store")
        if show_output:
            print(f"ToolDeps fields: {list(ToolDeps.__dataclass_fields__.keys())}")
            print(f"ToolDeps.run_context.run_id: {deps.run_context.run_id}")

    def test_with_run_context(self, show_output: bool) -> None:
        """ToolDeps carries RunContext with all snapshots."""
        from srmf.tools.deps import ToolDeps
        from unittest.mock import MagicMock

        ctx = RunContext(
            run_id="20260325T120000-aabbccdd",
            config_snapshot=_make_config_snapshot(),
            prompt_snapshot=_make_prompt_snapshot(),
            reference_snapshot=_make_reference_snapshot(),
        )
        deps = ToolDeps(
            run_context=ctx,
            assessment_store=MagicMock(),
            http_client=MagicMock(),
        )
        assert deps.run_context is ctx
        assert deps.run_context.run_id == "20260325T120000-aabbccdd"
        if show_output:
            print(f"ToolDeps.run_context.run_id: {deps.run_context.run_id}")


# ---------------------------------------------------------------------------
# Protocol method presence (Phase 12 additions)
# ---------------------------------------------------------------------------


class TestProtocolSnapshots:
    def test_config_provider_has_create_snapshot(self, show_output: bool) -> None:
        """ConfigProvider Protocol has create_snapshot method."""
        from srmf.interfaces import ConfigProvider
        import inspect
        members = {name for name, _ in inspect.getmembers(ConfigProvider)}
        assert "create_snapshot" in members
        if show_output:
            print(f"ConfigProvider has create_snapshot: True")

    def test_prompt_provider_has_create_snapshot(self, show_output: bool) -> None:
        """PromptProvider Protocol has create_snapshot method."""
        from srmf.interfaces import PromptProvider
        import inspect
        members = {name for name, _ in inspect.getmembers(PromptProvider)}
        assert "create_snapshot" in members
        if show_output:
            print(f"PromptProvider has create_snapshot: True")

    def test_reference_data_provider_has_resolve_snapshot(self, show_output: bool) -> None:
        """ReferenceDataProvider Protocol has resolve_snapshot method."""
        from srmf.interfaces import ReferenceDataProvider
        import inspect
        members = {name for name, _ in inspect.getmembers(ReferenceDataProvider)}
        assert "resolve_snapshot" in members
        if show_output:
            print(f"ReferenceDataProvider has resolve_snapshot: True")

    def test_assessment_store_no_clear_run_state(self, show_output: bool) -> None:
        """AssessmentStore Protocol does NOT have clear_run_state (D-07)."""
        from srmf.interfaces import AssessmentStore
        import inspect
        members = {name for name, _ in inspect.getmembers(AssessmentStore)
                    if not name.startswith("_")}
        assert "clear_run_state" not in members
        if show_output:
            print(f"AssessmentStore public members: {sorted(members)}")
            print(f"clear_run_state absent: True")
