---
phase: 15-events-quality-verification
plan: 01
subsystem: observability
tags: [dataclasses, typed-events, event-sink, protocol, callback]

# Dependency graph
requires:
  - phase: 09-pipeline-refinement
    provides: AgentCallback, AgentRunner, UsageTracker observability layer
provides:
  - 11 typed event dataclasses in srmf/events.py
  - Evolved EventSink Protocol accepting AssessmentEvent
  - AgentCallback rewritten to emit typed events via EventSink
  - AgentContext with event_sink field
  - CollectorEventSink test utility in conftest.py
affects: [15-02, 15-03]

# Tech tracking
tech-stack:
  added: []
  patterns: [typed-event-emission, event-sink-protocol, collector-test-utility]

key-files:
  created:
    - srmf/events.py
    - srmf/interfaces.py
  modified:
    - srmf/observability.py
    - srmf/agents/runner.py
    - srmf/agents/scoring_agent.py
    - tests/conftest.py
    - tests/test_events.py
    - tests/test_observability.py
    - tests/test_runner.py

key-decisions:
  - "AgentContext keeps both emit (deprecated) and event_sink fields for backward compat with 8 agent wrappers"
  - "create_emit kept as deprecated until Plan 15-02 migrates all callers"
  - "interfaces.py scoped to EventSink/NullEventSink only (full Protocol suite lives in build-final branch)"

patterns-established:
  - "Typed event emission: AgentCallback -> EventSink.emit(TypedEvent) instead of callable(str, **kw)"
  - "CollectorEventSink: test utility for asserting emitted events by type"

requirements-completed: [OBSV-01]

# Metrics
duration: 11min
completed: 2026-03-25
---

# Phase 15 Plan 01: Typed Event System Summary

**11 typed event dataclasses with AssessmentEvent base, evolved EventSink Protocol, and AgentCallback rewritten to emit ToolCalled/ToolCompleted/ToolFailed/LlmCompleted via EventSink**

## Performance

- **Duration:** 11 min
- **Started:** 2026-03-25T21:31:51Z
- **Completed:** 2026-03-25T21:43:45Z
- **Tasks:** 2
- **Files modified:** 8

## Accomplishments
- Created srmf/events.py with AssessmentEvent base + 11 typed subclasses (AssessmentStarted, NodeStarted, NodeCompleted, ToolCalled, ToolCompleted, ToolFailed, LlmCompleted, RunWarning, RunCompleted, RunFailed, RunCancelled)
- Evolved EventSink Protocol to accept AssessmentEvent instead of dict
- Rewrote AgentCallback to emit typed events via EventSink (replaces untyped emit_fn callable)
- Updated AgentRunner.run to emit RunWarning events for recursion limits, model fallbacks, and provider errors
- Added CollectorEventSink test utility to conftest.py for event collection and filtering

## Task Commits

Each task was committed atomically:

1. **Task 1: Create srmf/events.py with 11 typed event dataclasses and unit tests**
   - `bad4a48` (test) - failing tests for typed event dataclasses
   - `c8c6c21` (feat) - events module, interfaces.py, CollectorEventSink
2. **Task 2: Evolve EventSink Protocol, rewrite AgentCallback, update AgentContext** - `9f81d7b` (feat)

## Files Created/Modified
- `srmf/events.py` - 11 typed event dataclasses with AssessmentEvent base, to_dict() serialization
- `srmf/interfaces.py` - EventSink Protocol and NullEventSink (scoped to events only)
- `srmf/observability.py` - AgentCallback rewritten with event_sink/run_id params, typed event emission
- `srmf/agents/runner.py` - AgentContext with event_sink field, AgentRunner emits RunWarning
- `srmf/agents/scoring_agent.py` - Nudge callback updated for new parameter name
- `tests/conftest.py` - CollectorEventSink class and collector_sink fixture
- `tests/test_events.py` - 19 tests for all event types, serialization, and CollectorEventSink
- `tests/test_observability.py` - 11 new AgentCallback tests with typed event assertions
- `tests/test_runner.py` - Updated to use CollectorEventSink for RunWarning assertions

## Decisions Made
- AgentContext keeps both `emit` (deprecated, old stream-writer callable) and `event_sink` (new typed EventSink) fields to maintain backward compatibility with 8 agent wrapper files that still pass `emit=_emit`. Plan 15-02 will remove `emit` when all callers migrate.
- `create_emit()` factory function kept with deprecation comment since 8 agent files still import and use it.
- interfaces.py scoped to EventSink/NullEventSink only in this worktree (the full Protocol interface suite with ConfigProvider, AssessmentStore, etc. exists in the build-final branch).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Fixed AgentCallback emit_fn parameter in scoring_agent.py**
- **Found during:** Task 2 (rewriting AgentCallback)
- **Issue:** scoring_agent.py line 127 constructed AgentCallback with `emit_fn=_emit` keyword, which no longer exists after renaming to `event_sink`
- **Fix:** Changed to `AgentCallback("scoring_nudge", tracker=tracker)` (no event_sink needed for nudge callback)
- **Files modified:** srmf/agents/scoring_agent.py
- **Verification:** Full test suite passes (619 tests)
- **Committed in:** 9f81d7b (Task 2 commit)

**2. [Rule 3 - Blocking] Updated test_runner.py for new event emission pattern**
- **Found during:** Task 2 (updating runner.py)
- **Issue:** test_runner.py tests checked `emit_calls` list for old-style string events ("agent_provider_error", "model_fallback") which are now RunWarning typed events via event_sink
- **Fix:** Updated 3 test methods to use CollectorEventSink and assert RunWarning event types/messages
- **Files modified:** tests/test_runner.py
- **Verification:** All runner tests pass
- **Committed in:** 9f81d7b (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (2 blocking)
**Impact on plan:** Both auto-fixes were direct consequences of the planned parameter rename. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- All 11 typed events importable and tested
- EventSink accepts AssessmentEvent (no longer dict)
- AgentCallback emits typed events via EventSink
- Ready for Plan 15-02 to wire event_sink through agent wrappers and remove deprecated emit/create_emit

## Self-Check: PASSED

All 8 created/modified files verified on disk. All 3 commit hashes (bad4a48, c8c6c21, 9f81d7b) found in git log.

---
*Phase: 15-events-quality-verification*
*Completed: 2026-03-25*
