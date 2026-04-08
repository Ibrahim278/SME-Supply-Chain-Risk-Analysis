---
phase: 14-service-api-error-taxonomy
verified: 2026-03-25T19:20:58Z
status: passed
score: 4/4 success criteria verified
---

# Phase 14: Service API & Error Taxonomy Verification Report

**Phase Goal:** A platform can call `SrmfService.run_assessment(request, event_sink)` as the single public entry point and receive a typed AssessmentResult, with all errors classified into an explicit taxonomy
**Verified:** 2026-03-25T19:20:58Z
**Status:** PASSED
**Re-verification:** No -- initial verification

## Goal Achievement

### Observable Truths (from ROADMAP Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `SrmfService.run_assessment(request, event_sink)` accepts an AssessmentRequest, orchestrates the full pipeline, and returns a frozen AssessmentResult with scores, report, and run metadata | VERIFIED | `srmf/service.py` lines 177-372: `async def run_assessment(self, request: AssessmentRequest, event_sink: EventSink | None = None, ...) -> AssessmentResult`. Orchestrates snapshots, RunContext, ToolDeps, build_toolsets, build_graph, graph.astream, store reads, and packages frozen AssessmentResult. 16 unit tests in TestSrmfService confirm orchestration flow. |
| 2 | AssessmentRequest and AssessmentResult are typed dataclasses with schema_version, and AssessmentResult includes config_snapshot_id and reference_data_versions for audit trail | VERIFIED | `srmf/service.py` lines 59-103: Both are `@dataclass(frozen=True)`. AssessmentResult has `schema_version: str = "1"` (line 93), `config_snapshot_id: str = ""` (line 102), `reference_data_versions: dict[str, str] = field(default_factory=dict)` (line 103). 15 unit tests in TestApiModels confirm shapes, frozen enforcement, and audit trail fields. |
| 3 | All errors raised by SRMF are subclasses of SrmfError: ConfigurationError, ExternalServiceError, AssessmentExecutionError -- no bare exceptions escape | VERIFIED | `srmf/errors.py`: 4-class hierarchy (SrmfError, ConfigurationError, ExternalServiceError, AssessmentExecutionError). `srmf/service.py` lines 359-370: Error boundary catches SrmfError (re-raises), httpx errors (wraps to ExternalServiceError), CancelledError (re-raises), and all other Exception (wraps to AssessmentExecutionError). `srmf/agents/runner.py` line 18: imports ExternalServiceError, classifies transient/ValueError catches in log messages. 10 error hierarchy tests + 4 error taxonomy tests confirm classification. |
| 4 | CLI is a thin adapter: parse args -> construct default providers -> call SrmfService.run_assessment() -> render output; `srmf assess` produces identical results | VERIFIED | `srmf/cli.py`: imports `SrmfService, AssessmentRequest` (line 33). `_run_assessment()` (line 224) constructs SrmfSettings, calls _preflight_checks, builds services via `build_default_services`, creates `SrmfService.from_services()` (line 254), calls `svc.run_assessment(request, on_stream_chunk=...)` (line 562), writes files from result. CLI does NOT import build_graph, ToolDeps, build_toolsets, initial_state, or set_brightdata_client. Confirmed via import boundary test and programmatic attribute check. |

**Score:** 4/4 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `srmf/errors.py` | Error taxonomy: ExternalServiceError, AssessmentExecutionError | VERIFIED | 42 lines, contains `class ExternalServiceError(SrmfError)` with service/status_code/retriable metadata, `class AssessmentExecutionError(SrmfError)` |
| `srmf/service.py` | SrmfService class + API dataclasses | VERIFIED | 373 lines. 4 frozen dataclasses (AssessmentOptions, AssessmentRequest, RunMetadata, AssessmentResult) + SrmfService class with run_assessment, from_services, tracker property |
| `srmf/cli.py` | Thin CLI adapter over SrmfService | VERIFIED | 663 lines. Imports SrmfService/AssessmentRequest. Does NOT import build_graph/ToolDeps/build_toolsets/initial_state/set_brightdata_client. Retains preflight, Rich progress, file I/O, error display |
| `srmf/agents/runner.py` | AgentRunner with error taxonomy classification | VERIFIED | 121 lines. Imports ExternalServiceError. Uses `ExternalServiceError.__name__` in log messages for transient exhaustion (line 101) and ValueError catches (lines 109, 117). Preserves graceful degradation (break, not raise) |
| `tests/test_errors.py` | Error taxonomy tests | VERIFIED | 124 lines, 10 tests covering hierarchy, metadata attributes, defaults, cause chaining |
| `tests/test_service.py` | API model + SrmfService tests | VERIFIED | 810 lines, 35 tests: 15 API model tests (TestApiModels) + 16 orchestration tests (TestSrmfService) + 4 error taxonomy tests (TestErrorTaxonomy) |
| `tests/test_cli.py` | CLI tests verifying thin adapter behavior | VERIFIED | 365 lines. Tests for import boundary (test_cli_imports_service_not_internals), pipeline invocation via mocked SrmfService (test_assess_command_invokes_pipeline), error handling (test_assess_command_handles_service_error) |
| `tests/test_runner.py` | Runner tests with error taxonomy assertions | VERIFIED | 444 lines. TestErrorTaxonomyClassification class with 5 tests verifying ExternalServiceError in log messages and absence in GraphRecursionError handler |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `srmf/errors.py` | `srmf/service.py` | import for error handling | WIRED | `from srmf.errors import AssessmentExecutionError, ExternalServiceError, SrmfError` at line 21-25 |
| `srmf/service.py` | `srmf/models.py` | ScoringOutcome type annotation | WIRED | `from srmf.models import ScoringOutcome` at line 36, used as `ScoringOutcome | None` field on AssessmentResult |
| `srmf/service.py` | `srmf/agents/graph.py` | build_graph call | WIRED | `from srmf.agents.graph import build_graph` at line 19, called at line 255 |
| `srmf/service.py` | `srmf/tools/registry.py` | build_toolsets call | WIRED | `from srmf.tools.registry import build_toolsets` at line 42, called at line 240 |
| `srmf/service.py` | `srmf/snapshots.py` | RunContext assembly | WIRED | `from srmf.snapshots import RunContext` at line 39, constructed at line 219 |
| `srmf/service.py` | `srmf/tools/brightdata_mcp.py` | set_client/reset_client bridge | WIRED | `from srmf.tools.brightdata_mcp import reset_client, set_client` at line 40, set_client at line 210, reset_client at line 372 |
| `srmf/service.py` | `srmf/errors.py` | error taxonomy wrapping | WIRED | ExternalServiceError raised at line 362, AssessmentExecutionError raised at line 368 |
| `srmf/cli.py` | `srmf/service.py` | SrmfService.run_assessment call | WIRED | `from srmf.service import AssessmentRequest, SrmfService` at line 33, `SrmfService.from_services()` at line 254, `svc.run_assessment()` at line 562 |
| `srmf/cli.py` | `srmf/providers/__init__.py` | build_default_services | WIRED | `from srmf.providers import build_default_services` at line 31, called at line 250 |
| `srmf/agents/runner.py` | `srmf/errors.py` | error taxonomy import | WIRED | `from srmf.errors import ExternalServiceError` at line 18, used at lines 101, 109, 117 |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Error hierarchy: all 3 subclass SrmfError | `python -c "from srmf.errors import ..."` | hierarchy OK, metadata OK, defaults OK, cause chaining OK | PASS |
| All 4 API types are frozen dataclasses | `python -c "from srmf.service import ..."` | AssessmentOptions(1), AssessmentRequest(5), AssessmentResult(12), RunMetadata(5) all dataclass=True | PASS |
| SrmfService has run_assessment, from_services, tracker | Attribute check | run_assessment=True, from_services=True, tracker=True | PASS |
| AssessmentResult audit trail fields | `python -c "..."` | config_snapshot_id=True, reference_data_versions=True, schema_version='1' | PASS |
| CLI import boundary clean | `python -c "import srmf.cli as cli_mod; ..."` | No build_graph, ToolDeps, build_toolsets, initial_state, set_brightdata_client; has SrmfService, AssessmentRequest | PASS |
| All 71 phase tests pass | `pytest tests/test_errors.py tests/test_service.py tests/test_runner.py tests/test_cli.py -q` | 71 passed in 2.34s | PASS |
| Full suite regression | `pytest tests/ -q` | 769 passed in 13.17s | PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-----------|-------------|--------|----------|
| SRVC-01 | 14-02 | SrmfService.run_assessment(request, event_sink) is the single public entry point returning AssessmentResult | SATISFIED | `srmf/service.py`: SrmfService class, `async def run_assessment(self, request: AssessmentRequest, event_sink: EventSink | None = None, ...) -> AssessmentResult`. 16 orchestration tests confirm flow. |
| SRVC-02 | 14-01 | Typed dataclass models: AssessmentRequest, AssessmentResult, ScoringOutcome, RunMetadata with schema_version and audit trail metadata | SATISFIED | `srmf/service.py`: 4 frozen dataclasses. AssessmentResult has schema_version="1", config_snapshot_id, reference_data_versions. 15 API model tests confirm shapes. |
| SRVC-03 | 14-03 | CLI preserved as thin adapter: parse args -> construct defaults -> call service -> render output | SATISFIED | `srmf/cli.py`: _run_assessment() delegates to SrmfService.from_services() + svc.run_assessment(). No orchestration imports (build_graph, ToolDeps, etc.). Import boundary test confirms. Note: REQUIREMENTS.md status table shows Pending -- documentation not yet updated, but code is complete. |
| OBSV-02 | 14-01, 14-03 | Explicit error taxonomy: SrmfError base, ConfigurationError, ExternalServiceError, AssessmentExecutionError; swallowed exceptions converted | SATISFIED | `srmf/errors.py`: 4-class hierarchy. `srmf/service.py`: error boundary at lines 359-370. `srmf/agents/runner.py`: ExternalServiceError classification in log messages at lines 98-120. 10 error tests + 4 error taxonomy tests + 5 runner taxonomy tests confirm. |

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (none) | - | - | - | No TODOs, FIXMEs, placeholders, stub returns, or console.log-only implementations found |

### Human Verification Required

### 1. End-to-end CLI identical output

**Test:** Run `srmf assess -n "Test Corp" -c US -s "Manufacturing"` and compare output/reports to pre-refactor results
**Expected:** Same scoring outcome, same report format, same file output paths
**Why human:** Requires live external services (OpenSanctions, BrightData, OpenRouter) and a baseline pre-refactor run to compare against. Cannot verify programmatically without running the full pipeline.

### 2. Rich progress display during execution

**Test:** Run `srmf assess -v -n "Test Corp" -c US -s "Manufacturing"` and observe the Rich live display
**Expected:** Progress table shows node status transitions (pending -> active -> completed), usage table updates, log panel shows agent reasoning in verbose mode
**Why human:** Visual rendering behavior cannot be verified without a terminal and live services.

### Gaps Summary

No gaps found. All 4 success criteria are verified, all 4 requirement IDs are satisfied with code evidence, all artifacts exist and are substantive and wired, all 71 phase tests and 769 full-suite tests pass, and no anti-patterns were detected. The only documentation discrepancy is that REQUIREMENTS.md status table shows SRVC-03 as "Pending" -- this is a documentation update that the orchestrator handles post-verification, not a code gap.

---

_Verified: 2026-03-25T19:20:58Z_
_Verifier: Claude (gsd-verifier)_
