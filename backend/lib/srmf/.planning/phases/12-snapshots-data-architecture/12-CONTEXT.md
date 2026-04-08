# Phase 12: Snapshots & Data Architecture - Context

**Gathered:** 2026-03-25
**Status:** Ready for planning

<domain>
## Phase Boundary

Config, prompts, and reference data are frozen into immutable per-run snapshots at assessment start, and a RunContext object carries these snapshots through the LangGraph pipeline into every tool. FileAssessmentStore evolves to write to run_id-keyed directories for concurrent isolation. All decisions favor platform integration readiness — Protocol contracts must work cleanly when the platform provides its own implementations.

</domain>

<decisions>
## Implementation Decisions

### Protocol evolution strategy
- **D-01:** Add `create_snapshot()` and `resolve_snapshot()` as NEW methods on existing ConfigProvider, PromptProvider, and ReferenceDataProvider Protocols — alongside current accessor methods. Phase 13 migrates callers to use snapshots, then removes the old accessors. No breaking changes in Phase 12.

### Per-run resource pattern
- **D-02:** AssessmentStore is a per-run resource — constructed with `run_id` baked into the instance. Protocol methods have no `run_id` parameter. `FileAssessmentStore(data_dir, run_id)` writes to `data/assessments/{run_id}/`. Platform's `PostgresAssessmentStore(pool, run_id)` wraps a shared DB pool per-run. This diverges from the integration plan (which had `run_id` as a method parameter) — the plan's approach made the store a long-lived service when it should be a per-run resource.
- **D-03:** ReferenceDataProvider is also a per-run resource — constructed with a resolved snapshot baked in. The 11 data methods (`cpi()`, `ilab()`, etc.) keep their Phase 11 signatures unchanged. `resolve_snapshot()` is the only new Protocol method. Internally, the provider reads from the snapshot's resolved paths. Platform's `MountedReferenceDataProvider` resolves symlink-versioned directories at construction.

### CLI reference data versioning
- **D-04:** For CLI dev mode (flat `data/curated/` dirs, no symlinks), `resolve_snapshot()` reads from `PathSettings.data_dir` directly. Version string defaults to `"dev"`. No `versions/` layout created locally. Platform overrides with its own symlink-aware resolution.

### Run ID format
- **D-05:** Format: `{timestamp}-{short_uuid}` — e.g., `20260325T044600-a1b2c3d4`. Timestamp prefix gives chronological sort order for debugging. 8-char hex UUID suffix prevents collision for concurrent runs.

### Run lifecycle
- **D-06:** No auto-cleanup of run directories in the SRMF library. CLI users manage their own disk. Platform handles retention via its own policy.
- **D-07:** `clear_run_state()` is removed from the AssessmentStore Protocol and implementation. With run_id isolation, each run writes to a fresh directory — clean state by construction.

### Snapshot validation
- **D-08:** Structural validation only at snapshot creation time. Validates: all 7 themes have required fields (id, weight, indicators), indicator `scoring_type` is in the known set (`fixed`, `ordinal`, `range`, `continuous`), red flag triggers reference valid theme IDs, confidence grade thresholds are monotonic. Does NOT reject: new trust tiers, weight changes, new indicators added to a theme, band boundary adjustments. Raises `ConfigurationError` on structural failures.

### Snapshot ID hashing
- **D-09:** SHA-256 of canonical sorted-key JSON, truncated to 12 hex chars. Deterministic — same config always produces the same hash. Applies to `AssessmentConfigSnapshot.snapshot_id`, `PromptSnapshot.snapshot_id`, and `ReferenceDataSnapshot.snapshot_id`.

### Snapshot dataclass location
- **D-10:** All frozen snapshot dataclasses (`AssessmentConfigSnapshot`, `PromptSnapshot`, `ReferenceDataSnapshot`) and `RunContext` live in a dedicated `srmf/snapshots.py` module. Clean separation from Protocol definitions (`interfaces.py`) and provider implementations (`providers/`). No import cycle risk.

### RunContext threading
- **D-11:** `RunContext` added as a field on `ToolDeps`: `run_context: RunContext | None = None`. Optional (`None`) during Phase 12 for backward compatibility. Phase 13 makes it required when tools are migrated to read from snapshots. ToolDeps remains `@dataclass(frozen=True)`, built once per assessment.

### Snapshot creation wiring
- **D-12:** Snapshot creation and RunContext assembly happen in `SrmfService.run_assessment()` — the natural orchestration point. Phase 12 builds the machinery (snapshot dataclasses, `create_snapshot()`/`resolve_snapshot()` methods, `RunContext`). Phase 14 builds `SrmfService` and wires it. CLI does snapshot creation inline temporarily until Phase 14.

### Claude's Discretion
- Exact fields on `ReferenceDataSnapshot` beyond version strings and resolved paths
- Internal caching strategy in providers (e.g., whether `FileReferenceDataProvider` caches loaded data across calls within a run)
- `PromptSnapshot` fields beyond `prompts: dict[str, str]` and `prompt_hashes: dict[str, str]`
- Plan sequencing and task breakdown

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Integration architecture
- `docs/INTEGRATION_PLAN.md` — Full integration architecture: Protocol designs, snapshot dataclass shapes, data architecture layout, platform data versioning, tool dependency rewiring table, phase-by-phase migration plan. Note: some Protocol signatures (AssessmentStore run_id as method param, ReferenceDataProvider snapshot as method param) have been superseded by decisions D-02 and D-03 above.

### Scoring and framework
- `docs/FRAMEWORK.md` — Scoring methodology, 7 risk themes, indicator types, validation rules that inform snapshot structural validation (D-08)

### Data sources
- `docs/DATA_REFERENCE.md` — External data source details relevant to reference data snapshot resolution

### Requirements
- `.planning/REQUIREMENTS.md` §Data Architecture — DATA-01 through DATA-04 requirements for this phase

### Prior phase context
- `.planning/phases/11-protocols-providers/11-CONTEXT.md` — Phase 11 decisions on Protocol layout, provider structure, singleton elimination. Especially D-06 (AssessmentStore evolution), D-09 (ReferenceDataProvider evolution), D-18 (RuntimeServices)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/interfaces.py` — 7 Protocol definitions from Phase 11. Phase 12 adds `create_snapshot()` to ConfigProvider/PromptProvider and `resolve_snapshot()` to ReferenceDataProvider
- `srmf/providers/store.py` — `FileAssessmentStore` with in-memory + file persistence. Phase 12 evolves with run_id constructor param and `data/assessments/{run_id}/` directories
- `srmf/providers/config.py`, `prompts.py`, `reference_data.py` — Existing file-based providers. Phase 12 adds snapshot creation methods
- `srmf/tools/deps.py` — `ToolDeps` frozen dataclass. Phase 12 adds `run_context: RunContext | None` field
- `srmf/errors.py` — `ConfigurationError` already exists from Phase 10, used by snapshot validation
- `srmf/settings.py` — `SrmfSettings` with `PathSettings` providing `data_dir` and `config_dir`

### Established Patterns
- `@dataclass(frozen=True)` for all immutable data containers (Phase 10 convention)
- Protocol + default implementation pattern (Phase 11)
- `from __future__ import annotations` in interface modules to avoid import cycles

### Integration Points
- `srmf/agents/graph.py` — `build_graph()` constructs the LangGraph pipeline. RunContext flows through ToolDeps into tools
- `srmf/agents/services.py` — `RuntimeServices` dataclass carries all providers. Phase 12 adds snapshot-aware construction
- `srmf/cli.py` — Temporary snapshot creation wiring until Phase 14 builds SrmfService

</code_context>

<specifics>
## Specific Ideas

- The integration plan's AssessmentStore Protocol with run_id-as-parameter was explicitly rejected in favor of per-run instance construction — the store should be a per-run resource, not a long-lived service. Same reasoning applied to ReferenceDataProvider with snapshot-as-parameter.
- The overarching principle: every decision must favor platform integration readiness. Protocol contracts must work cleanly when the platform provides PostgresAssessmentStore, MountedReferenceDataProvider, etc.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 12-snapshots-data-architecture*
*Context gathered: 2026-03-25*
