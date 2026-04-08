---
phase: 17-integrate-deepeval-evaluation-framework
plan: 02
subsystem: testing
tags: [deepeval, openrouter, llm-judge, evaluation, langchain]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: srmf/llm.py LLM factory and config patterns
provides:
  - OpenRouterJudge(DeepEvalBaseLLM) custom judge model for DeepEval metrics
  - srmf/eval/ package for evaluation framework
affects: [17-03, 17-04, 17-05, 17-06, 17-07, 17-08]

# Tech tracking
tech-stack:
  added: [deepeval>=3.9]
  patterns: [DeepEvalBaseLLM subclass with ChatOpenAI backend, with_structured_output for schema responses]

key-files:
  created:
    - srmf/eval/__init__.py
    - srmf/eval/judge.py
    - tests/test_eval_judge.py
  modified: []

key-decisions:
  - "ChatOpenAI created directly (not via create_llm()) since judge needs independent model/key config separate from pipeline"
  - "Set _llm before super().__init__() because parent calls load_model() during init"
  - "_extract_text() extracted as module-level function for AIMessage.content normalization"
  - "with_structured_output() for schema responses instead of raw JSON parsing"

patterns-established:
  - "DeepEvalBaseLLM subclass pattern: set _llm before super().__init__() since parent calls load_model()"
  - "EVAL_JUDGE_MODEL env var for judge model configuration"

requirements-completed: [D-13, D-14, D-15]

# Metrics
duration: 4min
completed: 2026-03-26
---

# Phase 17 Plan 02: Judge Model Summary

**OpenRouterJudge DeepEvalBaseLLM subclass routing judge calls through OpenRouter with EVAL_JUDGE_MODEL env var config**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-26T09:49:31Z
- **Completed:** 2026-03-26T09:54:02Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- OpenRouterJudge class wrapping ChatOpenAI for DeepEval metric evaluation
- Judge model configurable via EVAL_JUDGE_MODEL env var (default: openai/gpt-4.1)
- 15 unit tests covering construction, generation, schema output, and content normalization
- Full test suite passes (608 tests, 0 regressions)

## Task Commits

Each task was committed atomically:

1. **Task 1: Spike DeepEvalBaseLLM API and implement OpenRouterJudge** - `7663ad8` (feat)
2. **Task 2: Unit tests for OpenRouterJudge** - `a79647f` (test)

## Files Created/Modified
- `srmf/eval/__init__.py` - Empty package init for eval subpackage
- `srmf/eval/judge.py` - OpenRouterJudge(DeepEvalBaseLLM) with generate/a_generate/load_model/get_model_name
- `tests/test_eval_judge.py` - 15 unit tests covering all judge functionality

## Decisions Made
- Used ChatOpenAI directly instead of create_llm() because the judge needs independent model/key configuration separate from the pipeline model (D-15 requirement)
- Set `_llm` attribute before `super().__init__()` because DeepEvalBaseLLM.__init__ calls `self.load_model()` which needs the LLM to exist
- Extracted `_extract_text()` as a module-level helper for AIMessage.content normalization (handles str and list-of-dicts/strings)
- Used `with_structured_output()` for schema-based generation instead of raw JSON parsing for better LangChain integration

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Adapted to actual create_llm() signature**
- **Found during:** Task 1 (spike)
- **Issue:** Plan referenced `create_llm(llm_settings: LlmSettings)` and `srmf/settings.py LlmSettings` but neither exists. Actual `create_llm()` takes only `temperature` and reads from `srmf.config` module.
- **Fix:** Created ChatOpenAI directly using the same pattern as `get_llm()` in srmf/llm.py, importing only `_reasoning_kwargs` from srmf.llm.
- **Files modified:** srmf/eval/judge.py
- **Verification:** Import and construction verified
- **Committed in:** 7663ad8

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** Adapted to actual codebase API. No scope creep.

## Issues Encountered
- deepeval package not yet installed -- installed via pip as first step
- srmf/eval/ directory did not exist -- created package directory and __init__.py

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- OpenRouterJudge ready for use by all DeepEval metric plans (17-03 through 17-08)
- srmf/eval/ package established for future evaluation modules

---
*Phase: 17-integrate-deepeval-evaluation-framework*
*Completed: 2026-03-26*
