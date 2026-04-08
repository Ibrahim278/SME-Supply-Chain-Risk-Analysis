---
phase: 07-agent-pipeline
plan: 02
subsystem: agents
tags: [langgraph, create_agent, research-agent, scoring-agent, narrative-agent, mode-a, mode-b, datastore]

# Dependency graph
requires:
  - phase: 07-agent-pipeline/01
    provides: create_agent spike, per-agent config, async DataStore, slimmed resolve_entity
  - phase: 01-foundation
    provides: PipelineState, initial_state(), DataStore ABC
  - phase: 02-entity-resolution
    provides: resolve_entity(), EntityResolutionConfig, GLEIF/Yente tools
provides:
  - run_research() wrapper with Mode A/B support, pre-resolution, second-pass instructions
  - run_scoring() wrapper with ScoringOutcome store reads and safe defaults
  - run_narrative() wrapper with report store reads and safe defaults
affects: [07-03-graph-wiring, 08-cli]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Agent wrapper pattern: fresh agent per call, ignore return, read from DataStore"
    - "Mode A pre-persistence: GLEIF/Yente findings stored before agent invocation for crash-safety"
    - "Transient error retry: one retry with 2s backoff for httpx timeout/connect errors"
    - "GraphRecursionError catch: read partial results from store on limit hit"

key-files:
  created:
    - srmf/agents/research_agent.py
    - srmf/agents/scoring_agent.py
    - srmf/agents/narrative_agent.py
    - tests/test_research_agent.py
    - tests/test_scoring_agent.py
    - tests/test_narrative_agent.py
  modified: []

key-decisions:
  - "research wrapper pre-persists GLEIF/Yente findings as FindingRecords to store BEFORE starting the agent (crash-safety)"
  - "research wrapper injects OC disambiguation config (mode, score_margin) into agent prompt context"
  - "research wrapper reads failed_sources from store (not just state) to capture agent-reported failures"
  - "all wrappers create fresh agent per call and ignore agent return dict -- results read from DataStore"
  - "scoring wrapper returns confidence_grade='C' as safe default when agent fails to save outcome"
  - "http_client passed as optional kwarg to run_research for Mode A pre-resolution"

patterns-established:
  - "Agent wrapper signature: async def run_X(state, *, toolsets, store, llm_factory) -> dict"
  - "Store-first result reading: wrapper always reads DataStore, never agent return"
  - "research_gaps always reset to [] to prevent stale gap loops with PipelineState overwrite semantics"

requirements-completed: [PIPE-01, PIPE-02, PIPE-03]

# Metrics
duration: 8min
completed: 2026-03-18
---

# Phase 7 Plan 2: Agent Wrappers Summary

**Three agent wrappers (research, scoring, narrative) bridging ReAct agents to PipelineState via DataStore reads with Mode A/B pre-resolution, crash-safe pre-persistence, and safe defaults**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-18T07:12:06Z
- **Completed:** 2026-03-18T07:20:32Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments
- Research wrapper handles Mode A (orchestrator pre-resolution via resolve_entity with GLEIF/Yente findings pre-persisted to store before agent runs) and Mode B (agent-sequenced, skips pre-resolution)
- Research wrapper injects OC disambiguation config, second-pass instructions, existing findings summary into agent prompt; always resets research_gaps to []
- Scoring wrapper reads ScoringOutcome from store with safe defaults (confidence_grade="C") when agent fails
- Narrative wrapper reads report from store with safe defaults (empty strings/dicts) when agent fails
- All 3 wrappers create fresh agent per call, ignore agent return, retry once on transient errors, catch GraphRecursionError
- 15 tests covering all wrapper behaviors (8 research + 4 scoring + 3 narrative), full suite at 453

## Task Commits

Each task was committed atomically:

1. **Task 1: Research agent wrapper with Mode A/B and tests** - `a43a930` (feat)
2. **Task 2: Scoring and Narrative agent wrappers with tests** - `3503898` (feat)

## Files Created/Modified
- `srmf/agents/research_agent.py` - Research wrapper with Mode A/B, pre-persistence, disambiguation config injection, transient retry
- `srmf/agents/scoring_agent.py` - Scoring wrapper reading ScoringOutcome from store with safe defaults
- `srmf/agents/narrative_agent.py` - Narrative wrapper reading report from store with safe defaults
- `tests/test_research_agent.py` - 8 tests: Mode A, Mode B, second pass, gaps reset, store reads, retry, failed_sources, pre-persistence
- `tests/test_scoring_agent.py` - 4 tests: store reads, empty defaults, fresh agent, recursion limit
- `tests/test_narrative_agent.py` - 3 tests: store reads, empty defaults, fresh agent

## Decisions Made
- **Pre-persistence before agent invocation:** GLEIF finding (gleif_lei or gleif_none) and Yente screening hits persisted to store BEFORE agent.ainvoke(). Ensures scoring can work even if agent crashes mid-run.
- **OC disambiguation in prompt context:** Agent receives disambiguation mode and score_margin in system prompt. Guides how many OC leads to investigate.
- **failed_sources from store:** Wrapper reads store.all("failed_sources") and merges with state-carried failures and pre-resolution failures. Store is source of truth since agent writes failures there during execution.
- **http_client as optional kwarg:** run_research accepts http_client for Mode A pre-resolution. Creates a short-lived client if none provided.
- **Safe defaults:** Scoring returns confidence_grade="C" (triggers feedback loop if budget remains). Narrative returns empty strings/dicts.
- **Fresh agent per call:** No agent reuse across invocations. Fresh message context every time.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- All 3 agent wrappers ready for graph wiring in Plan 03
- Wrapper signatures: `async def run_X(state, *, toolsets, store, llm_factory) -> dict`
- Graph builder (Plan 03) will use functools.partial to inject toolsets + store + llm_factory
- Research wrapper accepts optional http_client kwarg for Mode A
- 453 tests passing, no regressions

## Self-Check: PASSED

- srmf/agents/research_agent.py: FOUND
- srmf/agents/scoring_agent.py: FOUND
- srmf/agents/narrative_agent.py: FOUND
- tests/test_research_agent.py: FOUND
- tests/test_scoring_agent.py: FOUND
- tests/test_narrative_agent.py: FOUND
- Commit a43a930: FOUND
- Commit 3503898: FOUND

---
*Phase: 07-agent-pipeline*
*Completed: 2026-03-18*
