# Phase 12: Snapshots & Data Architecture - Research

**Researched:** 2026-03-25
**Domain:** Immutable per-run snapshots, run-isolated storage, RunContext threading
**Confidence:** HIGH

## Summary

Phase 12 introduces three categories of immutable per-run snapshots (config, prompts, reference data), evolves FileAssessmentStore to write to run_id-keyed directories, and creates a RunContext dataclass that threads all snapshots through the LangGraph pipeline into ToolDeps. This is a pure Python stdlib phase -- no new dependencies. All new code uses `@dataclass(frozen=True)`, `hashlib.sha256`, `json.dumps(sort_keys=True)`, `uuid.uuid4`, `pathlib.Path.resolve()`, and `os.path.realpath()` for symlink resolution.

The key architectural insight is the separation of concerns: ConfigProvider and PromptProvider produce frozen-by-value snapshots (deep copy of in-memory data, hashed for determinism), while ReferenceDataProvider resolves-by-path (symlink resolution at construction time, data loaded lazily from resolved paths). AssessmentStore becomes a per-run resource constructed with `run_id` baked in, not a long-lived singleton. All of this flows through a new `RunContext` dataclass carried on `ToolDeps`.

**Primary recommendation:** Build snapshot dataclasses and `RunContext` in a new `srmf/snapshots.py` module (D-10). Add `create_snapshot()` to ConfigProvider/PromptProvider and `resolve_snapshot()` to ReferenceDataProvider as NEW Protocol methods alongside existing accessors (D-01). Evolve FileAssessmentStore with a `run_id` constructor parameter and `data/assessments/{run_id}/` directories. Add `run_context: RunContext | None = None` to ToolDeps. Remove `clear_run_state()` from both Protocol and implementation (D-07).

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Add `create_snapshot()` and `resolve_snapshot()` as NEW methods on existing ConfigProvider, PromptProvider, and ReferenceDataProvider Protocols -- alongside current accessor methods. Phase 13 migrates callers to use snapshots, then removes the old accessors. No breaking changes in Phase 12.
- **D-02:** AssessmentStore is a per-run resource -- constructed with `run_id` baked into the instance. Protocol methods have no `run_id` parameter. `FileAssessmentStore(data_dir, run_id)` writes to `data/assessments/{run_id}/`. Platform's `PostgresAssessmentStore(pool, run_id)` wraps a shared DB pool per-run. This diverges from the integration plan (which had `run_id` as a method parameter) -- the plan's approach made the store a long-lived service when it should be a per-run resource.
- **D-03:** ReferenceDataProvider is also a per-run resource -- constructed with a resolved snapshot baked in. The 11 data methods (`cpi()`, `ilab()`, etc.) keep their Phase 11 signatures unchanged. `resolve_snapshot()` is the only new Protocol method. Internally, the provider reads from the snapshot's resolved paths. Platform's `MountedReferenceDataProvider` resolves symlink-versioned directories at construction.
- **D-04:** For CLI dev mode (flat `data/curated/` dirs, no symlinks), `resolve_snapshot()` reads from `PathSettings.data_dir` directly. Version string defaults to `"dev"`. No `versions/` layout created locally. Platform overrides with its own symlink-aware resolution.
- **D-05:** Format: `{timestamp}-{short_uuid}` -- e.g., `20260325T044600-a1b2c3d4`. Timestamp prefix gives chronological sort order for debugging. 8-char hex UUID suffix prevents collision for concurrent runs.
- **D-06:** No auto-cleanup of run directories in the SRMF library. CLI users manage their own disk. Platform handles retention via its own policy.
- **D-07:** `clear_run_state()` is removed from the AssessmentStore Protocol and implementation. With run_id isolation, each run writes to a fresh directory -- clean state by construction.
- **D-08:** Structural validation only at snapshot creation time. Validates: all 7 themes have required fields (id, weight, indicators), indicator `scoring_type` is in the known set (`fixed`, `ordinal`, `range`, `continuous`), red flag triggers reference valid theme IDs, confidence grade thresholds are monotonic. Does NOT reject: new trust tiers, weight changes, new indicators added to a theme, band boundary adjustments. Raises `ConfigurationError` on structural failures.
- **D-09:** SHA-256 of canonical sorted-key JSON, truncated to 12 hex chars. Deterministic -- same config always produces the same hash. Applies to `AssessmentConfigSnapshot.snapshot_id`, `PromptSnapshot.snapshot_id`, and `ReferenceDataSnapshot.snapshot_id`.
- **D-10:** All frozen snapshot dataclasses (`AssessmentConfigSnapshot`, `PromptSnapshot`, `ReferenceDataSnapshot`) and `RunContext` live in a dedicated `srmf/snapshots.py` module. Clean separation from Protocol definitions (`interfaces.py`) and provider implementations (`providers/`). No import cycle risk.
- **D-11:** `RunContext` added as a field on `ToolDeps`: `run_context: RunContext | None = None`. Optional (`None`) during Phase 12 for backward compatibility. Phase 13 makes it required when tools are migrated to read from snapshots. ToolDeps remains `@dataclass(frozen=True)`, built once per assessment.
- **D-12:** Snapshot creation and RunContext assembly happen in `SrmfService.run_assessment()` -- the natural orchestration point. Phase 12 builds the machinery (snapshot dataclasses, `create_snapshot()`/`resolve_snapshot()` methods, `RunContext`). Phase 14 builds `SrmfService` and wires it. CLI does snapshot creation inline temporarily until Phase 14.

### Claude's Discretion
- Exact fields on `ReferenceDataSnapshot` beyond version strings and resolved paths
- Internal caching strategy in providers (e.g., whether `FileReferenceDataProvider` caches loaded data across calls within a run)
- `PromptSnapshot` fields beyond `prompts: dict[str, str]` and `prompt_hashes: dict[str, str]`
- Plan sequencing and task breakdown

### Deferred Ideas (OUT OF SCOPE)
None -- discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DATA-01 | ConfigProvider and PromptProvider produce frozen per-run snapshots with snapshot_id hash and structural validation | Snapshot dataclasses in `srmf/snapshots.py`, `create_snapshot()` on Protocols, SHA-256 truncated hashing, structural validation in `FileConfigProvider.create_snapshot()` raising `ConfigurationError` |
| DATA-02 | ReferenceDataProvider resolves versioned manifests with atomic symlink-safe resolution for curated, sanctions, and modern slavery data | `resolve_snapshot()` on Protocol, `Path.resolve()` for symlink resolution at construction, `ReferenceDataSnapshot` with version strings and resolved paths |
| DATA-03 | FileAssessmentStore writes to run_id-keyed directories; concurrent assessments are fully isolated | `FileAssessmentStore(data_dir, run_id)` constructor, `_assessments_dir()` returns `data_dir / "assessments" / run_id`, `clear_run_state()` removed |
| DATA-04 | RunContext carries run_id, config snapshot, prompt snapshot, and reference snapshot through LangGraph state into ToolDeps | `RunContext` dataclass in `srmf/snapshots.py`, `run_context: RunContext | None = None` field on `ToolDeps` |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib `dataclasses` | 3.12 | `@dataclass(frozen=True)` for all snapshot/context types | Project convention (Phase 10/11) |
| Python stdlib `hashlib` | 3.12 | SHA-256 hashing for snapshot_id generation | No external deps for v2.0 additions |
| Python stdlib `json` | 3.12 | `json.dumps(sort_keys=True, separators=(',', ':'))` for canonical serialization | Deterministic hashing requires canonical form |
| Python stdlib `uuid` | 3.12 | `uuid.uuid4().hex[:8]` for run_id suffix | Collision-safe without external deps |
| Python stdlib `pathlib` | 3.12 | `Path.resolve()` for symlink resolution | Cross-platform symlink handling |

### Supporting
No new external dependencies needed. Phase 12 uses only stdlib additions.

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| SHA-256 truncated to 12 | Full SHA-256 (64 chars) | 12 hex chars gives 48 bits of entropy -- more than sufficient for config identity; shorter is friendlier in logs/UI |
| `json.dumps(sort_keys=True)` | `hashlib` of raw bytes | JSON canonical form handles nested dict ordering; raw bytes would be order-dependent |
| `@dataclass(frozen=True)` | `typing.NamedTuple` | Frozen dataclass is the established project convention and supports default values cleanly |

## Architecture Patterns

### Recommended Project Structure
```
srmf/
  snapshots.py               # NEW: AssessmentConfigSnapshot, PromptSnapshot,
                              #       ReferenceDataSnapshot, RunContext,
                              #       generate_run_id(), compute_snapshot_id()
  interfaces.py              # MODIFIED: add create_snapshot()/resolve_snapshot()
  errors.py                  # UNCHANGED: ConfigurationError already exists
  settings.py                # UNCHANGED: PathSettings provides data_dir
  tools/
    deps.py                  # MODIFIED: add run_context field
  providers/
    __init__.py              # MODIFIED: update build_default_services()
    config.py                # MODIFIED: add create_snapshot() with validation
    prompts.py               # MODIFIED: add create_snapshot()
    reference_data.py        # MODIFIED: add resolve_snapshot(), constructor change
    store.py                 # MODIFIED: add run_id constructor param, run_id dirs
```

### Pattern 1: Frozen-by-Value Snapshots (Config, Prompts)
**What:** At assessment start, load current config/prompts, deep-freeze into an immutable dataclass, hash the content for a deterministic snapshot_id.
**When to use:** Data that can change between runs (admin edits) but must be stable within a run.
**Example:**
```python
# srmf/snapshots.py
import hashlib
import json
from dataclasses import dataclass
from srmf.store.base import RiskFramework, SourceTrustCatalog

def compute_snapshot_id(data: dict) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]

@dataclass(frozen=True)
class AssessmentConfigSnapshot:
    risk_framework: RiskFramework
    source_catalog: SourceTrustCatalog
    entity_resolution_config: dict
    snapshot_id: str
```

### Pattern 2: Frozen-by-Path Snapshots (Reference Data)
**What:** At construction time, resolve symlinks to versioned directories. Data is loaded lazily from the resolved paths, immune to subsequent symlink swaps.
**When to use:** Large reference data (170MB+ sanctions XML, 87MB modern slavery CSVs) that would be expensive to deep-copy.
**Example:**
```python
@dataclass(frozen=True)
class ReferenceDataSnapshot:
    curated_version: str          # "dev" for CLI, date string for platform
    sanctions_version: str        # "dev" for CLI, timestamp for platform
    modern_slavery_version: str   # "dev" for CLI, year for platform
    curated_dir: Path             # resolved (symlink-free) path
    sanctions_dir: Path           # resolved (symlink-free) path
    modern_slavery_dir: Path      # resolved (symlink-free) path
    snapshot_id: str              # hash of version strings + resolved paths
```

### Pattern 3: Per-Run Resource (AssessmentStore)
**What:** Store is constructed once per run with `run_id` baked in. No `run_id` parameter on methods. Fresh directory by construction.
**When to use:** Any resource whose lifetime is a single assessment run.
**Example:**
```python
class FileAssessmentStore:
    def __init__(self, data_dir: Path, run_id: str) -> None:
        self._data_dir = data_dir
        self._run_id = run_id
        self._objects: dict[str, dict[str, Any]] = {}
        self._cache: dict[str, Any] = {}

    def _assessments_dir(self) -> Path:
        return self._data_dir / "assessments" / self._run_id
```

### Pattern 4: RunContext Threading
**What:** A frozen dataclass carrying run_id + all snapshots, injected into ToolDeps for access by any tool.
**When to use:** Any cross-cutting run metadata that tools need.
**Example:**
```python
@dataclass(frozen=True)
class RunContext:
    run_id: str
    config_snapshot: AssessmentConfigSnapshot
    prompt_snapshot: PromptSnapshot
    reference_snapshot: ReferenceDataSnapshot
```

### Anti-Patterns to Avoid
- **Mutable snapshot fields:** All snapshot dataclasses MUST use `@dataclass(frozen=True)`. A mutable snapshot defeats the entire purpose.
- **Snapshot-as-parameter on data methods:** D-02 and D-03 explicitly rejected the integration plan's `run_id`-as-parameter and `snapshot`-as-parameter approaches. The store/provider is a per-run resource, not a long-lived service.
- **Deep-copying reference data into the snapshot:** Sanctions XML is 170MB, modern slavery CSVs are 87MB. Snapshots capture resolved paths, not the data itself. Data is loaded lazily from the resolved (symlink-free) paths.
- **Importing snapshots.py from interfaces.py:** Would create an import cycle. `interfaces.py` uses `from __future__ import annotations` and references snapshot types only in method signatures (as strings under PEP 604 deferred evaluation).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Canonical JSON serialization | Custom dict walker | `json.dumps(sort_keys=True, separators=(",", ":"))` | Handles nested dicts, lists, unicode correctly |
| SHA-256 hashing | Custom hash function | `hashlib.sha256(data.encode()).hexdigest()[:12]` | Cryptographic-strength, stdlib, deterministic |
| UUID generation | Custom random string | `uuid.uuid4().hex[:8]` | Cryptographic PRNG, collision-safe |
| Symlink resolution | Manual readlink loops | `Path.resolve()` or `os.path.realpath()` | Handles chained symlinks, cross-platform |
| Timestamp formatting | Manual string building | `datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')` | Timezone-aware, ISO-8601 compatible |

**Key insight:** Every component of this phase is stdlib Python. The complexity is in the architecture (frozen dataclasses, Protocol evolution, DI threading) not in the implementation.

## Common Pitfalls

### Pitfall 1: Import Cycles Between snapshots.py and interfaces.py
**What goes wrong:** `interfaces.py` needs snapshot types for method return annotations; `snapshots.py` needs store.base types for RiskFramework/SourceTrustCatalog.
**Why it happens:** Circular module dependencies.
**How to avoid:** `interfaces.py` already uses `from __future__ import annotations`. Add snapshot types as string annotations in Protocol methods. `snapshots.py` imports from `store.base` (which has no upstream imports from interfaces or providers). The import DAG is: `store.base` <- `snapshots` <- `interfaces` <- `providers/*`.
**Warning signs:** `ImportError` or `AttributeError` at import time.

### Pitfall 2: Non-Deterministic Snapshot IDs
**What goes wrong:** Same config produces different snapshot_ids across runs.
**Why it happens:** Dict iteration order is insertion-order in Python 3.7+, but nested structures may have different insertion order depending on how they were constructed.
**How to avoid:** Always use `json.dumps(sort_keys=True, separators=(",", ":"))` for canonical form. The `separators` parameter eliminates whitespace variation. Pass the raw dict data (not the wrapper classes) to the hash function.
**Warning signs:** Same config file producing different hashes on reload.

### Pitfall 3: RiskFramework/SourceTrustCatalog Are Not JSON-Serializable
**What goes wrong:** Trying to `json.dumps()` a `RiskFramework` instance for hashing fails because it's a wrapper class, not a dict.
**Why it happens:** `RiskFramework(data)` stores `self._data` internally. The class is not JSON-serializable.
**How to avoid:** Hash the raw dict data BEFORE wrapping it in the accessor class. The `create_snapshot()` method should: (1) load raw JSON dicts, (2) compute snapshot_id from the raw dicts, (3) wrap in accessor classes, (4) construct frozen dataclass.
**Warning signs:** `TypeError: Object of type RiskFramework is not JSON serializable`.

### Pitfall 4: FileAssessmentStore Constructor Change Breaks Existing Code
**What goes wrong:** Adding `run_id` as a required constructor parameter breaks all existing callers.
**Why it happens:** `FileAssessmentStore(data_dir)` is called in `build_default_services()` and tests.
**How to avoid:** Make `run_id` optional with a default that generates one: `run_id: str | None = None`. If None, generate a run_id internally. This provides backward compatibility during Phase 12 while enabling explicit run_id injection. The Protocol does NOT mention run_id -- it's a constructor concern of the concrete implementation.
**Warning signs:** Test failures in existing `test_providers_fileimpls.py`.

### Pitfall 5: Existing Assessments Directory Layout
**What goes wrong:** Current `data/assessments/` contains flat files (entity_profile.json, scoring_outcome.json, etc.) mixed with named report files. The new run_id-keyed layout puts files under `data/assessments/{run_id}/`.
**Why it happens:** The old layout had no run isolation.
**How to avoid:** The new layout is additive -- new runs create subdirectories; old flat files are left in place (D-06: no auto-cleanup). No migration needed. Existing tests that use `FileAssessmentStore` with no run_id should still work via the backward-compat default.
**Warning signs:** Tests that assert on specific file paths in `data/assessments/`.

### Pitfall 6: Snapshot Validation Too Strict or Too Loose
**What goes wrong:** Validation rejects valid framework configs or passes invalid ones.
**Why it happens:** D-08 has a precise scope: structural validation only. Must validate required fields exist and have correct types, but must NOT reject additive changes.
**How to avoid:** Implement validation as a separate function (`validate_framework_structure(data: dict)`) with clear documentation of what it checks. Test both valid configs and edge cases (missing theme, bad scoring_type, missing indicators list).
**Warning signs:** `ConfigurationError` on configs that should be valid.

### Pitfall 7: sector_goods_mapping.json Not in Config Snapshot
**What goes wrong:** `sector_goods_mapping.json` is in `srmf/conf/` but loaded separately by `forced_labor.py` via a module-level cache. It's not part of the ConfigProvider or config snapshot.
**Why it happens:** It was loaded ad-hoc in v1 and not included in the Phase 11 ConfigProvider Protocol.
**How to avoid:** For Phase 12, this is acceptable -- the sector goods mapping is a static lookup table bundled with the package, not admin-editable config. It doesn't need per-run snapshotting. Document this as a known gap. Phase 13 tool migration can address it if needed.
**Warning signs:** Confusion about what's "config" vs "static package data".

## Code Examples

### Snapshot ID Generation (verified approach)
```python
# Source: Python 3.12 stdlib, verified on this machine
import hashlib
import json

def compute_snapshot_id(data: dict) -> str:
    """SHA-256 of canonical sorted-key JSON, truncated to 12 hex chars."""
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]
```

### Run ID Generation (verified approach)
```python
# Source: Python 3.12 stdlib, verified on this machine
import uuid
from datetime import datetime, timezone

def generate_run_id() -> str:
    """Generate run_id: {timestamp}-{short_uuid} per D-05."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    short_uuid = uuid.uuid4().hex[:8]
    return f"{ts}-{short_uuid}"
```

### Structural Validation (framework config)
```python
# Source: risk_framework.json structure analysis
from srmf.errors import ConfigurationError

_VALID_SCORING_TYPES = {"fixed", "ordinal", "range", "continuous"}
_REQUIRED_THEME_IDS = {"T1", "T2", "T3", "T4", "T5", "T6", "T7"}

def validate_framework_structure(data: dict) -> None:
    """Validate risk framework structural integrity per D-08."""
    themes = data.get("themes")
    if not isinstance(themes, dict):
        raise ConfigurationError("risk_framework missing 'themes' dict")

    # All 7 themes present
    missing = _REQUIRED_THEME_IDS - set(themes.keys())
    if missing:
        raise ConfigurationError(f"Missing required themes: {missing}")

    for theme_id, theme in themes.items():
        # Required fields per theme
        for field in ("name", "weight", "indicators"):
            if field not in theme:
                raise ConfigurationError(
                    f"Theme {theme_id} missing required field '{field}'"
                )
        if not isinstance(theme["indicators"], list):
            raise ConfigurationError(
                f"Theme {theme_id} 'indicators' must be a list"
            )
        # Validate each indicator scoring type
        for ind in theme["indicators"]:
            if "id" not in ind:
                raise ConfigurationError(
                    f"Theme {theme_id} has indicator without 'id'"
                )
            scoring = ind.get("scoring", {})
            stype = scoring.get("type")
            if stype not in _VALID_SCORING_TYPES:
                raise ConfigurationError(
                    f"Indicator {ind['id']} has invalid scoring type '{stype}'; "
                    f"valid: {_VALID_SCORING_TYPES}"
                )

    # Red flag triggers reference valid theme IDs
    for trigger in data.get("red_flag_triggers", []):
        for tid in trigger.get("themes", []):
            if tid not in themes:
                raise ConfigurationError(
                    f"Red flag trigger {trigger.get('id')} references "
                    f"unknown theme '{tid}'"
                )

    # Confidence grade thresholds are monotonic (A > B > C by min_tier1_2_sources)
    grades = data.get("confidence_grades", {})
    if grades:
        # At minimum, verify A, B, C exist
        for grade in ("A", "B", "C"):
            if grade not in grades:
                raise ConfigurationError(
                    f"Missing confidence grade '{grade}'"
                )
```

### Protocol Evolution (adding snapshot methods)
```python
# In srmf/interfaces.py -- add alongside existing methods per D-01
from __future__ import annotations

@runtime_checkable
class ConfigProvider(Protocol):
    # Existing Phase 11 methods (unchanged)
    async def risk_framework(self) -> RiskFramework: ...
    async def source_trust_catalog(self) -> SourceTrustCatalog: ...
    async def entity_resolution_config(self) -> dict: ...
    # NEW Phase 12 method
    async def create_snapshot(self) -> AssessmentConfigSnapshot: ...
```

### ToolDeps Evolution
```python
# In srmf/tools/deps.py -- add run_context field per D-11
from srmf.snapshots import RunContext

@dataclass(frozen=True)
class ToolDeps:
    store: DataStore
    http_client: httpx.AsyncClient
    llm: Any = None
    summarize_llm: Any = None
    embeddings: Any = None
    supplier_country: str = ""
    settings: SrmfSettings | None = None
    run_context: RunContext | None = None  # NEW: Phase 12 (optional for compat)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Flat `data/assessments/` directory | Run-id-keyed `data/assessments/{run_id}/` | Phase 12 | Concurrent run isolation |
| `clear_run_state()` wipes all state | Fresh directory per run -- clean by construction | Phase 12 | No cross-run interference |
| Config loaded on-demand, mutable | Frozen snapshot at run start | Phase 12 | Deterministic within a run |
| No audit trail for config | `snapshot_id` hash on every snapshot | Phase 12 | Config changes traceable |
| Integration plan: run_id as method param | Per-run resource with run_id in constructor | D-02/D-03 | Cleaner Protocol, simpler methods |

## Existing Code Analysis

### Files to Create
| File | Contents |
|------|----------|
| `srmf/snapshots.py` | `AssessmentConfigSnapshot`, `PromptSnapshot`, `ReferenceDataSnapshot`, `RunContext`, `generate_run_id()`, `compute_snapshot_id()`, `validate_framework_structure()` |

### Files to Modify
| File | Changes |
|------|---------|
| `srmf/interfaces.py` | Add `create_snapshot()` to ConfigProvider/PromptProvider, add `resolve_snapshot()` to ReferenceDataProvider. Remove `clear_run_state()` from AssessmentStore. Import snapshot types as string annotations. |
| `srmf/providers/config.py` | Add `create_snapshot()` method: loads raw dicts, validates structure, computes hash, returns `AssessmentConfigSnapshot`. |
| `srmf/providers/prompts.py` | Add `create_snapshot()` method: loads prompts, hashes each, computes overall hash, returns `PromptSnapshot`. |
| `srmf/providers/reference_data.py` | Add `resolve_snapshot()` method: resolves data_dir paths (symlink-safe), returns `ReferenceDataSnapshot` with version="dev". |
| `srmf/providers/store.py` | Add `run_id` to constructor (optional with default None for backward compat). `_assessments_dir()` returns `data_dir / "assessments" / run_id` when run_id is set. Remove `clear_run_state()`. |
| `srmf/providers/__init__.py` | Update `build_default_services()` signature/docs. May need run_id generation here or in caller. |
| `srmf/tools/deps.py` | Add `run_context: RunContext | None = None` field. |

### Existing Type Aliases (from store/base.py) Used in Snapshots
- `RiskFramework` -- wraps raw dict, provides accessor methods (theme_ids, indicators, traffic_light, etc.)
- `SourceTrustCatalog` -- wraps raw dict, provides domain_tier, source_tier, etc.
- `CpiData`, `IlabData`, `TipIndex`, etc. -- 11 reference data wrapper types

### Current data directory layout (on this machine)
```
data/
  curated/                   # 9 JSON files, 1.4MB total
    cpi_data.json
    epi_scores.json
    gsi_scores.json
    ilab_goods.json
    ituc_ratings.json
    tip_tiers.json
    uflpa_entities.json
    wb_cl_rates.json
    wgi_scores.json
  cache/                     # 4 sanctions XML files, ~170MB total
    sdn_advanced.xml         # 117MB
    eu_sanctions.xml         # 23MB
    uk_sanctions.xml         # 20MB
    consolidatedLegacyByPRN.xml  # 2MB
    download_timestamps.json
  uk_modern_slavery/         # 7 CSV files, ~87MB total
    StatementSummaries2020.csv through 2026.csv
  assessments/               # Flat directory with mixed files (legacy)
    entity_profile.json
    scoring_outcome.json
    report.json
    pipeline_input.json
    {supplier}_{date}.json   # named report files
    {supplier}_{date}.md     # named report files
```

### Import DAG (no cycles)
```
store/base.py               (RiskFramework, SourceTrustCatalog, etc.)
  ^
  |
snapshots.py                (snapshot dataclasses, RunContext, helpers)
  ^
  |
interfaces.py               (Protocols with string-annotated snapshot return types)
  ^
  |
providers/*.py              (implementations that import both snapshots and interfaces)
  ^
  |
tools/deps.py               (ToolDeps with RunContext field)
```

## Open Questions

1. **PromptSnapshot: Include raw prompt data or just hashes?**
   - What we know: Integration plan shows `prompts: dict[str, str]` and `prompt_hashes: dict[str, str]`. Tools don't currently read prompts from ToolDeps -- agents load them separately.
   - What's unclear: Whether tools will ever need prompt text from the snapshot.
   - Recommendation: Include both `prompts` (the actual text) and `prompt_hashes` (per-agent SHA-256). The cost is ~18KB of prompt text frozen in memory, which is negligible. Phase 13 agent migration benefits from having the data available.

2. **ReferenceDataSnapshot: Should it include `sector_goods_mapping.json`?**
   - What we know: `sector_goods_mapping.json` is in `srmf/conf/` (package data), loaded by `forced_labor.py` via a module-level cache. It's NOT part of the ConfigProvider Protocol.
   - What's unclear: Whether it should be part of config snapshot or treated as static package data.
   - Recommendation: Exclude from Phase 12 snapshots. It's static package data that doesn't change between deployments. The forced_labor tool already caches it module-level. Phase 13 tool migration can address if needed.

3. **build_default_services(): Where does run_id generation happen?**
   - What we know: D-12 says snapshot creation happens in `SrmfService.run_assessment()` (Phase 14). CLI does it inline temporarily.
   - What's unclear: Whether `build_default_services()` should accept a `run_id` parameter for constructing `FileAssessmentStore(data_dir, run_id)`.
   - Recommendation: `build_default_services()` should NOT take run_id -- it builds long-lived providers. The assessment store is special: it should be constructed separately per-run, not bundled into RuntimeServices. However, to avoid breaking RuntimeServices now, the backward-compat approach (run_id defaults to None in FileAssessmentStore) handles this cleanly. Phase 14's SrmfService will construct the store with an explicit run_id.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x + pytest-asyncio |
| Config file | `tests/conftest.py` (shared fixtures, --show-output) |
| Quick run command | `.venv/bin/python -m pytest tests/test_snapshots.py -q` |
| Full suite command | `.venv/bin/python -m pytest tests/ -q` |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DATA-01 | ConfigProvider.create_snapshot() returns frozen snapshot with deterministic hash | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_config_snapshot_creation -x` | Wave 0 |
| DATA-01 | Structural validation rejects invalid framework configs | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_framework_validation_rejects -x` | Wave 0 |
| DATA-01 | PromptProvider.create_snapshot() returns frozen snapshot with per-agent hashes | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_prompt_snapshot_creation -x` | Wave 0 |
| DATA-01 | Snapshot IDs are deterministic (same input = same hash) | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_snapshot_id_deterministic -x` | Wave 0 |
| DATA-02 | ReferenceDataProvider.resolve_snapshot() resolves paths correctly | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_reference_snapshot_resolution -x` | Wave 0 |
| DATA-02 | Symlink swap after snapshot does not affect running assessment | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_symlink_swap_isolation -x` | Wave 0 |
| DATA-03 | FileAssessmentStore(data_dir, run_id) writes to run_id subdirectory | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_store_run_id_isolation -x` | Wave 0 |
| DATA-03 | Two concurrent stores with different run_ids produce isolated output | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_concurrent_store_isolation -x` | Wave 0 |
| DATA-04 | RunContext dataclass is frozen and carries all snapshots | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_run_context_frozen -x` | Wave 0 |
| DATA-04 | ToolDeps accepts run_context field | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_tooldeps_run_context -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/test_snapshots.py -q`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_snapshots.py` -- covers DATA-01 through DATA-04 (all snapshot, validation, store, RunContext tests)
- [ ] No new framework install needed -- pytest + pytest-asyncio already available

## Project Constraints (from CLAUDE.md)

- **Spike before implement:** Verify unfamiliar library API behavior with throwaway scripts before committing
- **Frozen dataclasses:** All immutable containers use `@dataclass(frozen=True)` (project convention)
- **No import-time side effects:** `import srmf.snapshots` must read nothing from disk or env
- **ConfigurationError:** Use existing `srmf.errors.ConfigurationError` for validation failures
- **SOLID/DRY:** Single responsibility for each module; don't hand-roll what stdlib provides
- **Test output:** Every test must print actual results when `--show-output` is passed
- **No Co-Authored-By:** Git hooks strip them automatically
- **Zero new dependencies:** v2.0 additions are stdlib-only (typing.Protocol, dataclasses, hashlib)
- **Platform integration readiness:** Protocol contracts must work cleanly for platform implementations
- **Code review:** External AI reviewers (Codex, Gemini) will review -- write clean code first time

## Sources

### Primary (HIGH confidence)
- `srmf/interfaces.py` -- current 7 Protocol definitions, method signatures
- `srmf/providers/config.py`, `prompts.py`, `reference_data.py`, `store.py` -- current implementations
- `srmf/store/base.py` -- RiskFramework, SourceTrustCatalog, all accessor class definitions
- `srmf/tools/deps.py` -- current ToolDeps frozen dataclass
- `srmf/errors.py` -- ConfigurationError already defined
- `srmf/settings.py` -- PathSettings with data_dir and config_dir
- `srmf/conf/risk_framework.json` -- full framework structure (7 themes, indicators, confidence grades, red flags)
- `docs/INTEGRATION_PLAN.md` -- target architecture, snapshot shapes, data architecture layout
- `.planning/phases/11-protocols-providers/11-CONTEXT.md` -- Phase 11 decisions that Phase 12 builds on
- `.planning/phases/12-snapshots-data-architecture/12-CONTEXT.md` -- all locked decisions for Phase 12

### Secondary (MEDIUM confidence)
- Python 3.12 stdlib docs for hashlib, json, uuid, pathlib -- verified on this machine
- Integration plan data architecture section -- partially superseded by D-02/D-03 decisions

### Tertiary (LOW confidence)
- None -- all findings verified against source code and locked decisions

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- stdlib only, verified on this machine (Python 3.12)
- Architecture: HIGH -- all decisions locked in CONTEXT.md, existing code analyzed
- Pitfalls: HIGH -- derived from actual code analysis (import DAG, type wrappers, file layout)
- Validation: HIGH -- risk_framework.json structure analyzed in full detail

**Research date:** 2026-03-25
**Valid until:** 2026-04-25 (stable stdlib, no external deps to drift)
