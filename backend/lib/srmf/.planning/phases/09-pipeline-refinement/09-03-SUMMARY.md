---
phase: 09-pipeline-refinement
plan: 03
subsystem: agents
tags: [langgraph, fan-out, fan-in, sub-agents, agentrunner, parallel]

requires:
  - phase: 09-02
    provides: AgentRunner, pre_compute node, per-agent config constants
provides:
  - 4 sub-agent wrappers (identity, adverse_media, disclosure, gap_filler)
  - Per-agent toolsets in Toolsets dataclass (<10 tools each)
  - Fan-out/fan-in graph wiring (parallel adverse_media + disclosure)
  - Conditional gap-filler with T3-T7 fillability check
  - Shared build_findings_summary in srmf/agents/context.py
affects: [09-04, 09-05]

tech-stack:
  added: []
  patterns: [fan-out/fan-in via multiple edges to same target, unique state keys per parallel agent, theme-aware conditional routing]

key-files:
  created:
    - srmf/agents/identity_agent.py
    - srmf/agents/adverse_media_agent.py
    - srmf/agents/disclosure_agent.py
    - srmf/agents/gap_filler_agent.py
    - srmf/agents/context.py
    - tests/test_identity_agent.py
    - tests/test_adverse_media_agent.py
    - tests/test_disclosure_agent.py
    - tests/test_gap_filler_agent.py
  modified:
    - srmf/agents/graph.py
    - srmf/agents/state.py
    - srmf/tools/registry.py
    - srmf/agents/research_agent.py
    - tests/test_graph.py
    - tests/test_e2e_graph.py
    - tests/test_state.py
    - tests/test_batch_tools.py
    - tests/test_pipeline_live.py

key-decisions:
  - "Parallel agents return ONLY unique PipelineState keys to avoid LangGraph InvalidUpdateError on fan-in"
  - "build_findings_summary extracted to srmf/agents/context.py as shared utility across all sub-agents"
  - "Gap-filler runs only for T3-T7 gaps; T1/T2 are identity/sanctions themes that gap-filler cannot address"
  - "research alias in Toolsets points to identity tools for backward compatibility"
  - "Sub-agents use 'research' prompt template with scope-specific preamble until Plan 04 adds dedicated templates"

patterns-established:
  - "Unique state keys per parallel agent: adverse_media returns adverse_media_done/timing, disclosure returns disclosure_done/timing"
  - "Theme fillability check in route_after_scoring: _FILLABLE_THEMES = {T3, T4, T5, T6, T7}"
  - "Gap-filler translates indicator IDs to natural language descriptions via risk_framework.json for clearer agent prompts"

requirements-completed: [REFN-04, REFN-05]

duration: 10min
completed: 2026-03-19
---

# Phase 09 Plan 03: Agent Split Summary

**4 focused sub-agents (identity, adverse_media, disclosure, gap_filler) with parallel fan-out/fan-in graph wiring and conditional gap-filler routing**

## Performance

- **Duration:** 10 min
- **Started:** 2026-03-19T22:19:27Z
- **Completed:** 2026-03-19T22:30:05Z
- **Tasks:** 2
- **Files modified:** 19 (9 created, 10 modified)

## Accomplishments
- Split monolithic research agent into 4 focused sub-agents, each with <10 tools
- Rewired pipeline graph: pre_compute -> identity -> [adverse_media || disclosure] -> scoring -> narrative
- Implemented conditional gap-filler that only runs on grade C with fillable T3-T7 gaps
- 6 E2E graph tests covering normal flow, short-circuit, gap-filler, T1-only skip, parallel verify, real build_graph
- 14 unit tests for sub-agent wrappers
- All 557 tests pass

## Task Commits

Each task was committed atomically:

1. **Task 1: Create 4 sub-agent wrappers and extend Toolsets** - `a22da63` (feat)
2. **Task 2: Rewire graph with fan-out/fan-in and conditional gap-filler** - `972edde` (feat)

## Files Created/Modified
- `srmf/agents/identity_agent.py` - Identity sub-agent: disambiguates OC, discovers directors/BOs, screens new persons
- `srmf/agents/adverse_media_agent.py` - Adverse media sub-agent: T3_ALLEGATION, T4_INCIDENT, T5_CORRUPTION
- `srmf/agents/disclosure_agent.py` - Disclosure sub-agent: T3_MITIGATING, T4_SECTOR_BASE, T4_PERMITS, T7_*
- `srmf/agents/gap_filler_agent.py` - Gap-filler sub-agent: targeted fill of T3-T7 scoring gaps
- `srmf/agents/context.py` - Shared build_findings_summary utility
- `srmf/agents/graph.py` - Rewired to fan-out/fan-in with conditional gap-filler
- `srmf/agents/state.py` - Added parallel completion flags, updated routing functions
- `srmf/tools/registry.py` - Extended Toolsets with per-agent tool lists
- `srmf/agents/research_agent.py` - Updated to import from shared context module
- `tests/test_identity_agent.py` - 4 unit tests for identity agent
- `tests/test_adverse_media_agent.py` - 3 unit tests for adverse media agent
- `tests/test_disclosure_agent.py` - 3 unit tests for disclosure agent
- `tests/test_gap_filler_agent.py` - 4 unit tests for gap-filler agent
- `tests/test_graph.py` - 11 tests for new graph structure and routing
- `tests/test_e2e_graph.py` - 6 E2E tests for all routing scenarios
- `tests/test_state.py` - Updated routing tests for gap-filler semantics
- `tests/test_batch_tools.py` - Updated toolset structure assertions
- `tests/test_pipeline_live.py` - Added new agent model mappings

## Decisions Made
- Parallel agents (adverse_media, disclosure) return ONLY unique PipelineState keys to avoid LangGraph InvalidUpdateError on fan-in. Findings are persisted to store, not carried in state.
- build_findings_summary extracted to srmf/agents/context.py as shared utility. research_agent.py retains a backward-compat alias.
- Gap-filler conditional routing checks theme fillability: _FILLABLE_THEMES = {T3, T4, T5, T6, T7}. T1/T2 gaps skip gap-filler since those are identity/sanctions themes.
- Toolsets.research is a backward-compat alias pointing to identity tools.
- Sub-agents use the "research" prompt template with scope-constraining preamble text until Plan 04 adds dedicated prompt templates.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Updated existing test assertions for new Toolsets signature**
- **Found during:** Task 1 (extend Toolsets)
- **Issue:** tests/test_batch_tools.py asserted `len(ts.research) == 19` which is now 9 (alias for identity)
- **Fix:** Updated test to verify all per-agent toolsets individually
- **Files modified:** tests/test_batch_tools.py
- **Committed in:** a22da63 (Task 1 commit)

**2. [Rule 1 - Bug] Updated state routing tests for gap-filler semantics**
- **Found during:** Task 2 (rewire graph)
- **Issue:** tests/test_state.py asserted route_after_scoring returns "research" for grade C; now returns "gap_filler" or "narrative" depending on gaps
- **Fix:** Updated tests to cover gap_filler, T1-only, and no-gaps scenarios
- **Files modified:** tests/test_state.py
- **Committed in:** 972edde (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (2 bugs in existing tests)
**Impact on plan:** Both fixes necessary for correctness. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- 4 sub-agents ready for dedicated prompt templates (Plan 04)
- Graph shape finalized: Plan 04 will add prompt templates, Plan 05 will add observability
- All agent wrappers use AgentRunner consistently

## Self-Check: PASSED

All 14 created files verified on disk. Both task commits (a22da63, 972edde) verified in git log. 557 tests pass.

---
*Phase: 09-pipeline-refinement*
*Completed: 2026-03-19*
