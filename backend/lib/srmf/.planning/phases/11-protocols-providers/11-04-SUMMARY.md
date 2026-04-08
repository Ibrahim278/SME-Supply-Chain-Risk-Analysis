---
phase: 11-protocols-providers
plan: 04
subsystem: di
tags: [singleton-elimination, runtime-services, llm-provider, brightdata-client, dependency-injection]

# Dependency graph
requires:
  - phase: 11-protocols-providers
    provides: "Protocol interfaces (Plan 01), file-based providers (Plan 02), RuntimeServices + build_default_services (Plan 03)"
provides:
  - "Zero module-level singletons in llm.py, http.py, brightdata_mcp.py"
  - "All 7 agents use ctx.llm_provider.get_llm() for fallback model"
  - "CLI bootstraps via build_default_services -> RuntimeServices -> build_graph"
  - "Singleton elimination smoke tests"
affects: [future-phases, platform-integration]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Provider-based DI: services.llm_provider.get_llm() replaces singleton get_llm()"
    - "BrightData bridge: set_client() wires DefaultBrightDataClient for module-level tool compat"
    - "AgentContext.llm_provider: injected LlmProvider for agent fallback model creation"

key-files:
  created:
    - tests/test_singleton_elimination.py
  modified:
    - srmf/llm.py
    - srmf/http.py
    - srmf/tools/brightdata_mcp.py
    - srmf/agents/runner.py
    - srmf/agents/identity_agent.py
    - srmf/agents/adverse_media_agent.py
    - srmf/agents/disclosure_agent.py
    - srmf/agents/gap_filler_agent.py
    - srmf/agents/scoring_agent.py
    - srmf/agents/narrative_agent.py
    - srmf/agents/research_agent.py
    - srmf/agents/graph.py
    - srmf/cli.py
    - srmf/tools/registry.py
    - tests/test_llm.py
    - tests/test_http.py
    - tests/test_brightdata_mcp.py
    - tests/test_cli.py
    - tests/test_e2e_graph.py
    - tests/test_pipeline_live.py
    - tests/test_web_intelligence_integration.py

key-decisions:
  - "BrightData bridge via set_client/reset_client instead of removing module-level wrapper functions"
  - "AgentContext.llm_provider typed as Any to avoid import cycle with interfaces.py"
  - "build_graph services parameter is optional for backward compat with test code"

patterns-established:
  - "Provider injection: agents receive llm_provider via run_* parameter and AgentContext"
  - "CLI bootstrap: build_default_services(settings) -> RuntimeServices -> services.llm_provider.get_llm()"
  - "BrightData backward compat: set_client() bridges module-level functions to provider instance"

requirements-completed: [PROV-04]

# Metrics
duration: 15min
completed: 2026-03-25
---

# Phase 11 Plan 04: Integration - Singleton Elimination Summary

**Eliminated all module-level singletons from llm.py, http.py, brightdata_mcp.py and wired 7 agents + CLI to use RuntimeServices provider pattern**

## Performance

- **Duration:** 15 min
- **Started:** 2026-03-25T03:43:30Z
- **Completed:** 2026-03-25T03:58:07Z
- **Tasks:** 3
- **Files modified:** 21

## Accomplishments
- Removed all module-level mutable state from llm.py (3 singletons), http.py (1 singleton), and brightdata_mcp.py (5 globals)
- Fixed all 7 agent _build_fallback functions to use ctx.llm_provider.get_llm() instead of importing get_llm from srmf.llm
- Rewired CLI to bootstrap via build_default_services -> RuntimeServices, replacing all direct singleton calls
- Created set_client/reset_client bridge in brightdata_mcp.py for backward-compatible tool module access
- Added 7 singleton elimination smoke tests that verify PROV-04 criteria
- All 667 tests pass with zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1: Strip singletons from llm.py, http.py, brightdata_mcp.py and add llm_provider to AgentContext** - `a58272a` (feat)
2. **Task 2: Fix 7 agent DI bypasses, rewire graph.py and cli.py to RuntimeServices** - `8085cb1` (feat)
3. **Task 3: Create singleton elimination smoke tests** - `3ce7511` (test)

## Files Created/Modified
- `srmf/llm.py` - Stripped to pure helpers only: create_llm, create_embeddings, _reasoning_kwargs, cosine_similarity_top_k
- `srmf/http.py` - Stripped to create_http_client() factory and fetch() utility
- `srmf/tools/brightdata_mcp.py` - Replaced 5 module globals with set_client/reset_client bridge pattern
- `srmf/agents/runner.py` - Added llm_provider field to AgentContext dataclass
- `srmf/agents/identity_agent.py` - DI bypass fixed, llm_provider injected
- `srmf/agents/adverse_media_agent.py` - DI bypass fixed, llm_provider injected
- `srmf/agents/disclosure_agent.py` - DI bypass fixed, llm_provider injected
- `srmf/agents/gap_filler_agent.py` - DI bypass fixed, llm_provider injected
- `srmf/agents/scoring_agent.py` - DI bypass fixed, llm_provider injected
- `srmf/agents/narrative_agent.py` - DI bypass fixed, llm_provider injected
- `srmf/agents/research_agent.py` - DI bypass fixed, llm_provider injected
- `srmf/agents/graph.py` - Accepts services parameter, extracts and passes llm_provider to all nodes
- `srmf/cli.py` - Uses build_default_services, bridges brightdata client, no singleton imports
- `srmf/tools/registry.py` - Removed brightdata_mcp.configure() call (now handled by CLI set_client)
- `tests/test_singleton_elimination.py` - 7 grep-based smoke tests for PROV-04 criteria
- `tests/test_llm.py` - Removed singleton tests, updated to pure helper tests
- `tests/test_http.py` - Replaced get_http_client tests with create_http_client tests
- `tests/test_brightdata_mcp.py` - Rewrote to test client delegation pattern
- `tests/test_cli.py` - Updated mocks for build_default_services pattern
- `tests/test_e2e_graph.py` - Added llm_provider parameter to mock agent signatures
- `tests/test_pipeline_live.py` - Uses DefaultLlmProvider instead of get_llm singleton
- `tests/test_web_intelligence_integration.py` - Uses DefaultLlmProvider

## Decisions Made
- **BrightData bridge pattern**: Kept module-level wrapper functions (brightdata_scrape, brightdata_search, etc.) as thin delegates to a set_client()-injected instance. This preserves backward compat for tool modules (scrape.py, opencorporates.py, etc.) without migrating them in this phase.
- **AgentContext.llm_provider typed as Any**: Avoids import cycle between runner.py and interfaces.py. Type enforcement is via convention and tests, not static analysis at the runner level.
- **build_graph services parameter is optional**: Defaults to None for backward compatibility with existing test code that calls build_graph without services.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Updated registry.py to remove configure() call**
- **Found during:** Task 1 (brightdata_mcp.py rewrite)
- **Issue:** registry.py called brightdata_mcp.configure() which was removed
- **Fix:** Removed the configure() call; CLI now handles brightdata wiring via set_client()
- **Files modified:** srmf/tools/registry.py
- **Verification:** Full test suite passes
- **Committed in:** a58272a (Task 1 commit)

**2. [Rule 3 - Blocking] Updated test_e2e_graph.py mock signatures**
- **Found during:** Task 2 (agent signature changes)
- **Issue:** Mock agent functions in test_e2e_graph.py didn't accept new llm_provider parameter
- **Fix:** Added llm_provider=None to all mock function signatures
- **Files modified:** tests/test_e2e_graph.py
- **Verification:** test_e2e_graph.py passes all 6 tests
- **Committed in:** 8085cb1 (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (2 blocking)
**Impact on plan:** Both fixes necessary to maintain test compatibility. No scope creep.

## Issues Encountered
None -- plan executed cleanly after merging build-final branch to get Plans 01-03 artifacts.

## Known Stubs
None -- all code is fully wired with no placeholder values.

## User Setup Required
None -- no external service configuration required.

## Next Phase Readiness
- PROV-04 complete: zero module-level singletons, CLI bootstraps through provider pattern
- Phase 11 (protocols-providers) can be marked complete after this plan
- System ready for platform integration consumers who construct RuntimeServices directly

## Self-Check: PASSED

- FOUND: tests/test_singleton_elimination.py
- FOUND: .planning/phases/11-protocols-providers/11-04-SUMMARY.md
- FOUND: commit a58272a (Task 1)
- FOUND: commit 8085cb1 (Task 2)
- FOUND: commit 3ce7511 (Task 3)
- Test suite: 667 passed, 0 failed

---
*Phase: 11-protocols-providers*
*Completed: 2026-03-25*
