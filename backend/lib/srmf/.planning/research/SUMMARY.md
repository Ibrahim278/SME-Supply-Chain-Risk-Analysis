# Project Research Summary

**Project:** SRMF v2.0 Integration Readiness
**Domain:** Python library extraction — converting a standalone CLI pipeline into an injectable, pip-installable package
**Researched:** 2026-03-24
**Confidence:** HIGH

## Executive Summary

SRMF v2.0 is a library extraction milestone, not a feature milestone. The existing assessment pipeline — LangGraph graph, 24 tools, 7 ReAct agents, scoring and reporting — is functionally complete and must not change. What changes is the packaging and wiring layer: the pipeline must become importable by a platform process without poisoning its environment, and every external dependency (LLM, storage, config, HTTP, events) must be injectable rather than module-global. The established Python pattern for this class of problem is explicit constructor injection with `typing.Protocol` interfaces and default file-backed implementations for CLI mode. No new frameworks are needed; all structural additions are stdlib (`dataclasses`, `typing.Protocol`, `importlib.resources`, `pathlib`, `uuid`, `hashlib`).

The recommended approach is a strictly sequenced 6-phase migration. The ordering is forced by dependency: side-effect-free imports must be resolved first because every downstream module transitively imports `config.py`. Settings and protocols must exist before default implementations. Implementations must exist before the service layer can be extracted. Events and error taxonomy can be introduced in parallel with service extraction. The migration uses a `LegacyDataStoreAdapter` shim in the middle phases to avoid a single atomic 20-file commit that would be untestable and unreviewable. The shim is explicitly transitional and must be removed before the milestone is declared complete.

The primary risks are subtle contamination bugs rather than feature gaps. Import-time `load_dotenv()` silently overwrites platform credentials — this must be the very first thing fixed. Five module-level singletons (LLM cache, HTTP client, BrightData MCP client, store, failed domains) create cross-run state that corrupts concurrent assessments. Seven agent fallback paths hard-import `get_llm()` directly, bypassing dependency injection. Snapshot paths that resolve symlinks too late can hit file-not-found races when data refresh runs mid-assessment. Each pitfall has a specific verification test that must pass before the corresponding phase is declared complete.

## Key Findings

### Recommended Stack

The existing locked stack (LangGraph 1.1.2, LangChain 1.2.x, Pydantic 2.12.5, httpx 0.28.1, Click 8.3.1, Rich 14.3.3) is not re-evaluated. All structural additions for v2.0 are stdlib-only. The one new build artifact is `pyproject.toml` using `setuptools >=68.0` (already in the Python 3.12 toolchain, zero added cost). `importlib.resources.files()` replaces `Path(__file__).parent / "conf"` for package data access, which is the critical difference between editable and wheel installs. `pydantic-settings` is explicitly ruled out for `SrmfSettings` because it auto-reads env vars on construction — the exact behavior being eliminated.

**Core technologies:**
- `setuptools >=68.0`: build backend — already in toolchain, handles `package-data` for JSON config files with zero extra dependencies
- `typing.Protocol` (stdlib): all provider interfaces — structural subtyping lets platform implement contracts without subclassing SRMF internals
- `@dataclass` (stdlib): settings, events, snapshots, request/response models — zero import overhead on hot path
- `importlib.resources.files()` (stdlib): package data access — works in editable, wheel, and zip installs; `Path(__file__).parent` does not
- `hashlib.sha256` (stdlib): snapshot ID generation — hex digest of serialized config produces audit-trail IDs with no library needed
- `copy.deepcopy()` (stdlib): snapshot immutability — `frozen=True` on a dataclass does not make nested dicts immutable; deep copy is required at snapshot creation time

### Expected Features

All v1.0 deliverables are table-stakes features: without any one of them, the platform either cannot import SRMF safely or cannot run concurrent assessments safely. There is no optional subset for v1.0.

**Must have (table stakes — v1.0):**
- Zero side-effect imports — `import srmf` must not modify `os.environ`; blocks all platform integration if missing
- `SrmfSettings` dataclass — platform controls all ~40 config values explicitly; `from_env()` classmethod for CLI only
- Protocol-based interfaces (7 protocols) — `ConfigProvider`, `PromptProvider`, `ReferenceDataProvider`, `AssessmentStore`, `LlmProvider`, `BrightDataClient`, `EventSink`
- Default provider implementations (6 defaults) — CLI must keep working; wraps existing file/singleton code behind protocols
- Config/prompt snapshots frozen per-run — mid-assessment config change must not corrupt scores; required for auditability
- Reference data versioned manifests — concurrent refresh + assessment must not produce file-not-found races
- Run-scoped `FileAssessmentStore` — concurrent assessments write to `data/assessments/{run_id}/`, not shared singleton paths
- `RunContext` carrying snapshots through graph — single per-run object threading `run_id` + frozen snapshots into `ToolDeps`
- Tool dependency rewiring (13 tool files) — data access paths change, business logic unchanged
- `SrmfService.run_assessment()` — single public async method, platform's only entry point
- Typed `AssessmentRequest` / `AssessmentResult` — `AssessmentResult` is `frozen=True`
- Explicit error taxonomy — `SrmfError` → `ConfigurationError`, `ExternalServiceError`, `AssessmentExecutionError`
- CLI preserved as thin adapter — existing `srmf assess` must produce identical output post-refactor
- `pyproject.toml` packaging — platform installs via `pip install "srmf @ git+ssh://...@v2.0.0"`

**Should have (differentiators — v1.x, after basic integration is validated):**
- Typed event stream via `EventSink` — platform bridges to SSE; CLI bridges to Rich; triggers when platform starts building progress UI
- Audit trail metadata in `AssessmentResult` — `config_snapshot_id`, `reference_data_versions`, `run_metadata`; triggers when compliance reporting is needed
- Schema versioning on events/results — `schema_version: "1"` field; ships alongside events
- Cancellation support — let `CancelledError` propagate, emit `RunCancelled` event; triggers when ARQ job cancellation is needed
- CLI event rendering with Rich — same detail as current `create_emit()`; ships alongside `EventSink`

**Defer (v2+):**
- Cooperative cancellation token (mid-node shutdown)
- Sector-specific provider plugins
- Multi-tenant config isolation

### Architecture Approach

The v2.0 architecture is a boundary restructuring, not a rewrite. The LangGraph graph topology, node names, edges, conditional routing, `PipelineState` TypedDict, `ToolResult` envelope, `ToolBase` ABC, and all tool business logic are preserved without change. What changes is the parameter types flowing into these components: `store: DataStore` becomes `deps: ToolDeps` with `run_context` and `assessment_store`; `llm_factory` becomes `llm_provider`; module-level singletons become injected instances. The migration uses a `LegacyDataStoreAdapter` shim (Phase 3a) to bridge old and new interfaces, allowing tool migration one file at a time rather than atomically.

**Major components:**
1. `srmf/settings.py` — `SrmfSettings` dataclass; zero side effects on import; `from_env()` classmethod for CLI only
2. `srmf/interfaces.py` — all 7 `typing.Protocol` definitions; the complete integration surface in one file
3. `srmf/exceptions.py` — `SrmfError` hierarchy; 3 exception classes covering configuration, external service, and execution failures
4. `srmf/events.py` — 11 typed event dataclasses; `AssessmentEvent` base with `run_id`, `timestamp`, `event_type`, `schema_version`
5. `srmf/providers/` — 6 default implementations wrapping existing file/singleton code behind their respective protocols
6. `srmf/run_context.py` — `RunContext` dataclass; carries `run_id` + 3 frozen snapshots from `SrmfService` through graph into `ToolDeps`
7. `srmf/service.py` — `SrmfService`; single `async def run_assessment(request, event_sink) -> AssessmentResult`; the only public API
8. `pyproject.toml` — at repo root; `[tool.setuptools.package-data]` includes `srmf/conf/*.json`; `[project.scripts]` exposes `srmf` CLI entry point

### Critical Pitfalls

1. **Import-time `load_dotenv()` poisoning host environment** — `config.py` line 8 mutates `os.environ` on any `import srmf`; 8 modules transitively import it. Fix in Phase 1 before anything else. Verification: `python -c "import os; pre=dict(os.environ); import srmf; post=dict(os.environ); assert pre==post"`.

2. **Five global singletons creating cross-run state contamination** — LLM cache, HTTP client, BrightData MCP client, store singleton, failed domains set persist across runs in a long-lived worker process. One run's circuit breaker failure blocks another; `clear_run_state()` wipes a concurrent run's findings. Wrap all five behind provider instances in Phase 2. Eliminate `clear_run_state()` via run-scoped directories.

3. **Seven agent fallback paths bypassing dependency injection** — all 7 agent files contain `_build_fallback` functions that do `from srmf.llm import get_llm` directly, bypassing `llm_factory`. After Phase 2, these fallbacks use wrong API keys in multi-tenant scenarios. Post-Phase-2 grep check: `from srmf.llm import get_llm` in `srmf/agents/` must return zero hits.

4. **Snapshot paths referencing symlinks instead of versioned directories** — if `ReferenceDataSnapshot.resolved_paths` points to the `active` symlink rather than its target, a data refresh can atomically swap the symlink mid-assessment and leave the running pipeline pointing at a deleted directory. Resolve to versioned directory at snapshot creation time; never follow `active` again.

5. **`LegacyDataStoreAdapter` masking incomplete migration** — the adapter is a transitional tool, not a feature. If it stays permanently, two live code paths write to different locations silently. Removal gate in Phase 3c: make adapter methods raise `NotImplementedError`, run full test suite, require zero failures before deletion.

6. **`asyncio.Lock()` created before event loop** — when wrapping `brightdata_mcp.py` into `DefaultBrightDataClient`, creating the lock in `__init__` produces a `RuntimeError` on the second concurrent lock acquisition only. Preserve the existing lazy-init pattern from the current `_get_init_lock()` helper.

## Implications for Roadmap

The phase structure is forced by dependency — each phase creates the preconditions for the next. The integration plan in `docs/INTEGRATION_PLAN.md` already specifies 6 phases and this ordering is confirmed by research.

### Phase 1: Packaging and Settings

**Rationale:** Must come first because `config.py`'s import-time `load_dotenv()` and env reads make the package unsafe to import anywhere. Until this is fixed, no platform integration is possible and no subsequent phase can be validated in a realistic context. `pyproject.toml` is independent and risk-free — ships first. Settings extraction is the prerequisite for every provider.
**Delivers:** Safe `import srmf` (no env mutation), `SrmfSettings` dataclass, `pyproject.toml` with correct package data
**Addresses:** Zero side-effect imports, `SrmfSettings` dataclass, `pyproject.toml` packaging
**Avoids:** Import-time side-effect pitfall (Pitfall 1), package data missing from non-editable install (Pitfall 10)

### Phase 2: Injectable Providers

**Rationale:** Before the monolithic `DataStore` can be split (Phase 3), the global singletons it depends on (LLM, HTTP, BrightData) must be wrapped behind provider instances. This phase also fixes the agent fallback DI bypass. Protocols must be defined here because all subsequent implementations depend on them.
**Delivers:** 7 `typing.Protocol` interfaces in `interfaces.py`, 6 default provider implementations in `providers/`, global singletons eliminated
**Addresses:** Protocol-based interfaces, default provider implementations, LLM injection
**Avoids:** Global singleton contamination (Pitfall 2), agent fallback bypassing DI (Pitfall 3), `asyncio.Lock` wrong event loop (Pitfall 4)

### Phase 3a: Snapshots and Adapter Shim

**Rationale:** Config/prompt/reference data snapshots must be built before the monolithic `DataStore` is split, because tools currently reading `store.risk_framework()` need somewhere else to read from. The `LegacyDataStoreAdapter` bridges old call sites to new providers, enabling incremental per-file migration in Phase 3b instead of an untestable atomic commit.
**Delivers:** 3 frozen snapshot types (`AssessmentConfigSnapshot`, `PromptSnapshot`, `ReferenceDataSnapshot`), `LegacyDataStoreAdapter` shim, `RunContext` dataclass, `AssessmentStore` protocol with documented collection schemas
**Addresses:** Config/prompt snapshots, reference data versioned manifests, `RunContext`
**Avoids:** Snapshot paths referencing live symlinks (Pitfall 7), `AssessmentStore` too generic for SQL adapters (Pitfall 6)

### Phase 3b: Tool and Agent Call Site Migration

**Rationale:** With the adapter shim in place, each of the 13 tool files and 6 agent wrappers can be migrated individually and tested after each change. Business logic is untouched; only data access paths change.
**Delivers:** All 13 tool files reading from `run_context.config_snapshot` and `assessment_store` instead of monolithic `DataStore`; all 6 agent wrappers using `llm_provider` instead of raw singletons; `FileAssessmentStore` writing to `data/assessments/{run_id}/`
**Addresses:** Tool dependency rewiring, run-scoped `FileAssessmentStore`
**Avoids:** Leaking DataStore references during incremental migration (Pitfall 5)

### Phase 3c: Remove Legacy DataStore

**Rationale:** The `LegacyDataStoreAdapter` is transitional. Removing it while all tests pass is the verification gate that Phase 3b is complete. `DataStore` ABC, adapter, and `get_store()`/`set_store()` are deleted. Any remaining import becomes a compile-time error.
**Delivers:** Clean codebase with no `DataStore` references; run isolation is structural (directory per run_id), not procedural
**Verifies:** Zero `store.risk_framework()` / `store.cpi()` grep hits; adapter removal causes no test failures

### Phase 4: Public API (SrmfService Extraction)

**Rationale:** `SrmfService` can only be built after Phase 3c because it must construct providers and `RunContext`, wire them into the graph, and handle result assembly — all of which depend on the new provider and snapshot interfaces being stable. CLI becomes a thin adapter in this phase.
**Delivers:** `srmf/service.py` with `SrmfService.run_assessment(request, event_sink) -> AssessmentResult`, typed `AssessmentRequest` and `AssessmentResult`, `srmf/exceptions.py` with 3-class error taxonomy, CLI refactored to thin adapter
**Addresses:** `SrmfService` entry point, typed request/response models, error taxonomy, CLI as thin adapter
**Avoids:** CLI error semantics changed (Pitfall 8)

### Phase 5: Events and Errors

**Rationale:** `EventSink` can be partially developed in parallel with Phase 4 (protocol definition, event model creation) but final wiring into agent wrappers and `SrmfService` depends on `SrmfService` existing. Must replace `create_emit()` / `get_stream_writer()` entirely — not coexist alongside it. Two active event paths produce duplicate events.
**Delivers:** `srmf/events.py` with 11 typed event dataclasses, `EventSink` protocol replacing `create_emit()` throughout, Rich CLI adapter for events, schema versioning fields
**Addresses:** Typed event stream, cancellation support, audit trail metadata, schema versioning
**Avoids:** Duplicate events from stream writer + EventSink coexisting (Pitfall 9)

### Phase 6: Testing, Compatibility, and Documentation

**Rationale:** End-to-end integration tests validate that all phases compose correctly. Compatibility verification confirms CLI produces identical output before and after. Package data must be verified via non-editable install — editable installs mask missing package data.
**Delivers:** Integration test suite exercising `SrmfService.run_assessment()` with mock providers, CLI output parity verification, `pip install .` (non-editable) verification, public API documentation
**Verifies:** All pitfall verification tests pass; `srmf assess` output unchanged; `pip show -f srmf` lists `conf/*.json`

### Phase Ordering Rationale

- **Phase 1 must be first** because the import-time side effect blocks everything; no realistic testing is possible until `config.py` is clean.
- **Phase 2 before Phase 3** because the new provider instances (LLM, HTTP, BrightData) are prerequisites for the new provider implementations; `FileReferenceDataProvider` follows the same injection pattern established here.
- **Phase 3a before 3b** because the adapter shim is what makes incremental per-file migration possible; without it, Phase 3b requires a single atomic commit across 20+ files.
- **Phase 3c before Phase 4** because `SrmfService` depends on stable provider and snapshot interfaces; having the legacy `DataStore` alive creates ambiguity about which path is authoritative for any given data.
- **Phase 5 after Phase 4** because event wiring into `SrmfService` requires `SrmfService` to exist; protocol and model definitions in `events.py` and `interfaces.py` can start during Phase 4.
- **Phase 6 last** because it validates the composition of all prior phases and the one pitfall it catches (missing package data in wheel) only appears after the packaging work in Phase 1 is complete.

### Research Flags

Phases with standard patterns (skip research-phase during planning):
- **Phase 1:** `pyproject.toml` with setuptools is thoroughly documented; `importlib.resources` has stable stdlib docs; `@dataclass` is trivial.
- **Phase 2:** `typing.Protocol` is stdlib with clear semantics; constructor injection is established Python idiom; existing code is the implementation reference.
- **Phase 3c:** Purely mechanical deletion; no new patterns introduced.
- **Phase 6:** Standard test patterns; `pip install .` + import verification is mechanical.

Phases likely needing deeper research during planning:
- **Phase 3a:** `LegacyDataStoreAdapter` design — the exact interface boundary between old and new must be designed carefully to avoid masking incomplete migration. The integration plan specifies the intent but the shim method list needs to be verified against current `DataStore` call sites.
- **Phase 3b:** Tool migration scope — 13 tool files with varying levels of coupling to `DataStore`. Each file should be assessed for unexpected coupling before migration starts. The integration plan's change inventory has not been verified against current code state.
- **Phase 4:** `SrmfService` orchestration — extracting `_run_assessment()` from `cli.py` requires preserving all error handling, pre-compute short-circuit logic, and graph streaming. This is the highest-complexity phase and benefits from a detailed plan before coding.
- **Phase 5:** Event replacement strategy — the transition from `get_stream_writer()` / `create_emit()` to `EventSink` must be designed so the CLI's Rich display works identically. The mapping from ad-hoc dict events to typed dataclasses needs to be specified explicitly.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All versions verified against installed packages via `pip show`. All additions are stdlib — no version uncertainty. `pyproject.toml` patterns verified against official setuptools docs. |
| Features | HIGH | Feature set derived from `docs/INTEGRATION_PLAN.md` (primary source) plus cross-referenced with actual codebase state. Feature dependencies verified against code import graph. |
| Architecture | HIGH | Architecture derived from direct analysis of 30+ source files plus `docs/INTEGRATION_PLAN.md`. LangGraph state management patterns confirmed from existing working production code. All component boundaries validated against current implementation. |
| Pitfalls | HIGH | Pitfalls verified against actual codebase (grep counts, line numbers cited). Async pitfalls verified against Python docs and community reports. Integration plan's phase count error (says 3 agent files with fallback bypass, actual count is 7) caught via direct code analysis. |

**Overall confidence:** HIGH

### Gaps to Address

- **Tool migration scope (Phase 3b):** The integration plan lists 13 tool files but some may have additional coupling to `DataStore` not captured in the high-level inventory. Recommend a file-by-file grep for `DataStore` method calls before Phase 3b planning begins.
- **`AssessmentStore` collection schemas:** The protocol's generic `persist/fetch/all` interface requires documentation of exactly 3 collections (`findings`, `identified_persons`, `page_cache`) and their expected dict shapes so platform SQL adapters can be implemented correctly. This documentation must be written as part of Phase 3a, not deferred.
- **UK Modern Slavery CSV memory cost:** 87MB if `FileReferenceDataProvider` loads this eagerly per run. The correct approach is loading once at provider initialization and sharing the immutable snapshot across runs. The exact loading strategy should be decided during Phase 3a planning.
- **HTTP client lifecycle ownership:** The platform manages `httpx.AsyncClient` lifecycle in production, but the CLI must also manage it. The exact pattern for CLI `aclose()` needs to be confirmed in Phase 4 planning to avoid "Unclosed client session" warnings.

## Sources

### Primary (HIGH confidence)

- `docs/INTEGRATION_PLAN.md` — primary architecture source; all protocols, providers, events, errors, and phase ordering defined there; all claims cross-validated against actual codebase
- Direct codebase analysis of 30+ source files: `srmf/config.py`, `srmf/store/`, `srmf/tools/` (13 files), `srmf/agents/` (7 files), `srmf/cli.py`, `srmf/llm.py`, `srmf/http.py`, `srmf/observability.py`, `srmf/tools/brightdata_mcp.py`
- Python 3.12 stdlib documentation: `typing.Protocol` (PEP 544), `dataclasses`, `importlib.resources.files()`, `asyncio.Lock` lifecycle, `hashlib`, `copy.deepcopy`
- Installed package versions verified via `pip show`: langgraph 1.1.2, langchain-core 1.2.19, pydantic 2.12.5, pydantic-settings 2.13.1, httpx 0.28.1, click 8.3.1, rich 14.3.3

### Secondary (MEDIUM confidence)

- [Python Packaging User Guide](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) — `pyproject.toml` structure, `[project]` table, dependency specification
- [setuptools Data Files Support](https://setuptools.pypa.io/en/latest/userguide/datafiles.html) — `[tool.setuptools.package-data]` for JSON config files
- [PEP 544 — Protocols: Structural subtyping](https://peps.python.org/pep-0544/) — Protocol design rationale, `@runtime_checkable`
- [Architecture Patterns with Python: Service Layer](https://www.cosmicpython.com/book/chapter_04_service_layer.html) — service class extraction pattern
- [Structuring exceptions in Python](https://guicommits.com/how-to-structure-exception-in-python-like-a-pro/) — exception hierarchy design for libraries
- [Dependency Injection: a Python Way](https://www.glukhov.org/post/2025/12/dependency-injection-in-python/) — constructor injection pattern confirmation, Protocol-based DI best practices

### Tertiary (informational)

- [Why load_dotenv() Is an Anti-Pattern](https://dev.to/proteusiq/trending-anti-pattern-loading-environments-j55) — confirmed import-time side effect risks
- [Python asyncio footguns](https://ryanc118.medium.com/python-asyncio-and-footguns-8ebdb4409122) — async primitive lifecycle issues
- LangGraph issues #5990, #6241 — runtime context and InjectedState validation patterns
- [Statically enforcing frozen dataclasses](https://rednafi.com/python/statically-enforcing-frozen-dataclasses/) — ~2.4x instantiation overhead of `frozen=True` (negligible for one-per-run objects)
- [Are You Making These Critical Mistakes with Python Singletons?](https://www.leocon.dev/blog/2025/06/are-you-making-these-critical-mistakes-with-python-singletons/) — concurrency and async singleton pitfalls

---
*Research completed: 2026-03-24*
*Ready for roadmap: yes*
