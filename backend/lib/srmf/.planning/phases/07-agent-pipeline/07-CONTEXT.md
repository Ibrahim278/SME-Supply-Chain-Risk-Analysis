# Phase 7: Agent Pipeline - Context

**Gathered:** 2026-03-18
**Status:** Ready for planning

<domain>
## Phase Boundary

Wire 3 ReAct agents (Research, Scoring, Narrative) into a parent StateGraph that orchestrates the full assessment pipeline with a conditional feedback loop when confidence is insufficient. Includes refactoring `resolve_entity()` to GLEIF+Yente only, making store methods async, and implementing both orchestration modes with full test coverage.

</domain>

<decisions>
## Implementation Decisions

### Orchestration Mode

- **Mode A (orchestrator):** `run_research()` calls slimmed `resolve_entity()` on first pass only (`loop_count == 0`) — GLEIF + Yente in parallel. Agent gets pre-populated profile with LEI, legal name, screening results, `needs_web_fallback` flag. Results persisted to store AND injected as minimal summary into agent prompt via `{existing_findings_summary}`.
- **Mode B (agent-sequenced):** `run_research()` skips `resolve_entity()`. Agent calls GLEIF/Yente/OC tools itself. Toggle in `entity_resolution.json` → `orchestration_mode` field.
- Both modes fully implemented and tested.
- `resolve_entity()` refactored: remove OC call, OC merging, OC disambiguation logic. Becomes GLEIF + Yente only. ~12 existing tests updated/deleted as part of Phase 7.
- Identity tools (GLEIF, Yente, OC) stay in `toolsets.research` in both modes. In Mode A, agent prompt tells it entity is pre-resolved but tools remain available for subsidiary/related entity lookups.
- OC is a search tool, not a resolver — it returns leads (name, company_number, jurisdiction) that the agent investigates via `brightdata_search` + `summarize`. Even single OC matches need web follow-up.
- Country registries from `source_catalog.json` are always agent-driven. Agent uses `SourceCatalogTool` with **input country** (not registered country) to discover country-specific URLs + hints.
- SC #6 reinterpreted: Yente/GLEIF disambiguation already implemented. OC disambiguation = agent reads `disambiguation` config to guide how many leads to investigate.
- `needs_web_fallback` and `web_fallback_fields` kept on resolver result — injected into agent prompt so it knows which fields are missing.
- **Mode A's value is determinism, not speed** — GLEIF + Yente save ~3 seconds out of a 3-5 minute pipeline. Mode A exists for guaranteed resolution path, not performance.
- **Yente dual purpose** — In Mode A, Yente is used for entity-level sanctions/PEP screening during pre-resolution. The research agent will call Yente again for **person screening** (directors, BOs via `schema="Person"`). This is expected — different use cases.
- **`resolution_depth="registry"` path disappears** — when OC is removed from `resolve_entity()`, only `"lei"` (GLEIF found) or `"name_only"` (nothing found) remain. Tests asserting `"registry"` depth must be deleted.
- **Mode A pre-persistence** — the research wrapper MUST persist entity profile + GLEIF/Yente findings to the store BEFORE starting the agent. This ensures scoring can work even if the research agent crashes mid-run, and the agent's prompt summary prevents it from re-doing completed work.
- **OC disambiguation mechanism for the agent** — the agent receives `disambiguation` config values (mode, score_margin) via its prompt context. For unscored OC leads, the agent uses name similarity (thefuzz `token_sort_ratio`, already used for UFLPA) as tiebreaker to rank leads. Behavior differs by mode:
  - `top_match_wins`: agent investigates the best-matching lead first, uses others as fallback if the first doesn't pan out
  - `needs_review`: agent investigates multiple leads and flags ambiguity in findings (status=`needs_review`)
- **Edge cases for entity resolution:**
  - 0 OC matches: agent skips OC investigation, profile stays at GLEIF-only or `name_only`
  - 1 OC match: agent still web-investigates via BrightData (OC is leads, not resolution)
  - Multiple OC matches: agent ranks by name similarity, applies disambiguation mode (`top_match_wins` vs `needs_review`). OC always searches within the given country so all results share the same jurisdiction.
  - GLEIF found + multiple OC: agent matches OC leads to GLEIF entity by name (thefuzz >= 85), investigates best match
  - All sources fail: `resolution_depth="name_only"`, `failed_sources` populated, pipeline continues with degraded confidence

### Agent Wrapper Pattern

- **Fresh agent per call** — each `run_<agent>()` creates a new `create_react_agent` instance. No reuse across invocations. Fresh message context every time.
- **Config-driven recursion limits** — add `RESEARCH_MAX_STEPS`, `SCORING_MAX_STEPS`, `NARRATIVE_MAX_STEPS` to `config.py`. Passed via `config={"recursion_limit": N}` on `ainvoke()`.
- **File naming** — `research_agent.py`, `scoring_agent.py`, `narrative_agent.py` (consistent `_agent` suffix, avoids collision with `tools/scoring.py`).
- **Error handling** — retry once with backoff for transient errors (rate limit, timeout), then fail fast. On recursion limit hit ("need more steps"), return partial results from store + log warning.
- **Message handling** — wrapper ignores agent return dict entirely. Reads results from DataStore instead. No message stripping needed — `PipelineState` has no `messages` field.
- **Per-agent LLM model** — add `RESEARCH_LLM_MODEL`, `SCORING_LLM_MODEL`, `NARRATIVE_LLM_MODEL` to `config.py`, each defaulting to `LLM_MODEL`. Update `get_llm()` to accept optional `model` param with per-model caching (dict keyed by model string). `ChatOpenAI` is stateless — no context leakage between agents sharing the same model instance.
- **Minimal findings summary** — `{existing_findings_summary}` is ~200 tokens: entity resolution status, screening summary, per-theme finding counts. Enough to prevent duplication without bloating prompt context.
- **Agent tracks failed_sources** — agent interprets `ok=False` tool responses, decides whether to retry or move on. Wrapper reads `metadata.failed_sources` from store after agent completes.
- **Recursion limit starting ranges** — Research: 30-50 steps (16+ tools, many findings to save, OC web investigation). Scoring: 15-20 steps (6 tools, 7 themes + confidence + red flags). Narrative: 10-15 steps (3 tools, straightforward flow). Exact defaults from spike findings.
- **Sequential tool calls within agents** — ReAct loop is inherently sequential (LLM decides → calls tool → gets result → decides next). No concurrent store write risk. No locking needed on `FileDataStore`.

### Wrapper Return Signatures

Each wrapper returns a dict that overwrites specific PipelineState fields:

**Research wrapper:**
```
findings, entity_profile, identified_persons, metadata, loop_count (incremented), research_gaps (RESET to [])
```

**Scoring wrapper:**
```
theme_scores, composite_score, confidence_grade, red_flags, research_gaps
```

**Narrative wrapper:**
```
report_markdown, report_json
```

### Store-to-State Field Mapping

Wrappers read from two different store APIs depending on the data type:

| State field | Store API | Storage type |
|-------------|-----------|-------------|
| `findings` | `store.all("findings")` | In-memory |
| `identified_persons` | `store.all("identified_persons")` | In-memory |
| `entity_profile` | `await store.entity_profile()` | File-backed |
| `theme_scores`, `composite_score`, `confidence_grade`, `red_flags` | `await store.scoring_outcome()` | File-backed |
| `report_markdown`, `report_json` | `await store.report()` | File-backed |

### Store-to-state Sync

- **Raw data with defaults** — wrapper returns store data as-is, no re-validation at wrapper boundary. Scoring reads from store directly (not from `state["findings"]`). Wrapper provides a snapshot for state propagation and prompt building only.
- **Store accumulates across feedback loop passes** — same `FileDataStore` instance lives for the whole pipeline run. `store.all("findings")` returns findings from all research passes. Correct behavior — scoring sees the full evidence base.
- **Wrapper-level delta metadata** — research wrapper tracks `metadata["new_finding_ids"]` (findings added this pass), `metadata["findings_changed"]` (bool), `metadata["finding_count"]` (total). Makes "pass 2 found nothing new" explicit without modifying `FindingRecord`.
- **`research_gaps: []` reset is CRITICAL** — research wrapper MUST return `"research_gaps": []`. PipelineState overwrite semantics means absent keys keep old values — omitting this causes stale gaps to persist, making `route_after_scoring` loop.
- **Pre-resolution first pass only** — wrapper checks `state["loop_count"] == 0` before calling `resolve_entity()` in Mode A. On feedback loop passes, entity is already resolved.
- **`failed_sources` accumulate in store** — agent writes failures to store. Store accumulates naturally across passes. Wrapper reads from store, consistent with findings accumulation.
- **Dual storage design is intentional** — findings use in-memory `persist()`/`fetch()` (ephemeral working data), assessment outputs (entity_profile, scoring_outcome, report) use file-backed typed methods (durable deliverables). Wrapper reads each via the appropriate API.

### Async Store Refactor (bundled)

- Make `persist`, `fetch`, `fetch_many`, `all` async on `DataStore` ABC and `FileDataStore`. ~8 call sites across tools from Phases 2-6 need `await` added. Future-proofs for DB-backed store without changing interface signatures later.

### Feedback Loop Behavior

- **Research gaps format** — theme + indicator + context level from scoring agent. E.g., `"T4_EPI: country score found, no entity-level environmental data"`. `calculate_theme_score` already deterministically flags themes with zero findings. LLM scoring agent can add richer context.
- **Explicit second-pass instruction** — research wrapper injects "This is pass 2. Focus on the gaps below. Do not repeat completed research." into prompt when `loop_count > 0`.
- **Trust tools + LLM for gap identification** — no wrapper-level auto-derive fallback. `calculate_theme_score` catches zero-finding themes deterministically (appends `theme_id` to `research_gaps` when `has_any_findings` is False). Scoring agent aggregates per-theme gaps into `save_scoring_outcome(research_gaps=[...])`. LLM can add richer gaps for low-tier or single-source themes. Note: the deterministic tool only catches zero-findings, NOT "all findings are tier-4" or "only 1 source" — those richer gaps depend on the LLM.
- **Feedback loop capped at 2** — `GRAPH_MAX_ITERATIONS = 2` in config. If pass 2 finds nothing new, scoring re-scores same data and loop exits.
- **`route_after_scoring` reads from state, not store** — the router checks `state["confidence_grade"]`. If the scoring wrapper fails to populate this field correctly, the router never triggers the feedback loop. The spike must verify this end-to-end.
- **Scoring outcome overwrite on pass 2** — `save_scoring_outcome` writes to `data/assessments/scoring_outcome.json`. Pass 2 overwrites pass 1 data. Pass 1 scores are lost. Acceptable for v1 (deferred: pass comparison for observability).

### Comprehensive Spike (07-01)

The spike MUST verify all assumptions before any production agent code is written:
- `create_react_agent` parameters: `prompt` as string = system message, `recursion_limit` via config
- `ChatOpenAI` with OpenRouter base URL works with `create_react_agent`
- Agent actually calls `@tool`-wrapped tools (including async tools)
- Response shape from `ainvoke()`
- State overwrite semantics: when a node returns a partial dict, unmentioned keys keep old values
- Store reads after agent invocation: data is available after `ainvoke()` completes
- Feedback loop traversal: `add_conditional_edges` with router function works as expected
- Agent message isolation: parent graph doesn't accumulate messages from child agents
- One comprehensive spike script, not separate mini-spikes

### Claude's Discretion

- Exact prompt wording for second-pass research instructions
- How to structure the minimal findings summary (~200 tokens)
- Default values for recursion limit configs (starting points based on spike findings)
- Test strategy details (mock LLM patterns, fixture design)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Pipeline architecture
- `docs/plan/phase-5-agents-graph.md` — Old plan for agents + graph (Tasks 28-33). Reference for wrapper signatures, graph wiring, E2E test design. Not authoritative but useful context.
- `docs/plan/index.md` — Overall architecture, DI pattern, store-per-request design, CLI wiring flow.

### Agent prompts
- `srmf/conf/prompts.json` — Research, scoring, narrative agent system prompts with template variables (`{supplier_name}`, `{research_gaps}`, `{existing_findings_summary}`)

### State and routing
- `srmf/agents/state.py` — `PipelineState` TypedDict, `initial_state()`, `route_after_scoring()`
- `srmf/config.py` — `GRAPH_MAX_ITERATIONS`, LLM config, HTTP defaults

### Tool system
- `srmf/tools/registry.py` — `Toolsets` dataclass, `build_toolsets()` DI factory
- `srmf/tools/base.py` — `ToolBase`, `ToolResult`, `make_tool()` wrapper
- `srmf/tools/deps.py` — `ToolDeps` frozen dataclass (store + http_client)

### Entity resolution
- `srmf/tools/entity_resolver.py` — `resolve_entity()` (to be refactored: remove OC)
- `srmf/tools/entity_config.py` — `EntityResolutionConfig`, `Disambiguation`, `orchestration_mode` toggle
- `srmf/conf/entity_resolution.json` — Runtime config for thresholds, disambiguation, web fallback

### Store layer
- `srmf/store/base.py` — `DataStore` ABC, `ScoringOutcome` model, typed accessor methods
- `srmf/store/file_store.py` — `FileDataStore` implementation (dual storage: in-memory `_objects` + file-backed assessments)

### Scoring and findings
- `srmf/tools/scoring.py` — `CalculateThemeScoreTool` (deterministic gap detection), `SaveScoringOutcomeTool`
- `srmf/tools/findings.py` — `SaveFindingTool`, `GetFindingsTool`, `SaveEntityProfileTool`

### Source catalog
- `srmf/conf/source_catalog.json` — Country-specific registries with URLs, hints, search patterns, sector sources

### Framework and methodology
- `docs/FRAMEWORK.md` — Scoring methodology, point tables, traffic-light bands
- `docs/DATA_REFERENCE.md` — External data source endpoints, formats, access details

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `PipelineState` + `initial_state()` + `route_after_scoring()` in `srmf/agents/state.py` — ready to use
- `load_prompt()` in `srmf/agents/prompts.py` — template loader with `format_map(defaultdict(str))`
- `Toolsets` + `build_toolsets()` in `srmf/tools/registry.py` — 24 tools wired across 3 agent tool lists
- `get_llm()` / `create_llm()` in `srmf/llm.py` — LLM factory singleton (needs per-model extension)
- `resolve_entity()` in `srmf/tools/entity_resolver.py` — needs OC removal, then usable for Mode A
- `make_tool()` in `srmf/tools/base.py` — wraps ToolBase instances for LangGraph compatibility

### Established Patterns
- **ToolBase[I, O] + ToolResult[O]** — all tools follow this ABC pattern with `self.success()`/`self.failure()`
- **ToolDeps DI** — tools receive `store` and `http_client` via constructor injection
- **Overwrite semantics** — PipelineState uses dict overwrite, NOT operator.add
- **Dual storage** — findings in-memory via `persist()`/`fetch()`, assessment outputs file-backed via typed methods
- **Config-driven** — all scoring rules, thresholds, indicators from `risk_framework.json` and `entity_resolution.json`

### Integration Points
- `build_graph()` — new function in `srmf/agents/graph.py`, wires 3 agent wrappers + router into StateGraph
- CLI entry point (`srmf/cli.py`, Phase 8) — will call `build_toolsets()` + `build_graph()` + `graph.ainvoke()`
- `get_llm()` — needs `model` param added for per-agent model selection
- `DataStore` ABC — `persist`/`fetch`/`all`/`fetch_many` need async conversion

</code_context>

<specifics>
## Specific Ideas

- "OC is a search tool, not a resolver. Even a single OC match needs web follow-up via BrightData — the agent investigates leads, it doesn't auto-select."
- "Country registries in source_catalog.json have URLs with `{supplier_name}` templates and agent hints like 'requires BrightData' or 'JSON API no auth' — the agent should use these."
- "Both orchestration modes — build both, toggle, keep whichever works best" (carried forward from Phase 2 CONTEXT.md)
- "Spike before implement — no room for speculation about LangGraph behavior. Verify everything in the comprehensive spike."
- "Per-agent LLM models — configure now so we can tune after real testing. Research gets the hardest job."
- "Store dual storage is intentional — findings are ephemeral working data, assessment outputs are durable deliverables."

</specifics>

<deferred>
## Deferred Ideas

- Making findings file-backed (for resumability or cross-run comparison) — v2 consideration
- Pass-1 vs pass-2 scoring outcome comparison (for observability) — v2 consideration
- `pass_index` field on FindingRecord (per-record historical provenance) — only if needed beyond wrapper-level delta tracking

</deferred>

---

*Phase: 07-agent-pipeline*
*Context gathered: 2026-03-18*
