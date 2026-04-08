---
phase: 03-sanctions-compliance
plan: 01
subsystem: sanctions-screening
tags: [xml-parsing, ofac, un-sanctions, eu-sanctions, uk-ofsi, thefuzz, fuzzy-matching, pydantic]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: ToolBase/ToolResult pattern, config infrastructure
  - phase: 02-entity-resolution
    provides: EntityResolutionConfig, entity_config.py module, Yente screening
provides:
  - ScreeningConfig and PepThresholds Pydantic models with lru_cache loader
  - 4 XML sanctions file parsers (OFAC ADVANCED_XML, UN, EU, UK)
  - SanctionsIndex with fuzzy matching via thefuzz token_sort_ratio
  - ScreenSanctionsFilesTool with no-arg constructor and per-list bucketing
  - entity_type field on ScreenSanctionsFilesInput
affects: [03-02-screen-entity-orchestrator, scoring, narrative]

# Tech tracking
tech-stack:
  added: [thefuzz]
  patterns: [module-level lazy-cached index, namedtuple for internal data, XML namespace handling]

key-files:
  created:
    - tests/test_sanctions_files.py
  modified:
    - srmf/conf/entity_resolution.json
    - srmf/tools/entity_config.py
    - srmf/tools/models.py
    - srmf/tools/sanctions_files.py

key-decisions:
  - "Module-level _INDEX cache for SanctionsIndex -- single parse per process, shared across all screenings"
  - "ScreenSanctionsFilesTool takes no constructor args -- uses module-level get_sanctions_index() instead of DataStore"
  - "OFAC PartySubTypeID mapping: 3=Entity, 4=Individual -- confirmed against real OFAC data"

patterns-established:
  - "XML parser pattern: module-level function with (xml_path, entity_type) signature, returns list[NameEntry]"
  - "Lazy-cached module-level index with reset_sanctions_index() for testing"
  - "Separate ScreeningConfig loader alongside existing EntityResolutionConfig loader"

requirements-completed: [SNCT-02, SNCT-03]

# Metrics
duration: 6min
completed: 2026-03-16
---

# Phase 3 Plan 01: Screening Config and XML Sanctions File Parsing Summary

**ScreeningConfig with dataset routing, 4 XML sanctions parsers (OFAC/UN/EU/UK), and SanctionsIndex fuzzy matching via thefuzz -- 29 tests passing**

## Performance

- **Duration:** 6 min
- **Started:** 2026-03-16T00:03:52Z
- **Completed:** 2026-03-16T00:10:31Z
- **Tasks:** 3
- **Files modified:** 5

## Accomplishments
- Extended entity_resolution.json with screening section containing pep_thresholds, sanctions_dedup, dataset_routing (11 entries), and xml_fuzzy_threshold
- Implemented 4 XML sanctions parsers handling OFAC ADVANCED_XML (with namespace), UN (semicolon-delimited FIRST_NAME splitting), EU (nameAlias wholeName with namespace), UK (Name1-Name6 concatenation)
- Built SanctionsIndex with fuzzy matching via thefuzz token_sort_ratio, module-level lazy caching
- Replaced ScreenSanctionsFilesTool stub with full implementation -- no DataStore dependency, takes no constructor args
- 29 comprehensive tests covering all parsers, fuzzy matching, entity type filtering, edge cases (missing files, malformed XML, empty names, unicode)

## Task Commits

Each task was committed atomically:

1. **Task 1: Screening config schema and loader** - `1fb7429` (feat)
2. **Task 2: XML sanctions file parsers and SanctionsIndex** - `b62307c` (test/RED), `04de24b` (feat/GREEN)
3. **Task 3: XML parsing and sanctions file screening tests** - `fb02d18` (test)

## Files Created/Modified
- `srmf/conf/entity_resolution.json` - Added screening section with pep_thresholds, sanctions_dedup, dataset_routing, xml_fuzzy_threshold
- `srmf/tools/entity_config.py` - Added PepThresholds, ScreeningConfig models and load_screening_config() loader
- `srmf/tools/models.py` - Added entity_type field to ScreenSanctionsFilesInput
- `srmf/tools/sanctions_files.py` - Full implementation: 4 XML parsers, SanctionsIndex, ScreenSanctionsFilesTool
- `tests/test_sanctions_files.py` - 29 tests covering all parsers, index, tool, and edge cases

## Decisions Made
- Module-level _INDEX cache for SanctionsIndex: single parse per process, shared across all screenings. Linear scan is acceptable for fallback path (Yente is primary).
- ScreenSanctionsFilesTool takes no constructor args: uses module-level get_sanctions_index() instead of DataStore. Consistent with Plan 03-02 which instantiates with ScreenSanctionsFilesTool().
- OFAC PartySubTypeID mapping confirmed against real data: 3=Entity, 4=Individual.
- UN FIRST_NAME semicolon handling: split on `;`, each part becomes a separate NameEntry. Applies to both Entity and Individual types.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- ScreeningConfig, all 4 XML parsers, and ScreenSanctionsFilesTool are ready for Plan 03-02 (screen_entity orchestrator)
- Plan 03-02 can import ScreenSanctionsFilesTool() with no args and load_screening_config() for threshold/routing config
- 146 total tests passing (117 existing + 29 new)

## Self-Check: PASSED

- All 5 created/modified files exist on disk
- All 4 task commits verified in git log
- 146 tests passing (full suite)

---
*Phase: 03-sanctions-compliance*
*Completed: 2026-03-16*
