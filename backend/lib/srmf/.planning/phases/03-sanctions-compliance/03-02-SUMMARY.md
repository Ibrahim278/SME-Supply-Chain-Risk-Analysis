---
phase: 03-sanctions-compliance
plan: 02
subsystem: screening
tags: [yente, sanctions, pep, xml-fallback, orchestrator, dataset-routing]

# Dependency graph
requires:
  - phase: 03-sanctions-compliance/03-01
    provides: ScreenSanctionsFilesTool (XML fallback), ScreeningConfig, dataset_routing config
  - phase: 02-entity-resolution
    provides: YenteMatchTool, EntityResolutionConfig with Thresholds, entity_config.py
provides:
  - ScreenEntityTool -- single entry point for all sanctions/PEP screening
  - Config-driven dataset-to-indicator routing (11 Yente datasets mapped)
  - Score classification with T2_SANCTIONS refinement and PEP threshold divergence
  - Parallel person screening with per-person XML fallback
  - ScreenEntityInput/ScreenEntityData/ScreenEntityMatch/ScreenEntitySummary models
affects: [06-scoring-narrative, 07-langgraph-agents]

# Tech tracking
tech-stack:
  added: []
  patterns: [orchestrator-tool-pattern, indicator-routing, fuzzy-match-capping]

key-files:
  created:
    - srmf/tools/screening.py
    - tests/test_screening.py
  modified:
    - srmf/tools/models.py

key-decisions:
  - "T2_SANCTIONS-only refinement to T2_EXACT_MATCH/T2_FUZZY_HIGH/T2_FUZZY_PARTIAL; T2_BIS, T2_MDB, T1_INTERPOL, T3_UFLPA, T1_PEP_HIT preserved as-is"
  - "Score >= 99 used for exact match threshold (not strictly 100) to handle Yente float imprecision"
  - "Fuzzy cap groups by indicator (not dataset or source_id) -- stable grouping key"
  - "source_used only produces 'yente' or 'xml_fallback' (no 'both' -- unreachable in fallback-only design)"
  - "PEP fuzzy matches exempt from cap (may have multiple legitimate PEP hits)"

patterns-established:
  - "Orchestrator tool pattern: ScreenEntityTool wraps YenteMatchTool + ScreenSanctionsFilesTool with config-driven routing"
  - "Per-person XML fallback: when Yente fails for individual person, fall back to XML before counting as failed"
  - "Indicator-based grouping: collapse multiple Yente datasets to one match per distinct indicator"

requirements-completed: [SNCT-01, SNCT-04, SNCT-05]

# Metrics
duration: 4min
completed: 2026-03-16
---

# Phase 3 Plan 2: Screening Orchestrator Summary

**ScreenEntityTool orchestrating Yente + XML fallback with config-driven dataset routing, PEP threshold divergence, fuzzy match capping by indicator, and parallel person screening**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-16T00:14:23Z
- **Completed:** 2026-03-16T00:18:50Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- ScreenEntityTool provides single entry point for all sanctions/PEP screening with Yente primary + XML fallback
- Config-driven dataset-to-indicator routing maps 11 Yente datasets to 6 framework indicators with pattern matching
- Score classification uses divergent thresholds (base 90/70 for sanctions, stricter 95/80 for PEP) with T2_SANCTIONS-only sub-indicator refinement
- 47 comprehensive tests covering routing, classification, capping, fallback, person screening, dedup, and summary computation

## Task Commits

Each task was committed atomically:

1. **Task 1: ScreenEntityTool orchestrator and I/O models** - `6cfd888` (feat)
2. **Task 2: Comprehensive screening orchestrator tests** - `8a59bc8` (test)

## Files Created/Modified
- `srmf/tools/screening.py` - Screening orchestrator with Yente + XML fallback, routing, classification, capping, dedup, person screening
- `srmf/tools/models.py` - Added ScreenEntityInput, ScreenEntityMatch, ScreenEntitySummary, ScreenEntityData, PersonScreeningRequest; deprecated ScreeningMatch/ScreeningResult
- `tests/test_screening.py` - 47 tests for resolve_indicator, classify_match, and ScreenEntityTool integration

## Decisions Made
- T2_SANCTIONS-only refinement: Only T2_SANCTIONS gets sub-indicator refinement (T2_EXACT_MATCH/T2_FUZZY_HIGH/T2_FUZZY_PARTIAL); all other indicators preserved as-is to maintain distinct risk categories
- Score >= 99 for exact match threshold to handle Yente float imprecision (not strictly 100)
- Fuzzy cap groups by indicator as the stable key, not by dataset or source_id
- source_used only "yente" or "xml_fallback" (no "both" -- fallback-only design)
- PEP fuzzy matches exempt from cap to avoid missing legitimate multi-hit scenarios

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 3 (Sanctions & Compliance Screening) is fully complete
- ScreenEntityTool ready for integration into Phase 7 LangGraph agents
- 193 total tests passing across full suite

## Self-Check: PASSED

- All 3 files exist (screening.py, models.py, test_screening.py)
- Both commits found (6cfd888, 8a59bc8)
- 47 tests collected and passing
- 193 total tests in full suite passing

---
*Phase: 03-sanctions-compliance*
*Completed: 2026-03-16*
