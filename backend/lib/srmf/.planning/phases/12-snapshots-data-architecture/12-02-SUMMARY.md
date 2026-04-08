---
phase: 12-snapshots-data-architecture
plan: 02
subsystem: data-architecture
tags: [snapshot, frozen-dataclass, run-id, provider, sha256, symlink-resolution, deterministic-hashing]

# Dependency graph
requires:
  - phase: 12-snapshots-data-architecture
    plan: 01
    provides: Frozen snapshot dataclasses (AssessmentConfigSnapshot, PromptSnapshot, ReferenceDataSnapshot), compute_snapshot_id, generate_run_id, validate_framework_structure, Protocol interfaces with snapshot methods
  - phase: 11-protocols-providers
    provides: File-based provider implementations (FileConfigProvider, FilePromptProvider, FileReferenceDataProvider, FileAssessmentStore)
provides:
  - "FileConfigProvider.create_snapshot(): loads raw JSON, validates framework, returns frozen AssessmentConfigSnapshot with deterministic ID"
  - "FilePromptProvider.create_snapshot(): loads prompts, per-agent SHA-256 hashes, returns frozen PromptSnapshot with deterministic ID"
  - "FileReferenceDataProvider.resolve_snapshot(): resolves symlinks at call time, returns frozen ReferenceDataSnapshot with 'dev' versions"
  - "FileAssessmentStore run_id isolation: data_dir/assessments/{run_id}/ per-run directories, auto-generated or explicit"
  - "clear_run_state removed from FileAssessmentStore (structural isolation by construction)"
affects: [13-tool-migration, 14-service-layer]

# Tech tracking
tech-stack:
  added: []
  patterns: [snapshot-creation-from-raw-json, symlink-resolution-at-snapshot-time, run-id-directory-isolation]

key-files:
  created: []
  modified:
    - srmf/providers/config.py
    - srmf/providers/prompts.py
    - srmf/providers/reference_data.py
    - srmf/providers/store.py
    - tests/test_providers_fileimpls.py

key-decisions:
  - "Hash raw JSON dicts BEFORE wrapping in accessor classes (RiskFramework/SourceTrustCatalog are not JSON-serializable)"
  - "Per-agent prompt hashes truncated to 12 hex chars matching snapshot_id format"
  - "Reference data versions default to 'dev' for CLI mode (no versions/ directory layout yet)"
  - "FileAssessmentStore backward compat: run_id=None generates one automatically via generate_run_id()"

patterns-established:
  - "Snapshot creation pattern: load raw data, validate, hash raw, wrap in accessor classes, return frozen dataclass"
  - "Run-id isolation: each FileAssessmentStore writes to data_dir/assessments/{run_id}/ -- clean state by construction"
  - "Symlink-safe snapshot: Path.resolve() at snapshot time ensures directory swaps don't affect running assessment"

requirements-completed: [DATA-01, DATA-02, DATA-03, DATA-04]

# Metrics
duration: 9min
completed: 2026-03-25
---

# Phase 12 Plan 02: Provider Snapshot Implementations & Store Run-ID Isolation Summary

**Frozen snapshot creation on all file providers with deterministic SHA-256 IDs, symlink-safe reference data resolution, and per-run_id directory isolation on FileAssessmentStore**

## Performance

- **Duration:** 9 min
- **Started:** 2026-03-25T05:59:21Z
- **Completed:** 2026-03-25T06:08:21Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments
- Implemented create_snapshot() on FileConfigProvider with framework validation and deterministic hashing of raw JSON
- Implemented create_snapshot() on FilePromptProvider with per-agent SHA-256 hashes
- Implemented resolve_snapshot() on FileReferenceDataProvider with symlink resolution at call time
- Evolved FileAssessmentStore with optional run_id constructor parameter and per-run_id directory isolation
- Removed clear_run_state from FileAssessmentStore (D-07: structural isolation by construction)
- Full test suite: 717 tests passing with zero regressions

## Task Commits

Each task was committed atomically (TDD: test then feat):

1. **Task 1: Implement create_snapshot() on FileConfigProvider and FilePromptProvider** - `95cb23e` (feat)
2. **Task 2: Implement resolve_snapshot(), store run_id isolation, remove clear_run_state** - `04e3a9c` (feat)

## Files Created/Modified
- `srmf/providers/config.py` - create_snapshot() loads raw JSON, validates framework, computes deterministic hash, wraps in accessor classes
- `srmf/providers/prompts.py` - create_snapshot() loads prompts, per-agent SHA-256 hashes (12 hex chars), deterministic snapshot_id
- `srmf/providers/reference_data.py` - resolve_snapshot() resolves symlinks via Path.resolve(), returns frozen snapshot with "dev" versions
- `srmf/providers/store.py` - run_id constructor parameter (optional with auto-generation), _assessments_dir includes run_id, clear_run_state removed
- `tests/test_providers_fileimpls.py` - 10 new tests (snapshot creation, determinism, validation, symlink isolation, run_id explicit/default/concurrent, no clear_run_state)

## Decisions Made
- Raw JSON dicts are hashed BEFORE wrapping in RiskFramework/SourceTrustCatalog accessor classes because those classes are not JSON-serializable (this is the correct approach per research Pitfall 3)
- Reference data versions default to "dev" for CLI mode -- the versioned directory layout will be added in future phases
- FileAssessmentStore(data_dir) with no run_id auto-generates one via generate_run_id() for backward compatibility; build_default_services() requires no changes
- Per-agent prompt hashes use the same 12-char truncated SHA-256 format as snapshot_id for consistency

## Deviations from Plan

None -- plan executed exactly as written.

## Issues Encountered
None.

## Known Stubs
None -- all Plan 12-01 stubs (NotImplementedError) have been replaced with real implementations.

## User Setup Required
None -- no external service configuration required.

## Next Phase Readiness
- All 4 file-based providers now fully satisfy their updated Protocols with real snapshot methods
- RunContext can be constructed from provider snapshots -- Phase 13 tool migration can wire snapshot data through ToolDeps
- Store run_id isolation enables concurrent assessments -- Phase 14 service layer can construct per-request stores
- 717 tests passing -- clean baseline for next phase

## Self-Check: PASSED

All 6 files verified present. Both task commits (95cb23e, 04e3a9c) verified in git log.

---
*Phase: 12-snapshots-data-architecture*
*Completed: 2026-03-25*
