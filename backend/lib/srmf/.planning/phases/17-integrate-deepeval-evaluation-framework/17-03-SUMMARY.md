---
phase: 17-integrate-deepeval-evaluation-framework
plan: 03
subsystem: testing
tags: [deepeval, metrics, faithfulness, hallucination, summarization, json-correctness, tool-correctness]

# Dependency graph
requires:
  - phase: 17-01
    provides: "Eval data models (SummarizeStageData, ScoringStageData, etc.)"
  - phase: 17-02
    provides: "OpenRouterJudge (DeepEvalBaseLLM) for metric model param"
provides:
  - "Metric factory functions for 4 pipeline stages (summarize, narrative, scoring, agent)"
  - "LLMTestCase builder functions with correct field mapping per metric type"
  - "Split test case pattern: llm_judged vs json_schema for stages with dual outputs"
affects: [17-04, 17-05, 17-06, 17-07, 17-08]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Split test cases: stages with dual outputs (text + JSON) get separate LLMTestCase per metric group"
    - "Metric factory pattern: judge + thresholds dict -> list of configured metrics"

key-files:
  created:
    - srmf/eval/metrics.py
  modified: []

key-decisions:
  - "JsonCorrectnessMetric requires judge model param in deepeval 3.9.x (defaults to OpenAI otherwise)"
  - "ToolCorrectnessMetric also requires model param in 3.9.x despite deterministic comparison"
  - "build_agent_metrics takes optional judge param to support both usage patterns"
  - "ScoringOutcome imported from srmf.store.base (not srmf.models as plan assumed)"

patterns-established:
  - "Split test case pattern: build_*_test_cases returns dict[str, LLMTestCase] with 'llm_judged' and 'json_schema' keys"
  - "Metric factory returns list of pre-configured metrics; consumers pair with correct test case key"

requirements-completed: [D-03, D-04, D-05, D-06, D-07, D-08, D-29]

# Metrics
duration: 3min
completed: 2026-03-26
---

# Phase 17 Plan 03: Metric Factories Summary

**DeepEval metric factories for 4 pipeline stages with split LLMTestCase builders for text vs JSON validation**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-26T10:07:59Z
- **Completed:** 2026-03-26T10:11:41Z
- **Tasks:** 1
- **Files modified:** 4

## Accomplishments
- 4 metric factory functions mapping each stage to its DeepEval metrics (5+3+2+1 = 11 total)
- 4 test case builder functions with correct DeepEval field mapping (context vs retrieval_context, input semantics)
- Split test case pattern for summarize and scoring stages, ensuring summary text goes to LLM metrics and full JSON goes to schema validation
- All LLM-based metrics configured with async_mode=False per D-29

## Task Commits

Each task was committed atomically:

1. **Task 1: Create metrics.py with stage metric factories and test case builders** - `654a65b` (feat)

## Files Created/Modified
- `srmf/eval/metrics.py` - Metric factories and LLMTestCase builders for all 4 pipeline stages
- `srmf/eval/__init__.py` - Package init (dependency from plan 01)
- `srmf/eval/models.py` - Stage data models (dependency from plan 01)
- `srmf/eval/judge.py` - OpenRouterJudge (dependency from plan 02)

## Decisions Made
- **JsonCorrectnessMetric needs judge model**: In deepeval 3.9.x, passing `model=None` causes it to try initializing a default OpenAI client. Passing the judge model avoids this.
- **ToolCorrectnessMetric needs model too**: Despite the plan stating "no judge parameter needed", deepeval 3.9.x initializes a model internally for reason generation. Added optional `judge` param to `build_agent_metrics`.
- **ScoringOutcome location**: Imported from `srmf.store.base` (not `srmf.models` as plan assumed). Verified via spike.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] JsonCorrectnessMetric requires model param**
- **Found during:** Task 1 (verification step)
- **Issue:** Plan says JsonCorrectnessMetric needs "no model", but deepeval 3.9.x raises DeepEvalError trying to init OpenAI client when model=None
- **Fix:** Added `model=judge` param to both JsonCorrectnessMetric calls in build_summarize_metrics and build_scoring_metrics
- **Files modified:** srmf/eval/metrics.py
- **Verification:** All metrics construct without error
- **Committed in:** 654a65b

**2. [Rule 3 - Blocking] ToolCorrectnessMetric requires model param**
- **Found during:** Task 1 (verification step)
- **Issue:** Plan says "no judge parameter needed" for build_agent_metrics, but deepeval 3.9.x ToolCorrectnessMetric also initializes a model at construction time
- **Fix:** Added optional `judge: DeepEvalBaseLLM | None = None` param to build_agent_metrics; passes model only when provided
- **Files modified:** srmf/eval/metrics.py
- **Verification:** ToolCorrectnessMetric constructs successfully with judge param
- **Committed in:** 654a65b

**3. [Rule 3 - Blocking] ScoringOutcome import path**
- **Found during:** Task 1 (read-first investigation)
- **Issue:** Plan references `from srmf.models import ScoringOutcome`, but ScoringOutcome is defined in `srmf.store.base`
- **Fix:** Used correct import `from srmf.store.base import ScoringOutcome`
- **Files modified:** srmf/eval/metrics.py
- **Verification:** Import succeeds, ScoringOutcome confirmed as Pydantic BaseModel
- **Committed in:** 654a65b

---

**Total deviations:** 3 auto-fixed (3 blocking)
**Impact on plan:** All fixes necessary for correct operation with deepeval 3.9.x. No scope creep. API surface matches plan spec.

## Issues Encountered
None beyond the deviations documented above.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Metric factories ready for consumption by fixture loading (plan 04) and test runner (plans 05-08)
- Split test case pattern documented for downstream consumers
- All 11 metrics across 4 stages configured and verified

## Self-Check: PASSED

- FOUND: srmf/eval/metrics.py
- FOUND: srmf/eval/models.py
- FOUND: srmf/eval/judge.py
- FOUND: srmf/eval/__init__.py
- FOUND: commit 654a65b

---
*Phase: 17-integrate-deepeval-evaluation-framework*
*Completed: 2026-03-26*
