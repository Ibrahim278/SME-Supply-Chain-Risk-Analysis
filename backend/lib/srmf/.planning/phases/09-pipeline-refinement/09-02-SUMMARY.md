---
phase: 09-pipeline-refinement
plan: 02
subsystem: agents
tags: [agent-runner, pre-compute, asyncio-gather, retry-pattern, short-circuit, graph-wiring]

# Dependency graph
requires:
  - phase: 09-pipeline-refinement
    provides: "FrameworkIndicators, config-driven screening.py"
  - phase: 07-agent-pipeline
    provides: "Agent wrappers, graph, state, resolve_entity, build_finding_record"
provides:
  - "AgentRunner class with standardized retry/fallback/recursion-limit handling"
  - "Pre-compute node running entity resolution + country lookups before LLM agents"
  - "Short-circuit detection on exact sanctions match (score >= 0.99)"
  - "PipelineState.short_circuit field and route_after_precompute router"
  - "Per-agent LLM model and step config constants"
affects: [09-03, 09-04, 09-05]

# Tech tracking
tech-stack:
  added: []
  patterns: ["AgentRunner with build_initial/build_fallback hooks", "Pre-compute node for deterministic lookups before LLM", "asyncio.gather for concurrent country + entity resolution"]

key-files:
  created:
    - srmf/agents/runner.py
    - srmf/agents/pre_compute.py
    - tests/test_runner.py
    - tests/test_pre_compute.py
  modified:
    - srmf/agents/research_agent.py
    - srmf/agents/scoring_agent.py
    - srmf/agents/narrative_agent.py
    - srmf/agents/state.py
    - srmf/agents/graph.py
    - srmf/config.py
    - tests/test_graph.py
    - tests/test_e2e_graph.py
    - tests/test_research_agent.py

key-decisions:
  - "Score thresholds fixed to 0-1 scale (0.80, 0.99) matching ScreeningMatch.score range"
  - "Short-circuit requires BOTH single match AND score >= 0.99 with confirmed status"
  - "Pre-compute returns partial PipelineState dict (entity_profile, short_circuit, metadata)"
  - "Research agent no longer calls resolve_entity or fetches country data (pre-compute does it)"

patterns-established:
  - "AgentRunner pattern: build_initial/build_fallback hooks with AgentRunSpec dataclass"
  - "Pre-compute before LLM: deterministic lookups run before any agent invocation"
  - "Short-circuit routing: exact sanctions match skips research, goes straight to scoring"

requirements-completed: [REFN-02, REFN-03]

# Metrics
duration: 13min
completed: 2026-03-19
---

# Phase 09 Plan 02: AgentRunner + Pre-compute Summary

**AgentRunner DRYs ~120 lines of duplicated retry/fallback code across 3 agent wrappers; pre-compute node runs entity resolution and country lookups concurrently before any LLM agent with short-circuit on exact sanctions match**

## Performance

- **Duration:** 13 min
- **Started:** 2026-03-19T22:02:37Z
- **Completed:** 2026-03-19T22:16:07Z
- **Tasks:** 2
- **Files modified:** 13

## Accomplishments
- Extracted shared retry/fallback/recursion-limit logic into AgentRunner class with hook-based customization
- Built pre-compute node that runs entity resolution + country index lookups concurrently via asyncio.gather
- Wired pre-compute as graph entry point: START -> pre_compute -> conditional(scoring|research)
- Short-circuit detection: single unambiguous exact sanctions match (score >= 0.99) skips research
- Degraded screening persistence: Yente-down state persists failed_sources to prevent false "clear"
- All 538 tests pass (518 existing + 17 new + 3 updated)

## Task Commits

Each task was committed atomically:

1. **Task 1: Create AgentRunner and refactor existing wrappers** - `17c78af` (feat)
2. **Task 2: Build pre-compute node and wire into graph** - `3402d84` (feat)

## Files Created/Modified
- `srmf/agents/runner.py` - AgentRunner, AgentRunSpec, AgentContext, Invocation dataclasses
- `srmf/agents/pre_compute.py` - run_pre_compute() with concurrent country + entity resolution
- `srmf/agents/research_agent.py` - Refactored to use AgentRunner; removed pre-persist logic (moved to pre_compute)
- `srmf/agents/scoring_agent.py` - Refactored to use AgentRunner; removed duplicated retry loop
- `srmf/agents/narrative_agent.py` - Refactored to use AgentRunner; removed duplicated retry loop
- `srmf/agents/state.py` - Added short_circuit field, route_after_precompute() router
- `srmf/agents/graph.py` - Wired pre_compute node as entry point with conditional routing
- `srmf/config.py` - Added PRE_COMPUTE_TIMEOUT and per-agent model/step constants
- `tests/test_runner.py` - 8 tests covering happy path, recursion limit, transient retry, fallback, events
- `tests/test_pre_compute.py` - 9 tests covering normal, short-circuit, Yente-down, country-missing, persistence
- `tests/test_graph.py` - Updated with pre_compute node assertions and routing tests
- `tests/test_e2e_graph.py` - Updated for new graph shape with pre_compute entry
- `tests/test_research_agent.py` - Updated to reflect pre-persist moved to pre_compute

## Decisions Made
- Score thresholds fixed to 0-1 scale (0.80 for T2_FUZZY_HIGH, 0.99 for short-circuit) matching ScreeningMatch.score range -- the original code used integer thresholds (80, 99) against 0-1 floats, which was a pre-existing bug
- Short-circuit requires BOTH a single match AND score >= 0.99 with confirmed status and sanctions/debarment topics -- multiple matches (even high-scoring) bypass short-circuit since they need disambiguation
- Pre-compute returns partial PipelineState dict (entity_profile, short_circuit, loop_count=0, metadata with timing + country count)
- Research agent no longer calls resolve_entity() or fetches country data -- pre_compute does all deterministic lookups; research reads from store

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed score threshold scale in pre_compute.py**
- **Found during:** Task 2 (pre-compute tests)
- **Issue:** Original code (copied from research_agent.py) compared ScreeningMatch.score (0-1 float) against integer thresholds (80, 99). Since 0.95 < 80, the T2_FUZZY_HIGH indicator was never assigned via this path.
- **Fix:** Changed thresholds to 0-1 scale: `match.score >= 0.80` and `match.score >= 0.99`
- **Files modified:** srmf/agents/pre_compute.py
- **Verification:** test_pre_compute_short_circuit passes with score=0.99
- **Committed in:** 3402d84 (Task 2 commit)

**2. [Rule 3 - Blocking] Updated E2E graph test for new graph shape**
- **Found during:** Task 2 (full test suite run)
- **Issue:** test_e2e_graph.py patched only research/scoring/narrative but graph now starts with pre_compute
- **Fix:** Added mock_pre_compute function to E2E test, updated expected call log to include pre_compute
- **Files modified:** tests/test_e2e_graph.py
- **Verification:** All E2E tests pass
- **Committed in:** 3402d84 (Task 2 commit)

**3. [Rule 3 - Blocking] Updated research_agent tests for removed pre-persist logic**
- **Found during:** Task 2 (full test suite run)
- **Issue:** test_research_agent.py patched `resolve_entity` on research_agent module, but that import was removed
- **Fix:** Rewrote tests 1-3 and removed test 8 (pre-persistence tests now live in test_pre_compute.py)
- **Files modified:** tests/test_research_agent.py
- **Verification:** All 7 remaining research_agent tests pass
- **Committed in:** 3402d84 (Task 2 commit)

---

**Total deviations:** 3 auto-fixed (1 bug, 2 blocking)
**Impact on plan:** All fixes necessary for correctness and test compatibility with the architectural change. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- AgentRunner is ready for new sub-agents (identity, adverse_media, disclosure, gap_filler) in Plan 03
- Pre-compute node handles all deterministic lookups; sub-agents read from store
- Short-circuit routing enables dedicated sanctions alert report in Plan 04
- Per-agent config constants (IDENTITY_MAX_STEPS, etc.) are ready for Plan 03 agent split

## Self-Check: PASSED

All files exist, all commits verified.

---
*Phase: 09-pipeline-refinement*
*Completed: 2026-03-19*
