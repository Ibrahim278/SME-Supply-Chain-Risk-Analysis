---
phase: 02-entity-resolution
plan: 02
subsystem: api
tags: [opencorporates, entity-resolution, scraping, asyncio, pydantic, httpx]

# Dependency graph
requires:
  - phase: 02-entity-resolution
    plan: 01
    provides: "GleifLookupTool, YenteMatchTool, EntityResolutionConfig, entity_resolution.json"
  - phase: 01-foundation
    provides: "ToolBase, ToolResult, models, http client, config system, EntityProfile"
provides:
  - "OpenCorporatesLookupTool with search page scraping and company match extraction"
  - "resolve_entity() composite orchestrator chaining GLEIF + Yente + OC in parallel"
  - "EntityResolutionResult envelope with profile, failed_sources, web_fallback_fields"
affects: [03-research, 05-web-intelligence, 07-agent]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "OC search page scraping with regex extraction of /companies/{jurisdiction}/{number} URLs"
    - "Composite resolver: asyncio.gather with return_exceptions=True for fault-tolerant parallel queries"
    - "GLEIF-first merge priority: GLEIF golden source for legal_name, LEI, jurisdiction; OC fills registry_id"
    - "Source classification: success/failure/no_match tracking per source"
    - "Web fallback detection via config-driven trigger_fields inspection"

key-files:
  created:
    - srmf/tools/entity_resolver.py
    - tests/test_opencorporates.py
    - tests/test_entity_resolver.py
  modified:
    - srmf/tools/opencorporates.py

key-decisions:
  - "Direct httpx scrape of OC search page (Option A) with TODO marker for BrightData swap in Phase 5"
  - "OpenCorporatesLookupTool takes httpx.AsyncClient in constructor, matching GLEIF/Yente pattern"
  - "EntityResolutionResult model co-located in entity_resolver.py (not entity_config.py) -- it's resolver-specific"
  - "Yente matches classified into ScreeningResult with match_status (confirmed/review) based on config thresholds; confirmed sanction/pep matches also populate backward-compat sanctions_hits/pep_hits"
  - "Web fallback detection only (needs_web_fallback flag) -- actual execution deferred to Phase 7 agent mode"

patterns-established:
  - "entity_resolver.py: resolve_entity() as Mode A orchestrator, callable by agent or directly"
  - "Source classification pattern: _classify_source() for consistent success/failure/no_match tracking"
  - "Test pattern: unittest.mock.AsyncMock patching tool classes for resolver tests (mock at tool level, not HTTP)"

requirements-completed: [ENTY-03, ENTY-04]

# Metrics
duration: 4min
completed: 2026-03-15
---

# Phase 2 Plan 2: OpenCorporates + Composite Entity Resolver Summary

**OpenCorporates search scraping with regex company extraction, and parallel resolve_entity() orchestrator merging GLEIF + Yente + OC into populated EntityProfile with GLEIF-first priority**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-15T04:11:25Z
- **Completed:** 2026-03-15T04:15:41Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- OpenCorporatesLookupTool.run() scrapes OC search page, extracts company name/number/jurisdiction via regex
- resolve_entity() runs GLEIF, Yente, OC in parallel via asyncio.gather with return_exceptions=True
- GLEIF-first merge priority correctly applied: GLEIF overrides OC for legal_name, LEI, country
- resolution_depth ladder (lei > registry > name_only) set based on data quality
- Web fallback detection from config trigger_fields (directors, parent_name)
- 21 new tests (6 OC + 15 resolver), full suite 86 tests passing

## Task Commits

Each task was committed atomically:

1. **Task 1: OpenCorporates lookup tool** - `6c4bb8c` (test: RED) + `320d36b` (feat: GREEN)
2. **Task 2: Composite entity resolver** - `78219fc` (test: RED) + `2152178` (feat: GREEN)

_TDD tasks have two commits each (failing test then implementation)_

## Files Created/Modified
- `srmf/tools/opencorporates.py` - OpenCorporatesLookupTool with search page scraping and regex parsing
- `srmf/tools/entity_resolver.py` - resolve_entity() orchestrator + EntityResolutionResult model
- `tests/test_opencorporates.py` - 6 OC unit tests (URL construction, parsing, errors, limits)
- `tests/test_entity_resolver.py` - 15 resolver unit tests (merge priority, depth, fallback, sanctions/PEP)

## Decisions Made
- Used direct httpx scrape (Option A from plan) for OC search page, with TODO marker for BrightData Phase 5 swap point
- OpenCorporatesLookupTool constructor takes httpx.AsyncClient, matching the established GLEIF/Yente tool pattern
- EntityResolutionResult model placed in entity_resolver.py (not entity_config.py) since it's resolver-specific output
- Yente matches classified via ScreeningResult (match_status confirmed/review based on score thresholds); confirmed sanction/pep matches also populate backward-compat flat lists
- Web fallback is detection-only -- sets needs_web_fallback flag + web_fallback_fields list, actual execution deferred to Phase 7

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Entity resolution pipeline complete: GLEIF + Yente + OpenCorporates tools all implemented
- resolve_entity() ready for use by Phase 7 agent or direct invocation
- EntityResolutionResult provides needs_web_fallback flag for Phase 5 BrightData integration
- Full test suite (86 tests) green
- Phase 2 complete -- downstream phases (3, 4, 5) can proceed in parallel

---
*Phase: 02-entity-resolution*
*Completed: 2026-03-15*
