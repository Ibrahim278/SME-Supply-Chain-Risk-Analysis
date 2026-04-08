---
phase: 11-protocols-providers
plan: 01
subsystem: infra
tags: [protocol, typing, interfaces, runtime_checkable, dependency-injection]

# Dependency graph
requires:
  - phase: 10-packaging-settings
    provides: SrmfSettings, zero side-effect imports, store/base.py accessor classes
provides:
  - 7 @runtime_checkable Protocol classes in srmf/interfaces.py
  - NullEventSink default implementation of EventSink
  - Protocol contracts for ConfigProvider, PromptProvider, ReferenceDataProvider, AssessmentStore, LlmProvider, BrightDataClient, EventSink
affects: [11-02, 11-03, 11-04, 12-snapshots, 13-migration, 14-service, 15-events]

# Tech tracking
tech-stack:
  added: []
  patterns: [typing.Protocol for dependency injection interfaces, @runtime_checkable for isinstance checks]

key-files:
  created:
    - srmf/interfaces.py
    - tests/test_interfaces.py
  modified: []

key-decisions:
  - "All 7 Protocols in single interfaces.py file per D-01"
  - "LlmProvider methods are synchronous (matching existing create_llm pattern)"
  - "All Protocols have @runtime_checkable per D-19"
  - "NullEventSink in same file as EventSink per D-05"
  - "from __future__ import annotations used to avoid import cycles"

patterns-established:
  - "Protocol-based DI: all external dependencies accessed through typed Protocol interfaces"
  - "Null Object pattern: NullEventSink as silent default for EventSink"
  - "_protocol_method_names() helper for testing Protocol contracts in tests"

requirements-completed: [PROV-01]

# Metrics
duration: 3min
completed: 2026-03-25
---

# Phase 11 Plan 01: Protocol Interfaces Summary

**7 @runtime_checkable Protocol interfaces and NullEventSink default in srmf/interfaces.py with 12 contract tests**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-25T03:25:31Z
- **Completed:** 2026-03-25T03:28:06Z
- **Tasks:** 2
- **Files created:** 2

## Accomplishments
- Defined all 7 Protocol classes covering every external dependency: config, prompts, reference data, assessment store, LLM, BrightData, events
- NullEventSink default discards events silently, satisfies isinstance(EventSink) check
- 12 tests verify importability, @runtime_checkable, method counts, NullEventSink conformance, and zero side effects

## Task Commits

Each task was committed atomically:

1. **Task 1: Create srmf/interfaces.py with 7 Protocol classes and NullEventSink** - `83d4e38` (feat)
2. **Task 2: Create tests/test_interfaces.py covering PROV-01 contract** - `3640725` (test)

## Files Created/Modified
- `srmf/interfaces.py` - 7 @runtime_checkable Protocol classes + NullEventSink + __all__ export list
- `tests/test_interfaces.py` - 12 tests covering all Protocol contracts

## Decisions Made
- All 7 Protocols in a single interfaces.py file (per D-01) -- simpler imports for consumers
- LlmProvider.get_llm/get_summarize_llm/get_embeddings are synchronous, matching the existing ChatOpenAI construction pattern in llm.py
- Used `from __future__ import annotations` to prevent forward-reference import cycles between interfaces.py and store/base.py

## Deviations from Plan

None -- plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None -- no external service configuration required.

## Next Phase Readiness
- All 7 Protocol interfaces are ready for Plan 02 (file-based provider implementations) and Plan 03 (wrapper providers)
- Return types from store/base.py are imported and used in Protocol signatures
- NullEventSink ready for Plan 04 CLI wiring

---
*Phase: 11-protocols-providers*
*Completed: 2026-03-25*
