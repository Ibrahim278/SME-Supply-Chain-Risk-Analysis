---
phase: 15-events-quality-verification
plan: 02
subsystem: observability
tags: [events, event-sink, lifecycle-events, agent-wrappers, pipeline]

# Dependency graph
requires:
  - phase: 15-01
    provides: "Typed event dataclasses (11 events), EventSink protocol, AgentCallback with EventSink"
provides:
  - "Full event pipeline: agents emit NodeStarted, service emits lifecycle events"
  - "create_emit removed from codebase (zero callers)"
  - "on_stream_chunk removed from service API"
  - "CancelledError -> RunCancelled handling"
  - "stream_mode reduced to ['updates'] only"
affects: [15-03, cli-event-rendering]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "event_sink passed through graph.py partial() to all node wrappers"
    - "Service emits lifecycle events (AssessmentStarted, NodeCompleted, RunCompleted, RunFailed, RunCancelled)"
    - "Best-effort event emission in error handlers (wrapped in try/except)"

key-files:
  created: []
  modified:
    - "srmf/agents/graph.py"
    - "srmf/agents/identity_agent.py"
    - "srmf/agents/adverse_media_agent.py"
    - "srmf/agents/disclosure_agent.py"
    - "srmf/agents/gap_filler_agent.py"
    - "srmf/agents/scoring_agent.py"
    - "srmf/agents/narrative_agent.py"
    - "srmf/agents/research_agent.py"
    - "srmf/agents/pre_compute.py"
    - "srmf/observability.py"
    - "srmf/agents/runner.py"
    - "srmf/service.py"
    - "srmf/cli.py"
    - "tests/test_service.py"
    - "tests/test_runner.py"

key-decisions:
  - "Removed deprecated emit field from AgentContext (no longer needed after migration)"
  - "Pre-compute done and scoring store_read_done converted to RunWarning events (contextual data in context dict)"
  - "Tracker initialized before try block in run_assessment for safe CancelledError access"
  - "CLI on_stream_chunk removal is minimal -- full CLI event rendering deferred to Plan 15-03"
  - "NodeCompleted duration uses t0 as approximate start (acceptable since agents emit their own NodeStarted timestamps)"

patterns-established:
  - "event_sink=event_sink in all partial() calls for graph node wiring"
  - "Best-effort event emission in error handlers (try/except around sink.emit)"

requirements-completed: [OBSV-01, OBSV-03]

# Metrics
duration: 13min
completed: 2026-03-25
---

# Phase 15 Plan 02: Agent Wrapper Migration + Service Lifecycle Events Summary

**Complete event pipeline wiring: 8 agent wrappers migrated from create_emit to event_sink, service emits lifecycle events (AssessmentStarted/NodeCompleted/RunCompleted/RunFailed/RunCancelled), CancelledError produces RunCancelled, on_stream_chunk removed**

## Performance

- **Duration:** 13 min
- **Started:** 2026-03-25T21:52:18Z
- **Completed:** 2026-03-25T22:05:23Z
- **Tasks:** 2
- **Files modified:** 15

## Accomplishments
- Migrated all 8 agent wrappers (identity, adverse_media, disclosure, gap_filler, scoring, narrative, research, pre_compute) from create_emit to event_sink
- graph.py passes event_sink through partial() to all 7 node wrappers
- Service emits full lifecycle events: AssessmentStarted, NodeCompleted, RunCompleted, RunFailed, RunCancelled
- CancelledError handler emits RunCancelled (best-effort) and re-raises
- Deleted create_emit() function from observability.py -- zero callers remain
- Removed on_stream_chunk parameter from run_assessment() API
- Changed stream_mode from ["updates", "custom"] to ["updates"] only
- Removed deprecated emit field from AgentContext

## Task Commits

Each task was committed atomically:

1. **Task 1: Migrate 8 agent wrappers + graph.py to event_sink, delete create_emit** - `917ba24` (feat)
2. **Task 2: Service lifecycle events, CancelledError handling, remove on_stream_chunk** - `96ab87f` (feat)

## Files Created/Modified
- `srmf/agents/graph.py` - Added event_sink parameter, passes through partial() to all 7 nodes
- `srmf/agents/identity_agent.py` - Migrated to event_sink, emits NodeStarted
- `srmf/agents/adverse_media_agent.py` - Migrated to event_sink, emits NodeStarted
- `srmf/agents/disclosure_agent.py` - Migrated to event_sink, emits NodeStarted
- `srmf/agents/gap_filler_agent.py` - Migrated to event_sink, emits NodeStarted
- `srmf/agents/scoring_agent.py` - Migrated to event_sink, emits NodeStarted + RunWarning for scoring outcome
- `srmf/agents/narrative_agent.py` - Migrated to event_sink, emits NodeStarted
- `srmf/agents/research_agent.py` - Migrated to event_sink, emits NodeStarted, removed agent_created emit
- `srmf/agents/pre_compute.py` - Migrated to event_sink, emits NodeStarted + RunWarning for pre_compute_done
- `srmf/observability.py` - Deleted create_emit() function and deprecation docstring
- `srmf/agents/runner.py` - Removed deprecated emit field from AgentContext
- `srmf/service.py` - Added lifecycle event emission, CancelledError handling, removed on_stream_chunk
- `srmf/cli.py` - Removed on_stream_chunk argument from run_assessment call
- `tests/test_service.py` - Added 8 lifecycle event tests in TestLifecycleEvents
- `tests/test_runner.py` - Removed emit=None from _make_ctx

## Decisions Made
- Removed deprecated `emit` field from AgentContext since all 8 agent files now use `event_sink` -- no backward compat needed
- Pre-compute `_emit("pre_compute_done", ...)` converted to `RunWarning` event with context dict preserving the same data (country_indicators, sanctions_hits, pep_hits, short_circuit)
- Scoring agent `_emit("store_read_done", ...)` converted to `RunWarning` events with appropriate context
- `_emit("scoring_nudge_save")` removed entirely (internal implementation detail, not in the 11 typed events)
- `_emit("agent_created", ...)` in research_agent removed (low-value debug emit)
- Tracker initialized before try block in run_assessment to ensure safe access in CancelledError handler
- CLI `on_stream_chunk` removal is minimal change (removed the argument); full CLI event rendering migration deferred to Plan 15-03

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_runner.py emit=None reference**
- **Found during:** Task 1 (agent wrapper migration)
- **Issue:** tests/test_runner.py _make_ctx() still passed `emit=None` to AgentContext after the field was removed
- **Fix:** Removed `emit=None` from the test helper
- **Files modified:** tests/test_runner.py
- **Verification:** All 43 event/observability/runner tests pass
- **Committed in:** 917ba24 (Task 1 commit)

**2. [Rule 2 - Missing Critical] Added CLI on_stream_chunk removal**
- **Found during:** Task 2 (on_stream_chunk removal from service)
- **Issue:** CLI still called run_assessment(request, on_stream_chunk=_handle_stream_chunk) which would fail after signature change
- **Fix:** Removed on_stream_chunk argument from CLI call to run_assessment
- **Files modified:** srmf/cli.py
- **Verification:** Import succeeds, no on_stream_chunk references remain in srmf/
- **Committed in:** 96ab87f (Task 2 commit)

**3. [Rule 2 - Missing Critical] Added run_id to pipeline state metadata**
- **Found during:** Task 2 (service lifecycle events)
- **Issue:** Agent wrappers extract run_id from state metadata but service never set it -- run_id would always be empty string
- **Fix:** Added `state["metadata"]["run_id"] = request.run_id` before graph streaming
- **Files modified:** srmf/service.py
- **Verification:** run_id propagates through to all agent NodeStarted events
- **Committed in:** 96ab87f (Task 2 commit)

---

**Total deviations:** 3 auto-fixed (1 bug, 2 missing critical)
**Impact on plan:** All fixes necessary for correctness. CLI change was required to avoid runtime TypeError. run_id propagation was required for events to carry meaningful identifiers. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Full typed event pipeline is functional: agents emit NodeStarted + tool/LLM events, service emits lifecycle events
- Ready for Plan 15-03 to build CLI event rendering adapter that replaces _handle_stream_chunk with EventSink-based rendering
- The _handle_stream_chunk function in CLI is now dead code (on_stream_chunk removed), awaiting Plan 15-03 migration

## Self-Check: PASSED

All 15 modified files exist on disk. Both task commits (917ba24, 96ab87f) found in git log. 86 tests pass (test_events, test_observability, test_service, test_runner). Zero create_emit callers in srmf/. Zero on_stream_chunk references in srmf/service.py.

---
*Phase: 15-events-quality-verification*
*Completed: 2026-03-25*
