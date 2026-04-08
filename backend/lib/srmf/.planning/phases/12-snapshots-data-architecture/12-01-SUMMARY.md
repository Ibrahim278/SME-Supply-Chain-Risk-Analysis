---
phase: 12-snapshots-data-architecture
plan: 01
subsystem: data-architecture
tags: [dataclass, frozen, snapshot, run-context, protocol, sha256, validation]

# Dependency graph
requires:
  - phase: 11-protocols-providers
    provides: Protocol interfaces (ConfigProvider, PromptProvider, ReferenceDataProvider, AssessmentStore), file-based provider implementations
  - phase: 10-packaging-settings
    provides: SrmfSettings, ConfigurationError, ToolDeps with settings field
provides:
  - "srmf/snapshots.py: frozen snapshot dataclasses (AssessmentConfigSnapshot, PromptSnapshot, ReferenceDataSnapshot, RunContext)"
  - "compute_snapshot_id(): deterministic 12-char hex SHA-256 hash for config identity"
  - "generate_run_id(): timestamped unique run identifier ({YYYYMMDDTHHMMSS}-{8hex})"
  - "validate_framework_structure(): structural validation of risk_framework.json"
  - "Protocol interfaces with snapshot creation methods on ConfigProvider, PromptProvider, ReferenceDataProvider"
  - "ToolDeps.run_context field for RunContext threading into tools"
  - "AssessmentStore Protocol without clear_run_state (D-07 run_id isolation)"
affects: [12-02, 13-tool-migration, 14-service-layer]

# Tech tracking
tech-stack:
  added: []
  patterns: [frozen-snapshot-identity, deterministic-config-hashing, run-context-threading]

key-files:
  created:
    - srmf/snapshots.py
    - tests/test_snapshots.py
  modified:
    - srmf/interfaces.py
    - srmf/tools/deps.py
    - srmf/providers/config.py
    - srmf/providers/prompts.py
    - srmf/providers/reference_data.py
    - tests/test_interfaces.py

key-decisions:
  - "Snapshot types used as string annotations in Protocols via from __future__ import annotations -- no import cycle"
  - "Provider stubs (NotImplementedError) added for isinstance compat until Plan 02 implements real methods"
  - "Covariance checker updated to handle unresolved string annotations vs resolved types"

patterns-established:
  - "Frozen snapshot identity: SHA-256 of canonical JSON (sorted keys, compact separators), truncated to 12 hex chars"
  - "RunContext threading: optional RunContext field on ToolDeps, None default for backward compatibility"
  - "Protocol evolution: add new methods alongside existing ones, implementations get stubs until real implementation"

requirements-completed: [DATA-01, DATA-04]

# Metrics
duration: 8min
completed: 2026-03-25
---

# Phase 12 Plan 01: Snapshot Types & Protocol Evolution Summary

**Frozen snapshot dataclasses with deterministic SHA-256 identity, RunContext for per-run immutability, and Protocol evolution with snapshot creation methods**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-25T05:45:59Z
- **Completed:** 2026-03-25T05:54:28Z
- **Tasks:** 2
- **Files modified:** 9

## Accomplishments
- Created srmf/snapshots.py with 4 frozen dataclasses, 3 helper functions, and structural validation
- Evolved all 3 data Protocols with snapshot creation/resolution methods
- Removed clear_run_state from AssessmentStore Protocol per D-07
- Added RunContext field to ToolDeps for backward-compatible snapshot threading
- Full test suite: 707 tests passing with zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1: Create srmf/snapshots.py with all snapshot dataclasses, RunContext, and helpers** - `d561d9c` (feat)
2. **Task 2: Evolve Protocol interfaces and ToolDeps with snapshot methods** - `6292752` (feat)

## Files Created/Modified
- `srmf/snapshots.py` - Frozen snapshot dataclasses, compute_snapshot_id, generate_run_id, validate_framework_structure
- `srmf/interfaces.py` - ConfigProvider.create_snapshot, PromptProvider.create_snapshot, ReferenceDataProvider.resolve_snapshot, removed clear_run_state from AssessmentStore
- `srmf/tools/deps.py` - Added run_context: RunContext | None field
- `srmf/providers/config.py` - NotImplementedError stub for create_snapshot
- `srmf/providers/prompts.py` - NotImplementedError stub for create_snapshot
- `srmf/providers/reference_data.py` - NotImplementedError stub for resolve_snapshot
- `tests/test_snapshots.py` - 23 tests covering snapshot identity, validation, frozen-ness, Protocol methods, ToolDeps
- `tests/test_interfaces.py` - Updated Protocol method counts, covariance checker for string annotations

## Decisions Made
- Snapshot types are used as string annotations in Protocol definitions via `from __future__ import annotations`, avoiding any import of srmf.snapshots in interfaces.py and preventing import cycles
- Provider implementations received NotImplementedError stubs for new snapshot methods to maintain isinstance compatibility with updated Protocols. Plan 12-02 implements the real methods
- The covariance check in test_interfaces.py was updated to handle the case where Protocol annotations are unresolved strings while implementation annotations are resolved types

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Provider isinstance checks failing after Protocol evolution**
- **Found during:** Task 2 (Protocol interface evolution)
- **Issue:** Adding create_snapshot/resolve_snapshot to Protocols caused existing providers to fail isinstance checks since they lacked the new methods
- **Fix:** Added NotImplementedError stubs to FileConfigProvider, FilePromptProvider, FileReferenceDataProvider
- **Files modified:** srmf/providers/config.py, srmf/providers/prompts.py, srmf/providers/reference_data.py
- **Verification:** isinstance checks pass, 707 tests green
- **Committed in:** 6292752 (Task 2 commit)

**2. [Rule 3 - Blocking] Covariance checker failing on string annotation vs resolved type**
- **Found during:** Task 2 (Protocol interface evolution)
- **Issue:** test_protocol_return_annotations_covariant compared unresolved string "AssessmentConfigSnapshot" with resolved class type, failing the covariance check
- **Fix:** Added string-vs-type comparison branch to _is_covariant_return
- **Files modified:** tests/test_interfaces.py
- **Verification:** All covariance tests pass
- **Committed in:** 6292752 (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (2 blocking)
**Impact on plan:** Both fixes necessary for full test suite to pass. No scope creep -- stubs are explicitly temporary (Plan 02 replaces them).

## Issues Encountered
None beyond the auto-fixed deviations above.

## Known Stubs
- `srmf/providers/config.py:60` - `create_snapshot()` raises NotImplementedError (Plan 12-02 implements)
- `srmf/providers/prompts.py:44` - `create_snapshot()` raises NotImplementedError (Plan 12-02 implements)
- `srmf/providers/reference_data.py:139` - `resolve_snapshot()` raises NotImplementedError (Plan 12-02 implements)

These stubs are intentional -- Plan 12-02 (Wave 2, depends on 12-01) implements the real methods.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Snapshot type contracts established and tested -- Plan 12-02 can implement provider methods against these contracts
- RunContext field available on ToolDeps -- Phase 13 tool migration can wire snapshot data through tools
- All 707 tests passing -- clean baseline for Plan 12-02

---
*Phase: 12-snapshots-data-architecture*
*Completed: 2026-03-25*
