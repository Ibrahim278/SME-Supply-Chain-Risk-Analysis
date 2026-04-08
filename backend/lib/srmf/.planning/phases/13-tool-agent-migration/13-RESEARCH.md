# Phase 13: Tool & Agent Migration - Research

**Researched:** 2026-03-25
**Domain:** DataStore-to-provider migration (tools, agents, CLI wiring, store removal)
**Confidence:** HIGH

## Summary

Phase 13 is the final DataStore elimination phase. All tools and agents currently reading config/reference data through `DataStore` must be rewired to read from `RunContext` snapshots and `AssessmentStore`, and the entire `store/` package must be deleted. The migration is wide (25 production files reference `DataStore`) but mechanical -- business logic stays identical, only the data access path changes.

The codebase is well-prepared. Phase 11 created all 7 Protocols and default provider implementations. Phase 12 created snapshot dataclasses (`AssessmentConfigSnapshot`, `PromptSnapshot`, `ReferenceDataSnapshot`, `RunContext`), the `FileAssessmentStore` in `providers/store.py`, and added `run_context: RunContext | None = None` to `ToolDeps`. All 717 tests pass. The migration follows the 4-plan structure decided in CONTEXT.md: ToolDeps evolution + config reads, reference data reads, mutable state, DataStore removal.

**Primary recommendation:** Follow the 4-plan ordering from D-04 through D-07, using `LegacyDataStoreAdapter` (Plan 1) as a safety net during incremental migration. Each plan migrates tools alongside their tests. The type aliases (`RiskFramework`, `SourceTrustCatalog`, `ScoringOutcome`, `PipelineInput`, etc.) must move from `store/base.py` to a surviving module before the store package can be deleted.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** ToolDeps carries `run_context: RunContext` (required, no longer optional) and `assessment_store: AssessmentStore`. The `store: DataStore` field is removed.
- **D-02:** Tools access config via `deps.run_context.config_snapshot.risk_framework`, reference data via `deps.run_context.reference_snapshot.cpi`, mutable state via `deps.assessment_store.persist()`.
- **D-03:** 1:1 swap for mutable state -- every `store.persist()`, `store.fetch()`, etc. maps to AssessmentStore.
- **D-04:** Plan 1: ToolDeps evolution + LegacyDataStoreAdapter + config reads migration.
- **D-05:** Plan 2: Reference data reads migration.
- **D-06:** Plan 3: Mutable state migration (findings writes, scoring writes, report, summarize page_cache, all 7 agent wrappers, pre_compute, prompts.py).
- **D-07:** Plan 4: DataStore removal + cleanup.
- **D-08:** LegacyDataStoreAdapter delegates to providers as safety net during transition.
- **D-09:** Agent wrappers take `assessment_store: AssessmentStore` instead of `store: DataStore`. build_graph() extracts from RuntimeServices.
- **D-10:** run_pre_compute takes `assessment_store: AssessmentStore` + `reference_data: ReferenceDataProvider`.
- **D-11:** Tools take specific typed deps in __init__, not generic store. Config tools get `config: AssessmentConfigSnapshot`. Reference data tools get `ref_data: ReferenceDataSnapshot`. Mutable state tools get `store: AssessmentStore`.
- **D-12:** prompts.py migrates from module-level cache to PromptSnapshot via RunContext.
- **D-13:** CLI does inline snapshot creation temporarily (until Phase 14 builds SrmfService).
- **D-14:** build_toolsets(deps: ToolDeps) extracts what each tool needs from ToolDeps.
- **D-15:** BrightData tools take `config: AssessmentConfigSnapshot` for source_trust_catalog access.
- **D-16:** SummarizeTool keeps ToolDeps constructor but internally splits store access.
- **D-17:** ScreenEntityTool takes `ref_data: ReferenceDataSnapshot | None` for UFLPA fallback.
- **D-18:** Delete entire store/ package. Type aliases move to appropriate modules.
- **D-19:** Tests migrate alongside their production code in each plan.

### Claude's Discretion
- Exact LegacyDataStoreAdapter implementation details
- Whether type aliases move to models.py, snapshots.py, or interfaces.py
- Internal caching strategies within tools after migration
- Plan sequencing and task breakdown within each plan
- Whether screening.py tests need special handling for UFLPA fallback path

### Deferred Ideas (OUT OF SCOPE)
None -- discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DATA-05 | All 10+ tools that read config/reference data via DataStore migrated to providers via ToolDeps; legacy DataStore removed | Complete migration inventory of 25 files documented in Architecture Patterns; tool dependency rewiring table maps every tool's current vs new data access; 4-plan structure covers all migration paths |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

- **Spike before implement:** Verify library APIs via throwaway scripts before trusting plan snippets
- **Pydantic models:** Use `srmf/tools/models.py` for tool I/O, `srmf/models.py` for shared domain models
- **Config access:** Use `srmf/config.py` for paths/endpoints -- never hardcode
- **Import verification:** Verify new modules import cleanly with `.venv/bin/python -c "from srmf.<module> import <thing>"`
- **SOLID + DRY principles** enforced
- **Tests must print results** when `--show-output` is passed
- **No Co-Authored-By** in commits (prepare-commit-msg hook strips them)
- **External AI reviewers** will scrutinize all code -- write clean the first time

## Standard Stack

No new libraries needed. This phase is a purely internal refactoring using existing stdlib and project infrastructure.

### Core (already in project)
| Library | Version | Purpose | Notes |
|---------|---------|---------|-------|
| Python stdlib | 3.12+ | dataclasses, typing, Protocol | Already used throughout |
| Pydantic | 2.x | ScoringOutcome, PipelineInput models | Already used, no changes |
| httpx | 0.27+ | Async HTTP client (unchanged) | Passed via ToolDeps |

### Key Project Modules (created in prior phases)
| Module | Purpose | Status |
|--------|---------|--------|
| `srmf/interfaces.py` | All 7 Protocol definitions including AssessmentStore | Complete |
| `srmf/snapshots.py` | RunContext, AssessmentConfigSnapshot, PromptSnapshot, ReferenceDataSnapshot | Complete |
| `srmf/providers/store.py` | FileAssessmentStore (run_id-isolated) | Complete |
| `srmf/providers/__init__.py` | RuntimeServices, build_default_services() | Complete |
| `srmf/providers/config.py` | FileConfigProvider with create_snapshot() | Complete |
| `srmf/providers/prompts.py` | FilePromptProvider with create_snapshot() | Complete |
| `srmf/providers/reference_data.py` | FileReferenceDataProvider with resolve_snapshot() | Complete |

## Architecture Patterns

### Complete Migration Inventory

**25 production files** reference `DataStore`. Categorized by migration path:

#### Category A: Config reads (Plan 1) -- 4 tools
| Tool File | Current Access | New Access |
|-----------|---------------|------------|
| `srmf/tools/scoring.py` (8 classes) | `store.risk_framework()`, `store.source_trust_catalog()`, `store.all("findings")` | `config: AssessmentConfigSnapshot` for framework/catalog; `store: AssessmentStore` for findings |
| `srmf/tools/source_catalog.py` | `store.source_trust_catalog()` | `config: AssessmentConfigSnapshot` for catalog |
| `srmf/tools/findings.py` (config parts) | `store.risk_framework()` for validation, `store.source_trust_catalog()` for metadata | `config: AssessmentConfigSnapshot` for both |
| `srmf/tools/brightdata.py` (2 classes) | `store.source_trust_catalog()` for tier tagging | `config: AssessmentConfigSnapshot` for catalog |

#### Category B: Reference data reads (Plan 2) -- 5 tools
| Tool File | Current Access | New Access |
|-----------|---------------|------------|
| `srmf/tools/country_indices.py` | `store.epi()`, `store.ituc()`, `store.gsi()`, `store.tip()` | `ref_data: ReferenceDataSnapshot` (resolve paths, load data) |
| `srmf/tools/cpi.py` | `store.cpi()` | `ref_data: ReferenceDataSnapshot` |
| `srmf/tools/forced_labor.py` | `store.ilab()`, `store.uflpa()` | `ref_data: ReferenceDataSnapshot` |
| `srmf/tools/modern_slavery.py` | `store.uk_modern_slavery()` | `ref_data: ReferenceDataSnapshot` |
| `srmf/tools/screening.py` | `store` for UFLPA curated fallback | `ref_data: ReferenceDataSnapshot | None` |

#### Category C: Mutable state (Plan 3) -- 12 files
| File | Current Access | New Access |
|------|---------------|------------|
| `srmf/tools/findings.py` (write parts) | `store.persist("findings", ...)`, `store.all("findings")` | `store: AssessmentStore` for persist/fetch/fetch_all |
| `srmf/tools/scoring.py` (write parts) | `store.save_scoring_outcome()`, `store.scoring_outcome()` | `store: AssessmentStore` |
| `srmf/tools/report.py` (2 classes) | `store.scoring_outcome()`, `store.entity_profile()`, `store.all("findings")`, `store.save_report()` | `store: AssessmentStore` |
| `srmf/tools/summarize.py` | `store.source_trust_catalog()`, `store.fetch("page_cache", ...)`, `store.persist("page_cache", ...)` | `config: AssessmentConfigSnapshot` for catalog; `store: AssessmentStore` for page_cache |
| `srmf/agents/pre_compute.py` | 7 ref data reads + 8 mutable writes | `assessment_store: AssessmentStore` + `reference_data: ReferenceDataProvider` |
| `srmf/agents/identity_agent.py` | `store.entity_profile()`, `store.all("identified_persons")` | `assessment_store: AssessmentStore` |
| `srmf/agents/scoring_agent.py` | `store.scoring_outcome()` | `assessment_store: AssessmentStore` |
| `srmf/agents/narrative_agent.py` | `store.report()`, `RenderSanctionsAlertTool(store=store)` | `assessment_store: AssessmentStore` |
| `srmf/agents/adverse_media_agent.py` | Uses `store` via AgentContext | `assessment_store: AssessmentStore` |
| `srmf/agents/disclosure_agent.py` | Uses `store` via AgentContext | `assessment_store: AssessmentStore` |
| `srmf/agents/gap_filler_agent.py` | `store.risk_framework()` for gap translation + store via AgentContext | `assessment_store: AssessmentStore` + config for framework |
| `srmf/agents/prompts.py` | Module-level `_prompts_cache` + file read | `PromptSnapshot` from `RunContext` |

#### Category D: Wiring + cleanup (Plans 1 + 4)
| File | Current State | Migration |
|------|--------------|-----------|
| `srmf/tools/deps.py` | `store: DataStore`, `run_context: RunContext | None` | Remove `store`, make `run_context` required, add `assessment_store: AssessmentStore` |
| `srmf/tools/registry.py` | `build_toolsets()` creates all tools with `store=store` | Extract config_snapshot, ref_snapshot, assessment_store from ToolDeps |
| `srmf/agents/graph.py` | `build_graph(store=store)` passes store to all agent wrappers | Extract assessment_store from RuntimeServices, pass to agent wrappers |
| `srmf/agents/runner.py` | `AgentContext` has `store: Any` | Change to `assessment_store: Any` |
| `srmf/agents/context.py` | `build_findings_summary(store: DataStore)` | Change to `build_findings_summary(store: AssessmentStore)` |
| `srmf/cli.py` | Constructs `FileDataStore`, calls `set_store()`, `clear_run_state()` | Inline snapshot creation, construct `FileAssessmentStore`, build `RunContext` |
| `srmf/store/__init__.py` | Exports `DataStore`, `FileDataStore`, `get_store()`, `set_store()` | Delete entire package |
| `srmf/store/base.py` | `DataStore` ABC + 14 type aliases | Move type aliases, delete ABC |
| `srmf/store/file_store.py` | `FileDataStore` implementation | Delete |

### Tool Constructor Pattern (D-11)

Each tool takes exactly the typed dependency it needs:

```python
# Config-only tools (Plan 1)
class GetScoringRulesTool:
    def __init__(self, config: AssessmentConfigSnapshot) -> None:
        self._config = config

    async def run(self, inp):
        rf = self._config.risk_framework  # Direct attribute access, no await
        ...

# Reference-data-only tools (Plan 2)
class CpiLookupTool:
    def __init__(self, ref_data: ReferenceDataSnapshot) -> None:
        self._ref_data = ref_data
        # Load data from resolved paths at construction or on first call

# Mutable-state tools (Plan 3)
class SaveFindingTool:
    def __init__(self, store: AssessmentStore) -> None:
        self._store = store

# Mixed tools (Plan 1/3)
class SummarizeTool:
    def __init__(self, deps: ToolDeps) -> None:
        self._config = deps.run_context.config_snapshot  # for source catalog
        self._store = deps.assessment_store  # for page_cache
        self._llm = deps.summarize_llm or deps.llm
        self._embeddings = deps.embeddings
```

### Type Alias Relocation Strategy

`store/base.py` contains 14 classes that other modules depend on:
- **Pydantic models:** `ScoringOutcome`, `PipelineInput` -- move to `srmf/models.py` (already hosts domain models per CLAUDE.md convention)
- **Accessor classes:** `RiskFramework`, `SourceTrustCatalog`, `CpiData`, `EpiIndex`, `ItucIndex`, `GsiIndex`, `TipIndex`, `WgiIndex`, `ChildLaborIndex`, `UflpaData`, `IlabData`, `ModernSlaveryUkData` -- these are data wrapper classes used by both providers and snapshots. Move to `srmf/store/base.py` content into a new location. Best option: keep them in a dedicated `srmf/data_types.py` or move them to `srmf/models.py` alongside the Pydantic models (since they serve a similar role as typed data containers). The key constraint: `srmf/interfaces.py`, `srmf/snapshots.py`, `srmf/providers/*.py` all import these types.

**Recommendation:** Move all 14 classes to `srmf/models.py`. This module already exists, already holds domain models, and is a natural home for typed data containers. Alternative: a dedicated `srmf/data_types.py` for the accessor classes and keep only `ScoringOutcome` + `PipelineInput` in `models.py`.

### LegacyDataStoreAdapter Pattern

```python
class LegacyDataStoreAdapter(DataStore):
    """Delegates DataStore calls to provider system during incremental migration.

    Methods that still get called after a plan completes reveal missed migrations.
    Plan 4 raises NotImplementedError on all methods, then deletes the class.
    """
    def __init__(
        self,
        config_snapshot: AssessmentConfigSnapshot,
        reference_data_provider: ReferenceDataProvider,
        assessment_store: AssessmentStore,
    ) -> None:
        self._config = config_snapshot
        self._ref_data = reference_data_provider
        self._assessment_store = assessment_store

    # Config reads -- delegate to snapshot
    async def risk_framework(self) -> RiskFramework:
        return self._config.risk_framework

    async def source_trust_catalog(self) -> SourceTrustCatalog:
        return self._config.source_catalog

    # Reference data reads -- delegate to provider
    async def cpi(self) -> CpiData:
        return await self._ref_data.cpi()

    # Mutable state -- delegate to assessment store
    async def persist(self, collection, id, obj):
        return await self._assessment_store.persist(collection, id, obj)

    # ... etc for all methods
```

### Critical Async-to-Sync Change

Tools currently call `await store.risk_framework()` (async method on DataStore). After migration, config tools access `self._config.risk_framework` (synchronous attribute on frozen dataclass). This simplifies tool code but requires removing `await` at every call site. This is a mechanical but error-prone change -- tests must verify each one.

Reference data tools have a nuance: `ReferenceDataSnapshot` carries resolved *paths* (version dirs), not the loaded data objects. The actual data (e.g., `CpiData`, `EpiIndex`) lives in the `ReferenceDataProvider`, which is async. For reference data tools (Plan 2), there are two options:
1. Tools call `await ref_data_provider.cpi()` (keeps async, needs the provider not the snapshot)
2. Tools pre-load data from snapshot paths at construction

Per D-11 and D-02, tools take `ref_data: ReferenceDataSnapshot` -- but the snapshot only has paths. The tools need the *loaded* data objects. This means either:
- The `ReferenceDataProvider` is passed to tools (contradicts D-11's narrow dep)
- The snapshot is enriched to carry pre-loaded data (contradicts the current frozen dataclass design)
- Tools load data from the snapshot paths themselves

**Resolution per CONTEXT.md:** D-02 says reference data via `deps.run_context.reference_snapshot.cpi` -- implying the snapshot carries the loaded data. But the current `ReferenceDataSnapshot` only has paths/versions. The planner needs to decide whether to:
- Add loaded data to `ReferenceDataSnapshot` (pre-load at snapshot creation)
- Pass `ReferenceDataProvider` (which has the `cpi()` method) to reference data tools instead of the raw snapshot
- Create a loaded version of the snapshot at `RunContext` assembly time

The most pragmatic approach: pass the `ReferenceDataProvider` to reference data tools since it already has async methods that return the typed data objects. The `ReferenceDataSnapshot` captures the *version identity* (for audit/reproducibility); the provider does the actual loading. This aligns with how config works: `AssessmentConfigSnapshot` carries the actual `RiskFramework` and `SourceTrustCatalog` objects (not paths). The symmetry would be: enrich `ReferenceDataSnapshot` to carry loaded data objects too, or accept that reference data tools take the provider.

### build_toolsets() Rewiring (D-14)

```python
def build_toolsets(deps: ToolDeps, *, settings: SrmfSettings | None = None) -> Toolsets:
    config = deps.run_context.config_snapshot
    assessment_store = deps.assessment_store

    # Config-only tools
    get_scoring_rules = make_tool(GetScoringRulesTool(config=config))
    source_catalog = make_tool(SourceCatalogTool(config=config))

    # Reference data tools
    cpi_lookup = make_tool(CpiLookupTool(ref_data=...))  # provider or snapshot
    country_indices = make_tool(CountryIndicesTool(ref_data=...))

    # Mutable state tools
    save_finding = make_tool(SaveFindingTool(store=assessment_store))

    # Mixed tools (keep ToolDeps)
    summarize = make_tool(SummarizeTool(deps))

    # External tools (unchanged)
    gleif_lookup = make_tool(GleifLookupTool(client=client))
    ...
```

### Agent Wrapper Pattern (D-09)

```python
# Before (all 7 agents):
async def run_identity(state, *, toolsets, store: DataStore, llm_factory, ...):
    entity_profile = await store.entity_profile()

# After:
async def run_identity(state, *, toolsets, assessment_store: AssessmentStore, llm_factory, ...):
    entity_profile = await assessment_store.entity_profile()
```

### CLI Wiring Pattern (D-13)

```python
# Before:
store = FileDataStore(config_dir=settings.paths.config_dir, data_dir=settings.paths.data_dir)
set_store(store)
await store.clear_run_state()
deps = ToolDeps(store=store, ...)

# After (inline snapshots until Phase 14):
services = build_default_services(settings)
config_snapshot = await services.config_provider.create_snapshot()
prompt_snapshot = await services.prompt_provider.create_snapshot()
ref_snapshot = await services.reference_data_provider.resolve_snapshot()
run_id = generate_run_id()
run_context = RunContext(
    run_id=run_id,
    config_snapshot=config_snapshot,
    prompt_snapshot=prompt_snapshot,
    reference_snapshot=ref_snapshot,
)
assessment_store = FileAssessmentStore(settings.paths.data_dir, run_id)
deps = ToolDeps(
    run_context=run_context,
    assessment_store=assessment_store,
    http_client=services.http_client,
    llm=services.llm_provider.get_llm(),
    ...
)
```

### AgentContext / AgentRunner Pattern

`AgentContext` in `runner.py` currently has `store: Any`. This changes to `assessment_store: Any`. All 7 agent wrappers construct `AgentContext` with `assessment_store=assessment_store` instead of `store=store`.

`build_findings_summary()` in `context.py` currently takes `store: DataStore`. Change to take `assessment_store: AssessmentStore` (or just `store: AssessmentStore` -- the parameter name doesn't matter as long as the type changes). The function only calls `store.all("findings")` and `store.entity_profile()`, both present on `AssessmentStore`.

### prompts.py Migration (D-12)

Currently `load_prompt()` does a file read via module-level `_prompts_cache`. After migration, agent wrappers access prompts via `run_context.prompt_snapshot.prompts[agent_name]`. The `load_prompt()` function itself changes to accept the snapshot:

```python
def load_prompt(
    agent_name: str,
    variables: dict[str, Any],
    *,
    prompt_snapshot: PromptSnapshot | None = None,
    config_dir: Path | None = None,  # kept for backward compat during transition
) -> str:
    if prompt_snapshot is not None:
        template_str = prompt_snapshot.prompts[agent_name]
    else:
        prompts = _load_prompts(config_dir)
        template_str = prompts[agent_name]["system"]
    return template_str.format_map(defaultdict(str, variables))
```

Or, more cleanly per D-12: agent wrappers call `prompt_snapshot.prompts[agent_name]` directly and do the format_map themselves, eliminating the `load_prompt()` function entirely.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Run ID generation | Custom timestamp logic | `srmf.snapshots.generate_run_id()` | Already exists, tested |
| Snapshot creation | Manual JSON loading | `services.config_provider.create_snapshot()` | Already exists with validation |
| Assessment state | Custom file persistence | `FileAssessmentStore` from `providers/store.py` | Already implements AssessmentStore Protocol |
| Provider wiring | Manual construction | `build_default_services(settings)` | Already creates all providers |

## Common Pitfalls

### Pitfall 1: Async-to-Sync Confusion
**What goes wrong:** Tools that previously `await store.risk_framework()` forget to remove `await` when accessing `self._config.risk_framework` (a plain attribute).
**Why it happens:** Mechanical find-and-replace misses the `await` keyword.
**How to avoid:** After each tool migration, run its test file to catch "object RiskFramework can't be used in 'await' expression" errors. Config snapshot attributes are synchronous; AssessmentStore methods remain async.
**Warning signs:** Tests fail with TypeError about awaiting non-coroutine.

### Pitfall 2: Missing Method Parity Between DataStore and AssessmentStore
**What goes wrong:** Code calls a method that exists on `DataStore` but not on `AssessmentStore` Protocol (e.g., `all()` vs `fetch_all()`).
**Why it happens:** The two interfaces evolved independently.
**How to avoid:** Verify method name mapping:
- `DataStore.all(collection)` maps to `AssessmentStore.fetch_all(collection)`
- `DataStore.fetch(collection, id)` maps to `AssessmentStore.fetch(collection, key)`
- `DataStore.persist(collection, id, obj)` maps to `AssessmentStore.persist(collection, key, data)`
- `DataStore.fetch_many()` has no equivalent on AssessmentStore (check if anything uses it)
**Warning signs:** AttributeError at runtime.

### Pitfall 3: Circular Import from Type Alias Move
**What goes wrong:** Moving type aliases from `store/base.py` to `models.py` creates import cycles because `interfaces.py` and `snapshots.py` import these types.
**Why it happens:** The current import chain is `interfaces.py` -> `store/base.py`. If types move to `models.py` and `models.py` imports from `interfaces.py`, a cycle forms.
**How to avoid:** `models.py` must NOT import from `interfaces.py` or `snapshots.py`. Use `from __future__ import annotations` to defer type resolution. Verify imports work after the move.
**Warning signs:** ImportError on module load.

### Pitfall 4: Test Fixtures Still Using FileDataStore
**What goes wrong:** Tests pass during individual plan runs but fail after Plan 4 deletes the store package because test fixtures construct `FileDataStore` directly.
**Why it happens:** Tests are updated alongside production code per D-19, but some fixtures or conftest helpers might be missed.
**How to avoid:** Before Plan 4, grep tests for `FileDataStore`, `get_store`, `set_store`, `from srmf.store`. Every test must use `FileAssessmentStore` (from `providers/store.py`) or mock the `AssessmentStore` Protocol.
**Warning signs:** ImportError after store package deletion.

### Pitfall 5: Reference Data Snapshot Gap
**What goes wrong:** Reference data tools receive `ReferenceDataSnapshot` which only has paths and versions, not loaded data objects.
**Why it happens:** The snapshot design captures identity (versions) not content (loaded data). But D-02 says `deps.run_context.reference_snapshot.cpi` implying direct data access.
**How to avoid:** Either enrich the snapshot to carry loaded data at creation time, or pass the `ReferenceDataProvider` instead of the snapshot. Decide in planning, not during implementation.
**Warning signs:** AttributeError when tool tries to access `.cpi()` on snapshot.

### Pitfall 6: gap_filler Accesses risk_framework._data
**What goes wrong:** `gap_filler_agent.py` calls `rf._data` (private attribute) to translate gap IDs. After migration, `rf` comes from config_snapshot instead of store, but the `_data` access pattern is the same.
**Why it happens:** The `_translate_gaps()` function accesses `RiskFramework._data` directly.
**How to avoid:** Since `RiskFramework` is the same class regardless of source, this works. But verify the access path: `run_context.config_snapshot.risk_framework._data`. Or better, add a public accessor.
**Warning signs:** None (works but is a code smell).

### Pitfall 7: pre_compute's build_finding_record Uses store for Metadata Resolution
**What goes wrong:** `build_finding_record()` in `findings.py` takes `store: DataStore` and calls `store.source_trust_catalog()` for metadata resolution. This is in the config read category, not mutable state.
**Why it happens:** The helper conflates config reads and store writes.
**How to avoid:** Split `build_finding_record()` to accept `config: AssessmentConfigSnapshot` (or just `catalog: SourceTrustCatalog`) instead of the full store. pre_compute then passes the config_snapshot's catalog.
**Warning signs:** pre_compute fails to persist findings if the catalog dependency isn't satisfied.

### Pitfall 8: CLI Post-Pipeline Reads
**What goes wrong:** After the pipeline, `cli.py` reads results from store: `store.report()`, `store.scoring_outcome()`, `store.persist("execution_trace", ...)`. These must be converted to assessment_store calls.
**Why it happens:** CLI code is outside the pipeline graph, easy to overlook.
**How to avoid:** Ensure CLI uses the same `assessment_store` instance that was passed to the pipeline.
**Warning signs:** CLI reports "no report or scoring outcome found" after successful pipeline run.

## Code Examples

### ToolDeps After Migration (Plan 1)
```python
# srmf/tools/deps.py
@dataclass(frozen=True)
class ToolDeps:
    run_context: RunContext          # required -- carries all snapshots
    assessment_store: AssessmentStore  # required -- mutable state
    http_client: httpx.AsyncClient
    llm: Any = None
    summarize_llm: Any = None
    embeddings: Any = None
    supplier_country: str = ""
    settings: SrmfSettings | None = None
```

### Config Tool After Migration (Plan 1)
```python
# srmf/tools/source_catalog.py
class SourceCatalogTool(ToolBase[SourceCatalogInput, SourceCatalogData]):
    def __init__(self, config: AssessmentConfigSnapshot) -> None:
        self._catalog = config.source_catalog  # SourceTrustCatalog instance

    async def run(self, inp: SourceCatalogInput) -> ToolResult[SourceCatalogData]:
        catalog = self._catalog  # No await needed
        ...
```

### Mutable State Tool After Migration (Plan 3)
```python
# srmf/tools/findings.py - SaveFindingTool
class SaveFindingTool(ToolBase[SaveFindingInput, SaveFindingData]):
    def __init__(self, config: AssessmentConfigSnapshot, store: AssessmentStore) -> None:
        self._config = config  # for risk_framework validation
        self._store = store    # for persist()

    async def run(self, inp: SaveFindingInput) -> ToolResult[SaveFindingData]:
        rf = self._config.risk_framework  # sync access
        ...
        await self._store.persist("findings", finding.finding_id, ...)  # async
```

### Agent Wrapper After Migration (Plan 3)
```python
# build_graph() node wiring
pipeline.add_node("identity", partial(
    run_identity,
    toolsets=toolsets,
    assessment_store=assessment_store,  # was: store=store
    llm_factory=llm_factory,
    llm_provider=llm_provider,
    http_client=http_client,
    settings=settings,
))
```

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x with pytest-asyncio |
| Config file | `pyproject.toml` [tool.pytest.ini_options] |
| Quick run command | `.venv/bin/python -m pytest tests/ -q --tb=short` |
| Full suite command | `.venv/bin/python -m pytest tests/ -q` |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DATA-05.a | Config tools read from config_snapshot | unit | `.venv/bin/python -m pytest tests/test_scoring_engine.py tests/test_source_catalog.py tests/test_brightdata_search.py -q` | Yes |
| DATA-05.b | Reference data tools read from provider/snapshot | unit | `.venv/bin/python -m pytest tests/test_cpi.py tests/test_country_risk.py tests/test_worldbank.py tests/test_forced_labor.py tests/test_uflpa.py tests/test_modern_slavery.py -q` | Yes |
| DATA-05.c | Mutable state tools use AssessmentStore | unit | `.venv/bin/python -m pytest tests/test_findings_store.py tests/test_report.py tests/test_summarize.py -q` | Yes |
| DATA-05.d | Agent wrappers use assessment_store | unit | `.venv/bin/python -m pytest tests/test_scoring_agent.py tests/test_narrative_agent.py tests/test_pre_compute.py -q` | Yes |
| DATA-05.e | LegacyDataStoreAdapter raises NotImpl | unit | New test needed | No -- Wave 0 |
| DATA-05.f | grep -r "DataStore" srmf/ returns 0 hits | smoke | `grep -r "DataStore" srmf/ --include="*.py" \| grep -v "test"` | Manual |
| DATA-05.g | Full test suite passes | integration | `.venv/bin/python -m pytest tests/ -q` | Yes |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -q --tb=short` (full suite, 12s)
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -q` (full suite)
- **Phase gate:** Full suite green + `grep -r "DataStore" srmf/ --include="*.py"` returns 0 hits

### Wave 0 Gaps
- [ ] Test for `LegacyDataStoreAdapter` delegating to providers correctly
- [ ] Test for `LegacyDataStoreAdapter` raising NotImplementedError after Plan 4

## Open Questions

1. **Reference data access path for tools**
   - What we know: `ReferenceDataSnapshot` has `curated_dir`, `sanctions_dir`, `modern_slavery_dir` paths plus version strings. It does NOT have loaded data objects like `CpiData`.
   - What's unclear: D-02 says `deps.run_context.reference_snapshot.cpi` but `.cpi` doesn't exist on the snapshot. Tools need loaded data, not paths.
   - Recommendation: Either pass `ReferenceDataProvider` to reference data tools (it has async `cpi()` method), or enrich the snapshot with pre-loaded data at creation time. The provider approach is simpler and doesn't require changing the snapshot design.

2. **fetch_many() parity**
   - What we know: `DataStore.fetch_many(collection, ids)` exists. `AssessmentStore` Protocol has no equivalent.
   - What's unclear: Whether any production code actually calls `fetch_many()`.
   - Recommendation: Grep for usage. If unused, no action. If used, add to AssessmentStore or inline with multiple `fetch()` calls.

3. **Type alias destination module**
   - What we know: 14 classes need to move from `store/base.py`. `srmf/models.py` exists.
   - What's unclear: Whether putting 14 data accessor classes + existing models in `models.py` makes it too large.
   - Recommendation: Use `srmf/models.py` for `ScoringOutcome` and `PipelineInput` (Pydantic models). Create `srmf/data_types.py` for the 12 accessor classes (`RiskFramework`, `SourceTrustCatalog`, etc.). Update all imports accordingly.

## Sources

### Primary (HIGH confidence)
- **Direct codebase inspection** -- all 25 DataStore-referencing production files read in full
- **CONTEXT.md** -- 19 locked decisions defining the exact migration approach
- **Integration plan** (docs/INTEGRATION_PLAN.md) -- tool dependency rewiring table at lines 657-674
- **Phase 12 CONTEXT.md** -- snapshot design decisions D-01 through D-12

### Secondary (MEDIUM confidence)
- **Phase 11 CONTEXT.md** -- Protocol definitions, AssessmentStore boundary

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- no new libraries, purely internal refactoring
- Architecture: HIGH -- complete migration inventory from direct codebase inspection; all tool/agent files read
- Pitfalls: HIGH -- identified from actual code patterns (async/sync mismatch, method name parity, import cycles, reference data gap)

**Research date:** 2026-03-25
**Valid until:** 2026-04-25 (stable internal codebase -- no external dependency drift)
