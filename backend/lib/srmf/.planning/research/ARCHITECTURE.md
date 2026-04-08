# Architecture Research

**Domain:** Python package integration readiness -- making a standalone CLI pipeline into an injectable library
**Researched:** 2026-03-24
**Confidence:** HIGH

## System Overview

### Current Architecture (v1 -- Standalone CLI)

```
CLI (cli.py)
    |
    | constructs everything, calls asyncio.run()
    |
    v
DI Wiring (one-shot)
    |
    +-- FileDataStore(config_dir, data_dir)    <-- global singleton via set_store()
    +-- get_http_client()                       <-- module-level singleton
    +-- get_llm() / get_embeddings()            <-- module-level singletons with cache
    +-- config.py constants                     <-- import-time load_dotenv() + os.environ reads
    +-- BrightData MCP                          <-- module-level singleton with circuit breaker
    |
    v
build_toolsets(ToolDeps)                        <-- creates 24 tool instances
    |
    v
build_graph(toolsets, store, llm_factory, http_client)
    |
    v
StateGraph Pipeline
    |
    +-- pre_compute (deterministic lookups)
    |       |
    |       +-- [short-circuit] --> scoring --> narrative --> END
    |       |
    |       +-- [normal] --> identity
    |                           |
    |                           +---> adverse_media --+
    |                           |                     |--> scoring
    |                           +---> disclosure   ---+
    |                                                      |
    |                                                      +-- [grade C] --> gap_filler --> scoring
    |                                                      |
    |                                                      +-- [grade A/B] --> narrative --> END
    |
    v
Store reads (report, scoring_outcome) --> file output --> Rich summary
```

### Target Architecture (v2 -- Injectable Library)

```
Platform / CLI
    |
    | constructs providers + SrmfSettings, injects into SrmfService
    |
    v
SrmfService(settings, assessment_store, config_provider, prompt_provider,
            reference_data_provider, llm_provider, http_client, brightdata_client?)
    |
    | .run_assessment(request, event_sink) -> AssessmentResult
    |
    v
Snapshot Creation (frozen per-run)
    |
    +-- config_provider.create_snapshot()       --> AssessmentConfigSnapshot (frozen)
    +-- prompt_provider.create_snapshot()       --> PromptSnapshot (frozen)
    +-- reference_data_provider.resolve_snapshot() --> ReferenceDataSnapshot (frozen)
    |
    v
RunContext(run_id, config_snapshot, prompt_snapshot, reference_snapshot)
    |
    v
ToolDeps(run_context, assessment_store, http_client, llm_provider, ...)
    |
    v
build_toolsets(deps)     <-- tools read config/reference from snapshots via ToolDeps
    |
    v
build_graph(toolsets, run_context, llm_provider, http_client)
    |
    v
StateGraph Pipeline      <-- topology UNCHANGED
    |
    +-- Events emitted via EventSink protocol
    +-- Errors mapped to SrmfError hierarchy
    |
    v
AssessmentResult (frozen dataclass with report, scores, metadata)
```

### Component Responsibilities

| Component | Responsibility | Current Implementation | Target Implementation |
|-----------|----------------|------------------------|----------------------|
| `config.py` | Runtime settings (API keys, URLs, limits) | Import-time `load_dotenv()` + 40+ `os.environ` reads as module constants | Deleted/reduced to pure URL constants. `SrmfSettings` dataclass with zero side effects |
| `DataStore` | Config + reference data + assessment artifacts (all mixed) | Single `FileDataStore` ABC with 30+ methods spanning all three concerns | Split into 3 protocols + 1 store protocol |
| `ConfigProvider` | Risk framework + source catalog + entity resolution config | Methods on `DataStore` (`.risk_framework()`, `.source_trust_catalog()`) | Separate protocol, returns frozen `AssessmentConfigSnapshot` |
| `PromptProvider` | Agent system prompts | `prompts.py` reads `prompts.json` via `config.PROMPTS_PATH` global | Separate protocol, returns frozen `PromptSnapshot` |
| `ReferenceDataProvider` | CPI, ILAB, TIP, UFLPA, WGI, EPI, GSI, ITUC, child labor, sanctions, modern slavery | 11 methods on `DataStore` mixed with assessment methods | Separate protocol with versioned manifest snapshots |
| `AssessmentStore` | Per-run findings, scores, report, entity profile | `persist/fetch/all` collections + typed artifact methods on `DataStore`, singleton file paths | Run-scoped protocol keyed by `run_id`, writes to `data/assessments/{run_id}/` |
| `LlmProvider` | LLM and embeddings instances | Module-level singletons in `llm.py` with `_llm_cache` dict | Injectable protocol with `get_llm(model)` and `get_embeddings()` |
| `BrightDataClient` | Web search/scrape via MCP | Module-level singleton with circuit breaker in `brightdata_mcp.py` | Injectable protocol, optional (can be None) |
| `SrmfService` | Public API entry point | Does not exist. Orchestration logic is in `cli.py._run_assessment()` | New `service.py` with `run_assessment(request, event_sink)` |
| `EventSink` | Progress/observability streaming | Ad-hoc dict events via LangGraph `StreamWriter` consumed by CLI | Typed event protocol, CLI adapts to Rich, platform adapts to SSE |
| `ToolDeps` | Dependency injection container for tools | Holds `store`, `http_client`, `llm`, `summarize_llm`, `embeddings`, `supplier_country` | Holds `RunContext` (snapshots), `assessment_store`, `http_client`, `llm_provider`, `settings` |
| `AgentRunner` | Retry/fallback for agent invocations | Standardized class with `AgentRunSpec` hooks | Unchanged, but receives providers instead of raw singletons |

## Recommended Project Structure

### New files

```
srmf/
+-- settings.py            # SrmfSettings dataclass (zero side effects on import)
+-- interfaces.py          # Protocol defs: ConfigProvider, PromptProvider,
|                          #   ReferenceDataProvider, AssessmentStore,
|                          #   LlmProvider, BrightDataClient, EventSink
+-- events.py              # Typed event dataclasses (AssessmentStarted, NodeCompleted, etc.)
+-- exceptions.py          # SrmfError, ConfigurationError, ExternalServiceError, AssessmentExecutionError
+-- service.py             # SrmfService.run_assessment() -- public API
+-- run_context.py         # RunContext: carries run_id + frozen snapshots through graph
+-- providers/
|   +-- __init__.py
|   +-- file_config.py     # FileConfigProvider (loads from JSON files)
|   +-- file_prompts.py    # FilePromptProvider (loads from prompts.json)
|   +-- file_reference.py  # FileReferenceDataProvider (loads from data/ dirs)
|   +-- default_llm.py     # DefaultLlmProvider (wraps current llm.py)
|   +-- default_brightdata.py  # DefaultBrightDataClient (wraps current brightdata_mcp.py)
+-- store/
    +-- file_assessment_store.py  # Run-scoped file store (replaces singleton paths)
pyproject.toml             # Package definition (new, at repo root)
```

### Modified files

```
srmf/
+-- config.py              # Remove load_dotenv(), remove env reads, keep pure URL constants only
+-- cli.py                 # Thin adapter: construct defaults -> SrmfService -> render events
+-- llm.py                 # Remove global caches; functions become DefaultLlmProvider methods
+-- http.py                # Remove global singleton; HTTP client injected
+-- observability.py       # Emit typed events via EventSink protocol
+-- store/
|   +-- __init__.py        # Remove global store export (get_store/set_store)
|   +-- base.py            # DataStore ABC removed; index/accessor classes stay as data models
|   +-- file_store.py      # Replaced by FileAssessmentStore + FileConfigProvider + FileReferenceDataProvider
+-- tools/
|   +-- deps.py            # ToolDeps carries RunContext + providers instead of raw store
|   +-- scoring.py         # Read config from config_snapshot via ToolDeps
|   +-- source_catalog.py  # Read catalog from config_snapshot via ToolDeps
|   +-- findings.py        # Read framework from config_snapshot via ToolDeps
|   +-- country_indices.py # Read reference data from provider via ToolDeps
|   +-- cpi.py             # Read reference data from provider via ToolDeps
|   +-- forced_labor.py    # Read reference data from provider via ToolDeps
|   +-- modern_slavery.py  # Read reference data from provider via ToolDeps
|   +-- sanctions_files.py # Read reference data from provider via ToolDeps (remove DATA_DIR import)
|   +-- screening.py       # Read reference data from provider via ToolDeps
|   +-- summarize.py       # Read from assessment_store for page cache (per-run)
|   +-- brightdata.py      # Read tier from config_snapshot via ToolDeps
|   +-- brightdata_mcp.py  # Wrap behind DefaultBrightDataClient
|   +-- opensanctions.py   # URL from settings instead of config constant
|   +-- gleif.py           # URL from settings instead of config constant
|   +-- scrape.py          # Timeout/limits from settings instead of config constants
|   +-- entity_config.py   # Config from config_snapshot instead of CONFIG_DIR
|   +-- budget.py          # Limits from settings
+-- agents/
    +-- graph.py           # Accept providers/run_context instead of raw store
    +-- state.py           # Get max_iterations from settings instead of config constant
    +-- prompts.py         # Load from PromptSnapshot instead of file
    +-- runner.py           # Use LlmProvider instead of raw singletons
    +-- identity_agent.py   # Remove get_llm() fallback; use injected LlmProvider
    +-- adverse_media_agent.py  # Same
    +-- disclosure_agent.py # Same
    +-- gap_filler_agent.py # Same
    +-- scoring_agent.py    # Same
    +-- narrative_agent.py  # Same
    +-- pre_compute.py      # Use ReferenceDataProvider instead of store.cpi()/store.epi()/etc.
```

### Unchanged files (business logic intact)

```
srmf/
+-- conf/risk_framework.json     # Static defaults for CLI
+-- conf/source_catalog.json     # Static defaults for CLI
+-- conf/prompts.json            # Static defaults for CLI
+-- tools/base.py                # ToolResult envelope, ToolBase ABC, make_tool factory
+-- tools/models.py              # Pydantic I/O models for tools
+-- tools/report.py              # Report rendering logic (data access path changes, logic stays)
+-- tools/entity_resolver.py     # Entity resolution logic
+-- tools/opencorporates.py      # OC tool logic
+-- entity.py                    # Country/entity helpers
+-- models.py                    # Shared domain models
data/curated/*.json              # Reference data files
```

### Structure Rationale

- **`providers/`:** Groups all default implementations behind their protocols. Platform team only needs to look here to understand what they need to implement. Clean separation from tool business logic.
- **`interfaces.py` (single file):** All 7 protocols in one file because they form a cohesive contract. Platform team reads one file to understand the full integration surface.
- **`run_context.py`:** Dedicated module because RunContext is the central threading mechanism -- it flows from SrmfService through graph state into ToolDeps. Not a settings module, not an interface, not a provider. It is the per-run state carrier.
- **`store/file_assessment_store.py`:** New file rather than modifying `file_store.py` because the API contract changes fundamentally (run-scoped with `run_id` parameter vs. singleton flat files). Clean break, no adapter confusion.

## Architectural Patterns

### Pattern 1: Protocol-Based Dependency Injection

**What:** Define all injectable dependencies as `typing.Protocol` classes in `interfaces.py`. Default implementations live in `providers/`. Consumers depend on the protocol, never the implementation.

**When to use:** Every boundary between SRMF and the outside world (storage, config, LLM, web scraping, event emission).

**Trade-offs:** Protocols add a small amount of indirection. Worth it because the platform team implements 5-6 of these protocols independently. Without protocols, the platform would need to subclass SRMF internals.

**Example:**
```python
# interfaces.py
class ConfigProvider(Protocol):
    async def create_snapshot(self) -> AssessmentConfigSnapshot: ...

# providers/file_config.py
class FileConfigProvider:
    """Default implementation for CLI/standalone mode."""
    def __init__(self, config_dir: Path):
        self._config_dir = config_dir

    async def create_snapshot(self) -> AssessmentConfigSnapshot:
        rf_data = json.loads((self._config_dir / "risk_framework.json").read_text())
        sc_data = json.loads((self._config_dir / "source_catalog.json").read_text())
        # ... validate, hash, return frozen snapshot
```

### Pattern 2: Snapshot-Per-Run Immutability

**What:** At assessment start, all config, prompts, and reference data versions are frozen into immutable snapshots. The entire pipeline reads from these snapshots -- never from live files or DB rows that might change mid-run.

**When to use:** Every run. Non-optional.

**Trade-offs:** Slight memory cost for holding snapshots (config + prompts are small; reference data snapshot is just version strings + resolved paths, not the data itself). The alternative -- reading live config during a 5-minute assessment -- risks inconsistent scoring if an admin changes weights mid-run.

**Critical design detail:** Config and prompts are frozen **by value** (the actual data is copied into the snapshot). Reference data is frozen **by versioned manifest** (the snapshot records which version directory to read from; actual data is loaded lazily per-tool). This keeps memory reasonable while preventing mid-run corruption from data refreshes.

### Pattern 3: RunContext as the Threading Mechanism

**What:** A `RunContext` dataclass carries `run_id`, config snapshot, prompt snapshot, and reference data snapshot through the pipeline. It is constructed once by `SrmfService`, injected into the graph via `ToolDeps`, and accessed by tools and agents.

**When to use:** Any code that needs config, prompts, or reference data versions. Replaces direct imports from `config.py` and direct calls to `store.risk_framework()`.

**Trade-offs:** Every tool constructor changes from `store: DataStore` to receiving context indirectly via `ToolDeps`. This is a wide but mechanical change. The benefit is that tools are no longer coupled to a monolithic store interface.

**Key threading path:**
```
SrmfService.run_assessment()
    --> creates RunContext(run_id, config_snapshot, prompt_snapshot, ref_snapshot)
    --> creates ToolDeps(run_context=ctx, assessment_store=store, ...)
    --> build_toolsets(deps)
    --> build_graph(toolsets, ...)
    --> graph.astream(state)
        --> each tool reads from deps.run_context.config_snapshot
        --> each tool writes to deps.assessment_store (keyed by run_id)
```

### Pattern 4: Adapter Shim for Safe Migration

**What:** During the transition (Phase 3a), create a `LegacyDataStoreAdapter` that wraps the new providers behind the old `DataStore` interface. This lets existing tool code keep working while new providers are introduced one module at a time.

**When to use:** Phase 3a only. Removed in Phase 3c after all call sites are migrated.

**Trade-offs:** Temporary complexity. The adapter is throwaway code. But without it, the migration would require a single atomic commit touching 20+ files simultaneously, which is untestable and unreviewable.

### Pattern 5: Agent-as-Node-Wrapper (preserved from v1)

**What:** Each ReAct agent is invoked inside a regular node function (the "wrapper"), NOT added as a subgraph node. The wrapper builds a fresh prompt from PipelineState, creates or invokes the agent, discards internal messages, and returns only domain fields as a dict.

**When to use:** When agents have different internal state schemas from the parent graph. The parent uses a flat TypedDict; the agents use LangGraph's AgentState with messages.

**Trade-offs:** Clean separation between agent internals and parent state. Each agent gets a fresh context window. Avoids the `operator.add` duplication bug at subgraph boundaries. Loses cross-agent memory (acceptable -- each agent has a focused task).

**What changes in v2:** The wrapper function signature changes from `(state, *, toolsets, store, llm_factory)` to `(state, *, toolsets, run_context, llm_provider)`. Same pattern, different parameter types. No structural change.

## Data Flow

### Current Flow (v1)

```
CLI args (name, country, sector)
    |
    v
FileDataStore constructed -----> config JSON loaded (lazy, cached)
    |                     -----> reference data JSON loaded (lazy, cached)
    |                     -----> assessment artifacts (singleton flat files)
    |
    v
ToolDeps(store, http_client, llm, ...)
    |
    v
build_toolsets(deps) -- tools receive store directly
    |
    v
build_graph(toolsets, store, llm_factory, http_client)
    |
    v
graph.astream(initial_state)
    |
    +-- pre_compute: store.cpi(), store.epi(), ..., store.persist("findings", ...)
    +-- identity: tools read/write via store
    +-- adverse_media: tools read/write via store
    +-- disclosure: tools read/write via store
    +-- scoring: store.risk_framework(), store.persist(), store.save_scoring_outcome()
    +-- narrative: store.all("findings"), store.scoring_outcome(), store.save_report()
    |
    v
CLI reads: store.report(), store.scoring_outcome()
    |
    v
File output: data/assessments/report.json, data/assessments/scoring_outcome.json
```

### Target Flow (v2)

```
AssessmentRequest(supplier_name, country_code, run_id, sector, options)
    |
    v
SrmfService.run_assessment(request, event_sink)
    |
    +-- event_sink.emit(AssessmentStarted(...))
    |
    +-- config_snapshot = config_provider.create_snapshot()    # frozen by value
    +-- prompt_snapshot = prompt_provider.create_snapshot()    # frozen by value
    +-- ref_snapshot = reference_data_provider.resolve_snapshot()  # frozen by version
    |
    +-- run_context = RunContext(run_id, config_snapshot, prompt_snapshot, ref_snapshot)
    +-- deps = ToolDeps(run_context, assessment_store, http_client, llm_provider, ...)
    +-- toolsets = build_toolsets(deps)
    +-- graph = build_graph(toolsets, run_context, llm_provider, http_client)
    |
    v
graph.astream(initial_state)
    |
    +-- pre_compute: ref_provider.cpi_data(ref_snapshot), assessment_store.persist(run_id, ...)
    +-- identity: tools read config from run_context.config_snapshot
    +-- scoring: run_context.config_snapshot.risk_framework (already in memory)
    +-- narrative: assessment_store.fetch_all(run_id, "findings"), ...
    |
    +-- Each node: event_sink.emit(NodeStarted/NodeCompleted/ToolCalled/...)
    |
    v
Build AssessmentResult from assessment_store
    |
    +-- event_sink.emit(RunCompleted(...))
    |
    v
Return AssessmentResult to caller
```

### Key Data Flow Changes

1. **Config/reference reads:** `await store.risk_framework()` (lazy async call) becomes `run_context.config_snapshot.risk_framework` (synchronous attribute access on frozen snapshot). No awaiting needed -- config is pre-loaded at run start.

2. **Assessment persistence:** `await store.persist("findings", id, obj)` becomes `await assessment_store.persist(run_id, "findings", id, obj)`. Every write is scoped to the run.

3. **Event emission:** Ad-hoc `{"agent": "identity", "step": "tool_start", ...}` dicts become typed `ToolCalled(run_id=..., tool_name=..., node_name=...)` dataclass instances emitted via `event_sink.emit()`.

4. **LLM creation:** `get_llm(model)` module-level singleton becomes `llm_provider.get_llm(model)` instance method. Same caching behavior, but scoped to the provider instance.

5. **Prompt loading:** `load_prompt("identity", vars)` reads from file via `config.PROMPTS_PATH` becomes reading from `run_context.prompt_snapshot.prompts["identity"]` and applying variable substitution. Template rendering logic stays the same.

## Integration Points

### External Services (unchanged)

| Service | Integration Pattern | What Changes |
|---------|---------------------|-------------|
| OpenRouter (LLM) | `ChatOpenAI` via `langchain-openai` | API key/model from `SrmfSettings` instead of `config.py` constants |
| OpenSanctions/Yente | HTTP POST to `/match/default` | URL from `SrmfSettings` instead of `config.py` constant |
| GLEIF | HTTP GET to `api.gleif.org` | URL stays as constant (never changes) |
| BrightData MCP | `langchain-mcp-adapters` SSE transport | Wrapped behind `BrightDataClient` protocol; MCP URL from `SrmfSettings` |
| OpenCorporates | HTTP search via BrightData | No change |

### Internal Boundaries (new)

| Boundary | Direction | Contract | Notes |
|----------|-----------|----------|-------|
| `SrmfService` <-> Platform | Inbound | `run_assessment(request, event_sink) -> AssessmentResult` | Single async method, typed request/response |
| `SrmfService` <-> `ConfigProvider` | Inbound at start | `create_snapshot() -> AssessmentConfigSnapshot` | Called once per run, validates compatibility |
| `SrmfService` <-> `PromptProvider` | Inbound at start | `create_snapshot() -> PromptSnapshot` | Called once per run |
| `SrmfService` <-> `ReferenceDataProvider` | Inbound at start + lazy during run | `resolve_snapshot() -> ReferenceDataSnapshot`, then `cpi_data(snapshot)`, etc. | Snapshot resolves versions; data loaded lazily by tools |
| `SrmfService` <-> `AssessmentStore` | Bidirectional during run | `persist(run_id, collection, key, data)`, `fetch(...)`, typed artifact methods | All keyed by `run_id` |
| `SrmfService` <-> `EventSink` | Outbound during run | `emit(event: AssessmentEvent)` | Fire-and-forget; no backpressure |
| `SrmfService` <-> `LlmProvider` | During run | `get_llm(model) -> BaseChatModel`, `get_embeddings() -> Embeddings` | Called by AgentRunner and tools |
| `ToolDeps` <-> Tools | During run | Tools read from `deps.run_context.config_snapshot` and `deps.assessment_store` | Wide but mechanical change |

### How RunContext Threads Through LangGraph

The critical question: how does `RunContext` get from `SrmfService` into tools during graph execution?

**Approach:** Thread via `ToolDeps` at construction time, not via `PipelineState`.

```python
# In SrmfService.run_assessment():
run_ctx = RunContext(run_id=request.run_id, config_snapshot=..., ...)
deps = ToolDeps(run_context=run_ctx, assessment_store=store, ...)
toolsets = build_toolsets(deps)  # tools capture deps at construction
graph = build_graph(toolsets=toolsets, ...)
```

Tools already capture their dependencies at construction time (e.g., `CalculateThemeScoreTool(store=store)`). The change is that `store` becomes `deps` or specific fields from deps. No LangGraph state threading is needed because tools are closures over their deps.

**What about agents?** Agent wrappers (e.g., `run_identity`) currently receive `store` and `llm_factory` via `functools.partial` in `build_graph`. These would change to receive `run_context` and `llm_provider` instead. Same mechanism, different parameters.

**What about `pre_compute`?** Currently receives `store` directly for country index lookups. Would change to receive `run_context` which provides access to `reference_data_provider` for country index data and `assessment_store` for persisting findings. The `run_context.reference_snapshot` resolves which data versions to use.

## Anti-Patterns

### Anti-Pattern 1: Migrating All Call Sites Atomically

**What people do:** Try to remove `DataStore` and update all 20+ tool files in a single commit.
**Why it is wrong:** Untestable, unreviewable, high risk of subtle breakage in one of the 20 files that is not caught until production.
**Do this instead:** Phase 3a introduces the `LegacyDataStoreAdapter` so old code keeps working while new providers are built. Phase 3b migrates call sites one by one, testing after each. Phase 3c removes the adapter after all sites are migrated.

### Anti-Pattern 2: Putting Snapshots in PipelineState

**What people do:** Add `config_snapshot`, `prompt_snapshot`, `reference_snapshot` as fields in the `PipelineState` TypedDict so they flow through the graph.
**Why it is wrong:** LangGraph serializes/deserializes state at node boundaries. Frozen dataclasses with complex nested structures (RiskFramework, SourceTrustCatalog) would be serialized unnecessarily on every node transition. State bloat, performance hit, possible serialization errors.
**Do this instead:** Thread snapshots through `ToolDeps` at construction time. Tools are closures that capture deps once. No graph state serialization needed.

### Anti-Pattern 3: Making SrmfSettings a Pydantic BaseSettings

**What people do:** Use `pydantic-settings` for `SrmfSettings` because it automatically reads from env vars and `.env` files.
**Why it is wrong:** The entire point of this refactor is to eliminate import-time env reads. `BaseSettings` triggers env reads at instantiation, which is fine for CLI (`SrmfSettings.from_env()`) but dangerous if someone accidentally constructs `SrmfSettings()` without explicit values -- it would silently pull from the wrong environment in the platform process.
**Do this instead:** Plain `@dataclass` with explicit defaults. `from_env()` classmethod for CLI only. Platform constructs with explicit keyword arguments.

### Anti-Pattern 4: Keeping Global Store Singleton During Migration

**What people do:** Keep `get_store()` / `set_store()` in `store/__init__.py` as a convenience while building the new providers.
**Why it is wrong:** Any code that calls `get_store()` bypasses the provider injection and reads/writes to a different store instance than the one the pipeline is using. Silent data inconsistency.
**Do this instead:** Remove `get_store()` / `set_store()` early (Phase 2). If any code imports it, that is a compile-time error that forces the migration.

### Anti-Pattern 5: Using `from srmf.config import X` in New Code

**What people do:** New provider code imports constants from `config.py` for defaults.
**Why it is wrong:** `config.py` is being eliminated as a side-effect-ful module. New code should read from `SrmfSettings`.
**Do this instead:** Pure URL constants (like `GLEIF_API_URL`) can stay in a constants module. Anything that currently reads `os.environ` must come from `SrmfSettings`.

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| Single CLI user (current) | File-backed everything. No concurrency concerns. `FileDataStore` with singleton assessment directory. |
| Single platform worker (ARQ) | Run-scoped directories (`data/assessments/{run_id}/`). One assessment at a time per worker process. BrightData circuit breaker is process-wide (acceptable). |
| Multiple ARQ workers | Each worker gets its own SRMF service instance with injected providers. PostgresAssessmentStore handles concurrent writes. Reference data read from shared volume. Circuit breaker per-worker (acceptable since each worker runs one assessment). |
| High throughput (10+ concurrent) | Would need connection pool management in LlmProvider, rate limiting in BrightDataClient, and potentially read replicas for AssessmentStore. Out of scope for v2. |

### Scaling Priorities

1. **First bottleneck:** Assessment store concurrency. The current flat-file store cannot handle concurrent runs (they overwrite each other via `clear_run_state()`). Solved by run-scoped directories in v2.
2. **Second bottleneck:** LLM rate limits. Each assessment makes 20-60 LLM calls. At 5 concurrent assessments, that is 100-300 concurrent LLM requests. Solved at the platform level with rate-aware LlmProvider.

## Dependency Graph and Build Order

### Phase Dependencies (from Integration Plan)

```
Phase 1: Packaging & Settings (no behavior change)
    |
Phase 2: Injectable Providers (internal refactor)
    |
Phase 3a: Snapshots + Adapter Shims (bridge)
    |
Phase 3b: Migrate Tool & Agent Call Sites
    |
Phase 3c: Remove Legacy DataStore
    |
Phase 4: Public API (SrmfService extraction)
    |
Phase 5: Events & Errors (can partially overlap with Phase 4)
    |
Phase 6: Testing, Compatibility & Documentation
```

### Why This Order

1. **Phase 1 first** because `pyproject.toml` and `SrmfSettings` are prerequisites for everything else. Without `SrmfSettings`, providers cannot be configured without importing the side-effect-ful `config.py`.

2. **Phase 2 before Phase 3** because wrapping globals (LLM, HTTP, BrightData) behind provider protocols is necessary before the providers can be injected into the store split.

3. **Phase 3a before 3b** because the `LegacyDataStoreAdapter` lets existing tests pass while new providers are built. Without the adapter, Phase 3b would require all tool migrations to happen atomically.

4. **Phase 3c after 3b** because the legacy `DataStore` cannot be removed until all call sites are migrated.

5. **Phase 4 after Phase 3c** because `SrmfService` needs to construct providers and `RunContext`, which do not exist until Phase 3 is complete.

6. **Phase 5 overlappable with Phase 4** because typed events and error taxonomy are independent of the service API shape. The EventSink protocol can be defined and agent wrappers can emit typed events before SrmfService exists.

### File-Level Dependency Map

```
settings.py          -- no internal deps (imports only stdlib + pathlib)
    |
interfaces.py        -- imports settings.py types, store/base.py data models
    |
exceptions.py        -- no internal deps
    |
events.py            -- no internal deps (imports only dataclasses + datetime)
    |
providers/file_config.py    -- imports interfaces.py, store/base.py data models
providers/file_prompts.py   -- imports interfaces.py
providers/file_reference.py -- imports interfaces.py, store/base.py data models
providers/default_llm.py    -- imports interfaces.py, settings.py
providers/default_brightdata.py -- imports interfaces.py, brightdata_mcp.py
    |
run_context.py       -- imports interfaces.py snapshot types
    |
store/file_assessment_store.py -- imports interfaces.py
    |
tools/deps.py        -- imports run_context.py, interfaces.py
    |
tools/*.py           -- import deps.py (for RunContext access)
agents/*.py          -- import deps.py, interfaces.py (for LlmProvider)
    |
service.py           -- imports interfaces.py, run_context.py, events.py,
                        exceptions.py, agents/graph.py, tools/registry.py
    |
cli.py               -- imports service.py, settings.py,
                        providers/file_*.py, providers/default_*.py
```

### Impact Analysis: What Each New Component Touches

| New Component | Files It Replaces/Modifies | Downstream Impact |
|---------------|---------------------------|-------------------|
| `SrmfSettings` | `config.py` (40+ env reads) | 22 files that `from srmf import config` or `from srmf.config import X` |
| `ConfigProvider` + `FileConfigProvider` | `DataStore.risk_framework()`, `DataStore.source_trust_catalog()` | 6 tool files (scoring, source_catalog, findings, brightdata, report x2) |
| `PromptProvider` + `FilePromptProvider` | `agents/prompts.py` | 6 agent wrapper files |
| `ReferenceDataProvider` + `FileReferenceDataProvider` | 11 `DataStore` methods (cpi, epi, gsi, tip, ilab, wgi, child_labor, uflpa, uk_modern_slavery, sanctions_xml, data_index) | 6 tool files (country_indices, cpi, forced_labor, modern_slavery, sanctions_files, screening) + pre_compute.py |
| `AssessmentStore` + `FileAssessmentStore` | `DataStore.persist/fetch/all/save_*/get_*` methods | 3 tool files (findings, scoring, summarize) + report tools + all agent wrappers |
| `LlmProvider` + `DefaultLlmProvider` | `llm.py` singletons | 6 agent wrapper files + `SummarizeTool` |
| `BrightDataClient` + `DefaultBrightDataClient` | `brightdata_mcp.py` globals | `BrightdataSearchTool`, `BrightdataBatchSearchTool`, `SummarizeTool` |
| `EventSink` | `observability.py` `create_emit()` pattern | 6 agent wrapper files + `pre_compute.py` |
| `SrmfService` | `cli.py._run_assessment()` orchestration | `cli.py` (becomes thin adapter) |
| `RunContext` | Implicit threading via `store` parameter | `ToolDeps`, `build_graph`, `build_toolsets` |

### What Stays vs What Changes: Summary

| Category | Stays | Changes |
|----------|-------|---------|
| Graph topology | Node names, edges, fan-out/fan-in, conditional routing | Parameters passed to node functions |
| Tool business logic | Scoring algorithms, search parsing, entity resolution, report rendering | Data access paths (where tools get config/reference data) |
| Agent prompts | Prompt content, variable substitution logic | How prompts are loaded (file read -> snapshot attribute) |
| State management | `PipelineState` TypedDict, overwrite semantics, all field names | No changes |
| `ToolResult` envelope | `ok`, `source_id`, `data`, `error` structure | No changes |
| `ToolBase` ABC | `input_model`, `source_id`, `name`, `description`, `run()` | No changes |
| `make_tool` factory | LangGraph `@tool` wrapper pattern | No changes |
| Curated data files | JSON format, field names, directory structure | No changes |
| Config JSON files | `risk_framework.json`, `source_catalog.json`, `prompts.json` | No changes (remain as default source for CLI) |

## Sources

- `docs/INTEGRATION_PLAN.md` -- Primary architecture source. All protocols, providers, events, errors, and phase ordering defined there. HIGH confidence.
- Direct codebase analysis of 30+ source files -- `srmf/config.py`, `srmf/store/`, `srmf/tools/`, `srmf/agents/`, `srmf/cli.py`, `srmf/llm.py`, `srmf/http.py`, `srmf/observability.py`. HIGH confidence.
- Python `typing.Protocol` -- Standard library feature (Python 3.8+), well-understood. HIGH confidence.
- LangGraph state management -- Verified from existing working code in `agents/graph.py` and `agents/state.py`. Overwrite semantics confirmed in production. HIGH confidence.

---
*Architecture research for: SRMF v2.0 Integration Readiness*
*Researched: 2026-03-24*
