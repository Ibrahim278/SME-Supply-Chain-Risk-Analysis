---
phase: 04-country-risk-human-rights
plan: 01
subsystem: tools
tags: [cpi, wgi, epi, ituc, gsi, tip, child-labor, uflpa, country-risk, datastore]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: "DataStore ABC, FileDataStore caching pattern, ToolBase ABC"
provides:
  - "WgiIndex, ChildLaborIndex, UflpaData store accessor classes"
  - "CpiLookupTool (ISO-2 input, ISO-3 internal conversion)"
  - "CountryIndicesTool (EPI, ITUC, GSI, TIP in one call)"
  - "WorldbankEsgTool (WGI 6 indicators + child labor from DataStore)"
  - "indicator_ids on all interpretation_rules in risk_framework.json"
  - "tip_tier interpretation_rule entry"
  - "suggested_followup + indicator_hints on 7 output data models"
affects: [04-02, 04-03, 06-scoring, 07-agent]

# Tech tracking
tech-stack:
  added: []
  patterns: ["ISO-2 to ISO-3 conversion for CPI via pycountry", "stored wgi_avg for complete data, computed average for partial", "indicator_hints on tool output for downstream scoring"]

key-files:
  created:
    - tests/test_store_accessors.py
    - tests/test_cpi.py
    - tests/test_country_risk.py
    - tests/test_worldbank.py
  modified:
    - srmf/store/base.py
    - srmf/store/file_store.py
    - srmf/tools/models.py
    - srmf/tools/cpi.py
    - srmf/tools/country_indices.py
    - srmf/conf/risk_framework.json

key-decisions:
  - "CPI tool validates ISO-2 length (2 chars alpha) before pycountry lookup -- unrecognized 2-letter codes return found=False, malformed codes return failure"
  - "WorldbankEsgTool uses stored wgi_avg when all 6 indicators present, computes mean from available for partial data"
  - "CountryIndicesTool passes raw ITUC value (including '5+' string) through CountryIndexEntry.value"

patterns-established:
  - "indicator_hints: every tool output includes list of framework indicator IDs it feeds, enabling downstream scoring to map data to indicators"
  - "suggested_followup: optional field on tool output for agent to suggest next steps"

requirements-completed: [CTRY-01, CTRY-02, CTRY-03, CTRY-04, CTRY-05, CTRY-06, CTRY-07]

# Metrics
duration: 7min
completed: 2026-03-16
---

# Phase 4 Plan 1: Country Risk Index Tools Summary

**7 country risk index lookups (CPI, WGI, EPI, ITUC, GSI, TIP, child labor) via 3 tools reading from DataStore with lazy-cached accessors and indicator_hints for scoring**

## Performance

- **Duration:** 7 min
- **Started:** 2026-03-16T06:38:03Z
- **Completed:** 2026-03-16T06:45:00Z
- **Tasks:** 2
- **Files modified:** 10

## Accomplishments
- 3 new store accessor classes (WgiIndex, ChildLaborIndex, UflpaData) with typed query methods
- 3 tool implementations reading all 7 country indices from curated JSON via DataStore
- CPI tool accepts ISO-2, converts to ISO-3 internally for CpiData lookup
- WorldbankEsgTool uses DataStore (replaced httpx.AsyncClient constructor)
- indicator_ids added to all 7 existing interpretation_rules + new tip_tier entry
- suggested_followup and indicator_hints added to 7 output data models
- 27 new tests (17 store + 10 tool), 232 total tests passing

## Task Commits

Each task was committed atomically:

1. **Task 1: Store layer + data models + config updates**
   - `5400b2d` (test): failing tests for store accessors
   - `259f75d` (feat): store accessors, updated models, config indicator_ids
2. **Task 2: CPI, CountryIndices, WorldbankEsg tool implementations + tests**
   - `8c55051` (test): failing tests for CPI, CountryIndices, WorldbankEsg tools
   - `a41c637` (feat): implement CPI, CountryIndices, WorldbankEsg tools

## Files Created/Modified
- `srmf/store/base.py` - WgiIndex, ChildLaborIndex, UflpaData classes + DataStore abstract methods
- `srmf/store/file_store.py` - wgi(), child_labor(), uflpa() FileDataStore implementations
- `srmf/tools/models.py` - ISO-2 input fields, suggested_followup, indicator_hints, wgi_year/child_labor_year/wgi_indicator_count/gsi_govt_response
- `srmf/tools/cpi.py` - CpiLookupTool implementation with ISO-2 to ISO-3 conversion
- `srmf/tools/country_indices.py` - CountryIndicesTool and WorldbankEsgTool implementations
- `srmf/conf/risk_framework.json` - indicator_ids on all rules + tip_tier entry
- `tests/test_store_accessors.py` - 17 tests for WgiIndex, ChildLaborIndex, UflpaData
- `tests/test_cpi.py` - 3 tests for CpiLookupTool
- `tests/test_country_risk.py` - 4 tests for CountryIndicesTool
- `tests/test_worldbank.py` - 3 tests for WorldbankEsgTool

## Decisions Made
- CPI tool validates ISO-2 format (2 alpha chars) before pycountry lookup; unrecognized but well-formed codes return found=False (not failure)
- WorldbankEsgTool uses stored wgi_avg when all 6 indicators present; computes average from available for partial data (transparency)
- ITUC "5+" passed through as raw string value in CountryIndexEntry (scoring engine handles ordinal_map)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] CPI not-found vs invalid distinction**
- **Found during:** Task 2
- **Issue:** Plan said CPI for "XX" returns found=False, but pycountry rejects "XX" as invalid. Needed to distinguish between well-formed-but-unrecognized (found=False) and malformed (failure)
- **Fix:** Added length/alpha validation before pycountry lookup. 2-char alpha codes that pycountry doesn't recognize return found=False; malformed input returns failure
- **Files modified:** srmf/tools/cpi.py
- **Committed in:** a41c637

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Minor logic refinement for correctness. No scope creep.

## Issues Encountered
- Pre-existing test failure in `tests/test_modern_slavery.py::test_modern_slavery_uk_found` (NotImplementedError stub). Not caused by this plan's changes. Logged to deferred-items.md.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- All 7 country risk index lookups operational from curated JSON
- Ready for Phase 04-02 (forced labor / UFLPA tools) and Phase 04-03 (modern slavery tools)
- indicator_hints provide scoring engine the mapping from tool output to framework indicators

## Self-Check: PASSED

- All 10 created/modified files verified on disk
- All 4 task commits verified in git log (5400b2d, 259f75d, 8c55051, a41c637)

---
*Phase: 04-country-risk-human-rights*
*Completed: 2026-03-16*
