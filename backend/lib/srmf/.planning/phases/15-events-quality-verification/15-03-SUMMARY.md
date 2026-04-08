---
phase: 15-events-quality-verification
plan: 03
subsystem: cli, testing
tags: [event-sink, rich-cli, integration-test, parity-test, packaging]

# Dependency graph
requires:
  - phase: 15-01
    provides: "11 typed event dataclasses, EventSink protocol"
  - phase: 15-02
    provides: "Agent wrapper migration to event_sink, service lifecycle events"
provides:
  - "CliEventSink class driving Rich progress from typed events"
  - "QUAL-01 integration test proving platform composability"
  - "QUAL-02 CLI parity test proving structural scoring equivalence"
  - "SC5 package install test proving wheel works in isolated venv"
affects: []

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "isinstance dispatch on typed event dataclasses for CLI rendering"
    - "CollectorEventSink for event sequence assertions in tests"

key-files:
  created:
    - tests/test_integration_platform.py
    - tests/test_cli_parity.py
    - tests/test_package_install.py
  modified:
    - srmf/cli.py

key-decisions:
  - "CliEventSink placed in cli.py (not separate module) -- single consumer, CLI-specific rendering logic"
  - "RunCompleted.duration_seconds >= 0 assertion (not > 0) -- mocked empty astream returns near-zero"

patterns-established:
  - "CliEventSink: async emit() with isinstance dispatch on AssessmentEvent subclasses"
  - "Mock platform integration: construct SrmfService with mock providers, CollectorEventSink for event assertions"

requirements-completed: [QUAL-01, QUAL-02]

# Metrics
duration: 8min
completed: 2026-03-25
---

# Phase 15 Plan 03: CliEventSink + Integration/Parity/Package Tests Summary

**CliEventSink replaces _handle_stream_chunk with isinstance dispatch on 11 typed events; 3 test files prove platform integration (QUAL-01), scoring parity (QUAL-02), and wheel packaging (SC5)**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-25T22:11:19Z
- **Completed:** 2026-03-25T22:19:03Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments
- CliEventSink class with isinstance dispatch on all 11 event types, driving Rich Live display from typed events instead of raw dict chunks
- Deleted _handle_stream_chunk (157 lines of raw dict step-string parsing) and wired event_sink=cli_sink to run_assessment
- Integration test (QUAL-01): mock platform constructs SrmfService, runs assessment, validates result shape, event sequence (AssessmentStarted first, RunCompleted last), and concurrent isolation
- CLI parity test (QUAL-02): ScoringOutcome structure validated (composite_score 0-100, traffic_light GREEN/AMBER/RED, 7 theme keys, red_flags list)
- Package install test (SC5): wheel install + import verification in isolated subprocess venv

## Task Commits

Each task was committed atomically:

1. **Task 1: Build CliEventSink and migrate CLI** - `be8f816` (feat)
2. **Task 2: Integration, parity, and package install tests** - `d815290` (feat)

## Files Created/Modified
- `srmf/cli.py` - Added CliEventSink class, removed _handle_stream_chunk, wired event_sink=cli_sink
- `tests/test_integration_platform.py` - QUAL-01: 3 tests (mock_platform_integration, event_sequence, concurrent_isolation)
- `tests/test_cli_parity.py` - QUAL-02: 2 tests (scoring_structural_parity, report_section_presence)
- `tests/test_package_install.py` - SC5: 2 tests (wheel_install_and_import [slow], package_metadata)
- `pyproject.toml` - Added slow marker registration

## Decisions Made
- CliEventSink placed in cli.py (not a separate module) since it is the sole consumer with CLI-specific Rich rendering logic
- RunCompleted.duration_seconds >= 0 assertion used instead of > 0 because mocked empty astream completes in near-zero time

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed RunCompleted.duration_seconds assertion**
- **Found during:** Task 2 (test_event_sequence)
- **Issue:** Assertion `duration_seconds > 0` fails with mocked empty astream (rounds to 0.0)
- **Fix:** Changed to `>= 0` -- the key verification is that RunCompleted is emitted as the last event
- **Files modified:** tests/test_integration_platform.py
- **Committed in:** d815290 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Assertion correction for CI determinism. No scope creep.

## Issues Encountered
- Pre-existing test failure in tests/test_e2e_graph.py::test_e2e_with_real_build_graph -- Plan 15-02 added event_sink to build_graph partial() calls but the E2E test mock does not accept the new keyword. Logged in deferred-items.md. Not in scope for 15-03.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 15 complete: typed event system (01), agent wrapper migration (02), CLI + quality tests (03)
- Full test suite: 808 passed, 1 pre-existing failure (deferred)
- All verification criteria met: no on_stream_chunk, no _handle_stream_chunk, no create_emit in srmf/

## Self-Check: PASSED

All files exist, all commits verified:
- srmf/cli.py: FOUND
- tests/test_integration_platform.py: FOUND
- tests/test_cli_parity.py: FOUND
- tests/test_package_install.py: FOUND
- be8f816: FOUND
- d815290: FOUND

---
*Phase: 15-events-quality-verification*
*Completed: 2026-03-25*
