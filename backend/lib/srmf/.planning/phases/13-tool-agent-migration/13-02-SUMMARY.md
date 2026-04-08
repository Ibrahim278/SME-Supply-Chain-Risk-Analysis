---
phase: 13-tool-agent-migration
plan: 02
subsystem: tools
tags: [dependency-injection, reference-data, provider-pattern, migration]

requires:
  - phase: 13-01
    provides: "Evolved ToolDeps with run_context + assessment_store, LegacyDataStoreAdapter, reference_data_provider field"
provides:
  - All 6 reference data tool classes migrated from DataStore to ReferenceDataProvider
  - Registry wires ref data tools directly to deps.reference_data_provider
  - ScreenEntityTool UFLPA fallback uses ref_data parameter
  - All reference data tests use ReferenceDataProvider mocks
affects: [13-03, 13-04]

tech-stack:
  added: []
  patterns:
    - "Reference data tools take ref_data: ReferenceDataProvider in constructor instead of store: DataStore"
    - "Method name mapping: uk_modern_slavery() -> modern_slavery_statements()"

key-files:
  created: []
  modified:
    - srmf/tools/cpi.py
    - srmf/tools/country_indices.py
    - srmf/tools/forced_labor.py
    - srmf/tools/modern_slavery.py
    - srmf/tools/screening.py
    - srmf/tools/registry.py
    - tests/test_cpi.py
    - tests/test_country_risk.py
    - tests/test_worldbank.py
    - tests/test_forced_labor.py
    - tests/test_uflpa.py
    - tests/test_modern_slavery.py
    - tests/test_screening.py

key-decisions:
  - "ReferenceDataProvider (not ReferenceDataSnapshot) passed to tools -- tools need async data loading methods, not just path metadata"
  - "ScreenEntityTool parameter renamed from store to ref_data for UFLPA curated fallback"

patterns-established:
  - "ref_data pattern: tools store self._ref_data = ref_data and call await self._ref_data.cpi() etc."

requirements-completed: [DATA-05]

duration: 6min
completed: 2026-03-25
---

# Plan 13-02: Reference Data Tool Migration Summary

**Migrated 6 reference data tool classes (CPI, country indices, WorldBank ESG, forced labor, UFLPA, modern slavery) and ScreenEntityTool UFLPA fallback from DataStore to ReferenceDataProvider**

## Performance

- **Duration:** 6 min
- **Started:** 2026-03-25T08:37:34Z
- **Completed:** 2026-03-25T08:44:17Z
- **Tasks:** 2
- **Files modified:** 13

## Accomplishments
- All 6 reference data tool classes now read data from ReferenceDataProvider instead of DataStore
- Registry updated: ref data tools wired to deps.reference_data_provider (bypassing LegacyDataStoreAdapter)
- ScreenEntityTool UFLPA curated fallback migrated from store to ref_data parameter
- All 7 test files updated with ReferenceDataProvider mocks (35 ref data tests + 54 screening tests pass)
- Full test suite: 717 passed, zero regressions

## Task Commits

1. **Task 1: Migrate reference data tools to ReferenceDataProvider** - `c18a1fa` (feat)
2. **Task 2: Update registry and tests for ReferenceDataProvider** - `c2bd6de` (feat)

## Files Created/Modified
- `srmf/tools/cpi.py` - CpiLookupTool: store -> ref_data
- `srmf/tools/country_indices.py` - CountryIndicesTool + WorldbankEsgTool: store -> ref_data
- `srmf/tools/forced_labor.py` - CheckForcedLaborTool + CheckUflpaTool: store -> ref_data
- `srmf/tools/modern_slavery.py` - CheckModernSlaveryTool: store -> ref_data, uk_modern_slavery() -> modern_slavery_statements()
- `srmf/tools/screening.py` - ScreenEntityTool: store -> ref_data for UFLPA curated fallback
- `srmf/tools/registry.py` - build_toolsets extracts ref_data_provider for reference data tools
- `tests/test_cpi.py` - Mock ReferenceDataProvider instead of DataStore
- `tests/test_country_risk.py` - Mock ReferenceDataProvider for epi/ituc/gsi/tip
- `tests/test_worldbank.py` - Mock ReferenceDataProvider for wgi/child_labor
- `tests/test_forced_labor.py` - Mock ReferenceDataProvider for ilab
- `tests/test_uflpa.py` - Mock ReferenceDataProvider for uflpa
- `tests/test_modern_slavery.py` - Mock ReferenceDataProvider with modern_slavery_statements()
- `tests/test_screening.py` - UFLPA fallback tests use ref_data= parameter

## Decisions Made
- ReferenceDataProvider passed to tools (not ReferenceDataSnapshot) because tools need async data loading methods, not just path metadata. This is a pragmatic deviation from D-11's suggestion of ReferenceDataSnapshot.
- ScreenEntityTool parameter renamed from `store` to `ref_data` to match the new dependency type. CheckUflpaTool constructed inside the fallback path now receives the same ReferenceDataProvider.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
- Worktree did not have Plan 01 commits -- fast-forward merged before execution (standard parallel worktree procedure).
- forced_labor.py had been modified by Plan 01 (sector mapping cache refactored) -- adapted edits to match current file state.

## Next Phase Readiness
- All reference data reads eliminated from DataStore path
- Only mutable state operations (findings, entity_profile, scoring_outcome, report, page_cache) remain on legacy store
- Plan 3 can proceed with mutable state migration

## Self-Check: PASSED

- All 13 modified files verified present
- Both commit hashes (c18a1fa, c2bd6de) verified in git log
- Full test suite: 717 passed

---
*Phase: 13-tool-agent-migration*
*Completed: 2026-03-25*
