# Phase 14: Service API & Error Taxonomy - Research

**Researched:** 2026-03-25
**Domain:** Python service extraction, error taxonomy, CLI refactoring
**Confidence:** HIGH

## Summary

Phase 14 extracts orchestration logic from `srmf/cli.py` (lines 228-662) into a new `srmf/service.py` containing `SrmfService.run_assessment()`, creates typed request/response dataclasses, adds two error classes to the existing hierarchy, converts `runner.py` exception catches to the taxonomy, and reduces CLI to a thin adapter. This is primarily a code reorganization phase with well-understood boundaries -- the integration plan, CONTEXT.md decisions, and existing codebase patterns provide clear blueprints.

The main complexity lies in three areas: (1) correctly streaming graph chunks back to CLI while keeping the service boundary clean, (2) ensuring the error taxonomy wraps all exception paths at the service boundary without swallowing `CancelledError`, and (3) maintaining exact behavioral parity with the current CLI pipeline. The existing `_run_assessment()` function in `cli.py` is a 434-line monolith that mixes orchestration (snapshot creation, DI wiring, graph execution, result reading) with presentation (Rich progress, file I/O). The extraction is surgical: orchestration moves to service, presentation stays in CLI.

**Primary recommendation:** Create `srmf/service.py` with frozen stdlib dataclasses for all API types, extract the orchestration core from `cli.py:_run_assessment()`, wrap `graph.astream()` in try/except mapping to the error taxonomy, and rewrite CLI to construct SrmfService from RuntimeServices and delegate to `run_assessment()`.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Individual provider parameters in SrmfService constructor (not RuntimeServices as a param). Constructor signature: `SrmfService(settings, assessment_store, config_provider, prompt_provider, reference_data_provider, llm_provider, http_client, brightdata_client=None)`
- **D-02:** Service is constructed per-run, not long-lived. Lightweight coordinator with no expensive init.
- **D-03:** `run_assessment(request, event_sink=None) -> AssessmentResult`. Single public method. event_sink defaults to NullEventSink internally when None.
- **D-04:** Error classification at service boundary + runner.py. Service wraps graph.astream in try/except mapping to the taxonomy. AgentRunner's broad catches converted to use ExternalServiceError/AssessmentExecutionError. Tool-level `except Exception` catches left as-is -- they return structured ToolResult(ok=False).
- **D-05:** ExternalServiceError carries structured metadata: `ExternalServiceError(message, service=None, status_code=None, retriable=True)`. Fields optional, retriable=True by default.
- **D-06:** AssessmentExecutionError for fatal pipeline logic errors (graph routing failures, missing required state, agent crashes not from external services).
- **D-07:** No bare exceptions escape SrmfService.run_assessment(). All exceptions are SrmfError subclasses or wrapped into AssessmentExecutionError with original as __cause__.
- **D-08:** Preflight checks stay in CLI. Service fails with ExternalServiceError if services are down.
- **D-09:** Phase 14 exposes raw graph stream for CLI progress rendering. Phase 15 evolves to typed EventSink events.
- **D-10:** BrightData module bridge (set_brightdata_client) handled inside the service. Caller never touches module-level state. Service sets/resets the bridge in run_assessment().
- **D-11:** What moves to SrmfService: snapshot creation, RunContext assembly, per-run FileAssessmentStore construction (CLI path), ToolDeps + build_toolsets, llm_factory construction, build_graph + graph.astream invocation, reading results from store, assembling AssessmentResult.
- **D-12:** What stays in CLI: Click command parsing, SrmfSettings.from_env(), build_default_services(), Rich progress display + Live rendering, file I/O (report writing), console output, preflight checks, asyncio.run().
- **D-13:** Caller owns HTTP client lifecycle. Service never closes http_client. Standard DI pattern.
- **D-14:** Frozen dataclasses (stdlib-only) for AssessmentRequest, AssessmentResult, AssessmentOptions, RunMetadata. Consistent with v2.0 stdlib-only principle.
- **D-15:** Findings inclusion opt-in via AssessmentOptions(include_findings=True). Default: result has findings_count but not full list.
- **D-16:** schema_version: str = "1" on AssessmentResult. Bumped on breaking changes.
- **D-17:** AssessmentRequest fields: supplier_name, country_code, run_id (caller-provided), sector (optional), options (optional AssessmentOptions).
- **D-18:** AssessmentResult includes config_snapshot_id and reference_data_versions for audit trail, plus warnings list for non-fatal degradations.

### Claude's Discretion
- Exact RunMetadata fields (duration_seconds, token_usage, tool_call_counts, nodes_executed, failed_sources per integration plan -- or subset)
- Plan sequencing and task breakdown
- How run_assessment yields stream chunks to CLI (async generator vs callback vs direct astream passthrough)
- Whether SrmfService gets a convenience classmethod like `from_services(services)` or CLI just unpacks RuntimeServices manually
- Internal error wrapping strategy in runner.py (which specific exception types map to ExternalServiceError vs AssessmentExecutionError)

### Deferred Ideas (OUT OF SCOPE)
- Typed EventSink events replacing raw graph stream -- Phase 15 (OBSV-01)
- CancelledError propagation + RunCancelled event -- Phase 15 (OBSV-03)
- CliEventSink with Rich rendering driven by typed events -- Phase 15
- Cooperative cancellation token -- deferred per REQUIREMENTS.md
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SRVC-01 | SrmfService.run_assessment(request, event_sink) is the single public entry point returning AssessmentResult | D-01 through D-03 define constructor and method signature; cli.py:228-662 contains orchestration logic to extract; graph.py:build_graph already parameterized |
| SRVC-02 | Typed dataclass models: AssessmentRequest, AssessmentResult, ScoringOutcome, RunMetadata with schema_version and audit trail metadata | D-14 through D-18 define exact shapes; existing ScoringOutcome (Pydantic) carried as field; RunContext.config_snapshot provides snapshot_id; ReferenceDataSnapshot provides version strings |
| SRVC-03 | CLI preserved as thin adapter: parse args -> construct defaults -> call service -> render output; srmf assess produces identical results | D-08, D-11, D-12 define extraction boundary; cli.py functions validate_country, slugify, report_paths, _preflight_checks, _print_completion_summary, _print_error_block stay in CLI |
| OBSV-02 | Explicit error taxonomy: SrmfError base, ConfigurationError, ExternalServiceError, AssessmentExecutionError; swallowed exceptions converted | D-04 through D-07 define taxonomy scope; errors.py already has SrmfError + ConfigurationError; runner.py has 3 exception catch blocks to convert; ~20+ tool-level catches left as-is |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| stdlib dataclasses | 3.12+ | AssessmentRequest, AssessmentResult, AssessmentOptions, RunMetadata | v2.0 stdlib-only principle (D-14), consistent with RunContext, RuntimeServices, ToolDeps |
| langgraph | existing | graph.astream() for pipeline execution | Already used; build_graph() already parameterized for service use |
| httpx | existing | AsyncClient for HTTP calls | Already injected; service receives but never owns lifecycle (D-13) |
| pydantic | existing | ScoringOutcome model (carried as field on AssessmentResult) | Existing model; not replaced -- AssessmentResult wraps it |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| asyncio | stdlib | CancelledError propagation, gather | Basic support in Phase 14; full cancel semantics deferred to Phase 15 |
| time | stdlib | duration_seconds measurement | RunMetadata timing |
| logging | stdlib | Service-level logging | Warning/error logging within service |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| stdlib dataclasses | Pydantic models | Pydantic would add validation but violates v2.0 stdlib-only principle for new types |
| async generator streaming | callback-based streaming | Async generator is more Pythonic and composable; callback adds coupling |

No new package installations required. All dependencies already exist in the project.

## Architecture Patterns

### Recommended Project Structure
```
srmf/
    service.py          # NEW: SrmfService + API dataclasses
    errors.py           # MODIFIED: +ExternalServiceError, +AssessmentExecutionError
    cli.py              # MODIFIED: thin adapter over SrmfService
    agents/
        runner.py       # MODIFIED: exception catches use error taxonomy
    interfaces.py       # UNCHANGED
    snapshots.py        # UNCHANGED
    providers/
        __init__.py     # UNCHANGED: RuntimeServices stays as CLI convenience
```

### Pattern 1: Service as Orchestration Coordinator
**What:** SrmfService is a lightweight coordinator that assembles per-run resources (snapshots, RunContext, ToolDeps, toolsets), builds the graph, streams execution, reads results from store, and packages them into AssessmentResult.
**When to use:** Always -- it is the single public entry point.
**Key insight:** The service is per-run (D-02). Platform creates fresh SrmfService per assessment job. This means no caching concerns, no multi-run state management, no singleton issues.
**Example:**
```python
# srmf/service.py
from dataclasses import dataclass, field
from srmf.errors import SrmfError, AssessmentExecutionError, ExternalServiceError

@dataclass(frozen=True)
class AssessmentRequest:
    supplier_name: str
    country_code: str
    run_id: str
    sector: str = ""
    options: AssessmentOptions | None = None

@dataclass(frozen=True)
class AssessmentResult:
    run_id: str
    schema_version: str = "1"
    report_markdown: str = ""
    report_json: dict = field(default_factory=dict)
    scoring_outcome: ScoringOutcome | None = None
    entity_profile: dict = field(default_factory=dict)
    findings_count: int = 0
    findings: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    run_metadata: RunMetadata | None = None
    config_snapshot_id: str = ""
    reference_data_versions: dict[str, str] = field(default_factory=dict)

class SrmfService:
    def __init__(
        self,
        settings: SrmfSettings,
        assessment_store: AssessmentStore,
        config_provider: ConfigProvider,
        prompt_provider: PromptProvider,
        reference_data_provider: ReferenceDataProvider,
        llm_provider: LlmProvider,
        http_client: httpx.AsyncClient,
        brightdata_client: BrightDataClient | None = None,
    ) -> None:
        self._settings = settings
        self._assessment_store = assessment_store
        # ... store all providers

    async def run_assessment(
        self,
        request: AssessmentRequest,
        event_sink: EventSink | None = None,
    ) -> AssessmentResult:
        # 1. Create snapshots
        # 2. Build RunContext
        # 3. Set BrightData bridge (D-10)
        # 4. Build ToolDeps, toolsets, llm_factory, graph
        # 5. Stream graph execution
        # 6. Read results from store
        # 7. Package AssessmentResult
        # 8. Reset BrightData bridge
        ...
```

### Pattern 2: Async Generator for Stream Passthrough (Discretion)
**What:** `run_assessment()` is a regular async method that returns `AssessmentResult`. For CLI progress rendering, use an async generator helper method that yields raw graph stream chunks.
**When to use:** CLI needs real-time progress while the pipeline runs.
**Recommended approach:** Use an `async for` wrapper pattern. The service method `run_assessment()` returns the final result. Internally, it can use a private `_execute_graph()` async generator method that both yields stream chunks AND accumulates final state. CLI calls `run_assessment_stream()` (or similar) that returns an async generator of stream chunks and the final result.

**Concrete recommendation:** Make `run_assessment()` accept an optional callback for stream chunks, rather than making it an async generator. This keeps the API clean for platform callers who just want the result.

```python
async def run_assessment(
    self,
    request: AssessmentRequest,
    event_sink: EventSink | None = None,
    on_stream_chunk: Callable[[tuple[str, Any]], None] | None = None,
) -> AssessmentResult:
    ...
    async for chunk in graph.astream(state, stream_mode=["updates", "custom"]):
        if on_stream_chunk is not None:
            on_stream_chunk(chunk)
    ...
```

**Alternative (async generator):**
```python
async def run_assessment_stream(
    self,
    request: AssessmentRequest,
    event_sink: EventSink | None = None,
) -> AsyncGenerator[tuple[str, Any], None]:
    """Yield stream chunks, then yield final AssessmentResult as last item."""
    ...
```

The callback approach is simpler and keeps `run_assessment()` as a single-return async method. The async generator approach is more Pythonic but requires the caller to consume all chunks to get the result. **Recommend callback approach** for Phase 14 simplicity, with the understanding that Phase 15 replaces this with typed EventSink events.

### Pattern 3: Error Taxonomy at Service Boundary
**What:** A single try/except block at the top of `run_assessment()` catches all exceptions and maps them to the taxonomy.
**When to use:** Always in service boundary methods.
**Example:**
```python
async def run_assessment(self, request, event_sink=None):
    try:
        # ... all orchestration logic ...
        return result
    except SrmfError:
        raise  # Already classified
    except (httpx.TimeoutException, httpx.ConnectError) as exc:
        raise ExternalServiceError(
            str(exc), service="http", retriable=True
        ) from exc
    except asyncio.CancelledError:
        raise  # Never swallow -- Phase 15 adds RunCancelled event
    except Exception as exc:
        raise AssessmentExecutionError(
            f"Pipeline execution failed: {exc}"
        ) from exc
```

### Pattern 4: CLI as Thin Adapter
**What:** CLI function creates providers, constructs SrmfService, calls run_assessment(), and renders results.
**When to use:** The sole CLI flow.
**Example:**
```python
async def _run_assessment(supplier_name, country, sector, output, verbose, debug):
    settings = SrmfSettings.from_env()
    errors = await _preflight_checks(settings)
    if errors: ...

    services = build_default_services(settings)
    set_brightdata_client(services.brightdata_client)  # removed -- D-10, service handles
    run_id = generate_run_id()
    assessment_store = FileAssessmentStore(settings.paths.data_dir, run_id)

    svc = SrmfService(
        settings=settings,
        assessment_store=assessment_store,
        config_provider=services.config_provider,
        prompt_provider=services.prompt_provider,
        reference_data_provider=services.reference_data_provider,
        llm_provider=services.llm_provider,
        http_client=services.http_client,
        brightdata_client=services.brightdata_client,
    )

    request = AssessmentRequest(
        supplier_name=supplier_name,
        country_code=country,
        run_id=run_id,
        sector=sector,
    )

    # Stream for progress display
    async with httpx.AsyncClient(...) as client:  # or use services.http_client
        result = await svc.run_assessment(
            request,
            on_stream_chunk=lambda chunk: _handle_stream(chunk, ...),
        )

    # Write reports, print summary
    ...
```

### Anti-Patterns to Avoid
- **Service holding Rich/Click references:** Service must have zero presentation concerns. All console output stays in CLI.
- **Service closing injected resources:** Service MUST NOT call `http_client.aclose()` or similar. Caller owns lifecycle (D-13).
- **Passing RuntimeServices to service constructor:** D-01 explicitly requires individual params. RuntimeServices is a CLI convenience only.
- **Swallowing CancelledError:** Even though Phase 15 adds full cancel semantics, Phase 14 MUST let CancelledError propagate (never caught by the service boundary except block).
- **Converting tool-level exceptions:** D-04 explicitly states tool-level `except Exception` catches are left as-is. Only service boundary and runner.py catches are reclassified.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Run ID generation | Custom ID generator | `srmf.snapshots.generate_run_id()` | Already exists, produces `{timestamp}-{8hex}` format |
| Snapshot creation | Manual hash/freeze logic | `config_provider.create_snapshot()`, `prompt_provider.create_snapshot()`, `reference_data_provider.resolve_snapshot()` | Phase 12 already built these |
| Graph construction | New graph builder | `srmf.agents.graph.build_graph()` | Already fully parameterized with all DI params |
| Tool DI | New dependency container | `ToolDeps` + `build_toolsets()` | Phase 13 finalized this |
| LLM factory | Custom factory | Closure over `settings.agents.*_llm_model` + `llm_provider.get_llm()` | Same pattern as current cli.py:285-294 |
| HTTP client | Custom client creation | `srmf.http.create_http_client(settings.http)` | Already exists in http.py |
| Error base class | New exception hierarchy | Extend existing `srmf.errors.SrmfError` + `ConfigurationError` | Phase 10 established this |
| Initial state | Custom state builder | `srmf.agents.state.initial_state()` | Already exists with all required fields |

**Key insight:** Nearly every building block for SrmfService already exists. The service is primarily a wiring/sequencing layer that calls existing functions in the right order.

## Common Pitfalls

### Pitfall 1: Split-Store Bug
**What goes wrong:** Tools write to one AssessmentStore instance while agent wrappers read from a different one.
**Why it happens:** If service creates a new store but passes a different one to build_graph vs build_toolsets.
**How to avoid:** Create a single AssessmentStore instance, pass it to both ToolDeps and build_graph's assessment_store parameter. Phase 13 already fixed this exact bug in the CLI path.
**Warning signs:** Tests pass but results are empty -- scoring_outcome() returns None despite pipeline completing.

### Pitfall 2: BrightData Module Bridge Leak
**What goes wrong:** Service sets the module-level BrightData client via `set_client()` but crashes before resetting it, leaving stale state for subsequent runs in the same process.
**Why it happens:** No try/finally around the set/reset calls.
**How to avoid:** Use try/finally in `run_assessment()`: `set_client(self._brightdata_client)` before graph execution, `reset_client()` in the finally block. Alternatively, use a context manager pattern.
**Warning signs:** Second assessment in same process picks up wrong BrightData client.

### Pitfall 3: Frozen Dataclass with Mutable Default
**What goes wrong:** `@dataclass(frozen=True)` with `dict` or `list` default values raises TypeError or shares state across instances.
**Why it happens:** Forgetting `field(default_factory=dict)` for mutable defaults on frozen dataclasses.
**How to avoid:** Always use `field(default_factory=...)` for dict, list, or other mutable defaults. The integration plan examples already show this pattern.
**Warning signs:** `TypeError: unhashable type: 'dict'` or mutations affecting other instances.

### Pitfall 4: CancelledError Swallowed by Broad Except
**What goes wrong:** `except Exception` catches `asyncio.CancelledError` in Python 3.9+... wait, in Python 3.9+ `CancelledError` inherits from `BaseException`, not `Exception`. So `except Exception` does NOT catch it. But the service boundary must explicitly NOT catch `BaseException` broadly.
**Why it happens:** Writing `except BaseException` instead of `except Exception` at service boundary.
**How to avoid:** Service boundary catch is `except Exception`, with explicit `except SrmfError: raise` before it. `CancelledError` propagates naturally because it's a `BaseException`. Verify with: `issubclass(asyncio.CancelledError, BaseException)` = True, `issubclass(asyncio.CancelledError, Exception)` = False.
**Warning signs:** CancelledError silently disappears, pipeline hangs on cancellation.

### Pitfall 5: CLI Parity Regression
**What goes wrong:** After extraction, `srmf assess` produces different results or crashes on edge cases the old monolith handled.
**Why it happens:** Missing a step in the extraction (e.g., forgetting `reset_failed_domains()`, forgetting to set usage_tracker in state metadata, forgetting execution trace persistence).
**How to avoid:** Diff the old `_run_assessment()` against the new CLI adapter + SrmfService.run_assessment() line by line. Every operation in the old function must exist in exactly one of the two new locations.
**Warning signs:** Missing log file, missing execution trace, empty scoring outcome.

### Pitfall 6: ExternalServiceError Metadata Confusion
**What goes wrong:** Catching httpx errors and losing the original context (which service failed, what status code).
**Why it happens:** httpx exceptions don't always carry response status codes. DNS failures have no status_code. Timeouts have no response.
**How to avoid:** ExternalServiceError fields are optional (D-05): `service=None, status_code=None, retriable=True`. Set what's available, leave the rest as defaults. In runner.py, the `_TRANSIENT_ERRORS` catch should create `ExternalServiceError(str(exc), service="llm", retriable=True)`.
**Warning signs:** Platform retry logic can't distinguish retryable from non-retryable failures.

### Pitfall 7: Stream Chunk Ordering
**What goes wrong:** CLI progress display breaks because stream chunks arrive in unexpected order after service extraction.
**Why it happens:** The service wraps graph.astream() but the chunk format or ordering changes.
**How to avoid:** Stream chunks are passed through verbatim -- service does not transform them. CLI receives the exact same `(mode, data)` tuples as before. Phase 15 replaces this with typed events.
**Warning signs:** Progress panel shows wrong node states, "gap_filler" never appears dynamically.

## Code Examples

### Error Taxonomy Extension (errors.py)
```python
# srmf/errors.py
class SrmfError(Exception):
    """Base exception for all SRMF errors."""

class ConfigurationError(SrmfError):
    """Raised for missing or invalid configuration."""

class ExternalServiceError(SrmfError):
    """External API/service failure (BrightData, OpenSanctions, LLM provider).

    Carries structured metadata for platform retry decisions.
    """
    def __init__(
        self,
        message: str,
        *,
        service: str | None = None,
        status_code: int | None = None,
        retriable: bool = True,
    ) -> None:
        super().__init__(message)
        self.service = service
        self.status_code = status_code
        self.retriable = retriable

class AssessmentExecutionError(SrmfError):
    """Fatal error during pipeline graph execution."""
```

### Runner.py Error Conversion
```python
# In AgentRunner.run(), the transient error catch becomes:
except _TRANSIENT_ERRORS as exc:
    if retries < spec.max_transient_retries:
        retries += 1
        logger.warning(...)
        await asyncio.sleep(2)
    else:
        logger.warning(...)
        # Instead of silently breaking, raise for service boundary to handle
        # Actually per D-04: runner catches are converted to taxonomy.
        # But runner already gracefully degrades (uses partial results).
        # The conversion means: log + break remains, but if the agent
        # produced NO results, service can detect and raise.
        break
```

**Important nuance for runner.py:** The runner already handles errors gracefully by falling back to partial results. D-04 says "convert broad catches to use ExternalServiceError/AssessmentExecutionError." This means the runner should raise typed errors when the degradation is severe (no partial results available), but continue the "use partial results" pattern for recoverable degradation. The service boundary is the last line of defense.

**Recommended runner.py approach:**
- `_TRANSIENT_ERRORS` exhausted after max retries: raise `ExternalServiceError` instead of silent break (the service boundary catch can then decide to continue with partial results or propagate)
- `ValueError` with no fallback: raise `ExternalServiceError(message, service="llm", retriable=False)` instead of silent break
- `GraphRecursionError`: keep as break (partial results are valid)

Actually, re-reading D-04 more carefully: "AgentRunner's broad catches in runner.py converted to use ExternalServiceError/AssessmentExecutionError." But the runner's purpose is graceful degradation -- it logs and breaks, allowing the pipeline to continue with partial results. If we make it raise, the graph node fails, and LangGraph terminates the pipeline.

The correct interpretation is: the runner should log warnings as before AND accumulate warnings for the service to include in `result.warnings`. The service boundary catches are the fatal path. Runner catches remain non-fatal but use the taxonomy types for logging/warning classification, not for raising.

### AssessmentRequest/Result Shape
```python
@dataclass(frozen=True)
class AssessmentOptions:
    include_findings: bool = False

@dataclass(frozen=True)
class AssessmentRequest:
    supplier_name: str
    country_code: str
    run_id: str
    sector: str = ""
    options: AssessmentOptions | None = None

@dataclass(frozen=True)
class RunMetadata:
    duration_seconds: float
    token_usage: dict[str, int] = field(default_factory=dict)
    tool_call_counts: dict[str, int] = field(default_factory=dict)
    nodes_executed: list[str] = field(default_factory=list)
    failed_sources: list[str] = field(default_factory=list)

@dataclass(frozen=True)
class AssessmentResult:
    run_id: str
    schema_version: str = "1"
    report_markdown: str = ""
    report_json: dict = field(default_factory=dict)
    scoring_outcome: ScoringOutcome | None = None  # existing Pydantic model
    entity_profile: dict = field(default_factory=dict)
    findings_count: int = 0
    findings: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    run_metadata: RunMetadata | None = None
    config_snapshot_id: str = ""
    reference_data_versions: dict[str, str] = field(default_factory=dict)
```

### CLI Extraction -- What Stays
```python
# These functions STAY in cli.py (D-12):
validate_country()      # Click callback
slugify()               # Filesystem naming
report_paths()          # Collision-safe file naming
_preflight_checks()     # CLI-only health check
_build_log_panel()      # Rich UI
build_progress_table()  # Rich UI
build_usage_table()     # Rich UI
_make_renderable()      # Rich UI
_print_completion_summary()  # Rich UI
_print_error_block()    # Rich UI
_LiveRenderable         # Rich UI class
```

### CLI Extraction -- What Moves to Service
```python
# These operations MOVE to SrmfService.run_assessment() (D-11):
# From cli.py lines 256-312:
config_snapshot = await services.config_provider.create_snapshot()
prompt_snapshot = await services.prompt_provider.create_snapshot()
ref_snapshot = await services.reference_data_provider.resolve_snapshot()
run_context = RunContext(run_id=..., config_snapshot=..., prompt_snapshot=..., reference_snapshot=...)
deps = ToolDeps(run_context=..., assessment_store=..., ...)
toolsets = build_toolsets(deps, settings=settings)
llm_factory = lambda agent_name: ...
graph = build_graph(toolsets=..., llm_factory=..., ...)
state = initial_state(name=..., country=..., sector=..., ...)
tracker = UsageTracker()
state["metadata"]["usage_tracker"] = tracker
# graph.astream execution loop
# Post-pipeline: read results from store
report_data = await assessment_store.report()
outcome = await assessment_store.scoring_outcome()
# Package into AssessmentResult
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Monolithic CLI with orchestration | Service extraction with CLI adapter | Phase 14 (current) | Enables platform integration |
| Bare exceptions from pipeline | Typed error taxonomy | Phase 14 (current) | Platform can make retry decisions |
| Global singletons (LLM, HTTP) | Provider injection | Phase 11 | Service receives providers as params |
| Flat file storage | Per-run FileAssessmentStore | Phase 12 | run_id isolation enables concurrent runs |

**No longer an issue (per CONTEXT.md specifics):**
- Codex review note about "LLM/HTTP singletons ignoring settings identity" was fixed in Phase 11 D-04 (DefaultLlmProvider caches by full client config). Verified by examining `srmf/providers/llm.py` -- the LlmProvider is injected per-run, not a global singleton.

## Open Questions

1. **Runner.py error conversion semantics**
   - What we know: D-04 says "AgentRunner's broad catches converted to use ExternalServiceError/AssessmentExecutionError"
   - What's unclear: Whether runner should raise (breaking partial-results pattern) or just classify for logging/warnings
   - Recommendation: Runner continues break-and-use-partial-results pattern but logs with taxonomy type names. Service boundary catches fatal cases. Accumulated warnings go into `result.warnings`. This preserves the existing graceful degradation behavior that is core to the pipeline's resilience.

2. **Stream chunk delivery mechanism**
   - What we know: CLI needs real-time stream chunks for progress rendering (D-09). Phase 15 replaces with typed events.
   - What's unclear: Whether to use callback, async generator, or direct astream passthrough
   - Recommendation: **Async generator approach.** `run_assessment()` as the main entry point returns `AssessmentResult` directly for platform callers. A second method `run_assessment_stream()` returns an `AsyncGenerator` that yields `(mode, data)` tuples and makes the final `AssessmentResult` available as a property on the service after iteration completes. This is clean, Pythonic, and trivially replaced by Phase 15's EventSink. **Alternative: callback approach** -- simpler but less composable.

3. **from_services convenience classmethod**
   - What we know: CLI currently uses RuntimeServices for DI wiring
   - What's unclear: Whether SrmfService should have `from_services(services)` classmethod
   - Recommendation: Yes, add it. It's a 5-line convenience that avoids repeating the unpacking in every test and in CLI. Platform callers use the constructor directly. CLI uses `SrmfService.from_services(services, assessment_store=store)`.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest with asyncio_mode=auto |
| Config file | `pytest.ini` |
| Quick run command | `.venv/bin/python -m pytest tests/test_service.py tests/test_errors.py tests/test_cli.py -q` |
| Full suite command | `.venv/bin/python -m pytest tests/ -q` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SRVC-01 | SrmfService.run_assessment accepts request, returns AssessmentResult | unit | `.venv/bin/python -m pytest tests/test_service.py::TestSrmfService::test_run_assessment_returns_result -x` | Wave 0 |
| SRVC-01 | run_assessment with event_sink=None uses NullEventSink | unit | `.venv/bin/python -m pytest tests/test_service.py::TestSrmfService::test_null_event_sink_default -x` | Wave 0 |
| SRVC-02 | AssessmentRequest/Result are frozen dataclasses with schema_version | unit | `.venv/bin/python -m pytest tests/test_service.py::TestApiModels -x` | Wave 0 |
| SRVC-02 | AssessmentResult includes config_snapshot_id and reference_data_versions | unit | `.venv/bin/python -m pytest tests/test_service.py::TestApiModels::test_audit_trail_fields -x` | Wave 0 |
| SRVC-03 | CLI produces identical output to pre-refactor | integration | `.venv/bin/python -m pytest tests/test_cli.py -x` | Existing (modify) |
| OBSV-02 | ExternalServiceError carries service, status_code, retriable | unit | `.venv/bin/python -m pytest tests/test_errors.py::TestExternalServiceError -x` | Wave 0 |
| OBSV-02 | No bare exceptions escape run_assessment | unit | `.venv/bin/python -m pytest tests/test_service.py::TestErrorTaxonomy -x` | Wave 0 |
| OBSV-02 | Runner.py uses taxonomy error types | unit | `.venv/bin/python -m pytest tests/test_runner.py -x` | Existing (modify) |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/test_service.py tests/test_errors.py tests/test_cli.py tests/test_runner.py -q`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_service.py` -- covers SRVC-01, SRVC-02, OBSV-02 (service boundary error handling)
- [ ] `tests/test_errors.py` -- covers OBSV-02 (ExternalServiceError, AssessmentExecutionError)
- [ ] Update `tests/test_runner.py` -- covers OBSV-02 (runner exception mapping)
- [ ] Update `tests/test_cli.py` -- covers SRVC-03 (CLI imports from service, parity)

*(Existing test infrastructure (pytest, conftest.py, asyncio_mode=auto) covers all framework needs)*

## Sources

### Primary (HIGH confidence)
- `srmf/cli.py` -- full source of orchestration logic to extract (lines 228-662)
- `srmf/errors.py` -- existing SrmfError + ConfigurationError hierarchy
- `srmf/agents/runner.py` -- AgentRunner with 3 exception catch blocks
- `srmf/interfaces.py` -- all 7 Protocol definitions including EventSink
- `srmf/snapshots.py` -- RunContext, generate_run_id, snapshot dataclasses
- `srmf/agents/graph.py` -- build_graph() with full parameterization
- `srmf/tools/deps.py` -- ToolDeps frozen dataclass
- `srmf/tools/registry.py` -- build_toolsets() and Toolsets dataclass
- `srmf/providers/__init__.py` -- RuntimeServices and build_default_services()
- `srmf/agents/state.py` -- PipelineState, initial_state()
- `srmf/models.py` -- ScoringOutcome (Pydantic)
- `docs/INTEGRATION_PLAN.md` -- Public API Surface, Error Taxonomy, Files to Change
- `.planning/phases/14-service-api-error-taxonomy/14-CONTEXT.md` -- all 18 locked decisions

### Secondary (MEDIUM confidence)
- `srmf/tools/brightdata_mcp.py` -- set_client/reset_client bridge pattern
- `srmf/tools/scrape.py` -- reset_failed_domains() called per-run
- `srmf/observability.py` -- create_emit, UsageTracker patterns

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- no new libraries, all dependencies exist in project
- Architecture: HIGH -- extraction boundary fully specified by 18 locked decisions in CONTEXT.md
- Pitfalls: HIGH -- identified from actual codebase analysis (split-store bug from Phase 13, BrightData bridge from Phase 11)

**Research date:** 2026-03-25
**Valid until:** 2026-04-25 (stable domain, no external library dependencies)
