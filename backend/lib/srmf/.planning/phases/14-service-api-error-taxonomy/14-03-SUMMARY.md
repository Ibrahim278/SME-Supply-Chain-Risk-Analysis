---
phase: 14-service-api-error-taxonomy
plan: 03
subsystem: api
tags: [cli-adapter, service-layer, error-taxonomy, dependency-injection]

# Dependency graph
requires:
  - phase: 14-service-api-error-taxonomy
    provides: "SrmfService.run_assessment() with error boundary and API dataclasses (Plans 01+02)"
  - phase: 11-protocols-providers
    provides: "RuntimeServices, build_default_services, Protocol interfaces"
  - phase: 12-snapshots-data-architecture
    provides: "RunContext, generate_run_id, FileAssessmentStore"
provides:
  - "CLI as thin adapter: parse args -> construct defaults -> SrmfService.run_assessment() -> render output"
  - "AgentRunner exception catches classified with ExternalServiceError taxonomy"
  - "SrmfService.tracker property for CLI usage table access"
affects: [15-event-sink]

# Tech tracking
tech-stack:
  added: []
  patterns: ["CLI thin adapter over service layer", "error taxonomy classification in runner logs without raising"]

key-files:
  created: []
  modified: [srmf/cli.py, srmf/service.py, srmf/agents/runner.py, tests/test_cli.py, tests/test_runner.py, tests/test_singleton_elimination.py]

key-decisions:
  - "SrmfService.tracker property exposes UsageTracker for CLI usage table rendering"
  - "Stream chunk processing moved into _handle_stream_chunk callback passed to svc.run_assessment()"
  - "AgentRunner logs ExternalServiceError.__name__ for observability but does NOT raise -- graceful degradation preserved"
  - "GraphRecursionError handler intentionally excluded from taxonomy (not an external service error)"

patterns-established:
  - "CLI thin adapter: SrmfSettings.from_env -> build_default_services -> SrmfService.from_services -> run_assessment"
  - "Error taxonomy classification in log messages without changing control flow (break preserved)"

requirements-completed: [SRVC-03, OBSV-02]

# Metrics
duration: 8min
completed: 2026-03-25
---

# Phase 14 Plan 03: CLI Thin Adapter + Runner Error Taxonomy Summary

**CLI rewritten as thin adapter delegating to SrmfService.run_assessment(), AgentRunner exception catches classified with ExternalServiceError taxonomy for structured observability**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-25T19:01:32Z
- **Completed:** 2026-03-25T19:09:34Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments
- Rewrote CLI _run_assessment() from 434-line orchestration monolith to thin adapter: constructs SrmfService via from_services(), delegates to run_assessment() with stream callback, writes files from AssessmentResult
- Removed 5 internal orchestration imports (build_graph, initial_state, ToolDeps, build_toolsets, set_brightdata_client) from CLI, replaced with SrmfService + AssessmentRequest
- Added SrmfService.tracker property exposing UsageTracker for CLI usage table rendering
- Classified AgentRunner transient error exhaustion and ValueError catches with ExternalServiceError.__name__ in log messages while preserving graceful degradation (break, not raise)
- 769 tests pass with zero regressions across the full suite

## Task Commits

Each task was committed atomically:

1. **Task 1: Rewrite CLI as thin adapter over SrmfService** - `deec49f` (feat)
2. **Task 2: Convert AgentRunner exception catches to error taxonomy** - `0f6f4f7` (feat)

## Files Created/Modified
- `srmf/cli.py` - Thin adapter over SrmfService; removed all orchestration logic
- `srmf/service.py` - Added tracker property and _tracker initialization for CLI usage table access
- `srmf/agents/runner.py` - Added ExternalServiceError import, taxonomy classification in log messages
- `tests/test_cli.py` - Updated to mock SrmfService.run_assessment; added import boundary and error handling tests
- `tests/test_runner.py` - Added 5 taxonomy classification tests verifying log message content
- `tests/test_singleton_elimination.py` - Updated to expect SrmfService instead of set_brightdata_client in CLI

## Decisions Made
- SrmfService.tracker property (not constructor param) chosen for usage table access -- simplest approach that preserves CLI rendering while keeping tracker lifecycle inside the service
- Stream chunk processing moved to _handle_stream_chunk callback (synchronous, passed via on_stream_chunk param) -- verbatim move of chunk processing logic from the async for loop into a callback function
- AgentRunner logs ExternalServiceError.__name__ string (not raising ExternalServiceError) -- preserves graceful degradation while giving log consumers taxonomy context for filtering/alerting
- GraphRecursionError intentionally excluded from ExternalServiceError classification -- it is a pipeline control flow event (partial results are valid), not an external service failure

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Rebased worktree onto build-final for Plans 01+02 output**
- **Found during:** Task 1 setup
- **Issue:** Worktree branch was based on an older commit lacking srmf/service.py, srmf/errors.py (ExternalServiceError), srmf/settings.py, srmf/providers/ created in Plans 01+02
- **Fix:** Rebased worktree branch onto build-final which has all Plan 01+02 commits
- **Files modified:** None (rebase only)
- **Verification:** All imports succeed, srmf/service.py accessible

**2. [Rule 1 - Bug] Updated test_singleton_elimination.py assertion**
- **Found during:** Task 2 full suite regression
- **Issue:** test_cli_uses_build_default_services expected set_brightdata_client in cli.py, but BrightData bridge management correctly moved to SrmfService in Plan 02
- **Fix:** Changed required pattern from "set_brightdata_client" to "SrmfService" -- reflects the architectural change where CLI delegates BrightData management to the service layer
- **Files modified:** tests/test_singleton_elimination.py
- **Verification:** Full suite 769 tests pass

---

**Total deviations:** 2 auto-fixed (1 blocking dependency, 1 bug in existing test)
**Impact on plan:** Both fixes necessary for correctness. No scope creep.

## Known Stubs

None - CLI is fully wired to SrmfService with no placeholder values.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Phase 14 complete: SrmfService is the single public entry point, CLI is a thin adapter, error taxonomy covers service boundary and runner
- Phase 15 can evolve the raw stream callback (on_stream_chunk) to typed EventSink events
- 769 tests pass with zero regressions

## Self-Check: PASSED

- srmf/cli.py: FOUND
- srmf/service.py: FOUND
- srmf/agents/runner.py: FOUND
- tests/test_cli.py: FOUND
- tests/test_runner.py: FOUND
- deec49f (Task 1 commit): FOUND
- 0f6f4f7 (Task 2 commit): FOUND

---
*Phase: 14-service-api-error-taxonomy*
*Completed: 2026-03-25*
