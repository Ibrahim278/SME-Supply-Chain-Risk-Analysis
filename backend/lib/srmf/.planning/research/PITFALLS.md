# Pitfalls Research

**Domain:** Refactoring a standalone CLI into an importable async library with injectable dependencies (Python, LangGraph, Pydantic 2)
**Researched:** 2026-03-24
**Confidence:** HIGH (pitfalls verified against actual codebase state, integration plan, LangGraph docs, and community reports)

## Critical Pitfalls

### Pitfall 1: Import-Time Side Effects Poisoning Host Environment

**What goes wrong:**
`srmf/config.py` calls `load_dotenv(ROOT_DIR / ".env")` at module scope (line 8). Any `import srmf` or `from srmf.config import X` in a platform worker immediately mutates `os.environ` with SRMF's `.env` values, overwriting the platform's own environment variables (database URLs, API keys, secrets). This is invisible -- no error is raised, the platform just uses wrong credentials.

**Why it happens:**
The current pattern is standard for standalone CLI tools. When the module is imported in a library context, Python executes module-level code including `load_dotenv()` before any other code runs. Because `config.py` is transitively imported by nearly everything (8 direct importers found: `store/base.py`, `store/__init__.py`, `tools/sanctions_files.py`, `tools/opensanctions.py`, `tools/brightdata_mcp.py`, `tools/entity_config.py`, `tools/forced_labor.py`, `tools/gleif.py`), it is impossible to import any SRMF module without triggering the side effect.

**How to avoid:**
1. Remove `load_dotenv()` from `config.py` entirely -- it must move to CLI's `assess` command, behind `if __name__` or in Click's callback.
2. Replace every `os.environ.get()` call in `config.py` with plain default constants. All runtime values come from `SrmfSettings` passed explicitly.
3. `config.py` should contain only pure constants (URL templates, file name mappings, numeric defaults) that have zero side effects on import.
4. Test invariant: `python -c "import srmf"` must not modify `os.environ`.

**Warning signs:**
- Platform tests fail with wrong database credentials after adding SRMF dependency.
- `os.environ` snapshot before/after `import srmf` shows unexpected keys.
- `.env` file in SRMF repo directory gets loaded even when running platform code from a different directory.

**Phase to address:**
Phase 1 (Packaging & Settings) -- this is the very first thing to fix because it affects every subsequent phase.

---

### Pitfall 2: Global Singletons Creating Cross-Run State Contamination

**What goes wrong:**
The codebase has 5 distinct global singletons that persist across runs in a long-lived worker process:

1. `srmf/llm.py`: `_llm_cache` dict, `_summarize_instance`, `_embeddings_instance` (module globals)
2. `srmf/http.py`: `_client` (module global `httpx.AsyncClient`)
3. `srmf/tools/brightdata_mcp.py`: `_mcp_client`, `_tool_map`, `_init_lock`, `_connect_failures` (module globals)
4. `srmf/store/__init__.py`: `_store` via `get_store()`/`set_store()` (module global)
5. `srmf/tools/scrape.py`: `reset_failed_domains()` called manually in CLI (module global set)

When the platform runs concurrent assessments via ARQ workers, Run A's BrightData circuit breaker failure (`_connect_failures = 3`) blocks Run B. Run A's `clear_run_state()` wipes Run B's findings from the shared `FileDataStore`. LLM cache entries from Run A with tenant-specific API keys get reused by Run B with different tenant credentials.

**Why it happens:**
In a CLI that runs one assessment per process (via `asyncio.run()`), global singletons are fine because the process exits after each run. In a worker that handles multiple sequential or concurrent assessments, module-level state outlives the run boundary.

**How to avoid:**
1. Wrap every singleton into a provider class that is instantiated per-run or per-service-instance.
2. `DefaultLlmProvider` holds its own `_cache: dict[str, ChatOpenAI]`. Two `SrmfService` instances get separate caches.
3. `DefaultBrightDataClient` holds its own `_mcp_client`, `_connect_failures`, `_init_lock`. Circuit breaker is per-client-instance, not process-wide.
4. HTTP client is passed into `SrmfService.__init__()`, not created globally. Platform manages its lifecycle.
5. `FileAssessmentStore` writes to `data/assessments/{run_id}/`, not to flat singleton files.
6. No `clear_run_state()` -- run isolation is structural (directory per run_id), not procedural (wipe everything).

**Warning signs:**
- Concurrent assessment tests show findings from one supplier appearing in another's report.
- BrightData circuit breaker stays open across unrelated assessments.
- LLM requests fail with "invalid API key" when running assessments for different tenants.
- `reset_*()` functions exist at module level -- these are a smell indicating global state that needs manual cleanup.

**Phase to address:**
Phase 2 (Injectable Providers) -- all singletons wrapped behind provider instances. Phase 3a replaces `clear_run_state()` with run-scoped directories.

---

### Pitfall 3: Agent Fallback Paths Bypassing Dependency Injection

**What goes wrong:**
All 7 agent files (`identity_agent.py`, `adverse_media_agent.py`, `disclosure_agent.py`, `gap_filler_agent.py`, `scoring_agent.py`, `narrative_agent.py`, `research_agent.py`) contain a `_build_fallback` function that does `from srmf.llm import get_llm` as a deferred import and calls `get_llm(config.LLM_FALLBACK_MODEL)` directly, bypassing the injected `llm_factory`. This means:

- The fallback uses whatever API key was cached in the global `_llm_cache`, not the tenant-specific key from `LlmProvider`.
- The fallback model reads `config.LLM_FALLBACK_MODEL` from the (now-deleted) global config instead of from `SrmfSettings`.
- If `DefaultLlmProvider` is replaced with `PlatformLlmProvider`, fallbacks silently revert to the default implementation.

**Why it happens:**
Fallback was added as a quick fix -- "if the primary model fails, try the fallback." The expedient path was to import `get_llm` directly rather than threading the `llm_factory` through the fallback hook. The `_build_fallback` closures capture `ctx.llm_factory` in scope but chose not to use it.

**How to avoid:**
1. `_build_fallback` must use `ctx.llm_factory("fallback")` or `ctx.llm_factory(agent_name, fallback=True)`, never import `get_llm` directly.
2. `LlmProvider.get_llm()` protocol should accept a `model: str | None` parameter. The provider decides which model to use for fallbacks.
3. Add a lint rule or grep check: `from srmf.llm import` should not appear in `srmf/agents/` after Phase 2.
4. Consider making `LlmProvider.get_llm()` the single point of model resolution -- agent name maps to model via settings, fallback model is also resolved there.

**Warning signs:**
- Grep for `from srmf.llm import get_llm` in `srmf/agents/` -- currently 7 hits, should be 0 after refactor.
- Fallback LLM calls succeed but use wrong API key or model in platform logs.
- Tests with a mock `LlmProvider` pass on the happy path but the fallback path creates real OpenRouter connections.

**Phase to address:**
Phase 2 (Injectable Providers), specifically step 11: "Fix 3 agent files that call `get_llm()` directly." The integration plan says 3 but the actual count is 7 -- all agents have this pattern.

---

### Pitfall 4: asyncio.Lock Created Before Event Loop Exists

**What goes wrong:**
`srmf/tools/brightdata_mcp.py` uses a deferred lock pattern (`_get_init_lock()` creates `asyncio.Lock()` on first call). This was correctly designed to avoid the "Lock created in wrong event loop" problem. However, during refactoring to `DefaultBrightDataClient`, it is tempting to create the lock in `__init__()`:

```python
class DefaultBrightDataClient:
    def __init__(self):
        self._lock = asyncio.Lock()  # BUG: no event loop yet
```

If `DefaultBrightDataClient` is constructed during service setup (before `asyncio.run()` or outside an async context), the Lock references no event loop or the wrong one. The error only manifests on the second concurrent lock acquisition, not the first -- making it extremely hard to catch in basic testing.

**Why it happens:**
Python's `asyncio.Lock()` must be created within a running event loop context (since Python 3.10, the `loop` parameter was removed). Constructing async primitives in synchronous `__init__` is a common mistake when converting module-level singletons to class-based patterns.

**How to avoid:**
1. Use lazy initialization for all asyncio primitives: create the Lock on first `await`, not in `__init__`.
2. Alternative: use an `async def initialize()` method that must be called before use.
3. The existing `_get_init_lock()` pattern in `brightdata_mcp.py` is correct -- preserve it when wrapping in a class.
4. Test with `asyncio.run()` (which creates a new event loop), not with an existing loop from `get_event_loop()`.

**Warning signs:**
- `RuntimeError: got Future <Future pending> attached to a different loop` -- but only under concurrent access.
- Tests pass when running BrightData tools sequentially but fail when two assessments run concurrently.
- The error appears only on the second acquisition of the lock, not the first.

**Phase to address:**
Phase 2 (Injectable Providers) -- when wrapping `brightdata_mcp.py` globals into `DefaultBrightDataClient`.

---

### Pitfall 5: Leaking DataStore References During Incremental Migration

**What goes wrong:**
The integration plan correctly identifies a phased approach: Phase 3a introduces a `LegacyDataStoreAdapter` shim so tools keep working during transition, Phase 3b migrates individual tools, Phase 3c removes the legacy interface. The danger is in Phase 3b: if even one tool still holds a reference to the old `DataStore` interface (via `ToolDeps.store`) while others have been migrated to new providers, the system has two live paths to the same data. Writes via `AssessmentStore` (run-scoped, `{run_id}/findings/`) and reads via `DataStore` (singleton, `assessments/findings/`) diverge silently.

**Why it happens:**
With 13 tool module files and 16+ tools accessing the store, it is easy to miss one during migration. The `LegacyDataStoreAdapter` is designed to bridge this gap, but its presence also masks incomplete migration -- tests pass because the adapter routes correctly, but the tool is not actually using the new interface.

**How to avoid:**
1. Add a deprecation warning in `LegacyDataStoreAdapter` methods that logs which tool called it. After Phase 3b, any remaining log entries indicate missed migrations.
2. Phase 3c: before removing the adapter, run the full test suite with the adapter's methods raising `NotImplementedError` instead of forwarding. Any failure reveals un-migrated call sites.
3. Maintain a checklist of all 13 tool files with migration status. The integration plan's "Tool dependency rewiring" table is this checklist -- use it literally.
4. Grep for `store.risk_framework()`, `store.source_trust_catalog()`, `store.cpi()`, etc. after Phase 3b. Zero hits = ready for Phase 3c.

**Warning signs:**
- Tests pass with the adapter but findings are being written to the old flat-file location instead of the run-scoped directory.
- `data/assessments/scoring_outcome.json` (singleton path) is written alongside `data/assessments/{run_id}/scoring_outcome.json` (run-scoped path).
- Report reads from one path but scoring outcome was written to another.

**Phase to address:**
Phase 3b (Migrate Tool & Agent Call Sites) -- the migration phase itself. Verification gate at Phase 3c entry.

---

### Pitfall 6: AssessmentStore Protocol Too Generic for SQL Adapters

**What goes wrong:**
The `AssessmentStore` protocol defines generic methods:
```python
async def persist(self, run_id: str, collection: str, key: str, data: dict) -> None
async def fetch(self, run_id: str, collection: str, key: str) -> dict | None
async def fetch_all(self, run_id: str, collection: str) -> list[dict]
```

The `collection` parameter is a magic string (`"findings"`, `"identified_persons"`, `"page_cache"`). For `FileAssessmentStore`, this maps to directories. For `PostgresAssessmentStore`, the platform team must write a giant `if collection == "findings":` router that maps string keys to different SQL tables with different schemas. The `data: dict` parameter means no schema validation at the protocol boundary -- the platform store receives untyped blobs that it must decompose into normalized tables.

**Why it happens:**
The generic `persist/fetch/all` pattern was inherited from the v1 `DataStore` which stored everything as JSON files. It works perfectly for file-based storage but creates an impedance mismatch with relational databases.

**How to avoid:**
1. Document the exact collections SRMF will use and their schemas. The integration plan does this: `findings`, `identified_persons`, `page_cache`. This is sufficient -- the platform can write adapters for exactly these three collections.
2. Consider making the collections typed methods on the protocol (like the typed methods `save_entity_profile`, `get_entity_profile`), which already exist for entity profiles, scoring outcomes, and reports. The generic `persist/fetch/all` could be reserved for truly dynamic collections like `page_cache`.
3. If keeping the generic interface, add a `collection_schemas` method that returns the expected shape for each collection, enabling the platform to validate at connection time.
4. Accept that the platform adapter will need a mapping layer. Document this explicitly so the platform team is not surprised.

**Warning signs:**
- Platform team asks "what fields does a finding dict have?" -- the protocol does not answer this, they need to read `FindingRecord` in `models.py`.
- Platform store silently drops fields it does not expect, producing incomplete findings on read-back.
- Platform store serializes `dict` to JSONB column but SRMF code expects specific field types on read-back (e.g., `confidence` as float, not string).

**Phase to address:**
Phase 3a (Introduce Snapshots & Adapter Shims) -- when defining the `AssessmentStore` protocol. Document collection schemas in the protocol docstring at minimum.

---

### Pitfall 7: Config Snapshot Invalidation During Long-Running Assessments

**What goes wrong:**
The integration plan correctly freezes config per-run via `AssessmentConfigSnapshot`. However, the snapshot is created once at assessment start. An assessment takes 2-10 minutes. If an admin updates risk framework weights via the platform dashboard during this window, the in-progress assessment uses stale config while the next assessment uses new config. If both assessments cover the same supplier, their scores are not comparable -- but nothing flags this.

More subtly: if `ReferenceDataProvider` resolves a snapshot pointing to `active` symlink at start, and the symlink is atomically swapped during the run, the resolved `Path` objects in the snapshot still point to the old version. This is correct behavior (snapshot isolation), but if the old version directory is cleaned up while the assessment is still reading from it, file reads fail with `FileNotFoundError`.

**Why it happens:**
Snapshot isolation is the right design, but the lifecycle of the data backing the snapshot must outlive the assessment. File-based snapshots that reference paths (not copies of data) are vulnerable to cleanup races.

**How to avoid:**
1. `ReferenceDataSnapshot.resolved_paths` must point to versioned directories (e.g., `sanctions/versions/2026-03-24T020000Z/`), never to the `active` symlink.
2. Data cleanup jobs must never delete versioned directories that are less than N hours old (where N > max assessment duration). A 24-hour retention window is safe.
3. `AssessmentConfigSnapshot` should include a `framework_version` field (already planned) so audit logs can explain why two assessments produced different scores.
4. Consider loading reference data files into memory at snapshot creation (for small files like CPI, ILAB -- 1.4MB total), only keeping path references for large files (sanctions XML -- 170MB).

**Warning signs:**
- `FileNotFoundError` on sanctions XML during scoring, but only when data refresh ran during the assessment.
- Two assessments for the same supplier on the same day produce different scores with no explanation.
- Symlink resolution returns different paths depending on when during the run it is called (should only resolve once, at snapshot creation).

**Phase to address:**
Phase 3a (Introduce Snapshots & Adapter Shims) -- snapshot creation must resolve paths to versioned directories, not symlinks.

---

### Pitfall 8: Breaking CLI Backward Compatibility by Changing Error Semantics

**What goes wrong:**
The CLI currently calls `asyncio.run()` with the full pipeline logic. Errors propagate as Python exceptions and the CLI catches `SystemExit`, `KeyboardInterrupt`, and generic `Exception`. After refactoring, `SrmfService.run_assessment()` wraps errors in `SrmfError` subtypes (`ConfigurationError`, `ExternalServiceError`, `AssessmentExecutionError`). If the CLI adapter does not map these new exception types to the same exit behavior (error panel, exit code 1), users see raw tracebacks instead of the structured error output.

Worse: if `SrmfService` catches exceptions that the CLI previously handled (like `KeyboardInterrupt` propagating through the graph as `CancelledError`), the CLI loses the ability to display "Interrupted" and exit with code 130.

**Why it happens:**
The refactoring introduces a new error boundary (the service layer) between the CLI and the pipeline. If the service layer is too aggressive in wrapping or swallowing exceptions, the CLI loses its error-handling fidelity. If too permissive, raw internal exceptions leak to users.

**How to avoid:**
1. `SrmfService.run_assessment()` must never catch `KeyboardInterrupt` or `asyncio.CancelledError`. Let them propagate.
2. Define clear rules: `ConfigurationError` = exit code 1 with structured message. `ExternalServiceError` = exit code 1 with retry suggestion. `AssessmentExecutionError` = exit code 1 with partial data location.
3. CLI adapter maps `SrmfError` subtypes to `_print_error_block()` calls with appropriate context.
4. Test: run `srmf assess` with invalid API key, unreachable OpenSanctions, BrightData timeout. Compare error output before and after refactor.

**Warning signs:**
- `srmf assess` shows Python traceback instead of the red error panel.
- Ctrl+C during assessment shows "AssessmentExecutionError" instead of "Interrupted".
- Exit codes change from 1/130 to 0 or 2.

**Phase to address:**
Phase 4 (Public API / Service Extraction) -- when moving graph orchestration from `cli.py` to `SrmfService`.

---

### Pitfall 9: LangGraph Stream Writer Breaking on Provider Refactoring

**What goes wrong:**
The current observability system uses `langgraph.config.get_stream_writer()` inside `create_emit()` (called from every agent wrapper). This works because the agents run inside a LangGraph graph invoked via `graph.astream()`. After refactoring, if `SrmfService.run_assessment()` constructs the graph differently, or if event emission moves to the `EventSink` protocol, the `get_stream_writer()` call may fail with `RuntimeError` (no stream writer in context) or the two event systems (stream writer + EventSink) may fire duplicate events.

**Why it happens:**
`get_stream_writer()` is a context-sensitive LangGraph API that only works within a graph execution context. If `EventSink` is introduced alongside (not replacing) stream writers, events are emitted twice -- once via `custom` stream mode and once via `EventSink.emit()`. The CLI adapter consumes `custom` stream events; the platform adapter consumes `EventSink` events. If both are active, the platform gets duplicates.

**How to avoid:**
1. In Phase 5, `EventSink` replaces `create_emit()` entirely. The typed events become the single source of truth.
2. CLI adapter subscribes to `EventSink` and renders with Rich -- it no longer reads raw `custom` stream events.
3. If keeping `astream(stream_mode=["updates", "custom"])` for CLI, the CLI's `EventSink` implementation emits events via the stream writer internally.
4. Do not run both systems simultaneously. Choose one canonical event path.

**Warning signs:**
- CLI shows each tool call twice in the agent log.
- Platform SSE stream emits duplicate `tool_called` events.
- `get_stream_writer()` raises `RuntimeError` in tests that invoke `SrmfService.run_assessment()` without LangGraph streaming context.

**Phase to address:**
Phase 5 (Events & Errors) -- when introducing `EventSink` protocol.

---

### Pitfall 10: pyproject.toml Package Data Not Including JSON Config Files

**What goes wrong:**
SRMF ships default config files (`srmf/conf/risk_framework.json`, `srmf/conf/source_catalog.json`, `srmf/conf/prompts.json`) as package data. If `pyproject.toml` does not correctly include these via `[tool.setuptools.package-data]`, a `pip install srmf` results in a package where `FileConfigProvider` cannot find its default config files. The error only appears when running as an installed package (not in editable mode, where the source tree is the package).

**Why it happens:**
Editable installs (`pip install -e .`) symlink to the source tree, so all files are accessible regardless of `package-data` configuration. A real install (from git, from wheel) only includes files explicitly listed in `package-data`. This means the developer never sees the error during development.

**How to avoid:**
1. `[tool.setuptools.package-data]` must include `srmf = ["conf/*.json"]`.
2. Test with a non-editable install: `pip install .` in a fresh venv, then `python -c "from srmf.providers.file_config import FileConfigProvider; ..."`.
3. Use `importlib.resources` (Python 3.9+) to locate package data files instead of `Path(__file__).parent / "conf"`. This works correctly for both editable and installed packages, and handles zip-installed packages.
4. After any change to `pyproject.toml`, reinstall with `pip install -e .` to refresh the build metadata.

**Warning signs:**
- `FileNotFoundError: srmf/conf/risk_framework.json` when running from an installed package.
- Tests pass in CI (editable install) but platform deployment fails (wheel install).
- `pip show -f srmf` output does not list `conf/risk_framework.json`.

**Phase to address:**
Phase 1 (Packaging & Settings) -- set up `pyproject.toml` correctly from the start.

---

## Technical Debt Patterns

Shortcuts that seem reasonable but create long-term problems.

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Keep `config.py` as a compatibility shim that reads from `SrmfSettings` instance | Avoids touching 8+ importers immediately | Every module still imports from `config.py`, creating confusion about which is canonical | Phase 1 only -- must migrate all importers by Phase 2 end |
| `LegacyDataStoreAdapter` bridging old and new interfaces | Tools keep working during migration | Two live code paths to the same data; adapter masks incomplete migration | Phase 3a-3b only -- must be removed in Phase 3c, never shipped |
| Typed methods on `AssessmentStore` only for known artifacts, keep `persist/fetch` for extensibility | Avoids over-specifying the protocol | Platform team must reverse-engineer collection schemas from tool source code | Acceptable if documented; add schema docs to protocol |
| Keep `UsageTracker` as mutable dataclass on `PipelineState["metadata"]` | No refactoring needed, works today | Not thread-safe for concurrent graph branches (adverse_media + disclosure run in parallel) | Acceptable for v1.0 if both branches record to tracker sequentially (LangGraph ensures this via GIL + async serialization) |
| `from_env()` classmethod on `SrmfSettings` | Convenient for CLI | Encourages env-var-based config in contexts where explicit construction is better | Only in CLI bootstrap -- never imported by library consumers |

## Integration Gotchas

Common mistakes when connecting SRMF providers to external systems.

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| `PostgresAssessmentStore` | Serializing `FindingRecord` as a JSON blob in a single column | Decompose into `findings` + `finding_themes` tables per the 3NF schema. The `persist("findings", key, data)` call passes a dict -- the store must know the dict is a `FindingRecord` and extract `theme_tags` into a junction table. |
| `PlatformConfigProvider` | Reading config from DB on every `create_snapshot()` call without caching | Create snapshot once per run (already the design). But also: validate config compatibility at snapshot creation, not at first use deep in the scoring pipeline. |
| `MountedReferenceDataProvider` | Resolving `active` symlink to get the path, then reading files later | Resolve the symlink to its target versioned directory at snapshot time. Store the resolved path in `ReferenceDataSnapshot.resolved_paths`. Never follow `active` after snapshot creation. |
| `PlatformLlmProvider` | Sharing LLM instances across tenants with different API keys | Each `SrmfService` instance should get its own `LlmProvider` with tenant-specific credentials. Never cache LLM instances at module level. |
| `EventSink` -> SSE | Emitting events synchronously and blocking the graph execution | `EventSink.emit()` should be non-blocking. Queue events and let a separate task flush them to SSE. If the SSE consumer is slow, drop events rather than blocking the pipeline. |
| ARQ task wrapper | Calling `SrmfService.run_assessment()` without passing an `event_sink` | Assessment completes but no progress events reach the frontend. The task wrapper must construct an `EventSink` that bridges to the platform's SSE channel and pass it to `run_assessment()`. |

## Performance Traps

Patterns that work at small scale but fail as usage grows.

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| `FileAssessmentStore` with thousands of run directories | Slow directory listing, inode exhaustion | Use date-partitioned subdirectories (`2026/03/24/{run_id}/`) or switch to DB store | >10K assessments on a single volume |
| Loading all UK Modern Slavery CSVs (87MB) into memory per run | Memory spike on every assessment start | Load once into `ReferenceDataProvider` at service initialization, share immutable snapshot across runs | >5 concurrent workers on a memory-constrained host |
| Creating a new `httpx.AsyncClient` per assessment run | Connection pool thrashing, DNS re-resolution, TLS handshake overhead | Share the HTTP client across runs (it is stateless). Inject one per `SrmfService` instance, not per run. | >10 concurrent assessments |
| BrightData MCP client reconnection per run | SSE/WebSocket setup overhead (2-5s) per assessment | Keep MCP client alive across runs. Circuit breaker should be per-client, not per-run. | Back-to-back assessments in a worker |
| Sanctions XML parsing (170MB, 4 files) on every assessment | 10-20s parse time per run | Parse once at reference data snapshot creation, cache the parsed index. Or: pre-build search indices in the data refresh job. | >3 concurrent assessments each parsing XML |

## Security Mistakes

Domain-specific security issues beyond general web security.

| Mistake | Risk | Prevention |
|---------|------|------------|
| `SrmfSettings.from_env()` called by library consumers, loading platform's `.env` | Platform secrets (DB password, Redis URL) overwritten by SRMF defaults if SRMF `.env` exists on disk | `from_env()` must only be called by CLI. Library consumers construct `SrmfSettings(...)` directly. `load_dotenv()` should never be called inside the library package. |
| `AssessmentStore` accepting arbitrary `collection` names | If collection names come from user input (they don't currently, but the protocol allows it), path traversal in `FileAssessmentStore` (e.g., `collection="../../etc"`) | Validate collection names against an allowlist: `{"findings", "identified_persons", "page_cache"}`. Reject unknown collections. |
| API keys in `SrmfSettings` logged or serialized | If `SrmfSettings` is included in error details, assessment metadata, or event payloads, API keys leak | Mark sensitive fields with `repr=False` on the dataclass. Never include `SrmfSettings` in `AssessmentResult` or events. Only include `config_snapshot_id` (a hash). |
| Run-scoped directories writable by all workers | One worker reads another worker's findings before they are complete | Use file locking or ensure each worker only writes to its own `run_id` directory. Platform DB store avoids this entirely via row-level isolation. |

## UX Pitfalls

Common user experience mistakes when refactoring CLI behavior.

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Changing the Rich progress display format during refactor | Users who parse CLI output programmatically break | Preserve the same visual structure. Only change the internal wiring (EventSink -> Rich adapter instead of raw stream events -> Rich). |
| Removing `--verbose` flag behavior when switching to EventSink | Users lose agent reasoning logs they depend on for debugging | EventSink must emit the same detail level as the current `create_emit()` system. CLI adapter maps events to the same Rich log panel. |
| Report file paths changing from `data/assessments/` to `data/assessments/{run_id}/` | Existing scripts that look for `*_YYYY-MM-DD.md` break | Keep CLI writing to the same location as today. Run-scoped directories are internal to the store; CLI report output path is a separate concern. |
| `pip install srmf` failing because `python-dotenv` is no longer a dependency | Users who installed via requirements.txt get a different dep set than pyproject.toml | If `load_dotenv` is still used in CLI bootstrap, keep `python-dotenv` as a dependency (or in `[project.optional-dependencies] cli`). |

## "Looks Done But Isn't" Checklist

Things that appear complete but are missing critical pieces.

- [ ] **Settings extraction:** `config.py` has no `load_dotenv()` or `os.environ` calls -- but did you check `store/base.py` line 8 (`from srmf.config import GRAPH_MAX_ITERATIONS`)? This creates a transitive import-time dependency on config values.
- [ ] **Provider injection:** All agents use `llm_factory` -- but did you check the 7 `_build_fallback` functions that import `get_llm` directly? Grep: `from srmf.llm import get_llm` in `srmf/agents/`.
- [ ] **Run isolation:** `FileAssessmentStore` uses `{run_id}` directories -- but did you remove `clear_run_state()` from the `DataStore` protocol? Its existence implies callers still expect global wipe semantics.
- [ ] **EventSink wiring:** `SrmfService` accepts `event_sink` parameter -- but do agents actually emit to it? Check that `create_emit()` is replaced, not just coexisting.
- [ ] **Package data:** `pyproject.toml` lists `srmf = ["conf/*.json"]` -- but did you test with `pip install .` (not `-e .`)? Editable installs mask missing package data.
- [ ] **Protocol conformance:** `FileConfigProvider` implements `ConfigProvider` protocol -- but did you run mypy? `Protocol` checking is static only; `isinstance()` does not verify method signatures.
- [ ] **HTTP client lifecycle:** `httpx.AsyncClient` is injected -- but who calls `aclose()` on it? If the platform creates the client, the platform must close it. If SRMF creates it (for CLI), SRMF must close it. Missing `aclose()` causes "Unclosed client session" warnings.
- [ ] **Snapshot auditability:** `AssessmentResult` includes `config_snapshot_id` -- but does the snapshot hash actually change when framework weights change? Verify the hash function covers all mutable fields.
- [ ] **Test coverage of new paths:** Provider unit tests exist -- but do integration tests exercise the full path through `SrmfService.run_assessment()` with mock providers? Unit tests can pass while integration is broken.

## Recovery Strategies

When pitfalls occur despite prevention, how to recover.

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Import-time side effects poisoning host env | LOW | Remove `load_dotenv()`, release patch version. Platform re-deploys. No data loss. |
| Cross-run state contamination via singletons | MEDIUM | Identify affected assessments from logs (concurrent run_ids). Re-run affected assessments. Wrap singletons in provider instances. |
| Agent fallback bypassing DI | LOW | Fix 7 `_build_fallback` functions. No data impact -- fallback only fires on primary model failure. |
| asyncio.Lock in wrong event loop | LOW | Move Lock creation to lazy init. Only affects BrightData tools under concurrent load. |
| Incomplete DataStore migration (dual write paths) | HIGH | Audit all tool files. Identify which wrote to old path. Migrate stranded data. High effort because data may be split across old and new paths. |
| AssessmentStore protocol too generic for SQL | MEDIUM | Document collection schemas. Platform team writes mapping layer. No SRMF code change needed. |
| Config snapshot referencing cleaned-up data | MEDIUM | Add 24-hour retention policy for versioned data directories. Re-run affected assessments. |
| CLI error semantics changed | LOW | Map new exception types to existing error display. Patch release. |
| Duplicate events (stream writer + EventSink) | LOW | Remove one event path. Choose EventSink as canonical. |
| Package data missing from wheel | LOW | Fix `pyproject.toml`, rebuild wheel, re-deploy. |

## Pitfall-to-Phase Mapping

How roadmap phases should address these pitfalls.

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Import-time side effects | Phase 1 | `python -c "import os; pre=dict(os.environ); import srmf; post=dict(os.environ); assert pre==post"` |
| Global singleton contamination | Phase 2 | Concurrent assessment test: two runs with different supplier names produce independent results |
| Agent fallback bypassing DI | Phase 2 | `grep -r "from srmf.llm import" srmf/agents/` returns zero results |
| asyncio.Lock wrong event loop | Phase 2 | Concurrent BrightData test under `asyncio.run()` does not raise RuntimeError |
| Incomplete DataStore migration | Phase 3b -> 3c gate | `LegacyDataStoreAdapter` methods raise `NotImplementedError`; all tests still pass |
| AssessmentStore too generic | Phase 3a | Protocol docstring documents all collection names and their expected dict schemas |
| Config snapshot referencing cleaned data | Phase 3a | Assessment completes successfully when data refresh runs mid-assessment |
| CLI error semantics changed | Phase 4 | `srmf assess` with bad API key shows same error panel format as pre-refactor |
| Duplicate events | Phase 5 | Event count in test matches expected (no duplicates); `get_stream_writer()` not called outside CLI path |
| Package data missing | Phase 1 | `pip install .` in clean venv, then `python -c "from srmf.providers.file_config import FileConfigProvider"` succeeds |

## Sources

- [Why load_dotenv() Is an Anti-Pattern (DEV Community)](https://dev.to/proteusiq/trending-anti-pattern-loading-environments-j55) -- confirmed import-time side effect risks
- [Are You Making These Critical Mistakes with Python Singletons? (Leocon)](https://www.leocon.dev/blog/2025/06/are-you-making-these-critical-mistakes-with-python-singletons/) -- concurrency and async singleton pitfalls
- [LangGraph InjectedState Issue #6241](https://github.com/langchain-ai/langgraph/issues/6241) -- InjectedState validation problems
- [LangGraph Runtime Docs](https://docs.langchain.com/oss/python/langchain/runtime) -- Runtime context for tool DI
- [LangGraph Inject Runtime into tools Issue #5990](https://github.com/langchain-ai/langgraph/issues/5990) -- runtime dependency injection patterns
- [Setuptools Data Files Support](https://setuptools.pypa.io/en/latest/userguide/datafiles.html) -- package-data configuration
- [Python asyncio.Lock event loop pitfalls (sanic issue #1388)](https://github.com/huge-success/sanic/issues/1388) -- Lock created in wrong event loop
- [Python Asyncio Footguns (Ryan C)](https://ryanc118.medium.com/python-asyncio-and-footguns-8ebdb4409122) -- async primitive lifecycle issues
- [Python Protocols and Structural Subtyping (Real Python)](https://realpython.com/python-protocol/) -- Protocol runtime checking limitations
- Actual codebase analysis: `srmf/config.py`, `srmf/llm.py`, `srmf/http.py`, `srmf/tools/brightdata_mcp.py`, `srmf/store/__init__.py`, `srmf/agents/*.py`, `srmf/cli.py`, `srmf/observability.py`
- Integration plan: `docs/INTEGRATION_PLAN.md` -- architecture, protocols, phasing, change inventory

---
*Pitfalls research for: SRMF v2.0 Integration Readiness refactoring*
*Researched: 2026-03-24*
