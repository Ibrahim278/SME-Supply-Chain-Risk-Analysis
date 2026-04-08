# Feature Research

**Domain:** Python library integration readiness (converting standalone CLI to importable package with injectable dependencies)
**Researched:** 2026-03-24
**Confidence:** HIGH

## Feature Landscape

### Table Stakes (Consumers Expect These)

Features that any platform integrating SRMF as a library will assume exist. Missing any of these makes integration painful or impossible.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Zero side-effect imports** | Any `import srmf` that triggers `load_dotenv()` or reads `os.environ` clobbers the host app's environment. Every well-designed Python library (openai, stripe, httpx) imports cleanly. | MEDIUM | Currently `srmf/config.py` line 8 calls `load_dotenv()` and lines 13-78 read 40+ env vars at import time. Must move all env reads to explicit `SrmfSettings.from_env()` called only by CLI bootstrap. Mechanical but touches every module that imports `config`. |
| **Constructor-injected dependencies** | Platform must supply its own store, LLM provider, HTTP client, config source. Constructor injection is the standard Python pattern -- pass dependencies via `__init__`, not through globals or module-level singletons. | MEDIUM | Current codebase uses global singletons for LLM (`srmf/llm.py`), HTTP client (`srmf/http.py`), BrightData MCP (`srmf/tools/brightdata_mcp.py`), and store (`srmf/store/__init__.py`). Each must be wrapped behind a provider Protocol and injected through `SrmfService.__init__`. |
| **Protocol-based interfaces** | `typing.Protocol` (PEP 544) is the Pythonic way to define structural contracts without forcing inheritance. Platform implementations satisfy the protocol by implementing the right methods, no subclassing required. | LOW | Define 7 protocols in `srmf/interfaces.py`: `ConfigProvider`, `PromptProvider`, `ReferenceDataProvider`, `AssessmentStore`, `LlmProvider`, `BrightDataClient`, `EventSink`. Straightforward -- contracts already specified in `docs/INTEGRATION_PLAN.md`. |
| **Single public entry point** | `SrmfService.run_assessment(request, event_sink)` -- one method the platform calls. Reduces cognitive load and API surface area. Pattern used by OpenAI SDK (`client.chat.completions.create()`), Stripe SDK (`StripeClient`). | MEDIUM | Extract orchestration from `cli.py` + `agents/graph.py` into `srmf/service.py`. Requires wiring up provider construction, snapshot creation, graph execution, and result assembly. Depends on providers and snapshots being done first. |
| **Typed request/response models** | `AssessmentRequest` in, `AssessmentResult` out. Dataclasses (not dicts) so consumers get IDE autocomplete and type checking. Standard for any Python library API. | LOW | Pure data modeling. `AssessmentRequest`: 5 fields. `AssessmentResult`: ~10 fields including optional `findings`, `warnings`, `run_metadata`. Use `@dataclass(frozen=True)` for result to prevent consumer mutation. |
| **Explicit error taxonomy** | Library consumers must distinguish "bad config" from "external API down" from "graph execution failed" to decide retry vs. fix-config vs. alert-ops. Three error classes under `SrmfError` base. | LOW | Create `srmf/exceptions.py`. `ConfigurationError` (not retriable), `ExternalServiceError` (usually retriable), `AssessmentExecutionError` (fatal). Currently `pre_compute.py` swallows exceptions and `runner.py` uses broad `ValueError` catches. |
| **Run-scoped state isolation** | Concurrent assessments must not share state. Each run gets `run_id`-keyed storage. Current singleton file store + `clear_run_state()` is a data-loss hazard under concurrency. | MEDIUM | `FileAssessmentStore` writes to `data/assessments/{run_id}/` instead of flat singleton files. All `persist/fetch/all` calls get a `run_id` parameter. Mechanical but wide -- every tool that writes to the store must pass `run_id`. |
| **pip-installable package** | `pyproject.toml` with proper metadata, dependencies, entry points, and package data. Platform installs via `pip install "srmf @ git+ssh://...@v1.0.0"`. | LOW | Standard Python packaging. Include `srmf/conf/*.json` as package data. Curated data (`data/curated/`) stays external -- resolved at runtime via `SrmfSettings.data_dir`. |
| **CLI preserved as thin adapter** | Existing `srmf assess` CLI must keep working after refactor. CLI constructs default providers from env vars, calls `SrmfService`, renders output. | LOW | `cli.py` becomes: parse args -> `SrmfSettings.from_env()` -> construct default providers -> `SrmfService(...)` -> `service.run_assessment(request, cli_event_sink)` -> render with Rich. Depends on service API and default providers existing. |
| **SrmfSettings dataclass** | Platform constructs `SrmfSettings(openrouter_api_key="...", llm_model="...")` directly from its own config system. No env var pollution. All ~40 settings in one typed, inspectable object. | MEDIUM | `@dataclass` with all fields defaulted. `from_env()` classmethod for CLI only. Every module doing `from srmf.config import X` switches to reading from `SrmfSettings` instance via `RuntimeServices`/`ToolDeps`. Wide refactor (every config consumer changes). |
| **Default provider implementations** | CLI mode must keep working with file-based defaults. Each protocol needs a "batteries-included" default: `FileConfigProvider`, `FilePromptProvider`, `FileReferenceDataProvider`, `FileAssessmentStore`, `DefaultLlmProvider`, `DefaultBrightDataClient`. | MEDIUM | Wraps existing code behind protocol interfaces. `DefaultLlmProvider` wraps `llm.py`. `DefaultBrightDataClient` wraps `brightdata_mcp.py`. `FileConfigProvider` loads from `srmf/conf/*.json`. Mechanical refactoring of existing implementations. |

### Differentiators (Competitive Advantage)

Features that make SRMF a well-engineered integration point. Not strictly required for day-one import but signal maturity and prevent future rewrites.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Config/prompt snapshots frozen per-run** | Guarantees assessment reproducibility -- if admin edits config mid-run, results are not corrupted. Each run captures exact config via `snapshot_id` hash. Critical for auditability in compliance workflows where you must prove what rules were applied. | MEDIUM | `ConfigProvider.create_snapshot()` returns `@dataclass(frozen=True)` with deep-copied config. `PromptProvider.create_snapshot()` does same for prompts. Frozen dataclass instantiation is ~2.4x slower than mutable but negligible for one-per-run objects. |
| **Reference data versioned manifests** | Atomic symlink swap for data refresh means zero-downtime updates. Running assessments keep reading previously resolved versions. `ReferenceDataSnapshot` records exact versions for audit trail. | MEDIUM | `FileReferenceDataProvider` resolves `active` symlinks at snapshot time. Platform's `MountedReferenceDataProvider` reads from `/opt/srmf-data/` with versioned directories. Pattern (version directories + symlink) is battle-tested in deployment. |
| **Typed event stream via EventSink** | Platform bridges events to SSE for real-time progress UI. CLI bridges events to Rich console rendering. Same event objects, different sinks. Schema-versioned events protect against breaking contract changes. | MEDIUM | 11 event types as dataclasses inheriting from `AssessmentEvent` base. `EventSink` is single-method Protocol (`async def emit(event)`). Replace ad-hoc event dicts in `observability.py` with typed emission. Event catalog is fully specified in integration plan. |
| **Audit trail metadata in results** | `AssessmentResult` includes `config_snapshot_id`, `reference_data_versions`, `run_metadata` (duration, token usage, tool call counts, failed sources). Platform stores these for compliance reporting and cost tracking. | LOW | Pure data assembly at end of `run_assessment()`. `RunMetadata` aggregates from existing `UsageTracker`. Snapshot IDs come from frozen config/reference snapshots. No new infrastructure needed. |
| **Schema versioning on events and results** | `schema_version: "1"` on `AssessmentEvent` and `AssessmentResult`. Platform adapters detect breaking changes and handle migration without runtime failures. | LOW | Single string field per model. The discipline is in the process (bump on breaking changes, coordinate with platform team) not the code. |
| **Cancellation support (basic)** | Platform's ARQ worker can cancel a running assessment. SRMF lets `CancelledError` propagate, emits `RunCancelled` event, preserves partial state for debugging. | LOW | Don't swallow `CancelledError` (audit all `except Exception` blocks). Emit event before exit. Partial findings remain in store. Does not require cooperative cancellation token (v2). |
| **RunContext carrying snapshots through graph** | Single object threading `run_id` + frozen snapshots through LangGraph nodes into `ToolDeps`. Eliminates scattered parameter passing and ensures every tool reads from the same snapshot. | MEDIUM | `RunContext` dataclass holds `run_id`, `config_snapshot`, `prompt_snapshot`, `reference_snapshot`. Injected into `ToolDeps` at graph construction time. Tools access config via `deps.run_context.config_snapshot.risk_framework` instead of `deps.store.risk_framework()`. |

### Anti-Features (Commonly Requested, Often Problematic)

Features that seem reasonable but create more problems than they solve at this stage.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| **DI framework (Dependency Injector, inject)** | "We need proper DI like Java Spring." | SRMF has 7 providers and one service class. A DI framework adds a metaclass-heavy dependency, obscures the call graph, and forces consumers to learn the framework's container API. Python's constructor injection is sufficient for this scale. | Manual constructor injection. `SrmfService.__init__` takes 7-8 parameters. Platform constructs providers directly. If graph grows past ~15 providers, revisit. |
| **`contextvars` for per-request state** | "Thread-local equivalent for async -- no need to pass run_id everywhere." | Context variables are invisible state. They make testing harder (must set/reset context per test), hide dependencies, and can break when LangGraph spawns tasks in different contexts. Explicit parameter passing through `ToolDeps` is clearer and debuggable. | Pass `run_id` and providers explicitly through `RunContext` in `ToolDeps`. Verbose but transparent. Every tool knows exactly where its data comes from. |
| **ABCs instead of Protocols** | "ABCs enforce implementation at class definition time, catching missing methods early." | ABCs require inheritance (`class MyStore(AssessmentStore)`), coupling platform code to SRMF's class hierarchy. Protocols use structural subtyping -- platform implements the right methods without importing SRMF base classes. This matters when the platform has its own class hierarchies. | `typing.Protocol` for all interfaces. Platform classes satisfy the protocol structurally. `runtime_checkable` decorator available if runtime isinstance checks are needed. |
| **Pydantic for SrmfSettings** | "Pydantic validates settings automatically with type coercion and env var loading." | `SrmfSettings` has ~40 fields, all simple types (str, int, float, Path). Pydantic's validation overhead and 10-50ms import cost are unnecessary. SRMF already depends on Pydantic for tool models, but Settings is not a tool model -- it's internal configuration. | `@dataclass` for `SrmfSettings`. Add explicit validation in `from_env()` or a `validate()` method for the few fields that need it (API keys non-empty, paths exist). |
| **Generic plugin system** | "Let consumers register providers via entry points or plugin discovery." | Over-engineered for two consumers (CLI + one platform). Entry point discovery adds startup cost and debugging complexity. The provider set is fixed and well-known. | Explicit constructor injection. Seven parameters, all typed, all documented. If a third consumer emerges with different provider needs, revisit. |
| **Cooperative cancellation token** | "Check a cancel flag between graph nodes for clean mid-assessment shutdown." | Adds complexity to every node function. LangGraph's execution model does not natively support inter-node cancellation tokens. `CancelledError` propagation handles the 80% case (ARQ kills the task). | v1: let `CancelledError` propagate. v2 (deferred): if platform needs graceful mid-node cancellation, design a cancellation token checked at node boundaries. |
| **Async context manager on SrmfService** | "`async with SrmfService(...) as svc:` for resource cleanup." | `SrmfService` does not own the HTTP client or other resources -- they're injected. The injector (CLI or platform) owns lifecycle. `__aenter__`/`__aexit__` would imply ownership SrmfService doesn't have. | Platform manages resource lifecycle externally. CLI creates/closes `httpx.AsyncClient` in its own `async with`. `SrmfService` is a plain class with no lifecycle hooks. |
| **Runtime data downloads during assessment** | "Auto-fetch sanctions lists if stale, auto-download CPI data." | Violates core SRMF invariant: no runtime downloads. Data refresh is a separate command/job. Mixing data fetching into assessment execution makes runs unpredictable, adds network failure modes, and breaks reproducibility (same supplier could score differently 5 minutes apart). | Data refresh is platform-side (ARQ periodic jobs) or manual (`srmf refresh` command). Assessment pipeline reads only from disk via `ReferenceDataProvider`. |
| **LegacyDataStoreAdapter as permanent shim** | "Keep old DataStore interface working alongside new providers for backward compat." | Creates two paths to the same data, doubling the bug surface. The adapter is a migration tool, not a feature. If it stays permanently, maintainers must keep both interfaces in sync. | Use `LegacyDataStoreAdapter` during Phase 3a migration only. Remove in Phase 3c once all call sites are migrated. Clear lifecycle: bridge, not destination. |

## Feature Dependencies

```
[pyproject.toml packaging]  (independent, can be first)
    |
    v
[Zero side-effect imports]
    |
    v
[SrmfSettings dataclass]
    |
    +---> [Protocol definitions (interfaces.py)]
    |         |
    |         +---> [Default provider implementations]
    |         |         |
    |         |         +---> [SrmfService entry point]
    |         |         |         |
    |         |         |         v
    |         |         |     [CLI as thin adapter]
    |         |         |
    |         |         +---> [Config/prompt snapshots]
    |         |         |         |
    |         |         |         v
    |         |         |     [RunContext for graph/ToolDeps]
    |         |         |         |
    |         |         |         v
    |         |         |     [Tool dependency rewiring]
    |         |         |
    |         |         +---> [Run-scoped FileAssessmentStore]
    |         |                   |
    |         |                   v
    |         |               [Tool dependency rewiring]
    |         |
    |         +---> [Typed request/response models]
    |                   |
    |                   v
    |               [Audit trail metadata]
    |
    +---> [Error taxonomy (exceptions.py)]  (independent branch)
    |
    +---> [Typed event stream (events.py)]  (independent branch)
              |
              +---> [CLI event rendering]
              |
              +---> [Cancellation support]
```

### Dependency Notes

- **Packaging is independent and risk-free:** `pyproject.toml` can be added first with zero behavior change. All other features benefit from installability.
- **Zero side-effect imports gates everything:** Until `load_dotenv()` and env reads are out of `config.py`, the package cannot be safely imported by a host application.
- **SrmfSettings is the foundation:** Every downstream feature reads configuration from `SrmfSettings` instead of module globals. Without this, providers cannot be parameterized.
- **Protocols must precede implementations:** Define the contracts in `interfaces.py` before building `FileConfigProvider`, `DefaultLlmProvider`, etc.
- **Snapshots require providers:** `ConfigProvider.create_snapshot()` and `PromptProvider.create_snapshot()` are methods on the providers, so providers must exist first.
- **RunContext requires snapshots:** It carries frozen snapshots through the graph, so snapshot creation must work before RunContext can be populated.
- **Tool rewiring requires both RunContext and run-scoped store:** Tools switch from `deps.store.risk_framework()` to `deps.run_context.config_snapshot.risk_framework` and from `deps.store.persist(...)` to `deps.assessment_store.persist(run_id, ...)`.
- **Events and errors are independent:** Can be built in parallel with the provider/snapshot/service extraction pipeline. No blocking dependencies.
- **CLI adapter is last in the main chain:** It wraps everything else, so it depends on `SrmfService`, default providers, and events all existing.
- **LegacyDataStoreAdapter is transitional:** Used during migration (Phase 3a) to let old tool call sites work while new providers are being wired. Removed in Phase 3c. Not a permanent feature.

## MVP Definition

### Launch With (v1.0.0 -- Integration Ready)

All table stakes plus snapshots and reference versioning are required for v1.0.0. Without these, the platform either cannot integrate SRMF or risks data corruption under concurrent/mid-refresh scenarios.

- [ ] `pyproject.toml` packaging -- platform must `pip install` SRMF
- [ ] Zero side-effect imports -- importing SRMF must not pollute host environment
- [ ] `SrmfSettings` dataclass -- platform must control all config explicitly
- [ ] Protocol-based interfaces (7 protocols) -- platform must supply its own implementations
- [ ] Default provider implementations (6 defaults) -- CLI must keep working
- [ ] Config/prompt snapshots frozen per-run -- mid-assessment config changes must not corrupt results
- [ ] Reference data versioned manifests -- concurrent refresh + assessment must be safe
- [ ] Run-scoped `FileAssessmentStore` -- concurrent assessments must be isolated
- [ ] RunContext carrying snapshots through graph -- tools must read consistent config
- [ ] Tool dependency rewiring (10+ tools) -- data access paths change, business logic unchanged
- [ ] `SrmfService.run_assessment()` entry point -- single public API for platform
- [ ] Typed request/response models -- structured input/output for platform
- [ ] Explicit error taxonomy (3 exception classes) -- platform retry/alert logic
- [ ] CLI preserved as thin adapter -- existing users must not break

### Add After Validation (v1.x)

Features to add once basic integration is working end-to-end.

- [ ] Typed event stream via EventSink -- trigger: platform starts building SSE progress UI
- [ ] Audit trail metadata in results -- trigger: platform needs compliance reporting
- [ ] Schema versioning on events/results -- trigger: ship alongside events/results
- [ ] Cancellation support -- trigger: platform ARQ worker needs clean job cancellation
- [ ] CLI event rendering with Rich -- trigger: ship alongside EventSink for CLI parity

### Future Consideration (v2+)

- [ ] Cooperative cancellation token -- trigger: platform needs graceful mid-node shutdown
- [ ] Sector-specific provider plugins -- trigger: multiple sectors with different indicator sets
- [ ] Multi-tenant config isolation -- trigger: platform serves organizations with distinct risk frameworks

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| pyproject.toml packaging | HIGH | LOW | P1 |
| Zero side-effect imports | HIGH | MEDIUM | P1 |
| SrmfSettings dataclass | HIGH | MEDIUM | P1 |
| Protocol-based interfaces | HIGH | LOW | P1 |
| Default provider implementations | HIGH | MEDIUM | P1 |
| Config/prompt snapshots | HIGH | MEDIUM | P1 |
| Reference data versioned manifests | HIGH | MEDIUM | P1 |
| Run-scoped FileAssessmentStore | HIGH | MEDIUM | P1 |
| RunContext for graph/ToolDeps | HIGH | MEDIUM | P1 |
| Tool dependency rewiring | HIGH | MEDIUM | P1 |
| SrmfService entry point | HIGH | MEDIUM | P1 |
| Typed request/response models | HIGH | LOW | P1 |
| Error taxonomy | HIGH | LOW | P1 |
| CLI as thin adapter | HIGH | LOW | P1 |
| Typed event stream (EventSink) | MEDIUM | MEDIUM | P2 |
| Audit trail metadata | MEDIUM | LOW | P2 |
| Schema versioning | MEDIUM | LOW | P2 |
| Cancellation support | LOW | LOW | P2 |

**Priority key:**
- P1: Must have for launch -- integration is blocked or data-unsafe without these
- P2: Should have, add when possible -- improves integration quality and observability
- P3: Nice to have, future consideration

## Competitor Feature Analysis

SRMF is not competing with off-the-shelf products -- it is being integrated into a specific platform. The relevant comparison is how other Python libraries handle similar integration patterns.

| Feature | OpenAI Python SDK | Stripe Python SDK | LangChain | SRMF Approach |
|---------|-------------------|-------------------|-----------|---------------|
| **Configuration** | `client = OpenAI(api_key="...")` -- explicit constructor, no env reads on import | Modern: `StripeClient(api_key="...")`. Legacy: `stripe.api_key = "..."` module global. | Mix of env vars and explicit config; some modules read env on import | `SrmfSettings` dataclass. No env reads on import. `from_env()` for CLI only. |
| **Error hierarchy** | `openai.APIError` base -> `AuthenticationError`, `RateLimitError`, `APIConnectionError` | `stripe.error.StripeError` base -> `CardError`, `RateLimitError`, `AuthenticationError` | `langchain_core.exceptions` (sparse, mostly `OutputParserException`) | `SrmfError` -> `ConfigurationError`, `ExternalServiceError`, `AssessmentExecutionError` |
| **Async support** | Separate `AsyncOpenAI` class alongside sync `OpenAI` | Not async-native | Async variants on most chains, `astream_events` | Async-only. Single `SrmfService` with `async def run_assessment()`. Platform and CLI both call async. |
| **Dependency injection** | Minimal -- client takes API key and optional `httpx.AsyncClient` | Minimal -- API key constructor arg | Extensive -- callbacks, retrievers, LLMs all injectable via constructor/config | 7 Protocol-based providers via constructor injection into `SrmfService.__init__` |
| **Events/streaming** | Streaming via async iterators (`stream=True`) | Webhooks (external, not library-level) | Callbacks + `astream_events()` for streaming | `EventSink` Protocol with 11 typed event dataclasses. Consumer chooses sink (SSE, Rich, logging). |
| **Packaging** | `pip install openai` (PyPI) | `pip install stripe` (PyPI) | `pip install langchain` (PyPI) | `pip install "srmf @ git+ssh://..."` (private repo). `pyproject.toml` with optional extras. |
| **State isolation** | Stateless per-call | Stateless per-call | Via `RunnableConfig` per invocation | Run-scoped via `run_id` keyed storage + frozen config snapshots |

## Sources

- [Python Dependency Injector documentation](https://python-dependency-injector.ets-labs.org/) -- DI framework patterns (evaluated as reference, not adopted)
- [Python Design Patterns for Clean Architecture](https://www.glukhov.org/post/2025/11/python-design-patterns-for-clean-architecture/) -- Protocol-based DI design
- [ArjanCodes: DI Best Practices](https://arjancodes.com/blog/python-dependency-injection-best-practices/) -- Constructor injection patterns
- [Better Stack: Dependency Injection in Python](https://betterstack.com/community/guides/scaling-python/python-dependency-injection/) -- Practical DI guide
- [Python contextvars documentation](https://docs.python.org/3/library/contextvars.html) -- Per-request state isolation (evaluated, not recommended for SRMF)
- [Python dataclasses documentation](https://docs.python.org/3/library/dataclasses.html) -- Frozen dataclass semantics for config snapshots
- [Statically enforcing frozen dataclasses](https://rednafi.com/python/statically-enforcing-frozen-dataclasses/) -- Performance overhead analysis (~2.4x instantiation)
- [Python Packaging Guide: pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) -- Package configuration standard
- [Architecture Patterns with Python: Service Layer](https://www.cosmicpython.com/book/chapter_04_service_layer.html) -- Service class extraction pattern
- [Structuring exceptions in Python](https://guicommits.com/how-to-structure-exception-in-python-like-a-pro/) -- Exception hierarchy design for libraries
- [Python Built-in Exceptions](https://docs.python.org/3/library/exceptions.html) -- Standard exception hierarchy reference
- [Elastic: Async patterns for Python services](https://www.elastic.co/blog/async-patterns-building-python-service) -- Async service design patterns

---
*Feature research for: SRMF v2.0 Integration Readiness*
*Researched: 2026-03-24*
