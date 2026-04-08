---
phase: 17-integrate-deepeval-evaluation-framework
plan: 01
subsystem: testing
tags: [deepeval, evaluation, event-capture, pydantic, pytest]

requires:
  - phase: 09-pipeline-refinement
    provides: pipeline event system and observability patterns
provides:
  - srmf/eval/ package with Pydantic data models for evaluation fixtures
  - CaptureEventSink and CompositeEventSink for trajectory capture
  - srmf/events.py with 11 typed event dataclasses
  - deepeval optional [eval] extra in pyproject.toml
  - tests/eval/ infrastructure with conftest, config, fixture/report directories
affects: [17-02, 17-03, 17-04, 17-05, 17-06, 17-07, 17-08]

tech-stack:
  added: [deepeval (optional), pyproject.toml]
  patterns: [zero-deepeval-import capture layer, CompositeEventSink fan-out, typed event dataclasses]

key-files:
  created:
    - srmf/events.py
    - srmf/eval/__init__.py
    - srmf/eval/models.py
    - srmf/eval/capture.py
    - pyproject.toml
    - tests/test_eval_capture.py
    - tests/eval/__init__.py
    - tests/eval/conftest.py
    - tests/eval/eval_config.json
    - tests/eval/fixtures/.gitkeep
    - tests/eval/reports/.gitkeep
  modified:
    - pytest.ini
    - .gitignore

key-decisions:
  - "Created srmf/events.py with 11 typed event dataclasses -- blocking dependency for CaptureEventSink that did not exist on this branch"
  - "Created pyproject.toml (project had only requirements.txt) to support [eval] optional extra"
  - "SummarizeStageData has dual output fields: summary_text for SummarizationMetric, actual_output_json for JsonCorrectnessMetric"
  - "ScoringStageData has dual output fields: rationale_text for FaithfulnessMetric, actual_output_json for JsonCorrectnessMetric"
  - "ToolCompleted pairing matches on both tool_name AND node_name to handle same tool in different nodes"

patterns-established:
  - "Zero-deepeval-import pattern: srmf/eval/models.py and capture.py have no deepeval imports, always importable"
  - "CompositeEventSink: log-and-continue on sink failure, never propagate exceptions"
  - "Eval test exclusion via pytest.ini --ignore=tests/eval (authoritative config), explicit runs still work"
  - "Eval config in tests/eval/eval_config.json with per-stage metric thresholds"

requirements-completed: [D-22, D-23, D-24, D-25, D-26, D-28, D-30, D-31]

duration: 5min
completed: 2026-03-26
---

# Phase 17 Plan 01: Foundation Summary

**Eval foundation with CaptureEventSink, CompositeEventSink, 7 Pydantic fixture models, and typed event dataclasses -- zero deepeval imports in capture layer**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-26T09:50:41Z
- **Completed:** 2026-03-26T09:55:53Z
- **Tasks:** 2
- **Files modified:** 13

## Accomplishments
- Created srmf/eval/ package with 7 Pydantic v2 models supporting dual output fields per stage for correct metric-to-data mapping
- Implemented CaptureEventSink (trajectory capture via EventSink protocol) and CompositeEventSink (fan-out with failure isolation)
- Created srmf/events.py with 11 typed event dataclasses for pipeline observability
- Set up tests/eval/ infrastructure with conftest (telemetry disable, import guards, CLI flags), config, and directory structure
- Added deepeval as optional [eval] extra via pyproject.toml
- 9 unit tests covering tool collection, completion pairing, node dedup, fan-out, failure isolation, and irrelevant event handling

## Task Commits

Each task was committed atomically:

1. **Task 1: Create srmf/eval/ package with models.py and capture.py** - `7002faa` (feat)
2. **Task 2: Unit tests and eval test infrastructure** - `f2053c8` (test)

## Files Created/Modified
- `srmf/events.py` - 11 typed event dataclasses (AssessmentEvent base + 10 subtypes)
- `srmf/eval/__init__.py` - Package marker with docstring
- `srmf/eval/models.py` - 7 Pydantic v2 models: EvalFixture, CapturedTrajectory, CapturedToolCall, SummarizeStageData, NarrativeStageData, ScoringStageData, AgentStageData
- `srmf/eval/capture.py` - CaptureEventSink and CompositeEventSink satisfying EventSink protocol
- `pyproject.toml` - Project metadata with [eval] optional extra for deepeval>=3.9,<4.0
- `pytest.ini` - Added --ignore=tests/eval to exclude eval from default runs
- `.gitignore` - Added tests/eval/reports/*.md pattern
- `tests/test_eval_capture.py` - 9 unit tests for capture sinks
- `tests/eval/__init__.py` - Package marker
- `tests/eval/conftest.py` - Eval fixtures, --live/--max-cases flags, telemetry disable, judge guard
- `tests/eval/eval_config.json` - Judge model and per-stage metric thresholds
- `tests/eval/fixtures/.gitkeep` - Directory placeholder
- `tests/eval/reports/.gitkeep` - Directory placeholder

## Decisions Made
- **Created srmf/events.py**: Plan referenced event dataclasses from srmf/events.py but the file did not exist. Created it with the 11 typed event dataclasses described in the plan's interface context (Rule 3 - blocking dependency).
- **Created pyproject.toml**: Project used only requirements.txt; created minimal pyproject.toml to support [eval] optional dependency group (Rule 3 - blocking).
- **Dual output fields**: SummarizeStageData and ScoringStageData each have two output fields (text for faithfulness metrics, JSON for schema validation metrics) per Codex review feedback.
- **ToolCompleted pairing by (tool_name, node_name)**: Matches on both fields to handle same tool called in different pipeline nodes.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Created srmf/events.py (missing dependency)**
- **Found during:** Task 1 (Create srmf/eval/ package)
- **Issue:** capture.py imports ToolCalled, ToolCompleted, NodeCompleted from srmf.events, but srmf/events.py did not exist on this branch
- **Fix:** Created srmf/events.py with all 11 typed event dataclasses matching the plan's interface specification
- **Files modified:** srmf/events.py
- **Verification:** `from srmf.eval.capture import CaptureEventSink` succeeds
- **Committed in:** 7002faa (Task 1 commit)

**2. [Rule 3 - Blocking] Created pyproject.toml (missing project config)**
- **Found during:** Task 1 (Add [eval] optional extra)
- **Issue:** Plan instructed adding [eval] extra to pyproject.toml but no pyproject.toml existed (project uses requirements.txt only)
- **Fix:** Created minimal pyproject.toml with project metadata and [eval] optional dependency
- **Files modified:** pyproject.toml
- **Verification:** `grep 'deepeval>=3.9' pyproject.toml` confirms content
- **Committed in:** 7002faa (Task 1 commit)

---

**Total deviations:** 2 auto-fixed (2 blocking)
**Impact on plan:** Both auto-fixes were necessary to unblock plan execution. No scope creep -- events.py and pyproject.toml are foundational files referenced by the plan.

## Issues Encountered
None -- spike confirmed pytest --ignore behavior works as expected for both exclusion and explicit targeting.

## Known Stubs
None -- all models and capture sinks are fully implemented.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- srmf/eval/ package ready for judge.py (Plan 02), metrics.py (Plan 03), and fixture creation (Plan 04+)
- CaptureEventSink ready for integration with CLI --capture-eval flag
- Event dataclasses ready for use across the pipeline observability layer

## Self-Check: PASSED

All 11 created files verified on disk. Both task commits (7002faa, f2053c8) found in git log.

---
*Phase: 17-integrate-deepeval-evaluation-framework*
*Completed: 2026-03-26*
