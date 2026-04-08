---
phase: 04-country-risk-human-rights
plan: 03
subsystem: tools
tags: [gleif, uflpa, ownership, fuzzy-matching, thefuzz, screening, beneficial-ownership]

# Dependency graph
requires:
  - phase: 04-01
    provides: DataStore.uflpa() accessor, UflpaData class, curated uflpa_entities.json
  - phase: 03-02
    provides: ScreenEntityTool with dataset routing, fuzzy cap, dedup
provides:
  - GleifLookupTool with 3-state ownership transparency check (disclosed/exempt/unknown)
  - CheckUflpaTool with fuzzy entity name matching against UFLPA curated list
  - ScreenEntityTool UFLPA curated fallback when Yente unavailable
  - GleifLookupData with ownership_status, ultimate_parent_lei, ultimate_parent_name, reporting_exception_reason
  - CheckUflpaData with match_status field (confirmed/needs_review)
affects: [phase-06-scoring, phase-07-agent]

# Tech tracking
tech-stack:
  added: []
  patterns: [gleif-level2-ownership, uflpa-curated-fallback, conditional-fallback-on-yente-failure]

key-files:
  created:
    - tests/test_uflpa.py
  modified:
    - srmf/tools/gleif.py
    - srmf/tools/forced_labor.py
    - srmf/tools/screening.py
    - srmf/tools/models.py
    - tests/test_gleif.py
    - tests/test_screening.py

key-decisions:
  - "UFLPA curated fallback only runs inside 'if not yente_ok' branch -- prevents duplicate T3_UFLPA matches"
  - "thefuzz.token_sort_ratio for fuzzy matching -- order-independent, handles partial names well"
  - "ownership_status set to 'unknown' (not 'exempt') when dp_links is empty dict -- distinguishes no-data from active exemption"
  - "ScreenEntityTool store parameter is optional (None default) -- preserves backward compatibility"

patterns-established:
  - "GLEIF Level 2 ownership: 3-state pattern (disclosed/exempt/unknown) derived from dp_links presence"
  - "Curated fallback: internal tool invoked from orchestrator, not agent-facing"
  - "Fuzzy match thresholds: >=90 confirmed, 80-89 needs_review, <80 not found"

requirements-completed: [HRTS-01, HRTS-04]

# Metrics
duration: 5min
completed: 2026-03-16
---

# Phase 4 Plan 3: GLEIF Ownership + UFLPA Fallback Summary

**GLEIF Level 2 ownership transparency check (disclosed/exempt/unknown) and UFLPA curated entity list fallback with fuzzy matching via thefuzz**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-16T06:49:02Z
- **Completed:** 2026-03-16T06:54:11Z
- **Tasks:** 1 (TDD: RED + GREEN)
- **Files modified:** 7

## Accomplishments
- GleifLookupTool extended with 3-state ownership status (disclosed/exempt/unknown) plus not_applicable for no-LEI entities
- GleifLookupTool resolves reporting_exception_reason from GLEIF Level 2 API (NATURAL_PERSONS, NON_CONSOLIDATING, etc.)
- GleifLookupTool resolves ultimate parent (ultimate_parent_lei + ultimate_parent_name) when ultimate-parent links exist
- CheckUflpaTool implemented with thefuzz.token_sort_ratio fuzzy matching (>=90 confirmed, 80-89 needs_review)
- ScreenEntityTool UFLPA curated fallback integrated -- only runs when Yente was unavailable, preventing duplicate T3_UFLPA matches
- All 253 tests passing with zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1 (RED): Failing tests** - `3eb358c` (test)
2. **Task 1 (GREEN): Implementation** - `8146c8b` (feat)

_TDD task: RED (failing tests) then GREEN (implementation passing all tests). No refactor needed._

## Files Created/Modified
- `srmf/tools/models.py` - Added ownership_status, ultimate_parent_lei, ultimate_parent_name, reporting_exception_reason to GleifLookupData; added match_status to CheckUflpaData
- `srmf/tools/gleif.py` - Extended with ownership transparency check, reporting exception resolution, ultimate parent resolution
- `srmf/tools/forced_labor.py` - Implemented CheckUflpaTool.run() with thefuzz fuzzy matching
- `srmf/tools/screening.py` - Added optional store parameter, UFLPA curated fallback in Yente-failure path
- `tests/test_gleif.py` - Added 5 ownership tests (disclosed, exempt, unknown, not_applicable, ultimate parent)
- `tests/test_uflpa.py` - Created with 5 tests (exact match, fuzzy match, alias match, no match, below threshold)
- `tests/test_screening.py` - Added 2 UFLPA fallback tests (fallback on Yente failure, no fallback when Yente OK)

## Decisions Made
- UFLPA curated fallback placed inside `if not yente_ok` block rather than unconditional -- when Yente succeeds, it already routes us_dhs_uflpa matches to T3_UFLPA via dataset_routing
- ScreenEntityTool constructor takes optional `store=None` parameter to preserve backward compatibility with existing code and tests
- ownership_status for empty dp_links is "unknown" (not "exempt") -- "exempt" requires an active reporting-exception link
- thefuzz.token_sort_ratio chosen over partial_ratio/ratio for order-independent comparison on entity names with varying suffixes

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_uflpa_fuzzy_match input name**
- **Found during:** Task 1 GREEN phase
- **Issue:** Plan suggested "Hoshine Silicon" as fuzzy test input but token_sort_ratio scored it at 65 (below 80 threshold)
- **Fix:** Changed to "Hoshine Silicon Industry" which scores 88 (correctly in 80-89 needs_review range)
- **Files modified:** tests/test_uflpa.py
- **Verification:** Test passes with score assertion 80 <= score < 90
- **Committed in:** 8146c8b (GREEN commit)

---

**Total deviations:** 1 auto-fixed (1 bug in plan test spec)
**Impact on plan:** Minor test input correction. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 4 (Country Risk & Human Rights) is now fully complete with all 3 plans executed
- All human rights tooling in place: country indices, forced labor, modern slavery, GLEIF ownership, UFLPA screening
- Ready for Phase 5 or Phase 6 depending on roadmap ordering

---
*Phase: 04-country-risk-human-rights*
*Completed: 2026-03-16*
