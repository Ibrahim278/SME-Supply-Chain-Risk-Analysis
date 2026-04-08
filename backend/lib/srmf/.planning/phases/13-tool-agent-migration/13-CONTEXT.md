# Phase 13: Tool & Agent Migration - Context

**Gathered:** 2026-03-25
**Status:** Ready for planning

<domain>
## Phase Boundary

All tools and agents read config/reference data through providers and RunContext instead of the legacy DataStore, and the DataStore abstraction is fully removed from the codebase. This includes migrating mutable state operations (findings, entity_profile, scoring_outcome) to AssessmentStore, migrating prompts.py to PromptSnapshot, and updating CLI wiring with inline snapshot creation. Every decision favors platform integration readiness.

</domain>

<decisions>
## Implementation Decisions

### ToolDeps evolution
- **D-01:** Follow the integration plan: ToolDeps carries `run_context: RunContext` (required, no longer optional) for all immutable config/reference reads, and `assessment_store: AssessmentStore` for all mutable state operations. The `store: DataStore` field is removed.
- **D-02:** Tools access config via `deps.run_context.config_snapshot.risk_framework`, reference data via `deps.run_context.reference_snapshot.cpi`, and mutable state via `deps.assessment_store.persist()`.

### Mutable state migration
- **D-03:** 1:1 swap — every `store.persist()`, `store.fetch()`, `store.save_entity_profile()`, `store.scoring_outcome()`, etc. maps directly to the equivalent AssessmentStore method. AssessmentStore Protocol already has all required methods from Phase 11. No API changes needed.

### Migration ordering (4 plans by data access type)
- **D-04:** Plan 1: ToolDeps evolution + LegacyDataStoreAdapter (delegates to providers as safety net) + config reads migration (scoring.py, source_catalog.py, findings.py config access, brightdata.py source_catalog access).
- **D-05:** Plan 2: Reference data reads migration (country_indices.py, cpi.py, forced_labor.py, modern_slavery.py, sanctions_files.py, screening.py UFLPA fallback).
- **D-06:** Plan 3: Mutable state migration (findings.py writes, scoring.py writes, report.py, summarize.py page_cache, all 7 agent wrappers, pre_compute.py, prompts.py → PromptSnapshot).
- **D-07:** Plan 4: DataStore removal + cleanup (delete LegacyDataStoreAdapter, DataStore ABC, FileDataStore, entire store/ package, all remaining DataStore references).

### Adapter strategy
- **D-08:** Build LegacyDataStoreAdapter in Plan 1 that delegates to providers. Swap ToolDeps.store to use adapter during transition. As tools migrate off store in Plans 2-3, adapter methods that still get called reveal missed migrations. Delete adapter in Plan 4.

### Agent wrapper signatures
- **D-09:** Agent wrappers take `assessment_store: AssessmentStore` (narrow parameter) instead of `store: DataStore`. build_graph() extracts assessment_store from RuntimeServices and passes it to each agent wrapper. Agents only see what they need.

### pre_compute migration
- **D-10:** run_pre_compute takes two explicit params: `assessment_store: AssessmentStore` + `reference_data: ReferenceDataProvider`. build_graph() extracts both from RuntimeServices. Reference data reads (cpi, epi, ituc, gsi, tip, wgi, child_labor) go through reference_data provider. Mutable writes (persist findings, save_entity_profile, save_pipeline_input) go through assessment_store.

### Tool constructor patterns
- **D-11:** Tools take specific typed deps in __init__, not generic store or ToolDeps. Config tools get `config: AssessmentConfigSnapshot`. Reference data tools get `ref_data: ReferenceDataSnapshot`. Mutable state tools get `store: AssessmentStore`. Each tool declares exactly what it needs.

### prompts.py migration
- **D-12:** Included in Phase 13 (Plan 3). agents/prompts.py migrates from module-level cache + importlib.resources file read to loading from PromptSnapshot via RunContext. Agent wrappers already receive RunContext which carries prompt_snapshot. Removes the `_prompts_cache` module-level state.

### CLI wiring
- **D-13:** Inline snapshot creation in cli.py (temporary until Phase 14 builds SrmfService). CLI calls services.config_provider.create_snapshot(), services.prompt_provider.create_snapshot(), services.reference_data_provider.resolve_snapshot() directly. Builds RunContext from snapshots + generated run_id. Constructs FileAssessmentStore(data_dir, run_id). Per Phase 12 D-12.

### Registry/build_toolsets wiring
- **D-14:** build_toolsets(deps: ToolDeps) extracts what each tool needs from ToolDeps: `deps.run_context.config_snapshot` for config tools, `deps.run_context.reference_snapshot` for reference data tools, `deps.assessment_store` for mutable state tools. No signature change to build_toolsets — ToolDeps carries everything.

### BrightData tools migration
- **D-15:** BrightdataSearchTool and BrightdataBatchSearchTool take `config: AssessmentConfigSnapshot` instead of `store: DataStore`. Access source_trust_catalog via `self._config.source_catalog` for domain tier tagging. Same pattern as SourceCatalogTool and GetScoringRulesTool.

### SummarizeTool deps
- **D-16:** SummarizeTool.__init__(deps: ToolDeps) stays (it needs llm, embeddings, settings). Internally swaps: `self._config = deps.run_context.config_snapshot` for source catalog access, `self._store = deps.assessment_store` for page_cache fetch/persist. Two data paths, one constructor.

### Screening.py UFLPA fallback
- **D-17:** ScreenEntityOrchestrator takes `ref_data: ReferenceDataSnapshot | None = None` instead of `store=None`. Passes ref_data to CheckUflpaTool for UFLPA curated fallback construction. Narrow dependency.

### store/ package removal
- **D-18:** Delete entire store/ package (store/base.py, store/file_store.py, store/__init__.py). SC3 requires grep -r "DataStore" srmf/ returns zero hits in production code. Type aliases (RiskFramework, ScoringOutcome, PipelineInput, etc.) already live in or move to appropriate modules (srmf/models.py, srmf/snapshots.py, srmf/interfaces.py).

### Test migration strategy
- **D-19:** Tests migrate alongside their production code in each plan. Plan 1 updates scoring/source_catalog/findings/brightdata tests. Plan 2 updates country_indices/cpi/forced_labor/modern_slavery/screening tests. Plan 3 updates agent/report/summarize tests. Plan 4 deletes store-specific tests. Tests stay green after every plan.

### Claude's Discretion
- Exact LegacyDataStoreAdapter implementation details (which methods delegate to which providers)
- Whether type aliases move to models.py, snapshots.py, or interfaces.py
- Internal caching strategies within tools after migration
- Plan sequencing and task breakdown within each plan
- Whether screening.py tests need special handling for the UFLPA fallback path

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Integration architecture
- `docs/INTEGRATION_PLAN.md` — Full integration architecture. §Tool dependency rewiring table maps each tool's current vs new data access. §Phase 3b (migrate call sites) and §Phase 3c (remove legacy DataStore) define the migration sequence. Note: some details superseded by Phase 11-12 decisions.
- `docs/INTEGRATION_PLAN.md` §Files to Change — Modified files list for this phase scope

### Scoring and framework
- `docs/FRAMEWORK.md` — Scoring methodology, 7 risk themes, indicator types. Relevant for understanding what config_snapshot.risk_framework contains.

### Data sources
- `docs/DATA_REFERENCE.md` — External data source details relevant to reference data snapshot content

### Requirements
- `.planning/REQUIREMENTS.md` §Data Architecture — DATA-05: "All 10+ tools that read config/reference data via DataStore migrated to providers via ToolDeps; legacy DataStore removed"

### Prior phase context
- `.planning/phases/12-snapshots-data-architecture/12-CONTEXT.md` — Phase 12 decisions on snapshot types, RunContext, ToolDeps.run_context field, per-run resource pattern (D-02, D-03), CLI inline snapshot creation (D-12)
- `.planning/phases/11-protocols-providers/11-CONTEXT.md` — Phase 11 decisions on Protocol layout, provider structure, AssessmentStore boundary (D-06), ReferenceDataProvider surface (D-09), RuntimeServices (D-18), DataStore coexistence (D-20)

### Key source files
- `srmf/tools/deps.py` — Current ToolDeps shape (store + run_context optional)
- `srmf/tools/registry.py` — build_toolsets() constructs all tools with store
- `srmf/agents/graph.py` — build_graph() passes store to agent wrappers
- `srmf/interfaces.py` — AssessmentStore Protocol with all mutable methods
- `srmf/snapshots.py` — RunContext, AssessmentConfigSnapshot, PromptSnapshot, ReferenceDataSnapshot
- `srmf/cli.py` — CLI bootstrap wiring (lines 248-299)
- `srmf/store/base.py` — DataStore ABC to be deleted
- `srmf/store/file_store.py` — FileDataStore to be deleted
- `srmf/agents/prompts.py` — Module-level cache to be replaced with PromptSnapshot

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/interfaces.py:AssessmentStore` — Already has all mutable methods (persist, fetch, fetch_all, save_entity_profile, entity_profile, save_scoring_outcome, scoring_outcome, save_report, report, save_pipeline_input). 1:1 replacement for DataStore mutable operations.
- `srmf/snapshots.py:RunContext` — Carries config_snapshot, prompt_snapshot, reference_snapshot. Already on ToolDeps as optional field.
- `srmf/snapshots.py:AssessmentConfigSnapshot` — Contains risk_framework and source_catalog for config reads.
- `srmf/snapshots.py:ReferenceDataSnapshot` — Contains reference data for country index reads.
- `srmf/providers/store.py:FileAssessmentStore` — Already implements AssessmentStore Protocol with run_id isolation.
- `srmf/agents/services.py:RuntimeServices` — Carries all providers. build_graph() already accepts `services: Any = None`.

### Established Patterns
- `@dataclass(frozen=True)` for ToolDeps — mutation safety preserved
- Tool constructors take specific typed dependencies (client, country_code, data_dir) — extending this to config/ref_data/assessment_store
- Agent wrappers receive narrow keyword args from build_graph() closures
- build_default_services(settings) factory in CLI — providers already constructed

### Integration Points
- `srmf/cli.py` — Bootstrap: constructs FileDataStore + ToolDeps + build_graph(). Must rewire to RunContext + AssessmentStore + inline snapshot creation.
- `srmf/agents/graph.py:build_graph()` — Receives store, passes to agent wrapper closures. Must extract assessment_store from RuntimeServices.
- `srmf/tools/registry.py:build_toolsets()` — Constructs ~25 tools with store. Must extract config_snapshot, reference_snapshot, assessment_store from ToolDeps.
- `srmf/agents/pre_compute.py:run_pre_compute()` — Heaviest store user (7 reference data reads + 8 mutable writes). Gets two explicit params.

</code_context>

<specifics>
## Specific Ideas

- The integration plan's tool dependency rewiring table (§Tool dependency rewiring) maps every tool's migration path — use it as the authoritative checklist.
- LegacyDataStoreAdapter serves as a safety net during incremental migration. Methods that still get called after a plan completes reveal missed migrations. This was chosen over direct migration (faster but riskier).
- SummarizeTool keeps its ToolDeps constructor (needs llm, embeddings, settings) but internally splits store access into config_snapshot (catalog) and assessment_store (page_cache).
- prompts.py is included because it's a data access migration (module-level file read → frozen snapshot), same category as tools migrating off DataStore.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 13-tool-agent-migration*
*Context gathered: 2026-03-25*
