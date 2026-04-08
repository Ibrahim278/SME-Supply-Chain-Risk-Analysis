---
phase: 13-tool-agent-migration
plan: 01
subsystem: tools
tags: [dependency-injection, dataclass, config-snapshot, assessment-store]

requires: []
provides:
  - Evolved ToolDeps with run_context (required) + assessment_store (required)
  - LegacyDataStoreAdapter bridging DataStore to new providers
  - Config-reading tools migrated to synchronous AssessmentConfigSnapshot
  - Pre-migration baseline test counts (717 passed)
affects: [13-02, 13-03, 13-04, 13-05]

tech-stack:
  added: []
  patterns:
    - "Config reads via self._config.risk_framework (sync) instead of await store.risk_framework() (async)"
    - "ToolDeps carries RunContext + AssessmentStore, not DataStore"

key-files:
  created:
    - srmf/store/adapter.py
    - .planning/phases/13-tool-agent-migration/baseline_test_counts.txt
  modified:
    - srmf/tools/deps.py
    - srmf/tools/scoring.py
    - srmf/tools/source_catalog.py
    - srmf/tools/findings.py
    - srmf/tools/brightdata.py
    - srmf/tools/registry.py
    - tests/test_scoring_engine.py
    - tests/test_source_catalog.py
    - tests/test_brightdata_search.py
    - tests/test_findings_store.py
    - tests/test_batch_tools.py
    - tests/test_budget.py

key-decisions:
  - "Added reference_data_provider as optional field on ToolDeps for Plan 2 bridge"
  - "LegacyDataStoreAdapter created in registry.build_toolsets for Plan 2 tools still using DataStore"
  - "build_finding_record takes SourceTrustCatalog directly instead of DataStore"

patterns-established:
  - "Config snapshot pattern: tools receive AssessmentConfigSnapshot at construction, access as sync attributes"
  - "Assessment store pattern: mutable state tools receive AssessmentStore typed parameter"

requirements-completed: []

duration: 25min
completed: 2026-03-25
---

# Plan 13-01: ToolDeps Evolution + Config Tool Migration Summary

**Evolved ToolDeps to carry RunContext + AssessmentStore, migrated 4 tool files (14 classes) from async DataStore config reads to sync AssessmentConfigSnapshot**

## Performance

- **Duration:** ~25 min
- **Started:** 2026-03-25T08:10:00Z
- **Completed:** 2026-03-25T08:35:00Z
- **Tasks:** 3
- **Files modified:** 15

## Accomplishments
- Pre-migration baseline captured: 717 tests passing
- ToolDeps evolved: run_context (required) + assessment_store (required), store field removed
- LegacyDataStoreAdapter created to bridge DataStore interface to new providers
- All config-reading tools (scoring 8 classes, source_catalog, findings, brightdata) migrated to sync config_snapshot access
- Registry updated to extract config from deps.run_context.config_snapshot
- All 717 tests passing post-migration

## Task Commits

1. **Task 0: Capture CLI baseline** - `8f7afe6` (chore)
2. **Task 1: Evolve ToolDeps + create adapter** - `5d3f87e` (feat)
3. **Task 2: Migrate config tools + update tests** - `682b8a4` (feat)

## Files Created/Modified
- `srmf/tools/deps.py` - Evolved ToolDeps dataclass with new required fields
- `srmf/store/adapter.py` - LegacyDataStoreAdapter bridging DataStore to providers
- `srmf/tools/scoring.py` - 8 scoring tool classes migrated to config snapshot
- `srmf/tools/source_catalog.py` - SourceCatalogTool migrated to config snapshot
- `srmf/tools/findings.py` - Finding tools migrated to config/store split
- `srmf/tools/brightdata.py` - 2 BrightData tools migrated to config snapshot
- `srmf/tools/registry.py` - build_toolsets extracts config + assessment_store from deps

## Decisions Made
- Added `reference_data_provider: Any = None` as optional field on ToolDeps to bridge Plan 2 tools
- Created LegacyDataStoreAdapter inside build_toolsets for tools not yet migrated
- build_finding_record function parameter changed from DataStore to SourceTrustCatalog directly

## Deviations from Plan

### Auto-fixed Issues

**1. Fixed test_batch_tools.py and test_budget.py**
- **Found during:** Task 2 (config tool migration)
- **Issue:** These test files construct ToolDeps with old `store` kwarg, not listed in plan
- **Fix:** Updated both tests to use new ToolDeps signature with run_context + assessment_store
- **Files modified:** tests/test_batch_tools.py, tests/test_budget.py
- **Verification:** All 717 tests pass

---

**Total deviations:** 1 auto-fixed (blocking - tests using removed field)
**Impact on plan:** Essential fix for correctness. No scope creep.

## Issues Encountered
- Agent crashed mid-task due to API error; work was recovered from worktree and completed manually

## Next Phase Readiness
- ToolDeps has new shape, all config tools migrated
- Plan 2 can proceed with reference data tool migration
- LegacyDataStoreAdapter available for tools not yet migrated

---
*Phase: 13-tool-agent-migration*
*Completed: 2026-03-25*
