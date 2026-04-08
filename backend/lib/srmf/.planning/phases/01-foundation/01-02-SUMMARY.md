---
phase: 01-foundation
plan: 02
subsystem: infra
tags: [httpx, tenacity, langchain-openai, openrouter, prompts, retry]

# Dependency graph
requires:
  - phase: 01-01
    provides: "pytest.ini with asyncio_mode=auto, conftest.py, agents/__init__.py"
provides:
  - HTTP client singleton with retry on 429/502/503/504 (srmf.http)
  - fetch() async request helper with tenacity exponential backoff
  - LLM factory singleton via ChatOpenAI/OpenRouter (srmf.llm)
  - Agent prompt templates for research, scoring, narrative (srmf/conf/prompts.json)
  - Prompt loader with safe variable substitution (srmf.agents.prompts)
affects: [02-tools, 03-scoring, 05-agents, 06-narrative, 07-agents]

# Tech tracking
tech-stack:
  added: [tenacity, respx]
  patterns: [singleton-with-reset, tenacity-retry-if-result, format-map-defaultdict]

key-files:
  created:
    - srmf/http.py
    - srmf/llm.py
    - srmf/conf/prompts.json
    - srmf/agents/prompts.py
    - tests/test_http.py
    - tests/test_llm.py
    - tests/test_prompts.py
  modified: []

key-decisions:
  - "wait_exponential(multiplier=1, min=1, max=10) for production retry; tests patch to wait_none() for speed"
  - "Transport-level limits: httpx.Limits on AsyncHTTPTransport, not on AsyncClient (per RESEARCH.md pitfall #1)"
  - "format_map(defaultdict(str, vars)) for prompt substitution: handles missing vars without KeyError, avoids string.Template brace/dollar mangling"

patterns-established:
  - "Singleton with reset: module-level _instance + get_*() + reset_*() for test teardown"
  - "tenacity retry_if_result: inspect response status code without raising exceptions"
  - "respx side_effect: sequential mock responses for retry testing"

requirements-completed: [INFR-02, INFR-03, INFR-05]

# Metrics
duration: 5min
completed: 2026-03-15
---

# Phase 1 Plan 2: Infrastructure Services Summary

**HTTP client singleton with tenacity retry on transient errors, LLM factory via ChatOpenAI/OpenRouter, and agent prompt templates with safe variable substitution -- all backed by 23 passing TDD tests**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-15T00:11:49Z
- **Completed:** 2026-03-15T00:16:43Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments
- HTTP client singleton (get_http_client) with transport-level connection retries and tenacity status-code retries on 429/502/503/504
- LLM factory singleton (create_llm/get_llm) backed by OpenRouter via ChatOpenAI with config values
- Agent prompt templates (prompts.json) with research, scoring, and narrative system prompts including locked judgemental heuristics
- Prompt loader (load_prompt) with format_map/defaultdict for safe variable substitution
- 23 new tests (8 HTTP + 6 LLM + 9 prompts), full suite at 47 tests passing

## Task Commits

Each task was committed atomically (TDD: RED then GREEN):

1. **Task 1 RED: HTTP client tests** - `e2c9554` (test)
2. **Task 1 GREEN: HTTP client implementation** - `eabc923` (feat)
3. **Task 2 RED: LLM and prompt tests** - `48419c9` (test)
4. **Task 2 GREEN: LLM factory, prompts.json, prompt loader** - `6c578de` (feat)

## Files Created/Modified
- `srmf/http.py` - HTTP client singleton (get_http_client, fetch, reset_http_client)
- `srmf/llm.py` - LLM factory singleton (create_llm, get_llm, reset_llm)
- `srmf/conf/prompts.json` - Agent system prompts for research, scoring, narrative
- `srmf/agents/prompts.py` - Prompt loader with variable substitution (load_prompt, reset_prompts_cache)
- `tests/test_http.py` - 8 tests for HTTP client and retry behavior
- `tests/test_llm.py` - 6 tests for LLM factory
- `tests/test_prompts.py` - 9 tests for prompts.json structure and load_prompt

## Decisions Made
- Used wait_exponential(multiplier=1, min=1, max=10) for production retry backoff; tests patch to wait_none() via fixture for speed
- Limits placed on AsyncHTTPTransport (not AsyncClient) per documented pitfall -- client-level limits ignored with custom transport
- format_map with defaultdict(str) chosen over string.Template to avoid brace/dollar mangling in prompt text
- Prompt content taken from old plan (docs/plan/phase-2-config-files.md Task 10) which was already verified

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- HTTP client singleton ready for all tool implementations (ToolDeps.http_client can use get_http_client())
- LLM factory ready for agent construction in Phase 7
- Prompt templates ready for agent prompt loading
- Phase 1 fully complete: all 5 INFR requirements delivered (01-04 via plan 01, 02-03-05 via plan 02)
- Full test suite at 47 tests passing, ready for Phase 2 tool implementations

## Self-Check: PASSED

- All 7 files verified present on disk
- All 4 commit hashes verified in git log

---
*Phase: 01-foundation*
*Completed: 2026-03-15*
