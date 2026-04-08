# Phase 12: Snapshots & Data Architecture - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-25
**Phase:** 12-snapshots-data-architecture
**Areas discussed:** Protocol evolution, CLI reference data versioning, Run ID format & lifecycle, Snapshot validation strictness, RunContext in ToolDeps, Snapshot dataclass location, Snapshot ID hashing, clear_run_state evolution, Store per-run construction, AssessmentStore Protocol run_id, Snapshot creation wiring, ReferenceDataSnapshot shape

---

## Round 1

### Protocol evolution

| Option | Description | Selected |
|--------|-------------|----------|
| Add alongside | Add create_snapshot()/resolve_snapshot() as new methods alongside existing Phase 11 methods. Phase 13 migrates callers, then removes old ones. | ✓ |
| Replace methods | Replace current accessor methods with create_snapshot(). All callers updated in Phase 12. | |
| Separate snapshot Protocols | New SnapshotConfigProvider/SnapshotReferenceDataProvider Protocols. Original untouched. | |

**User's choice:** Add alongside
**Notes:** Consistent with incremental evolution — Phase 12 adds, Phase 13 migrates.

---

### CLI reference data versioning

| Option | Description | Selected |
|--------|-------------|----------|
| Passthrough | resolve_snapshot() reads from PathSettings.data_dir directly. Version defaults to "dev". No versions/ layout locally. | ✓ |
| Symlink resolution always | Always resolves symlinks via readlink(). Falls back to raw path if no symlink. | |
| Adopt versions/ locally | Restructure local data/ to match platform layout. | |

**User's choice:** Passthrough
**Notes:** Platform overrides with its own symlink-aware implementation.

---

### Run ID format

| Option | Description | Selected |
|--------|-------------|----------|
| Timestamp + short UUID | Format: 20260325T044600-a1b2c3d4. Human-readable sort + collision safety. | ✓ |
| UUID4 only | Standard uuid4 hex string. Universally unique but not sortable. | |
| Timestamp only | ISO-ish format. Sortable but collision risk. | |

**User's choice:** Timestamp + short UUID

---

### Run lifecycle / cleanup

| Option | Description | Selected |
|--------|-------------|----------|
| No auto-cleanup | Runs persist until manually deleted. Library has no cleanup code. | ✓ |
| Optional max-runs config | SrmfSettings gains max_retained_runs. Prunes oldest at start. | |
| clear_run_state per run_id | Keep clear_run_state() but make per-run_id. | |

**User's choice:** No auto-cleanup

---

### Snapshot validation strictness

| Option | Description | Selected |
|--------|-------------|----------|
| Structural only | Validate shape: required keys, known indicator types, valid scoring modes. Additive changes pass silently. | ✓ |
| Strict schema | Full Pydantic model validation. Any unknown field raises ConfigurationError. | |
| Minimal / log-only | Only check valid JSON. Log warnings for suspicious patterns. | |

**User's choice:** Structural only

---

## Round 2

### RunContext in ToolDeps

| Option | Description | Selected |
|--------|-------------|----------|
| Add to ToolDeps | Add run_context: RunContext | None field. Built once at assessment start. | ✓ |
| In PipelineState | Add to PipelineState TypedDict. Flows through LangGraph state. | |
| Standalone injection | Passed as separate argument through function signatures. | |

**User's choice:** Add to ToolDeps

---

### Snapshot dataclass location

| Option | Description | Selected |
|--------|-------------|----------|
| srmf/snapshots.py | Dedicated module for all frozen snapshot dataclasses + RunContext. | ✓ |
| In srmf/interfaces.py | Colocate with Protocol definitions. | |
| In provider modules | Each snapshot in its provider module. | |

**User's choice:** srmf/snapshots.py

---

### Snapshot ID hashing

| Option | Description | Selected |
|--------|-------------|----------|
| SHA-256 of canonical JSON, truncated 12 hex | Deterministic, readable in logs. | ✓ |
| SHA-256 full | Full 64-char digest. Maximum collision resistance. | |
| Content-addressable UUID5 | Looks like a UUID, deterministic. | |

**User's choice:** SHA-256 truncated to 12 hex

---

### clear_run_state evolution

| Option | Description | Selected |
|--------|-------------|----------|
| Remove it | With run_id isolation, fresh directory = clean state by construction. | ✓ |
| Keep as per-run delete | Evolve to clear_run_state(run_id). Useful for retries. | |
| Replace with archive | archive_run(run_id) moves to _archived/. | |

**User's choice:** Remove it

---

## Round 3

### AssessmentStore + run_id association

| Option | Description | Selected |
|--------|-------------|----------|
| Per-run instance | Construct with run_id baked in. Methods stay clean. | ✓ |
| run_id as method parameter | Match integration plan literally. One store serves all runs. | |
| Abstract away | Factory method creates run-scoped store. | |

**User's choice:** Per-run instance
**Notes:** User asked why the integration plan wanted run_id as method param. Explained it was designed for PostgresAssessmentStore (shared DB pool). User said "I don't care if it's out of scope for v2. I want the best decision made now so we don't regret it later." Per-run instance works for both File and Postgres — pool is a constructor arg, store wraps it per-run.

---

### Snapshot creation wiring

| Option | Description | Selected |
|--------|-------------|----------|
| In SrmfService.run_assessment() | Natural orchestration point. Phase 12 builds machinery, Phase 14 wires it. | ✓ |
| In build_default_services() | Snapshots at construction time. Couples snapshot to services lifecycle. | |
| In CLI before graph start | Inline creation. Simple but moves to SrmfService in Phase 14. | |

**User's choice:** In SrmfService.run_assessment()

---

### ReferenceDataSnapshot shape

**User's choice:** Snapshot baked into provider instance — consistent with AssessmentStore per-run pattern. Data methods keep Phase 11 signatures. resolve_snapshot() is the only new Protocol method.
**Notes:** User asked what the integration plan really meant. Explained the plan's two-layer approach: snapshot as lightweight path bookmark, data loaded lazily by provider methods taking snapshot as param. User then asked for the best option. Recommended baking snapshot into provider instance (same pattern as AssessmentStore). User noted the overarching goal: every decision must favor platform integration readiness.

---

## Key User Feedback

User emphasized: **"The final goal is to be integration ready into the main platform. Every decision must favor that."** This was saved to memory as a guiding principle for all v2.0 decisions.

## Claude's Discretion

- Exact fields on ReferenceDataSnapshot beyond version strings and resolved paths
- Internal caching strategy in providers
- PromptSnapshot fields beyond prompts dict and prompt_hashes dict
- Plan sequencing and task breakdown

## Deferred Ideas

None — discussion stayed within phase scope
