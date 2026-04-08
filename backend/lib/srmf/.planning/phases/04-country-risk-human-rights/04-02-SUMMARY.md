---
phase: 04-country-risk-human-rights
plan: 02
subsystem: tools
tags: [ilab, forced-labor, modern-slavery, thefuzz, brightdata, pycountry, sector-mapping]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: "ToolBase/ToolResult pattern, DataStore abstraction"
  - phase: 04-country-risk-human-rights
    provides: "Store accessors (IlabData, ModernSlaveryUkData), enhanced models (04-01)"
provides:
  - "CheckForcedLaborTool: ILAB goods check by country+sector with config-driven mapping"
  - "CheckModernSlaveryTool: UK fuzzy CSV match, AU/CA BrightData scrape"
  - "sector_goods_mapping.json: 9-sector config mapping sector labels to ILAB goods names"
affects: [04-country-risk-human-rights, 06-scoring-narrative, 07-agent-wiring]

# Tech tracking
tech-stack:
  added: [thefuzz]
  patterns: [lru_cache sector mapping loader, country-scoped registry dispatch, two-step BrightData scrape]

key-files:
  created:
    - srmf/conf/sector_goods_mapping.json
    - tests/test_forced_labor.py
    - tests/test_modern_slavery.py
  modified:
    - srmf/tools/forced_labor.py
    - srmf/tools/modern_slavery.py

key-decisions:
  - "sector_goods_mapping.json verified against actual ILAB data: adjusted Cobalt->Cobalt Ore (heterogenite), Tantalum->Tantalum Ore (coltan), Tungsten->Tungsten Ore (wolframite), Silk->Silk Fabric/Silk Thread"
  - "pycountry common_name preferred over .name (e.g., 'Bolivia' vs 'Bolivia, Plurinational State of')"
  - "CA search URL uses DATA_REFERENCE.md URL (publicsafety.gc.ca/cnt/rsrcs/lbrr/ctlg/) not plan's alternate URL"
  - "ModernSlaveryHit model fields (quality_indicators, match_status, registry, error) already added by 04-01, no duplicate changes needed"

patterns-established:
  - "Config-driven sector mapping: sector_goods_mapping.json loaded once via lru_cache, used for ILAB goods filtering"
  - "Country-scoped registry dispatch: single run() routes to _check_uk/_check_au/_check_ca based on ISO-2"
  - "Scrape error tolerance: BrightDataError yields found=False + error note, tool ok=True overall"

requirements-completed: [HRTS-02, HRTS-03]

# Metrics
duration: 6min
completed: 2026-03-16
---

# Phase 04 Plan 02: Forced Labor & Modern Slavery Tools Summary

**ILAB forced labor checker with config-driven sector-goods mapping and modern slavery registry tool covering UK fuzzy CSV match plus AU/CA BrightData scrape**

## Performance

- **Duration:** 6 min
- **Started:** 2026-03-16T06:38:03Z
- **Completed:** 2026-03-16T06:44:37Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments
- CheckForcedLaborTool: ISO-2 to country name via pycountry, sector-goods mapping from JSON config, strict filtering with no fallback
- CheckModernSlaveryTool: UK fuzzy match (thefuzz token_sort_ratio, >=90 confirmed, 80-89 needs_review), quality indicators from CSV columns
- AU/CA BrightData scrape with graceful error handling (scrape failure = found=False + error, not tool failure)
- sector_goods_mapping.json with 9 sectors verified against actual ILAB data (169 unique goods)
- 16 new tests (7 forced labor + 9 modern slavery), full suite 231 tests passing

## Task Commits

Each task was committed atomically:

1. **Task 1: CheckForcedLaborTool + sector_goods_mapping.json + tests**
   - `01a99e5` (test: add failing tests for CheckForcedLaborTool)
   - `f0e287a` (feat: implement CheckForcedLaborTool with sector-goods mapping)
2. **Task 2: CheckModernSlaveryTool (UK/AU/CA) + enhanced model + tests**
   - `1ec78b3` (test: add failing tests for CheckModernSlaveryTool)
   - `979cc58` (feat: implement CheckModernSlaveryTool with UK/AU/CA registries)

_TDD tasks: test (RED) -> feat (GREEN) for each task_

## Files Created/Modified
- `srmf/conf/sector_goods_mapping.json` - 9-sector mapping of sector labels to exact ILAB goods names
- `srmf/tools/forced_labor.py` - CheckForcedLaborTool with lru_cache sector mapping, pycountry ISO-2 conversion
- `srmf/tools/modern_slavery.py` - CheckModernSlaveryTool with UK/AU/CA registry dispatch
- `tests/test_forced_labor.py` - 7 tests: match, no-match-sector, no-match-country, ISO-2, flags, invalid code, unknown sector
- `tests/test_modern_slavery.py` - 9 tests: UK found/not-found/best-year/quality/confirmed, not-applicable, AU success/failure, CA success

## Decisions Made
- Sector goods mapping verified against actual ilab_goods.json data: adjusted names like "Cobalt" to "Cobalt Ore (heterogenite)" and "Silk" to "Silk Fabric"/"Silk Thread" to match exact data strings
- Used pycountry common_name (e.g., "Bolivia") over .name (e.g., "Bolivia, Plurinational State of") for ILAB lookup
- CA search URL from DATA_REFERENCE.md (publicsafety.gc.ca/cnt/rsrcs/lbrr/ctlg/rslts-en.aspx) not plan's alternate URL
- Model enhancements (quality_indicators, match_status, registry, error) already present from 04-01, no duplicate edits needed

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Corrected goods names in sector_goods_mapping.json**
- **Found during:** Task 1 (sector mapping creation)
- **Issue:** Plan suggested "Cobalt", "Tantalum", "Tungsten", "Silk", "Sugar", "Steel", "Copper" but actual ILAB data uses longer names like "Cobalt Ore (heterogenite)"
- **Fix:** Extracted all 169 unique goods from ilab_goods.json, used exact data strings in mapping
- **Files modified:** srmf/conf/sector_goods_mapping.json
- **Verification:** Tests pass with correct matching
- **Committed in:** f0e287a

**2. [Rule 1 - Bug] Corrected CA search URL**
- **Found during:** Task 2 (CA registry implementation)
- **Issue:** Plan used `publicsafety.gc.ca/cnt/cntrng-crm/frcd-lbr-hdr/prpsflly/en` but DATA_REFERENCE.md specifies `publicsafety.gc.ca/cnt/rsrcs/lbrr/ctlg/rslts-en.aspx?l=7&qs={name}`
- **Fix:** Used the correct URL from DATA_REFERENCE.md
- **Files modified:** srmf/tools/modern_slavery.py
- **Verification:** CA scrape test passes with mocked response
- **Committed in:** 979cc58

---

**Total deviations:** 2 auto-fixed (2 bug fixes)
**Impact on plan:** Both fixes ensure correctness of data matching and URL endpoints. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Forced labor and modern slavery tools complete, ready for agent wiring in Phase 7
- CheckUflpaTool stub remains for Plan 04-03
- All 231 tests passing across full suite

---
*Phase: 04-country-risk-human-rights*
*Completed: 2026-03-16*

## Self-Check: PASSED
- All 5 created files verified on disk
- All 4 commit hashes verified in git log
