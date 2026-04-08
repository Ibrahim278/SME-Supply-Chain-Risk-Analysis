# Phase 14: Service API & Error Taxonomy - Context

**Gathered:** 2026-03-25
**Status:** Ready for planning

<domain>
## Phase Boundary

A platform can call `SrmfService.run_assessment(request, event_sink)` as the single public entry point and receive a typed AssessmentResult, with all errors classified into an explicit taxonomy. CLI becomes a thin adapter: parse args -> construct default providers -> call SrmfService -> render output. The service is constructed per-run (not long-lived). Phase 15 evolves the event stream from raw graph chunks to typed EventSink events.

</domain>

<decisions>
## Implementation Decisions

### SrmfService constructor contract
- **D-01:** Individual provider parameters (per integration plan), NOT RuntimeServices as a param. The service declares its actual dependencies explicitly:
  ```
  SrmfService(settings, assessment_store, config_provider, prompt_provider,
              reference_data_provider, llm_provider, http_client,
              brightdata_client=None)
  ```
  RuntimeServices stays as a CLI convenience for constructing these. Platform constructs SrmfService directly with their own providers.
- **D-02:** Service is constructed per-run, not long-lived. Platform creates `PostgresAssessmentStore(pool, run_id)` then constructs `SrmfService(assessment_store=that_store, ...)` per assessment. Lightweight coordinator — no expensive init.
- **D-03:** `run_assessment(request, event_sink=None) -> AssessmentResult`. Single public method. event_sink defaults to NullEventSink internally when None.

### Error taxonomy scope
- **D-04:** Error classification at service boundary + runner.py. Service wraps graph.astream in try/except mapping to the taxonomy. AgentRunner's broad catches in runner.py converted to use ExternalServiceError/AssessmentExecutionError. Tool-level `except Exception` catches left as-is — they already return structured ToolResult(ok=False) and agents handle tool failures gracefully.
- **D-05:** ExternalServiceError carries structured metadata for platform retry decisions:
  ```
  ExternalServiceError(message, service=None, status_code=None, retriable=True)
  ```
  Fields are optional (status_code=None for DNS timeout, retriable=True by default). Platform ARQ retry logic reads these programmatically.
- **D-06:** AssessmentExecutionError for fatal pipeline logic errors (graph routing failures, missing required state, agent crashes that aren't external service issues).
- **D-07:** No bare exceptions escape SrmfService.run_assessment(). All exceptions are SrmfError subclasses or wrapped into AssessmentExecutionError with the original as __cause__.

### CLI extraction boundary
- **D-08:** Preflight checks stay in CLI. Platform has its own health checks. Service fails with ExternalServiceError if services are down — that's sufficient.
- **D-09:** Phase 14: service exposes the raw graph stream for CLI progress rendering. `run_assessment()` internally uses `graph.astream(stream_mode=["updates", "custom"])` and yields chunks. Phase 15 evolves this to typed EventSink events (Option B), replacing stream leakage with clean event callbacks.
- **D-10:** BrightData module bridge (`set_brightdata_client`) handled inside the service. Caller never touches module-level state. Service sets/resets the bridge in run_assessment().
- **D-11:** What moves to SrmfService: snapshot creation, RunContext assembly, per-run FileAssessmentStore construction (CLI path), ToolDeps + build_toolsets, llm_factory construction, build_graph + graph.astream invocation, reading results from store, assembling AssessmentResult.
- **D-12:** What stays in CLI: Click command parsing, SrmfSettings.from_env(), build_default_services(), Rich progress display + Live rendering, file I/O (report writing), console output, preflight checks, asyncio.run().

### HTTP client lifecycle
- **D-13:** Caller owns lifecycle, service never closes http_client. CLI wraps in `async with httpx.AsyncClient(...) as client:` and closes after service returns. Platform manages its own pooled client across multiple jobs. Standard DI pattern — creator is responsible for cleanup.

### AssessmentResult shape
- **D-14:** Frozen dataclasses (stdlib-only) for AssessmentRequest, AssessmentResult, AssessmentOptions, RunMetadata. Consistent with v2.0 stdlib-only principle and existing RunContext/RuntimeServices/ToolDeps patterns. Existing Pydantic ScoringOutcome stays as-is — AssessmentResult carries it as a field.
- **D-15:** Findings inclusion is opt-in via `AssessmentOptions(include_findings=True)`. Default: result has `findings_count` but not the full list. Findings can be hundreds of records — platform fetches from AssessmentStore when needed.
- **D-16:** `schema_version: str = "1"` on AssessmentResult. Bumped on breaking changes to the result contract. Cheap to add, signals versioned contract to platform consumers.
- **D-17:** AssessmentRequest fields per integration plan: supplier_name, country_code, run_id (caller-provided), sector (optional), options (optional AssessmentOptions).
- **D-18:** AssessmentResult includes config_snapshot_id and reference_data_versions for audit trail, plus warnings list for non-fatal degradations (e.g., BrightData unavailable, fallback model used).

### Claude's Discretion
- Exact RunMetadata fields (duration_seconds, token_usage, tool_call_counts, nodes_executed, failed_sources per integration plan — or subset)
- Plan sequencing and task breakdown
- How run_assessment yields stream chunks to CLI (async generator vs callback vs direct astream passthrough)
- Whether SrmfService gets a convenience classmethod like `from_services(services)` or CLI just unpacks RuntimeServices manually
- Internal error wrapping strategy in runner.py (which specific exception types map to ExternalServiceError vs AssessmentExecutionError)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Integration architecture
- `docs/INTEGRATION_PLAN.md` — Full integration architecture. §Public API Surface has SrmfService constructor, AssessmentRequest/AssessmentResult shapes, AssessmentOptions. §Error Taxonomy has the 3-class hierarchy and failure semantics table. §Cancellation Semantics has CancelledError propagation rules (basic v1 support). §Files to Change lists srmf/service.py as new file.
- `docs/INTEGRATION_PLAN.md` §Files to Change — `srmf/service.py` (new), `srmf/cli.py` (thin adapter rewrite), `srmf/errors.py` (add 2 error classes)

### Error handling (current state)
- `srmf/errors.py` — Current: SrmfError + ConfigurationError. Phase 14 adds ExternalServiceError, AssessmentExecutionError.
- `srmf/agents/runner.py` — AgentRunner with broad exception catches for retry/fallback. Must convert to error taxonomy.

### CLI and graph wiring (extraction sources)
- `srmf/cli.py` — Current 725-line file with _run_assessment() containing all orchestration logic. Must be gutted to thin adapter.
- `srmf/agents/graph.py` — build_graph() with 7 partial() node bindings. Called from CLI, will be called from SrmfService.
- `srmf/providers/__init__.py` — RuntimeServices dataclass + build_default_services() factory. CLI convenience, not passed to SrmfService.

### DI and snapshots
- `srmf/snapshots.py` — RunContext, generate_run_id(), AssessmentConfigSnapshot, PromptSnapshot, ReferenceDataSnapshot
- `srmf/tools/deps.py` — ToolDeps frozen dataclass (run_context, assessment_store, etc.)
- `srmf/tools/registry.py` — build_toolsets(deps, settings) factory
- `srmf/providers/store.py` — FileAssessmentStore (per-run, run_id isolation)

### Domain models
- `srmf/models.py` — ScoringOutcome (Pydantic), PipelineInput, RiskFramework, EntityProfile. ScoringOutcome carried as field on AssessmentResult.
- `srmf/interfaces.py` — All 7 Protocol definitions including EventSink, AssessmentStore

### Prior phase context
- `.planning/phases/12-snapshots-data-architecture/12-CONTEXT.md` — D-02 (AssessmentStore per-run resource), D-05 (run_id format), D-12 (snapshot creation in SrmfService)
- `.planning/phases/13-tool-agent-migration/13-CONTEXT.md` — D-01 (ToolDeps shape), D-13 (CLI inline snapshot creation as temporary measure)
- `.planning/phases/11-protocols-providers/11-CONTEXT.md` — D-17 (no HttpClient Protocol), D-18 (RuntimeServices)
- `.planning/phases/10-packaging-settings/10-CONTEXT.md` — D-11 (error hierarchy foundation)

### Requirements
- `.planning/REQUIREMENTS.md` §Service API — SRVC-01, SRVC-02, SRVC-03
- `.planning/REQUIREMENTS.md` §Observability — OBSV-02 (error taxonomy)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/providers/__init__.py:RuntimeServices` — frozen DI container. CLI unpacks it to construct SrmfService with individual params.
- `srmf/providers/__init__.py:build_default_services()` — constructs all default providers from SrmfSettings. CLI-only bootstrap.
- `srmf/errors.py` — SrmfError + ConfigurationError exist. Add ExternalServiceError, AssessmentExecutionError.
- `srmf/cli.py:_run_assessment()` — lines 228-662 contain all orchestration logic to extract into SrmfService.
- `srmf/snapshots.py:generate_run_id()` — already exists, generates {timestamp}-{short_uuid} format.
- `srmf/models.py:ScoringOutcome` — Pydantic model, carried as field on frozen AssessmentResult.
- `srmf/agents/graph.py:build_graph()` — already parameterized with toolsets, llm_factory, services, run_context, assessment_store.
- `srmf/tools/brightdata_mcp.py:set_client()` — module bridge function, called by service internally per D-10.

### Established Patterns
- `@dataclass(frozen=True)` for all immutable DI containers and result types
- Per-run resource construction (AssessmentStore, ReferenceDataProvider with resolved snapshot)
- Provider injection via constructor params (not container)
- build_toolsets(deps) + build_graph(...) chain for pipeline setup
- graph.astream(state, stream_mode=["updates", "custom"]) for progress events

### Integration Points
- `srmf/service.py` — NEW file. Public API: SrmfService class + AssessmentRequest/AssessmentResult/AssessmentOptions/RunMetadata dataclasses.
- `srmf/cli.py` — Gutted to thin adapter. Constructs SrmfSettings, build_default_services(), unpacks into SrmfService constructor, calls run_assessment, renders Rich progress from stream, writes files.
- `srmf/errors.py` — Add ExternalServiceError(message, service, status_code, retriable) and AssessmentExecutionError.
- `srmf/agents/runner.py` — Convert broad exception catches to error taxonomy types.

</code_context>

<specifics>
## Specific Ideas

- The integration plan's SrmfService constructor signature is the authoritative reference for parameter list and types.
- Service is per-run (not long-lived) — platform creates fresh SrmfService per assessment job. This resolves the AssessmentStore per-run binding naturally.
- Phase 14 exposes raw graph stream for CLI progress. Phase 15 replaces with typed EventSink events. This is an intentional two-phase evolution, not tech debt.
- Codex review note (ROADMAP.md Phase 14 Notes): "LLM/HTTP singletons cache by model name or are global singletons — they ignore settings identity." Already fixed in Phase 11 D-04 (DefaultLlmProvider caches by full client config). Confirm this is no longer an issue.
- ~20+ broad `except Exception` catches in tools are NOT converted — they return ToolResult(ok=False) which agents handle. Only service boundary and runner.py catches are reclassified.

</specifics>

<deferred>
## Deferred Ideas

- Typed EventSink events replacing raw graph stream — Phase 15 (OBSV-01)
- CancelledError propagation + RunCancelled event — Phase 15 (OBSV-03)
- CliEventSink with Rich rendering driven by typed events — Phase 15
- Cooperative cancellation token — deferred per REQUIREMENTS.md

</deferred>

---

*Phase: 14-service-api-error-taxonomy*
*Context gathered: 2026-03-25*
