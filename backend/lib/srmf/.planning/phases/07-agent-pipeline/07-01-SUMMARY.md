---
phase: 07-agent-pipeline
plan: 01
subsystem: agents
tags: [langgraph, langchain, create_agent, async-store, entity-resolution, llm-factory]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: PipelineState, initial_state(), route_after_scoring(), DataStore ABC, FileDataStore
  - phase: 02-entity-resolution
    provides: resolve_entity(), EntityResolutionConfig, GLEIF/Yente/OC tools
provides:
  - LangGraph spike confirming create_agent API, overwrite semantics, conditional edges, recursion limits
  - Per-agent config constants (3 recursion limits, 3 LLM models)
  - Per-model LLM factory with dict-keyed caching
  - Async DataStore methods (persist, fetch, fetch_many, all)
  - Slimmed resolve_entity() running GLEIF + Yente only (no OC)
affects: [07-02-agent-wrappers, 07-03-graph-wiring]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Per-model LLM caching via dict-keyed get_llm(model=...)"
    - "Async store methods on DataStore ABC and FileDataStore"

key-files:
  created:
    - tests/spike_langgraph.py
  modified:
    - srmf/config.py
    - srmf/llm.py
    - srmf/store/base.py
    - srmf/store/file_store.py
    - srmf/tools/entity_resolver.py
    - srmf/tools/findings.py
    - srmf/tools/scoring.py
    - srmf/tools/summarize.py
    - srmf/tools/report.py
    - tests/test_entity_resolver.py
    - tests/test_findings_store.py
    - tests/test_phase6_integration.py
    - tests/test_confidence_redflags.py
    - tests/test_report.py
    - tests/test_summarize.py
    - tests/test_batch_tools.py

key-decisions:
  - "GraphRecursionError raised (not graceful degradation) -- wrappers must catch this exception"
  - "create_agent from langchain.agents confirmed as current API (system_prompt param, name param)"
  - "Per-model LLM caching via dict[str, ChatOpenAI] keyed by model string"
  - "Async store methods are trivial wrappers (in-memory dict ops, no actual I/O) but future-proof for DB-backed store"
  - "OC removed from resolve_entity() -- resolution_depth now only 'lei' or 'name_only'"

patterns-established:
  - "get_llm(model=...) for per-agent model selection with caching"
  - "await store.persist/fetch/all on all call sites (async DataStore contract)"

requirements-completed: [PIPE-06]

# Metrics
duration: 18min
completed: 2026-03-18
---

# Phase 7 Plan 1: Infrastructure Spike and Refactors Summary

**LangGraph create_agent API verified via spike, per-model LLM factory with dict cache, async DataStore methods, resolve_entity() slimmed to GLEIF+Yente only**

## Performance

- **Duration:** 18 min
- **Started:** 2026-03-18T06:49:57Z
- **Completed:** 2026-03-18T07:08:00Z
- **Tasks:** 3
- **Files modified:** 17

## Accomplishments
- Comprehensive spike verified all 5 LangGraph API areas: create_agent params, overwrite semantics, conditional edges, message isolation, recursion limits
- Extended config.py with 6 per-agent constants (RESEARCH/SCORING/NARRATIVE max steps and LLM models)
- Replaced LLM singleton with per-model dict cache supporting get_llm(model=...)
- Made 4 DataStore methods async across ABC, FileDataStore, 8 tool sites, and 10+ test sites
- Removed OC from resolve_entity() leaving only GLEIF+Yente with resolution_depth in {lei, name_only}

## Task Commits

Each task was committed atomically:

1. **Task 1: LangGraph comprehensive spike** - `390b5cb` (feat)
2. **Task 2: Config extensions + LLM per-model factory + async store refactor** - `7baf4b7` (feat)
3. **Task 3: Entity resolver OC removal + test updates** - `4875183` (feat)

## Files Created/Modified
- `tests/spike_langgraph.py` - Comprehensive spike verifying create_agent, overwrite semantics, conditional edges, isolation, recursion
- `srmf/config.py` - Added RESEARCH/SCORING/NARRATIVE_MAX_STEPS and LLM_MODEL per-agent constants
- `srmf/llm.py` - Replaced _llm_instance singleton with _llm_cache dict, get_llm(model=...) accepts optional model
- `srmf/store/base.py` - Made persist/fetch/fetch_many/all async on DataStore ABC
- `srmf/store/file_store.py` - Made persist/fetch/fetch_many/all async on FileDataStore
- `srmf/tools/entity_resolver.py` - Removed OC, GLEIF+Yente only, resolution_depth limited to lei/name_only
- `srmf/tools/findings.py` - Added await to 3 store call sites
- `srmf/tools/scoring.py` - Added await to 2 store.all call sites
- `srmf/tools/summarize.py` - Added await to store.fetch and store.persist
- `srmf/tools/report.py` - Added await to store.all
- `tests/test_entity_resolver.py` - Rewrote 21 tests removing all OC mocks and assertions
- `tests/test_findings_store.py` - Made 2 store tests async with await
- `tests/test_phase6_integration.py` - Added await to store.persist in _populate
- `tests/test_confidence_redflags.py` - Made _populate_store async, added await to all calls
- `tests/test_report.py` - Changed store.all mock from sync lambda to AsyncMock
- `tests/test_summarize.py` - Changed store.fetch/persist mocks from MagicMock to AsyncMock
- `tests/test_batch_tools.py` - Changed store.fetch/persist mocks from MagicMock to AsyncMock

## Decisions Made
- **GraphRecursionError is raised, not graceful "need more steps":** The spike found that hitting the recursion limit raises `GraphRecursionError` instead of graceful degradation. Agent wrappers in Plan 02 must wrap ainvoke() in try/except and read partial results from store.
- **create_agent confirmed as current API:** `from langchain.agents import create_agent` with `system_prompt=str`, `name=str` params. Return dict has single key `messages`.
- **Dict-keyed LLM cache:** Per-model instances cached by model string. ChatOpenAI is stateless so sharing across agents with same model is safe.
- **Async store is future-proofing:** Current FileDataStore operations are pure in-memory dict reads/writes (no I/O), but async signatures prepare for future DB-backed store without interface changes.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Fixed sync store mocks in test_report.py, test_summarize.py, test_batch_tools.py**
- **Found during:** Task 2 (async store refactor)
- **Issue:** Mock stores in test_report.py used sync lambda for store.all; test_summarize.py and test_batch_tools.py used MagicMock for store.fetch/persist. After making these async, tests failed with "object dict can't be used in await expression".
- **Fix:** Changed store.all to AsyncMock with side_effect in test_report.py, changed store.fetch/persist to AsyncMock in test_summarize.py and test_batch_tools.py
- **Files modified:** tests/test_report.py, tests/test_summarize.py, tests/test_batch_tools.py
- **Verification:** Full test suite passes (438 tests)
- **Committed in:** 7baf4b7 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (blocking)
**Impact on plan:** Fix was necessary for correctness -- plan didn't enumerate mock store sites in non-listed test files. No scope creep.

## Issues Encountered
None beyond the auto-fixed mock issue above.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- All infrastructure ready for agent wrappers in Plan 02
- Spike confirmed exact create_agent API parameters and behavior
- Async store contract established for all tool and test call sites
- Entity resolver slimmed for Mode A pre-resolution
- Per-agent config constants ready for wrapper use
- Key finding for Plan 02: recursion limit raises GraphRecursionError, must be caught

## Self-Check: PASSED

- tests/spike_langgraph.py: FOUND
- .planning/phases/07-agent-pipeline/07-01-SUMMARY.md: FOUND
- Commit 390b5cb: FOUND
- Commit 7baf4b7: FOUND
- Commit 4875183: FOUND

---
*Phase: 07-agent-pipeline*
*Completed: 2026-03-18*
