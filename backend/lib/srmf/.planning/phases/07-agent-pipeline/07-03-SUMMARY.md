---
phase: 07-agent-pipeline
plan: 03
subsystem: pipeline
tags: [langgraph, stategraph, feedback-loop, conditional-routing, e2e-test]

# Dependency graph
requires:
  - phase: 07-agent-pipeline (plan 01)
    provides: PipelineState, initial_state(), route_after_scoring(), LangGraph spike findings
  - phase: 07-agent-pipeline (plan 02)
    provides: run_research, run_scoring, run_narrative wrappers
provides:
  - build_graph() compiled parent StateGraph with 3 agent nodes and conditional feedback loop
  - Graph compilation tests (4 tests)
  - Mocked E2E tests covering feedback loop, no-loop, max iterations, overwrite semantics (6 tests)
affects: [08-cli-integration]

# Tech tracking
tech-stack:
  added: []
  patterns: [test-only graph builder for E2E isolation, partial-binding of wrappers to graph nodes]

key-files:
  created:
    - srmf/agents/graph.py
    - tests/test_graph.py
    - tests/test_e2e_graph.py
  modified: []

key-decisions:
  - "Test-only _build_test_graph() helper with injectable mock functions for E2E isolation -- avoids brittle module-level patching"
  - "6 E2E tests (exceeding 5 planned) including real build_graph with patched wrappers to validate DI wiring"

patterns-established:
  - "build_test_graph pattern: inject mock async functions directly into StateGraph nodes for routing verification"
  - "call_log pattern: list of (node_name, loop_count) tuples for verifying traversal order"

requirements-completed: [PIPE-04, PIPE-05, PIPE-06]

# Metrics
duration: 4min
completed: 2026-03-18
---

# Phase 7 Plan 3: Parent Graph with Conditional Feedback Loop Summary

**build_graph() wires research/scoring/narrative into a StateGraph with conditional feedback loop on confidence C, verified by 10 graph+E2E tests (463 total passing)**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-18T07:23:58Z
- **Completed:** 2026-03-18T07:28:43Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- build_graph() function compiles a StateGraph(PipelineState) with research, scoring, narrative nodes
- Conditional edge correctly routes scoring -> research on confidence C (loop < max) and scoring -> narrative on A/B or budget exhausted
- E2E tests verify full feedback loop traversal, happy path (no loop), max iterations cap, overwrite semantics, and stale gap prevention
- Full test suite passes (463 tests, 0 failures)

## Task Commits

Each task was committed atomically:

1. **Task 1: Parent graph build_graph() + compilation tests** - `81274ed` (feat)
2. **Task 2: Mocked end-to-end graph test with feedback loop** - `1ae4537` (test)

## Files Created/Modified
- `srmf/agents/graph.py` - Parent pipeline graph: build_graph() with 3 nodes, conditional feedback loop, compile()
- `tests/test_graph.py` - Graph compilation tests: compiles, nodes, edges, route integration (4 tests)
- `tests/test_e2e_graph.py` - Mocked E2E tests: feedback loop, no loop, max iterations, overwrite, gaps reset, real build_graph (6 tests)

## Decisions Made
- Used test-only _build_test_graph() helper with injectable mock functions for E2E test isolation, rather than patching at module level
- Added 6th E2E test (test_e2e_real_build_graph_with_patched_wrappers) beyond plan's 5 to validate that real build_graph's partial() DI wiring works correctly with patched wrappers

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Phase 7 complete: PipelineState, agent wrappers, and parent graph all wired and tested
- Ready for Phase 8 (CLI integration): build_graph() returns CompiledStateGraph ready for ainvoke()
- CLI needs: build_toolsets() + build_graph() + graph.ainvoke(initial_state(...))

## Post-Execution Fixes (2026-03-18)

4 live E2E runs (logs/1-4.txt) exposed critical issues. Full analysis: `.planning/4-ISSUES.md`

### Scoring pipeline (composite_score was 0.0, now working)

- **Indicator auto-mapping** — Added `auto_map_indicators()` in `srmf/tools/findings.py` with mapping tables for all structured sources (CPI, GLEIF, ILAB, Yente, etc.). Called in `SaveFindingTool.run()` after validation. Without this, `FindingRecord.indicator_ids` was always empty and the scoring engine matched zero indicators.
- **Pre-persisted findings schema** — GLEIF/Yente pre-persist in `research_agent.py` used wrong keys (`theme_id`, `source`, `content`). Converted to valid `FindingRecord` schema with proper `indicator_ids`.
- **Score regression prevention** — Scoring LLM re-called `calculate_theme_score` without overrides, zeroing T4/T5. Fixed by caching resolved scores in `CalculateThemeScoreTool._resolved` dict. (`srmf/tools/scoring.py`)
- **Scoring prompt hardening** — Rewrote SCORE INTEGRITY section to forbid third calls per theme. (`srmf/conf/prompts.json`)

### Missing T6 country data

- **Country data pre-persist** — CPI/country_indices/worldbank_esg fetched but never saved as findings. Added `build_finding_record()` factory in `findings.py` with catalog-resolved `source_tier`/`source_type` + auto-mapped `indicator_ids` + derived `theme_tags`. Config-driven loop in `research_agent.py` with 3 fetcher functions. (`srmf/tools/findings.py`, `srmf/agents/research_agent.py`)
- **Registered `country_indices`** in `source_catalog.json` as `local_snapshot, tier 2`.

### GLEIF entity resolution

- **Dual-query + similarity ranking** — "Siemens AG" resolved to wrong LEI (subsidiary). Rewrote `gleif.py` with parallel queries (exact name + base name with suffix stripped), legal form normalization (AG→Aktiengesellschaft, etc.), `thefuzz` similarity ranking, ambiguity detection for LLM disambiguation. (`srmf/tools/gleif.py`)

### Report rendering

- **Report "Unknown" fields** — `render_report` used wrong field names (`name` vs `legal_name`, `country` vs `registered_country`). Fixed. (`srmf/tools/report.py`)
- **Report markdown not persisted** — `RenderReportTool` saved `ReportJson` but not the generated markdown. Fixed by including markdown in saved dict. (`srmf/tools/report.py`)
- **Pipeline_input never persisted** — Nobody called `save_pipeline_input()`, so sector was always "Unknown". Added persistence at research start. (`srmf/agents/research_agent.py`)

### Entity profile

- **Entity profile overwrite** — LLM's `save_entity_profile` overwrote orchestrator's pre-resolved profile. Changed to merge semantics. (`srmf/store/file_store.py`)

### Research prompt

- **Indicator tagging guidance** — Added INDICATOR TAGGING section for web-sourced findings. (`srmf/conf/prompts.json`)

### Tests

- Added `tests/test_indicator_mapping.py` (38 tests covering all source types)
- Updated `tests/test_gleif.py` for similarity-based ranking
- Updated `tests/test_report.py` for corrected field names
- Fixed `tests/test_pipeline_live.py` theme display bug (`theme_id` → `theme_tags`)
- All 501 unit tests passing after fixes.

---
*Phase: 07-agent-pipeline*
*Completed: 2026-03-18*
