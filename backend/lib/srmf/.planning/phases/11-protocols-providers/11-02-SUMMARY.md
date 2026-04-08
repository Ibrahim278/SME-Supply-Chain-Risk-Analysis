---
phase: 11-protocols-providers
plan: 02
subsystem: infra
tags: [providers, file-io, protocol-implementations, dependency-injection, caching]

# Dependency graph
requires:
  - phase: 11-protocols-providers
    plan: 01
    provides: 7 @runtime_checkable Protocol interfaces in srmf/interfaces.py
  - phase: 10-packaging-settings
    provides: SrmfSettings with PathSettings for config_dir/data_dir paths
provides:
  - FileConfigProvider loading risk_framework.json, source_catalog.json, entity_resolution.json
  - FilePromptProvider loading prompts.json with system prompt extraction
  - FileReferenceDataProvider with all 11 curated data source accessors
  - FileAssessmentStore with in-memory + file-backed per-run persistence
  - srmf/providers/ package with re-exports and NullEventSink convenience import
affects: [11-03, 11-04, 12-snapshots, 13-migration, 14-service]

# Tech tracking
tech-stack:
  added: []
  patterns: [structural subtyping for Protocol conformance, async cached file loading with _acached pattern]

key-files:
  created:
    - srmf/providers/__init__.py
    - srmf/providers/config.py
    - srmf/providers/prompts.py
    - srmf/providers/reference_data.py
    - srmf/providers/store.py
    - tests/test_providers_fileimpls.py
  modified: []

key-decisions:
  - "Structural subtyping only -- no Protocol inheritance per research anti-patterns"
  - "Async caching via _acached pattern replicating FileDataStore design"
  - "FilePromptProvider extracts 'system' key from prompt entries (prompts.json is agent_name -> {system: text})"
  - "FileAssessmentStore entity_profile merge preserves orchestrator-set fields on update"

patterns-established:
  - "Provider _acached pattern: dict[str, Any] cache with async factory for lazy file loading"
  - "Sanctions path resolution via _SANCTIONS_FILENAMES mapping (reused from file_store.py)"
  - "Modern slavery CSV loading with utf-8-sig encoding and glob pattern"

requirements-completed: [PROV-02]

# Metrics
duration: 3min
completed: 2026-03-25
---

# Phase 11 Plan 02: File-Based Provider Implementations Summary

**4 file-based providers (config, prompts, reference data, assessment store) satisfying Protocol contracts with async caching and 18 behavioral tests**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-25T03:31:22Z
- **Completed:** 2026-03-25T03:35:17Z
- **Tasks:** 2
- **Files created:** 6

## Accomplishments
- Created srmf/providers/ package with 4 complete file-based provider implementations
- All 4 providers pass isinstance checks against their respective Protocol contracts
- 18 tests verify Protocol conformance, real data loading, round-trip persistence, and caching behavior
- Full test suite passes at 644 tests with zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1: Create srmf/providers/ package with 4 file-based provider implementations** - `d459a89` (feat)
2. **Task 2: Create tests for file-based providers (isinstance + behavioral)** - `ac8309c` (test)

## Files Created/Modified
- `srmf/providers/__init__.py` - Package init re-exporting all 4 providers + NullEventSink
- `srmf/providers/config.py` - FileConfigProvider: risk framework, source catalog, entity resolution config
- `srmf/providers/prompts.py` - FilePromptProvider: agent prompt template loading with system key extraction
- `srmf/providers/reference_data.py` - FileReferenceDataProvider: all 11 curated data source accessors
- `srmf/providers/store.py` - FileAssessmentStore: in-memory + file-backed per-run persistence
- `tests/test_providers_fileimpls.py` - 18 tests: isinstance checks, behavioral tests, round-trip persistence

## Decisions Made
- Structural subtyping only (no Protocol inheritance) per research anti-patterns documentation
- Replicated FileDataStore's _acached async caching pattern for consistency across all providers
- FilePromptProvider extracts 'system' key from each prompt entry since prompts.json stores {agent_name: {system: "...", ...}}
- FileAssessmentStore.save_entity_profile merges with existing profile to preserve orchestrator-set fields (matching FileDataStore behavior)

## Deviations from Plan

None -- plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None -- no external service configuration required.

## Next Phase Readiness
- All 4 file-based providers ready for Plan 03 (DefaultLlmProvider, DefaultBrightDataClient wrapper providers)
- Plan 04 (CLI wiring) can construct RuntimeServices using these providers
- srmf/providers/ package structure ready for additional provider implementations

## Self-Check: PASSED

All 7 created files verified on disk. Both commit hashes (d459a89, ac8309c) found in git log.

---
*Phase: 11-protocols-providers*
*Completed: 2026-03-25*
