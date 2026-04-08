---
phase: 14-service-api-error-taxonomy
plan: 02
subsystem: api
tags: [service-layer, orchestration, error-boundary, dependency-injection, async]

# Dependency graph
requires:
  - phase: 14-service-api-error-taxonomy
    provides: "Error taxonomy (ExternalServiceError, AssessmentExecutionError) and API dataclasses (AssessmentRequest, AssessmentResult)"
  - phase: 13-tool-agent-migration
    provides: "AssessmentStore protocol, ToolDeps with RunContext, build_graph with assessment_store param"
  - phase: 12-snapshots-data-architecture
    provides: "RunContext, snapshot dataclasses, create_snapshot/resolve_snapshot on providers"
  - phase: 11-protocols-providers
    provides: "Protocol interfaces (ConfigProvider, PromptProvider, etc.), RuntimeServices, build_default_services"
provides:
  - "SrmfService class with run_assessment() as single public entry point"
  - "from_services() classmethod for CLI/test convenience"
  - "Error boundary wrapping all exceptions into SrmfError subclasses"
  - "BrightData bridge lifecycle management (set_client/reset_client)"
affects: [14-03, 15-event-sink]

# Tech tracking
tech-stack:
  added: []
  patterns: ["per-run service coordinator with explicit provider DI", "error boundary at service boundary with cause chaining"]

key-files:
  created: []
  modified: [srmf/service.py, tests/test_service.py]

key-decisions:
  - "SrmfService uses individual provider params per D-01, not RuntimeServices"
  - "from_services classmethod typed as Any for services param to avoid circular import with providers/__init__.py"
  - "Findings fetched via fetch_all('findings') -- AssessmentStore has no dedicated findings() method"
  - "ref_versions extracted via getattr with 'dev' fallback for forward compatibility"

patterns-established:
  - "Service boundary error wrapping: SrmfError passthrough, httpx->ExternalServiceError, CancelledError propagation, generic->AssessmentExecutionError"
  - "BrightData module bridge set/reset in try/finally at service level"

requirements-completed: [SRVC-01]

# Metrics
duration: 5min
completed: 2026-03-25
---

# Phase 14 Plan 02: SrmfService Orchestration Summary

**SrmfService.run_assessment() as single public entry point orchestrating snapshots, RunContext, ToolDeps, graph streaming, and error boundary wrapping into frozen AssessmentResult**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-25T18:48:13Z
- **Completed:** 2026-03-25T18:53:24Z
- **Tasks:** 1 (TDD: RED + GREEN)
- **Files modified:** 2

## Accomplishments
- SrmfService class with 8 individual provider params (settings, assessment_store, config_provider, prompt_provider, reference_data_provider, llm_provider, http_client, brightdata_client) per D-01
- run_assessment orchestrates full pipeline: snapshot creation, RunContext assembly, ToolDeps/toolsets/graph construction, graph.astream streaming, execution trace persistence, store result reading, AssessmentResult packaging
- Error boundary at service boundary: SrmfError subclasses pass through, httpx.TimeoutException/ConnectError wrapped to ExternalServiceError(retriable=True), CancelledError never swallowed, all other exceptions wrapped to AssessmentExecutionError with __cause__
- from_services classmethod for CLI/test convenience (unpacks RuntimeServices into individual params)
- 35 tests pass (15 existing API model tests + 16 orchestration tests + 4 error taxonomy tests)

## Task Commits

Each task was committed atomically:

1. **Task 1 (RED): Failing tests for SrmfService** - `ad784f2` (test)
2. **Task 1 (GREEN): SrmfService implementation** - `54ca599` (feat)

_TDD task: test commit followed by implementation commit._

## Files Created/Modified
- `srmf/service.py` - Extended with SrmfService class (run_assessment, from_services, error boundary)
- `tests/test_service.py` - Added TestSrmfService (16 tests) and TestErrorTaxonomy (4 tests)

## Decisions Made
- SrmfService constructor takes individual provider params per D-01, not a RuntimeServices container. Platform callers construct directly with their own providers.
- from_services classmethod param typed as Any to avoid circular import with srmf.providers -- duck typing is acceptable here since it is a convenience method.
- Findings retrieved via fetch_all("findings") since AssessmentStore Protocol has no dedicated findings() method. Values extracted and counted.
- Reference data versions extracted via getattr() with "dev" fallback for forward compatibility when snapshot attributes may not exist.
- on_stream_chunk callback (optional Callable) provides CLI progress rendering hook. Phase 15 replaces with typed EventSink events.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Rebased onto build-final to get phase 10-13 infrastructure**
- **Found during:** Task 1 setup
- **Issue:** Worktree was based on main branch which lacks phases 10-13 (interfaces.py, providers/, snapshots.py, settings.py). Plan references all these modules.
- **Fix:** Rebased worktree branch onto build-final which contains all prerequisite code.
- **Files modified:** None (rebase only)
- **Verification:** All imports succeed, 762 tests pass

---

**Total deviations:** 1 auto-fixed (blocking dependency)
**Impact on plan:** Rebase was necessary to access prerequisite infrastructure. No scope creep.

## Known Stubs

None - SrmfService is fully wired to real provider interfaces and graph construction.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- SrmfService ready for Plan 03 to rewire CLI as thin adapter (parse args -> construct providers -> call SrmfService -> render output)
- Error boundary ready for Plan 03 CLI error rendering (catch SrmfError subclasses, render appropriate messages)
- 762 tests pass with zero regressions

## Self-Check: PASSED

- srmf/service.py: FOUND
- tests/test_service.py: FOUND
- ad784f2 (RED commit): FOUND
- 54ca599 (GREEN commit): FOUND

---
*Phase: 14-service-api-error-taxonomy*
*Completed: 2026-03-25*
