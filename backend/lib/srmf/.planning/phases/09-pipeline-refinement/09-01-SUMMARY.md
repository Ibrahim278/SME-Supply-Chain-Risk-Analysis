---
phase: 09-pipeline-refinement
plan: 01
subsystem: screening
tags: [config-driven, pydantic, validation, indicator-routing, lru-cache]

# Dependency graph
requires:
  - phase: 03-sanctions-compliance
    provides: "ScreenEntityTool, classify_match, sanctions_files, entity_config loaders"
provides:
  - "FrameworkIndicators class with validated indicator semantics"
  - "load_framework_indicators() cached loader with fail-fast validation"
  - "screening_roles config section in risk_framework.json"
  - "xml_list_routing config section in entity_resolution.json"
  - "Config-driven screening.py with zero hardcoded indicator IDs"
affects: [09-02, 09-03, 09-04, 09-05]

# Tech tracking
tech-stack:
  added: []
  patterns: ["Config-driven indicator semantics via FrameworkIndicators", "Virtual base indicator pattern for routing indirection", "Fail-fast config validation at load time"]

key-files:
  created:
    - tests/test_entity_config.py
  modified:
    - srmf/conf/risk_framework.json
    - srmf/conf/entity_resolution.json
    - srmf/tools/entity_config.py
    - srmf/tools/screening.py
    - tests/test_screening.py

key-decisions:
  - "UFLPA curated fallback indicator resolved from dataset_routing config instead of hardcoded string"
  - "FrameworkIndicators is a plain class (not Pydantic) since it is internal-only normalized output"

patterns-established:
  - "Config-driven indicator semantics: all indicator references in screening flow read from FrameworkIndicators, never hardcoded"
  - "Virtual base indicator: T2_SANCTIONS exists in routing but not in framework indicator definitions, validated at load time"
  - "Fail-fast config validation: load_framework_indicators raises ValueError with actionable messages for any config inconsistency"

requirements-completed: [REFN-01]

# Metrics
duration: 7min
completed: 2026-03-19
---

# Phase 09 Plan 01: Config Extraction Summary

**Config-driven FrameworkIndicators loader with fail-fast validation, eliminating all 6 hardcoded indicator coupling points from screening.py**

## Performance

- **Duration:** 7 min
- **Started:** 2026-03-19T21:52:14Z
- **Completed:** 2026-03-19T21:59:37Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments
- Externalized all hardcoded indicator IDs from screening.py into validated FrameworkIndicators config
- Created comprehensive fail-fast validation for all indicator references (9 validation checks)
- Added 14 new tests covering every validation error path and happy cases
- All 518 tests pass (504 existing + 14 new config validation tests)

## Task Commits

Each task was committed atomically:

1. **Task 1: Add config sections and build FrameworkIndicators loader** - `894bf9a` (feat)
2. **Task 2: Refactor screening.py to config-driven + comprehensive tests** - `6374a82` (feat)

## Files Created/Modified
- `srmf/conf/risk_framework.json` - Added screening_roles section with pep_indicators, interpol_indicators, sanctions config
- `srmf/conf/entity_resolution.json` - Added xml_list_routing to screening section
- `srmf/tools/entity_config.py` - Added FrameworkIndicators, Pydantic config models, load_framework_indicators() loader, reset function
- `srmf/tools/screening.py` - Refactored all 6 coupling points to use FrameworkIndicators; zero hardcoded indicator IDs remain
- `tests/test_entity_config.py` - 14 tests covering loader happy path and all validation error cases
- `tests/test_screening.py` - Added _make_framework_indicators helper, updated all unit tests to pass framework parameter

## Decisions Made
- UFLPA curated fallback indicator resolved from dataset_routing config via resolve_indicator("us_dhs_uflpa", ...) instead of hardcoded "T3_UFLPA" -- ensures consistency with rest of config-driven approach
- FrameworkIndicators is a plain class (not Pydantic) since it is internal-only normalized output, not a config parse target

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Eliminated 7th coupling point in UFLPA curated fallback**
- **Found during:** Task 2 (screening.py refactor)
- **Issue:** The plan identified 6 coupling points but the UFLPA curated fallback at line 164 also hardcoded "T3_UFLPA"
- **Fix:** Replaced with resolve_indicator("us_dhs_uflpa", config.dataset_routing) to read indicator from config
- **Files modified:** srmf/tools/screening.py
- **Verification:** Regex check confirms zero T1_/T2_/T3_ string literals in executable code
- **Committed in:** 6374a82 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 missing critical)
**Impact on plan:** Essential for achieving the stated goal of zero hardcoded indicator IDs. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- FrameworkIndicators loader is ready for consumption by Phase 9 plans 02-05
- Pre-compute node (plan 02) and agent wrappers (plan 03) can import load_framework_indicators directly
- All existing integration tests pass unchanged, confirming backward compatibility

## Self-Check: PASSED

All files exist, all commits verified.

---
*Phase: 09-pipeline-refinement*
*Completed: 2026-03-19*
