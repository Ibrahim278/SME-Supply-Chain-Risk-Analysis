---
phase: 10-packaging-settings
plan: 04
subsystem: packaging
tags: [settings, dependency-injection, agent-wrappers, config-migration, SrmfSettings]

# Dependency graph
requires:
  - phase: 10-packaging-settings
    plan: 02
    provides: "SrmfSettings frozen dataclass tree, backward-compat shims in config.py"
provides:
  - "All 11 agent files (7 wrappers + state + prompts + graph + pre_compute) config-free"
  - "build_graph() threads settings to all 7 agent nodes via partial()"
  - "state.py stores max_iterations in PipelineState, route_after_scoring reads from state"
  - "prompts.py accepts config_dir parameter, defaults via importlib.resources"
  - "Each agent wrapper reads max_steps, llm_model, budget from settings.agents"
affects: [10-05]

# Tech tracking
tech-stack:
  added: []
  patterns: [settings-threading-via-partial, max-iterations-in-state, config-dir-parameter]

key-files:
  created: []
  modified:
    - srmf/agents/state.py
    - srmf/agents/prompts.py
    - srmf/agents/identity_agent.py
    - srmf/agents/adverse_media_agent.py
    - srmf/agents/disclosure_agent.py
    - srmf/agents/gap_filler_agent.py
    - srmf/agents/scoring_agent.py
    - srmf/agents/narrative_agent.py
    - srmf/agents/research_agent.py
    - srmf/agents/graph.py
    - srmf/cli.py
    - tests/test_identity_agent.py
    - tests/test_adverse_media_agent.py
    - tests/test_disclosure_agent.py
    - tests/test_gap_filler_agent.py
    - tests/test_scoring_agent.py
    - tests/test_narrative_agent.py
    - tests/test_research_agent.py
    - tests/test_e2e_graph.py

key-decisions:
  - "max_iterations stored in PipelineState instead of read from config at routing time"
  - "load_prompt config_dir defaults via importlib.resources (same as settings.py) for backward compat"
  - "Agent wrappers use settings: Any = None to avoid import cycle with settings.py"
  - "Fallback model read from settings.llm.fallback_model, get_llm receives settings.llm"

patterns-established:
  - "Settings threading: graph.py partial(run_X, ..., settings=settings) for all agent nodes"
  - "Agent wrapper receives settings as kwarg, reads all config from settings.agents and settings.paths"
  - "Tests construct SrmfSettings() with defaults for agent wrapper invocations"

requirements-completed: [PKG-02]

# Metrics
duration: 12min
completed: 2026-03-24
---

# Phase 10 Plan 04: Agent Layer Settings Migration Summary

**Migrated all 11 agent files to receive config from SrmfSettings instead of importing from config.py -- zero env-derived imports remain in srmf/agents/**

## Performance

- **Duration:** 12 min
- **Started:** 2026-03-24T08:06:07Z
- **Completed:** 2026-03-24T08:18:23Z
- **Tasks:** 2
- **Files modified:** 19

## Accomplishments
- Removed `from srmf import config` from all 11 agent-layer files (7 wrappers + state + prompts + graph + pre_compute)
- state.py stores max_iterations in PipelineState TypedDict; route_after_scoring reads from state instead of config
- prompts.py load_prompt accepts config_dir keyword parameter with importlib.resources default
- All 7 agent wrappers (identity, adverse_media, disclosure, gap_filler, scoring, narrative, research) receive settings via keyword parameter
- build_graph() threads settings to all 7 agent nodes via partial() binding
- cli.py passes max_iterations=settings.agents.graph_max_iterations to initial_state
- Updated 8 test files to pass settings=SrmfSettings() -- all 610 tests pass

## Task Commits

Each task was committed atomically:

1. **Task 1: Migrate state.py, prompts.py to settings** - `603aa1f` (feat)
2. **Task 2: Migrate 7 agent wrappers + graph.py to use settings** - `5934169` (feat)

## Files Created/Modified
- `srmf/agents/state.py` - Added max_iterations to PipelineState, initial_state accepts parameter, route_after_scoring reads from state
- `srmf/agents/prompts.py` - Removed config import, load_prompt accepts config_dir keyword, defaults via importlib.resources
- `srmf/agents/identity_agent.py` - Receives settings, reads max_steps/budget/fallback from settings
- `srmf/agents/adverse_media_agent.py` - Receives settings, reads max_steps/budget/fallback from settings
- `srmf/agents/disclosure_agent.py` - Receives settings, reads max_steps/budget/fallback from settings
- `srmf/agents/gap_filler_agent.py` - Receives settings, reads max_steps/budget/fallback from settings
- `srmf/agents/scoring_agent.py` - Receives settings, reads max_steps/fallback from settings, nudge path also uses config_dir
- `srmf/agents/narrative_agent.py` - Receives settings, threads to _run_narrative_agent, reads max_steps/fallback from settings
- `srmf/agents/research_agent.py` - Receives settings, _build_research_prompt accepts config_dir, reads max_steps/fallback from settings
- `srmf/agents/graph.py` - build_graph passes settings=settings to all 7 partial() bindings
- `srmf/cli.py` - Passes max_iterations=settings.agents.graph_max_iterations to initial_state
- `tests/test_identity_agent.py` - Passes settings=SrmfSettings() to run_identity calls
- `tests/test_adverse_media_agent.py` - Passes settings=SrmfSettings() to run_adverse_media calls
- `tests/test_disclosure_agent.py` - Passes settings=SrmfSettings() to run_disclosure calls
- `tests/test_gap_filler_agent.py` - Passes settings=SrmfSettings() to run_gap_filler calls
- `tests/test_scoring_agent.py` - Passes settings=SrmfSettings(), rewrote recursion_limit test to use AgentSettings
- `tests/test_narrative_agent.py` - Passes settings=SrmfSettings() to run_narrative calls
- `tests/test_research_agent.py` - Passes settings=SrmfSettings() to run_research calls
- `tests/test_e2e_graph.py` - Mock functions accept settings=None for real build_graph test

## Decisions Made
- **max_iterations in PipelineState:** Stored the value in state itself so route_after_scoring can read it without any config import. Default is 2 (matching prior behavior). cli.py sets it from settings.agents.graph_max_iterations.
- **load_prompt config_dir defaults:** Uses importlib.resources for default config_dir (same mechanism as settings.py), ensuring backward compatibility when config_dir is not passed (e.g. test calls without settings).
- **settings: Any = None type:** Used Any to avoid circular import between agent modules and settings.py. Type narrowing happens at usage sites.
- **Fallback model from settings.llm:** Changed fallback callbacks from `get_llm(config.LLM_FALLBACK_MODEL)` to `get_llm(settings.llm, settings.llm.fallback_model)` matching the new get_llm(LlmSettings, model) signature from Plan 02.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Updated 8 test files for new agent wrapper signatures**
- **Found during:** Task 2 (agent wrapper migration)
- **Issue:** Tests called agent wrappers without settings parameter, causing AttributeError on settings.agents access
- **Fix:** Added `settings=SrmfSettings()` to all test invocations; rewrote test_scoring_agent Test 4 to use AgentSettings instead of patching config
- **Files modified:** tests/test_identity_agent.py, tests/test_adverse_media_agent.py, tests/test_disclosure_agent.py, tests/test_gap_filler_agent.py, tests/test_scoring_agent.py, tests/test_narrative_agent.py, tests/test_research_agent.py, tests/test_e2e_graph.py
- **Verification:** All 610 tests pass
- **Committed in:** 5934169 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 bug fix)
**Impact on plan:** Test updates necessary since agent wrapper signatures changed. No scope creep.

## Issues Encountered
None beyond the auto-fixed test updates.

## User Setup Required
None - no external service configuration required.

## Known Stubs
None - no placeholder data or unresolved stubs.

## Next Phase Readiness
- All 11 agent files are now config-free
- Combined with Plan 03 (tools layer), this achieves the full PKG-02 clean sweep
- Backward-compat shims in config.py can be thinned as Plan 05 removes remaining consumers
- All 610 tests pass

## Self-Check: PASSED

All 19 modified files verified on disk. Both task commits (603aa1f, 5934169) verified in git log.

---
*Phase: 10-packaging-settings*
*Completed: 2026-03-24*
