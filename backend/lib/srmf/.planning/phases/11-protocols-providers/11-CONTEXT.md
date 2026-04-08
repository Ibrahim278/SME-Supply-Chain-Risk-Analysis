# Phase 11: Protocols & Providers - Context

**Gathered:** 2026-03-25
**Status:** Ready for planning

<domain>
## Phase Boundary

Define 7 typed Protocol interfaces for all external dependencies (LLM, storage, config, prompts, reference data, BrightData, events) with default file-based and wrapper implementations. Eliminate all global singletons in llm.py, http.py, and brightdata_mcp.py. Fix all 7 agent DI bypasses. Wire providers through a RuntimeServices dataclass and a factory function. DataStore and existing tool call sites are NOT migrated — they coexist until Phase 13.

</domain>

<decisions>
## Implementation Decisions

### Provider module layout
- **D-01:** All 7 Protocols in `srmf/interfaces.py` per PROV-01
- **D-02:** All 6 default implementations in a `srmf/providers/` sub-package: `providers/__init__.py`, `providers/config.py`, `providers/prompts.py`, `providers/reference_data.py`, `providers/store.py`, `providers/llm.py`, `providers/brightdata.py`

### Singleton elimination
- **D-03:** Kill all module-level caches entirely — no `_llm_cache`, no `_summarize_instance`, no `_embeddings_instance`, no `_client` singleton, no BrightData module globals. Provider instance IS the cache boundary. Fresh instances per provider construction.
- **D-04:** Cache within DefaultLlmProvider by full client config (model + api_key + base_url), not just model name. Fixes Codex review finding that caches ignore settings identity.

### EventSink scope
- **D-05:** Phase 11 defines EventSink Protocol in interfaces.py AND builds a NullEventSink default (silently discards all events). Wire NullEventSink through DI so no Optional[EventSink] checks needed. Phase 15 adds typed event dataclasses and real CliEventSink.

### AssessmentStore boundary
- **D-06:** Phase 11 builds AssessmentStore Protocol + thin FileAssessmentStore wrapping current DataStore file I/O behavior (no run_id isolation yet). Phase 12 evolves it with run_id-keyed directories (DATA-03) and RunContext (DATA-04).

### LlmProvider contract
- **D-07:** 3-method Protocol matching existing Phase 7+ pattern:
  - `get_llm(model: str | None = None) -> BaseChatModel` — returns default model when model=None, specific model for per-agent overrides. Per-agent model dispatch stays in the caller factory (cli.py/SrmfService), not in the provider.
  - `get_summarize_llm() -> BaseChatModel` — separate method because summarize can use a different API endpoint, API key, and model (not just a different model on the same endpoint).
  - `get_embeddings() -> Embeddings | None` — separate method because it returns a fundamentally different type (Embeddings, not BaseChatModel).
- **D-08:** DefaultLlmProvider stores LlmSettings only (not AgentSettings — per-agent dispatch stays in the caller factory). Creates ChatOpenAI instances using create_llm() helper from stripped llm.py.

### ReferenceDataProvider surface
- **D-09:** All 11 typed methods defined in Phase 11 per integration plan (one per data source: cpi, ilab, tip, uflpa, wgi, epi, gsi, ituc, child_labor, sanctions_path, modern_slavery_statements + resolve_snapshot). Methods map 1:1 to existing DataStore accessors. FileReferenceDataProvider wraps current file-loading code. Phase 12 adds snapshot resolution logic only.

### Agent DI fix
- **D-10:** AgentContext gets an `llm_provider: LlmProvider` field. All 7 agent fallback paths (`_build_fallback`) call `ctx.llm_provider.get_llm(fallback_model)` instead of `from srmf.llm import get_llm`. Success criterion: grep for `get_llm` in `srmf/agents/` returns zero hits.

### CLI wiring
- **D-11:** Factory function `build_default_services(settings: SrmfSettings) -> RuntimeServices` constructs all default providers from settings. CLI calls the factory, passes RuntimeServices to build_graph().

### BrightDataClient Protocol
- **D-12:** Protocol matches current public API with search params preserved: `scrape(url)`, `scrape_batch(urls)`, `search(query, engine, geo_location)`, `search_batch(queries)`. Circuit breaker, captcha detection, MCP connection management stay internal to DefaultBrightDataClient.

### ConfigProvider / PromptProvider split
- **D-13:** Kept as separate Protocols per integration plan. Different operational lifecycles (config = admin edits, prompts = A/B testing). Each has its own file-based default implementation (~30 lines each).

### Module cleanup after refactor
- **D-14:** `srmf/llm.py` — remove all singleton functions (get_llm, get_summarize_llm, get_embeddings, reset_*). Keep `create_llm()`, `create_embeddings()`, `_reasoning_kwargs()` as helpers imported by DefaultLlmProvider. Move `cosine_similarity_top_k()` if needed.
- **D-15:** `srmf/http.py` — remove `get_http_client()` singleton and `reset_http_client()`. Keep client construction logic as a helper. CLI constructs httpx.AsyncClient from settings and passes it through.
- **D-16:** `srmf/tools/brightdata_mcp.py` — strip module globals. Keep internal helpers (_normalize_tool_output, _is_captcha_page, _CAPTCHA_INDICATORS) used by DefaultBrightDataClient.

### HttpClient
- **D-17:** No HttpClient Protocol. Pass `httpx.AsyncClient` directly — it's already an abstraction. CLI creates it from HttpSettings, platform passes its own.

### RuntimeServices
- **D-18:** `RuntimeServices` is a `@dataclass(frozen=True)` holding all 7 providers + httpx.AsyncClient + SrmfSettings. `build_default_services(settings)` returns it. Passed to `build_graph()` and eventually `SrmfService`.

### Testing
- **D-19:** All 7 Protocols get `@runtime_checkable` decorator. Tests verify `isinstance(DefaultImpl(...), Protocol)` for each. Plus unit tests for each default provider's actual behavior.

### DataStore coexistence
- **D-20:** Phase 11 creates new Protocols and providers alongside the existing DataStore. Both systems coexist. DataStore is NOT modified or removed — that's Phase 13. ToolDeps gets some provider fields in Phase 11 (per integration plan step 12) but the full RunContext migration is Phase 12-13.

### Claude's Discretion
- Plan sequencing and task breakdown
- Exact field names on RuntimeServices dataclass
- Whether cosine_similarity_top_k stays in llm.py or moves to a math utility
- Internal caching strategy within DefaultLlmProvider and DefaultBrightDataClient
- How ToolDeps evolves in Phase 11 vs later phases (integration plan says step 12 updates ToolDeps to receive providers)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Integration architecture
- `docs/INTEGRATION_PLAN.md` — Target architecture: Protocol definitions (§ Three Integration Interfaces, § LlmProvider, § BrightDataClient, § EventSink), default implementations, SrmfService API, execution order (Phase 2 = our Phase 11)
- `docs/INTEGRATION_PLAN.md` §Files to Change — New files list and modified files list for Phase 2 scope

### Current singleton code (to be wrapped/eliminated)
- `srmf/llm.py` — LLM factory with 3 module-level singletons (_llm_cache, _summarize_instance, _embeddings_instance). Keep create_llm()/create_embeddings() as helpers.
- `srmf/http.py` — HTTP client singleton (_client). Keep client construction logic.
- `srmf/tools/brightdata_mcp.py` — BrightData MCP client with 4 module globals, circuit breaker, async init lock. Public API: scrape, scrape_batch, search, search_batch.

### Agent files with DI bypasses (all 7 import get_llm in _build_fallback)
- `srmf/agents/identity_agent.py`
- `srmf/agents/adverse_media_agent.py`
- `srmf/agents/disclosure_agent.py`
- `srmf/agents/gap_filler_agent.py`
- `srmf/agents/scoring_agent.py`
- `srmf/agents/narrative_agent.py`
- `srmf/agents/research_agent.py`

### DI wiring points
- `srmf/agents/runner.py` — AgentRunner + AgentContext dataclass (receives llm_factory, needs llm_provider)
- `srmf/agents/graph.py` — build_graph() signature (receives llm_factory, needs RuntimeServices)
- `srmf/cli.py` — CLI bootstrap (lines 250-285: constructs ToolDeps, llm_factory closure, calls build_graph)
- `srmf/tools/registry.py` — build_toolsets() factory
- `srmf/tools/deps.py` — ToolDeps frozen dataclass

### Settings (from Phase 10)
- `srmf/settings.py` — SrmfSettings with nested LlmSettings, HttpSettings, AgentSettings, BrightDataSettings, PathSettings
- `srmf/errors.py` — SrmfError base + ConfigurationError (Phase 14 adds ExternalServiceError, AssessmentExecutionError)

### Prior phase context
- `.planning/phases/10-packaging-settings/10-CONTEXT.md` — SrmfSettings structure, config.py migration, package data decisions

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/llm.py:create_llm()` — ChatOpenAI construction logic, reusable by DefaultLlmProvider
- `srmf/llm.py:create_embeddings()` — OpenAIEmbeddings construction logic, reusable by DefaultLlmProvider
- `srmf/llm.py:_reasoning_kwargs()` — Reasoning model config builder, reusable
- `srmf/http.py` — httpx.AsyncClient construction with transport retries and limits, reusable
- `srmf/tools/brightdata_mcp.py` — MCP connection management, captcha detection, circuit breaker logic, reusable by DefaultBrightDataClient
- `srmf/store/base.py` — DataStore ABC with accessor classes (RiskFramework, SourceTrustCatalog, CpiData, etc.) — reference for provider method signatures
- `srmf/store/file_store.py` — FileDataStore implementation — reference for FileConfigProvider/FileReferenceDataProvider behavior

### Established Patterns
- **Frozen dataclasses for DI containers**: ToolDeps, Toolsets, SrmfSettings all use `@dataclass(frozen=True)` — RuntimeServices should follow
- **typing.Protocol for interfaces**: stdlib-only, consistent with v2.0 constraint (no third-party deps for new abstractions)
- **Agent wrapper signature**: `run_<agent>(state, *, toolsets, store, llm_factory, emit, tracker)` — llm_factory becomes llm_provider
- **AgentContext dataclass**: carries shared context for agent build hooks — add llm_provider field

### Integration Points
- `srmf/cli.py` — Bootstrap point: constructs all deps, calls build_graph(). Will construct RuntimeServices via factory function.
- `srmf/agents/graph.py:build_graph()` — Receives toolsets, store, llm_factory, http_client, settings. Will receive RuntimeServices instead.
- `srmf/agents/runner.py:AgentContext` — Carries llm_factory. Will carry llm_provider.
- `srmf/tools/deps.py:ToolDeps` — Carries store, http_client, llm, summarize_llm, embeddings, settings. May get provider fields in Phase 11.

</code_context>

<specifics>
## Specific Ideas

- Per-agent model overrides exist since Phase 7 as env vars (IDENTITY_LLM_MODEL, etc.) — the LlmProvider.get_llm(model) param serves this. Agent-to-model mapping stays in the caller factory, not in the provider.
- Summarize LLM can use a different API endpoint AND API key — that's why it's a separate method, not just get_llm("summarize-model").
- Codex recommended 4 methods on LlmProvider but we settled on 3 — the user correctly identified that per-agent roles don't belong in the LLM provider Protocol.
- DefaultLlmProvider should cache by full ChatClientConfig (model + api_key + base_url), not just model name — fixes the Codex review finding.
- Integration plan step 12 says "Update ToolDeps to receive providers" in Phase 2 scope — confirm during planning whether ToolDeps changes are Phase 11 or deferred.

</specifics>

<deferred>
## Deferred Ideas

- ExternalServiceError, AssessmentExecutionError — Phase 14 per errors.py comment
- RunContext carrying run_id + snapshots through graph — Phase 12
- LegacyDataStoreAdapter bridge — Phase 12
- Tool migration from DataStore to providers — Phase 13
- DataStore ABC removal — Phase 13
- Typed event dataclasses (11 events) — Phase 15
- CliEventSink with Rich rendering — Phase 15
- Cooperative cancellation token — deferred per REQUIREMENTS.md

</deferred>

---

*Phase: 11-protocols-providers*
*Context gathered: 2026-03-25*
