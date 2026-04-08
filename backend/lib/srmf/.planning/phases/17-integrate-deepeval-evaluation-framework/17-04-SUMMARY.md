---
phase: 17-integrate-deepeval-evaluation-framework
plan: 04
subsystem: cli
tags: [click, eval, capture, fixture, event-sink, composite-pattern]

# Dependency graph
requires:
  - phase: 17-01
    provides: CaptureEventSink, CompositeEventSink, EvalFixture model
provides:
  - "--capture-eval CLI flag for golden fixture generation"
  - "CompositeEventSink wiring in CLI assess command"
  - "JSON eval fixture dump with narrative/scoring/agents/trajectory"
affects: [17-05, 17-06, 17-07, 17-08]

# Tech tracking
tech-stack:
  added: []
  patterns: ["CompositeEventSink wrapping for multi-consumer event dispatch"]

key-files:
  created: []
  modified:
    - srmf/cli.py
    - tests/test_cli.py

key-decisions:
  - "Lazy import of CaptureEventSink/CompositeEventSink inside if-block to avoid eval dependency on normal runs"
  - "Summarize stage left empty in fixture (user curates manually) since summarize data is not directly accessible from AssessmentResult"
  - "Uses result.scoring_outcome.model_dump() and result.findings from actual service API, not deprecated store reads"

patterns-established:
  - "Composite event sink pattern: wrap existing sink with additional capture sink for optional instrumentation"

requirements-completed: [D-21, D-09]

# Metrics
duration: 2min
completed: 2026-03-26
---

# Phase 17 Plan 04: CLI Capture Flag Summary

**--capture-eval Click flag on assess command enabling golden eval fixture generation via CompositeEventSink + CaptureEventSink wiring**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-26T10:07:15Z
- **Completed:** 2026-03-26T10:09:42Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- Added --capture-eval flag to CLI assess command with include_findings=True for populated findings
- Wired CompositeEventSink to fan events to both CliEventSink and CaptureEventSink when capture active
- JSON eval fixture dump with narrative/scoring/agents stages and full trajectory data
- Tests verify flag visibility in help and correct include_findings + fixture content wiring

## Task Commits

Each task was committed atomically:

1. **Task 1: Add --capture-eval flag to CLI and wire CompositeEventSink** - `eea73a1` (feat)
2. **Task 2: Test --capture-eval flag** - `ad3fe06` (test)

## Files Created/Modified
- `srmf/cli.py` - Added --capture-eval Click option, CompositeEventSink wiring, AssessmentOptions include_findings, fixture dump logic
- `tests/test_cli.py` - Added test_capture_eval_flag_in_help and test_capture_eval_enables_findings

## Decisions Made
- Lazy import of eval.capture inside if-block to avoid loading eval module on normal CLI runs
- Summarize stage is intentionally empty in the fixture (documented for manual curation) since AssessmentResult does not expose raw summarize data
- Uses result.scoring_outcome (Pydantic model with .model_dump()) and result.findings directly from service API

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- CLI --capture-eval flag ready for use with live assessments to generate golden eval fixtures
- Fixture format matches EvalFixture model from 17-01 for use by eval test suite in plans 05-08

---
*Phase: 17-integrate-deepeval-evaluation-framework*
*Completed: 2026-03-26*
