---
phase: 14-service-api-error-taxonomy
plan: 01
subsystem: api
tags: [error-handling, dataclasses, service-api, frozen-types]

# Dependency graph
requires:
  - phase: 10-packaging-settings
    provides: "SrmfError base + ConfigurationError hierarchy"
  - phase: 06-scoring-narrative
    provides: "ScoringOutcome Pydantic model carried as AssessmentResult field"
provides:
  - "ExternalServiceError with service/status_code/retriable metadata"
  - "AssessmentExecutionError for pipeline logic failures"
  - "AssessmentRequest, AssessmentResult, AssessmentOptions, RunMetadata frozen dataclasses"
affects: [14-02, 14-03, 15-event-sink]

# Tech tracking
tech-stack:
  added: []
  patterns: ["frozen stdlib dataclasses for API contracts", "structured error metadata for retry decisions"]

key-files:
  created: [srmf/service.py, tests/test_errors.py, tests/test_service.py]
  modified: [srmf/errors.py]

key-decisions:
  - "ExternalServiceError defaults retriable=True (most external failures are transient)"
  - "API dataclasses use stdlib dataclasses (not Pydantic) per v2.0 stdlib-only principle"
  - "ScoringOutcome referenced by import, not re-defined -- single source of truth in models.py"

patterns-established:
  - "Frozen dataclasses for all service API request/response types"
  - "Error taxonomy with structured metadata for platform consumption"

requirements-completed: [SRVC-02, OBSV-02]

# Metrics
duration: 3min
completed: 2026-03-25
---

# Phase 14 Plan 01: Error Taxonomy + API Dataclasses Summary

**Error taxonomy with ExternalServiceError/AssessmentExecutionError plus 4 frozen API dataclasses (AssessmentRequest, AssessmentResult, AssessmentOptions, RunMetadata) forming the SrmfService contract**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-25T18:32:32Z
- **Completed:** 2026-03-25T18:35:47Z
- **Tasks:** 1 (TDD: RED + GREEN)
- **Files modified:** 4

## Accomplishments
- Extended error hierarchy with ExternalServiceError (carries service, status_code, retriable metadata for platform retry decisions) and AssessmentExecutionError (wraps pipeline failures with __cause__)
- Created 4 frozen stdlib dataclasses in srmf/service.py: AssessmentRequest, AssessmentResult, AssessmentOptions, RunMetadata
- AssessmentResult includes audit trail fields (config_snapshot_id, reference_data_versions, schema_version) and degradation reporting (warnings list)
- 25 tests covering error hierarchy, metadata attributes, frozen enforcement, default values, and mutable default independence

## Task Commits

Each task was committed atomically:

1. **Task 1 (RED): Failing tests** - `9591274` (test)
2. **Task 1 (GREEN): Error taxonomy + API dataclasses** - `3b6e446` (feat)

_TDD task: test commit followed by implementation commit._

## Files Created/Modified
- `srmf/errors.py` - Extended with ExternalServiceError (service/status_code/retriable) and AssessmentExecutionError
- `srmf/service.py` - New: 4 frozen API dataclasses (AssessmentRequest, AssessmentResult, AssessmentOptions, RunMetadata)
- `tests/test_errors.py` - New: 10 tests for error hierarchy and metadata
- `tests/test_service.py` - New: 15 tests for dataclass shapes, frozen enforcement, defaults, audit trail

## Decisions Made
- ExternalServiceError defaults retriable=True because most external failures (timeouts, 500s) are transient
- API dataclasses use stdlib @dataclass(frozen=True) per v2.0 stdlib-only principle, consistent with RunContext/RuntimeServices/ToolDeps patterns
- ScoringOutcome imported from srmf.models (not re-defined) -- single source of truth for the Pydantic model
- AssessmentResult.report_json typed as plain dict (not Dict[str, Any]) for consistency with integration plan contract

## Deviations from Plan

None - plan executed exactly as written.

## Known Stubs

None - all types are complete data contracts with no placeholder values.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- srmf/service.py ready for Plan 02 to add SrmfService class alongside the dataclasses
- Error taxonomy ready for Plan 02 runner.py integration and Plan 03 CLI adapter error handling
- 742 tests pass with zero regressions

---
*Phase: 14-service-api-error-taxonomy*
*Completed: 2026-03-25*
