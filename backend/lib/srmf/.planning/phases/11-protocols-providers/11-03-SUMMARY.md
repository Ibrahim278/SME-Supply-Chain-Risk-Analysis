---
phase: 11-protocols-providers
plan: 03
subsystem: infra
tags: [provider, wrapper, llm-cache, brightdata, null-object, runtime-services, dependency-injection]

# Dependency graph
requires:
  - phase: 11-protocols-providers
    plan: 01
    provides: 7 Protocol interfaces in srmf/interfaces.py
  - phase: 10-packaging-settings
    provides: SrmfSettings, LlmSettings, BrightDataSettings frozen dataclasses
provides:
  - DefaultLlmProvider with config-keyed caching (D-04)
  - DefaultBrightDataClient with instance-scoped MCP state
  - NullBrightDataClient null object for disabled BrightData
  - RuntimeServices frozen dataclass (D-18) with 9 fields
  - build_default_services factory function (D-11)
affects: [11-04, 12-snapshots, 13-migration, 14-service]

# Tech tracking
tech-stack:
  added: []
  patterns: [config-keyed LLM cache tuple, null object pattern for disabled services, sys.modules patching for cross-plan test isolation]

key-files:
  created:
    - srmf/providers/llm.py
    - srmf/providers/brightdata.py
    - tests/test_providers_wrappers.py
  modified:
    - srmf/providers/__init__.py

key-decisions:
  - "LLM cache key is (model, api_key, base_url) tuple -- fixes D-04 Codex finding"
  - "DefaultLlmProvider is a plain class, not @dataclass -- no auto-generated __init__ confusion"
  - "DefaultBrightDataClient extracts _check_enabled and _check_circuit_breaker helpers to DRY the 4 public methods"
  - "build_default_services uses deferred imports for Plan 02 providers -- enables independent merging"
  - "Tests use sys.modules patching to mock Plan 02 providers that may not exist yet"

patterns-established:
  - "Config-keyed caching: full (model, api_key, base_url) tuple prevents cross-tenant cache collisions"
  - "Null object for disabled services: NullBrightDataClient raises BrightDataError instead of Optional checks"
  - "Deferred imports in factory: build_default_services imports Plan 02 providers inside function body"

requirements-completed: [PROV-03]

# Metrics
duration: 7min
completed: 2026-03-25
---

# Phase 11 Plan 03: Wrapper Providers & RuntimeServices Summary

**DefaultLlmProvider with config-keyed caching, DefaultBrightDataClient with instance-scoped state, NullBrightDataClient null object, RuntimeServices frozen dataclass, and build_default_services factory**

## Performance

- **Duration:** 7 min
- **Started:** 2026-03-25T03:30:56Z
- **Completed:** 2026-03-25T03:37:55Z
- **Tasks:** 3
- **Files created:** 3 (srmf/providers/llm.py, srmf/providers/brightdata.py, tests/test_providers_wrappers.py)
- **Files modified:** 1 (srmf/providers/__init__.py)

## Accomplishments

- DefaultLlmProvider wraps create_llm/create_embeddings from srmf.llm with cache keyed by full config tuple (model, api_key, base_url), fixing the Codex review finding (D-04) where caching by model name alone could cause cross-config collisions
- DefaultBrightDataClient moves all 5 module-level globals (_mcp_client, _tool_map, _init_lock, _connect_failures, _bd_settings) from brightdata_mcp.py into instance attributes, preserving circuit breaker, captcha detection, and double-checked locking patterns
- NullBrightDataClient implements null object pattern (D-05) -- raises BrightDataError on all 4 methods
- RuntimeServices frozen dataclass (D-18) with 9 fields: 7 providers + httpx.AsyncClient + SrmfSettings
- build_default_services factory (D-11) constructs complete RuntimeServices from SrmfSettings, auto-selecting DefaultBrightDataClient vs NullBrightDataClient based on settings.brightdata.enabled
- 19 tests covering isinstance checks, caching behavior, null object raises, frozen enforcement, and factory construction

## Task Commits

Each task was committed atomically:

1. **Task 1: DefaultLlmProvider, DefaultBrightDataClient, NullBrightDataClient** - `9fdec05` (feat)
2. **Task 2: RuntimeServices dataclass and build_default_services factory** - `cec3104` (feat)
3. **Task 3: Tests for wrapper providers and RuntimeServices** - `4092908` (test)

## Files Created/Modified

- `srmf/providers/llm.py` - DefaultLlmProvider with config-keyed cache dict[tuple[str,str,str], ChatOpenAI]
- `srmf/providers/brightdata.py` - DefaultBrightDataClient (instance-scoped MCP state) + NullBrightDataClient (raises on all calls)
- `srmf/providers/__init__.py` - RuntimeServices frozen dataclass, build_default_services factory, re-exports
- `tests/test_providers_wrappers.py` - 19 tests: isinstance, caching, null object, frozen, factory

## Decisions Made

- LLM cache key is (model, api_key, base_url) tuple, not just model name -- two providers with different API keys for the same model get separate ChatOpenAI instances
- DefaultLlmProvider is a plain class rather than @dataclass to avoid confusion from auto-generated __init__ being overridden by explicit __init__
- DefaultBrightDataClient extracts _check_enabled() and _check_circuit_breaker() helpers rather than duplicating the guard logic in all 4 public methods
- build_default_services uses deferred imports (inside function body) for Plan 02 file-based providers, enabling independent merge ordering
- Tests mock Plan 02 providers via sys.modules patching rather than requiring Plan 02 to be merged first

## Deviations from Plan

None -- plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None -- no external service configuration required.

## Known Stubs

None -- all implementations are complete and functional.

## Next Phase Readiness

- All wrapper providers ready for Plan 04 (agent DI bypass fixes and CLI wiring)
- RuntimeServices provides the DI container that build_graph() will receive
- build_default_services provides the CLI bootstrap path

## Self-Check: PASSED

All 4 files found. All 3 commits verified.

---
*Phase: 11-protocols-providers*
*Completed: 2026-03-25*
