"""Frozen per-run snapshot dataclasses and helper functions.

Phase 12: Establishes immutable config/prompt/reference-data identity for each
assessment run.  RunContext bundles all three snapshots plus the run_id.

Public API:
    compute_snapshot_id   -- deterministic 12-char hex hash of a dict
    generate_run_id       -- timestamped unique run identifier
    validate_framework_structure -- structural validation of risk_framework data
    AssessmentConfigSnapshot  -- frozen config snapshot
    PromptSnapshot            -- frozen prompt snapshot
    ReferenceDataSnapshot     -- frozen reference data snapshot
    RunContext                -- frozen bundle of run_id + all 3 snapshots
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from srmf.errors import ConfigurationError
from srmf.models import RiskFramework, SourceTrustCatalog

__all__ = [
    "compute_snapshot_id",
    "generate_run_id",
    "validate_framework_structure",
    "AssessmentConfigSnapshot",
    "PromptSnapshot",
    "ReferenceDataSnapshot",
    "RunContext",
]

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_REQUIRED_THEME_IDS = {"T1", "T2", "T3", "T4", "T5", "T6", "T7"}
_VALID_SCORING_TYPES = {"fixed", "ordinal", "range", "continuous"}
_REQUIRED_CONFIDENCE_GRADES = {"A", "B", "C"}


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def compute_snapshot_id(data: dict) -> str:
    """Return a deterministic 12-char hex hash for *data*.

    Uses SHA-256 of canonical JSON (sorted keys, compact separators).
    Key ordering does not affect the result.
    """
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]


def generate_run_id() -> str:
    """Return a unique run identifier: ``{YYYYMMDDTHHMMSS}-{8hex}``.

    The timestamp prefix gives chronological sort order; the UUID suffix
    prevents collisions for concurrent runs.
    """
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    suffix = uuid.uuid4().hex[:8]
    return f"{ts}-{suffix}"


def validate_framework_structure(data: dict) -> None:
    """Validate the structural integrity of a risk-framework dict.

    Checks:
        - ``themes`` key exists and contains all 7 required theme IDs
        - Each theme has ``name`` (str), ``weight`` (number), ``indicators`` (list)
        - Each indicator has ``id`` (str) and ``scoring.type`` in the known set
        - Each red-flag trigger references only known theme IDs
        - Confidence grades A, B, C are all present

    Raises ``ConfigurationError`` with a descriptive message on failure.
    """
    # --- themes key ---
    themes = data.get("themes")
    if not isinstance(themes, dict):
        raise ConfigurationError(
            "Risk framework missing 'themes' key or themes is not a dict"
        )

    # --- all 7 theme IDs present ---
    present = set(themes.keys())
    missing = _REQUIRED_THEME_IDS - present
    if missing:
        raise ConfigurationError(
            f"Missing required themes: {sorted(missing)}"
        )

    # --- per-theme and per-indicator validation ---
    for theme_id, theme in themes.items():
        if not isinstance(theme.get("name"), str):
            raise ConfigurationError(
                f"Theme {theme_id} missing 'name' (str)"
            )
        if not isinstance(theme.get("weight"), (int, float)):
            raise ConfigurationError(
                f"Theme {theme_id} missing 'weight' (number)"
            )
        indicators = theme.get("indicators")
        if not isinstance(indicators, list):
            raise ConfigurationError(
                f"Theme {theme_id} missing 'indicators' (list)"
            )
        for ind in indicators:
            ind_id = ind.get("id")
            if not isinstance(ind_id, str):
                raise ConfigurationError(
                    f"Theme {theme_id}: indicator missing 'id' (str)"
                )
            scoring = ind.get("scoring")
            if not isinstance(scoring, dict):
                raise ConfigurationError(
                    f"Indicator {ind_id}: missing 'scoring' dict"
                )
            stype = scoring.get("type")
            if stype not in _VALID_SCORING_TYPES:
                raise ConfigurationError(
                    f"Indicator {ind_id}: invalid scoring type '{stype}' "
                    f"(expected one of {sorted(_VALID_SCORING_TYPES)})"
                )

    # --- red flag triggers reference valid themes ---
    for rf in data.get("red_flag_triggers", []):
        for theme_ref in rf.get("themes", []):
            if theme_ref not in present:
                raise ConfigurationError(
                    f"Red flag trigger {rf.get('id')}: unknown theme '{theme_ref}'"
                )

    # --- confidence grades ---
    grades = data.get("confidence_grades")
    if not isinstance(grades, dict):
        raise ConfigurationError(
            "Risk framework missing 'confidence_grades' key"
        )
    missing_grades = _REQUIRED_CONFIDENCE_GRADES - set(grades.keys())
    if missing_grades:
        raise ConfigurationError(
            f"Missing required confidence grade(s): {sorted(missing_grades)}"
        )


# ---------------------------------------------------------------------------
# Snapshot dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AssessmentConfigSnapshot:
    """Immutable snapshot of assessment configuration."""

    risk_framework: RiskFramework
    source_catalog: SourceTrustCatalog
    entity_resolution_config: dict
    snapshot_id: str


@dataclass(frozen=True)
class PromptSnapshot:
    """Immutable snapshot of agent prompt templates."""

    prompts: dict[str, str]
    prompt_hashes: dict[str, str]
    snapshot_id: str


@dataclass(frozen=True)
class ReferenceDataSnapshot:
    """Immutable snapshot of reference data resolution paths and versions."""

    curated_version: str
    sanctions_version: str
    modern_slavery_version: str
    curated_dir: Path
    sanctions_dir: Path
    modern_slavery_dir: Path
    snapshot_id: str


@dataclass(frozen=True)
class RunContext:
    """Per-run immutable context carrying the run_id and all config snapshots."""

    run_id: str
    config_snapshot: AssessmentConfigSnapshot
    prompt_snapshot: PromptSnapshot
    reference_snapshot: ReferenceDataSnapshot
