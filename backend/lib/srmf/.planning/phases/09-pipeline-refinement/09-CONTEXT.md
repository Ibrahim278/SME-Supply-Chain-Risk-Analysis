# Phase 9: Pipeline Refinement - Context

**Gathered:** 2026-03-19
**Status:** Ready for planning

<domain>
## Phase Boundary

Refine the existing assessment pipeline for performance, accuracy, and efficiency. The pipeline (agents, tools, graph, CLI) is fully built in Phases 1-8 -- this phase restructures execution order, splits the monolithic research agent into focused sub-agents, DRYs up retry/fallback logic, and improves observability. External interfaces (CLI flags, report format) are unchanged except for a new sanctions alert report template.

Also subsumes the unexecuted plan 03-03 (config-driven indicator mapping) -- screening.py indicator externalization is part of this refactor. Note: the assistant recommended executing 03-03 separately first (cleaner foundation), but user preferred subsumption to avoid two passes over screening.py.

</domain>

<decisions>
## Implementation Decisions

### Pre-compute Stage

**New graph node** (`pre_compute`) runs before any LLM agent. Handles all deterministic lookups.

**What pre-compute does (concurrent via asyncio.gather):**

Two independent workstreams run concurrently:

1. **Country/curated lookups** (zero API calls): T3_TIP, T3_UFLPA, T3_ILAB_HIT, T4_LOW_EPI, T5_CPI_INVERT, T5_WGI_LOW, T6_CPI, T6_ILAB_PAIR, T6_ITUC, T6_GSI, T6_CHILD_LABOR, plus ILAB forced labor check (country + sector) and UFLPA entity check (supplier name)

2. **Entity resolution + screening via `resolve_entity()`** — this is a SINGLE function call, not two separate steps. `resolve_entity()` already does GLEIF lookup → gets legal name → Yente matching (using the resolved legal name) → screening classification. It produces an entity profile with screening results. There is ONE Yente call, not two. Moving `resolve_entity()` to pre-compute moves both entity resolution AND primary entity screening together.

**Deduplication and disambiguation:**
- Primary entity is screened exactly once — inside `resolve_entity()`. The identity agent does NOT re-screen the primary entity. It only screens newly discovered directors/BOs/aliases.
- **Multiple matches:** When Yente returns multiple fuzzy matches, pre-compute persists ALL matches with scores/status. The **identity agent (LLM)** disambiguates using OC data, web evidence, sector context to determine which match is the real entity.
- **Short-circuit** only fires when there's a single unambiguous exact match (score >= 99). Multiple fuzzy matches = no short-circuit, identity agent runs to disambiguate.
- **Disambiguation persistence:** After the identity agent decides which Yente match is the real entity, it updates rejected matches' findings in the store to `status: "rejected"`. Pre-compute persisted all matches with their original status (confirmed/needs_review/fuzzy_partial). Identity agent reads those findings, keeps the correct match as-is, and sets rejected ones to `status: "rejected"`. Scoring already respects the status field — rejected findings don't contribute to indicator scoring. The identity agent also updates the entity profile via `store.save_entity_profile()` with the confirmed match's details (legal name, entity_id, OC registry data).

**Error handling:**
- Yente unreachable: retry first (existing retry pattern), then degrade gracefully -- log warning, fall through to XML-only sanctions check. Pipeline continues with partial data.
- Missing curated data files: skip and warn. Log which indicator was skipped. Confidence grade will naturally drop.
- **Degraded screening must not produce false "clear":** When Yente is down, XML-only covers sanctions lists but NOT PEP/Interpol. The absence of PEP data must NOT be interpreted by scoring as "entity is clear on PEP." Pre-compute must persist a `failed_sources` entry (e.g., `"yente"`) so that the scoring agent knows PEP/Interpol was not checked. The confidence assessment tool already reads `failed_sources` — it should treat missing screening coverage as a gap, not a clear result.

**Store contract:** Same FindingRecord schema, no new fields. Pre-computed findings identifiable by existing source_id (cpi, yente, etc.). Scoring treats all findings equally regardless of origin.

**Short-circuit on exact sanctions match (T2_EXACT_MATCH):**
- Pre-compute detects exact match → skip identity/adverse_media/disclosure agents → go straight to scoring → narrative
- Produces a **dedicated sanctions alert report** — a separate report template, NOT the full 7-theme assessment. This is a distinct report format, not a degraded version of the normal report.
- Sanctions alert includes: entity match details, sanctions list(s) matched, match confidence, OpenSanctions link (`https://opensanctions.org/entities/{entity_id}/`), country risk snapshot, EDD recommendation
- Implementation: new report renderer function (or a second mode in `render_report` — planner decides). The existing `render_report` expects full theme_assessments from scoring, which won't exist on the short-circuit path.

### Agent Architecture -- Split Research into Sub-Agents

**Motivation:** The monolithic research agent hits 190k+ tokens in some runs. 16+ tools, broad mandate, growing message history per tool call. Splitting into focused sub-agents with <10 tools each keeps individual contexts small. Estimated total token cost for split pipeline: ~80-115k (vs 190k monolithic) because each agent starts with a clean context and doesn't waste tokens on irrelevant tool calls.

The monolithic research agent is split into focused sub-agents:

**Pipeline shape:**
```
START → pre_compute → identity → [adverse_media, disclosure] → scoring → (grade C?) → gap_filler → scoring → narrative → END
```

Short-circuit path:
```
START → pre_compute → (exact match?) → scoring → narrative → END
```

**Identity agent** (runs after pre-compute, sequential):
- Tools: OpenCorporatesLookupTool, BrightData search/scrape (web fallback), YenteMatchTool (for screening discovered directors/BOs)
- Focus: OC disambiguation, web fallback for entities not in GLEIF/OC, BO/director discovery, screen discovered persons immediately
- Reads entity profile + screening from store (persisted by pre-compute)
- **Alias/trade name handling:** If identity discovers an alias or trade name for the primary entity (e.g., "Foxconn Technology Co Ltd" for "Foxconn"), it should NOT re-screen that name — it's the same entity, already screened in pre-compute. Only screen genuinely NEW persons (directors, BOs) or genuinely separate related entities (parent companies, subsidiaries).

**Adverse media agent** (runs after identity, parallel with disclosure):
- Tools: BrightData search, BrightData scrape, SummarizeTool, SummarizeBatchTool, SourceCatalogTool
- Focus: T3_ALLEGATION, T4_INCIDENT, T5_CORRUPTION -- labor allegations, environmental incidents, corruption adverse media
- ~3 distinct web search actions

**Disclosure agent** (runs after identity, parallel with adverse media):
- Tools: BrightData search, BrightData scrape, SummarizeTool, CheckModernSlaveryTool
- Focus: T3_MITIGATING, T4_SECTOR_BASE, T4_PERMITS, T7_NO_POLICY, T7_NO_STATEMENT, T7_NO_GRIEVANCE, T7_NO_AUDIT, T7_NO_SECTOR_CERT
- Company website scrape covers most T7 checks; modern slavery registries for T7_NO_STATEMENT

**Gap-filler agent** (conditional, only on confidence grade C):
- Tools: reduced set -- BrightData search/scrape, SummarizeTool, CheckModernSlaveryTool. No GLEIF/Yente (identity gaps are rare after dedicated identity agent; if T1 gap persists, flag as unresolvable)
- Low recursion limit (e.g., 10 steps vs 50 for other agents)
- Constrained prompt: "Fill EXACTLY these gaps: [list]. One targeted search per gap. Do NOT investigate new areas."
- Research gaps translated from theme IDs to natural language in the prompt builder using risk_framework.json theme descriptions (not raw codes like "T7")
- **Route by gap type, not just grade:** If confidence is C entirely because of T1 (identity) gaps that the gap-filler can't address (no GLEIF/Yente tools), skip the gap-filler — it would waste tokens and grade stays C regardless. Only route to gap-filler when the gaps are in themes it can actually fill (T3-T7 web research gaps). The routing function should inspect `research_gaps` theme IDs and check if any are fillable before dispatching.

**Parallel fan-in — store-only communication, no PipelineState conflict:**
Adverse media and disclosure do NOT return findings via PipelineState (which uses overwrite semantics). They write findings to the DataStore via `store.persist()` (in-memory dict, asyncio single-threaded = safe). Scoring reads all findings from the store, not from PipelineState. This avoids the overwrite problem entirely — the same pattern used in v1 where agents write to store and downstream reads from store.

Each parallel agent returns only non-overlapping PipelineState keys:
- `adverse_media` returns: `{"metadata": {"adverse_media_done": True, "adverse_media_timing": ...}}`
- `disclosure` returns: `{"metadata": {"disclosure_done": True, "disclosure_timing": ...}}`
- Neither returns `findings`, `entity_profile`, or `identified_persons` — those live in the store only

The shared `metadata` dict has overwrite semantics at the PipelineState level — if both agents return `{"metadata": {...}}`, the second overwrites the first's metadata entirely. The planner must solve this: either each agent reads current `state["metadata"]` and extends it before returning (read-modify-write), or a lightweight join node merges them after both complete. This is an implementation detail to resolve during planning.

**Note:** Verify during implementation that LangGraph StateGraph blocks the fan-in node (scoring) until all incoming parallel edges complete. Spike this before finalizing the graph wiring.

**Agent-to-agent context passing:** Downstream agents (adverse media, disclosure) get a ~200 token findings summary injected into their prompts via `_build_findings_summary()` (already exists). Includes legal name, directors found, screening hits. Agents know who to search for.

### Agent Retry/Error DRY -- AgentRunner Pattern

All agent wrappers share identical retry/fallback/transient-error logic (~40 lines each). Refactor using Codex-designed runner class with hooks:

**Pattern:** `AgentRunSpec` dataclass + `AgentRunner` class in new `srmf/agents/runner.py`

- `Invocation` dataclass: agent, user_message, recursion_limit
- `AgentContext` dataclass: state, toolsets, store, llm_factory, emit, tracker
- `AgentRunSpec`: name, build_initial (async hook), build_fallback (async hook), max_transient_retries, fallback_model
- `AgentRunner.run(spec, ctx)`: owns the retry loop -- GraphRecursionError (break), transient errors (retry), ValueError (rebuild agent via build_fallback hook)

Each wrapper provides two async hooks:
- `build_initial(ctx) -> Invocation` -- create agent with primary model
- `build_fallback(ctx, failed, exc) -> Invocation` -- rebuild with fallback model (research agent also rebuilds prompt from store state + rewrites user message)

Simple agents (scoring, narrative): fallback just swaps model, reuses prompt/message. Complex agents (identity, etc.): fallback can rebuild prompt and message -- explicit in their own hook, not hacked into core loop.

### Sub-Agent Prompt Design

Each sub-agent (identity, adverse media, disclosure, gap-filler) gets its own prompt. Hybrid approach: base template per agent in prompts.json, dynamic context injected by each agent's prompt builder.

**Shared principles across all sub-agent prompts:**
1. **Pre-compute awareness** -- prompt lists what's already computed (country indicators, screening results, entity profile). Agent knows not to repeat this work.
2. **Scope constraints** -- each agent's prompt explicitly lists which indicators/themes are in its scope. It does NOT investigate areas outside its mandate.
3. **Stop conditions** -- "if you have findings for all themes in your scope, consider stopping"
4. **Findings summary injection** -- downstream agents (adverse media, disclosure) get `_build_findings_summary()` output injected, so they know the legal name, directors, and screening hits from earlier stages.

**Gap-filler prompt is distinct:**
- Receives natural language descriptions of gaps (not theme IDs)
- Constrained: "Fill EXACTLY these gaps. One targeted search per gap. Do NOT investigate new areas."
- Pass 2 semantics: reads existing findings from store to avoid duplicating work

### Config-Driven Indicator Mapping (from 03-03)

Subsumes unexecuted plan 03-03. Externalize all hardcoded indicator IDs from screening.py:

**6 coupling points to eliminate:**
1. `classify_match` PEP threshold selection -- string check → `framework.pep_indicators` set membership
2. `classify_match` sanctions refinement -- hardcoded T2_SANCTIONS → `framework.sanctions_base_indicator` + `sanctions_refinement_map`
3. `_screen_via_xml` list routing -- hardcoded dict → `config.xml_list_routing`
4. `_apply_fuzzy_cap` indicator set -- hardcoded set → `framework.sanctions_family_indicators`
5. `_build_summary` sanctions hit detection -- hardcoded set → `framework.sanctions_family_indicators`
6. `_build_summary` PEP/Interpol flags -- hardcoded IDs → `framework.pep_indicators` / `framework.interpol_indicators`

**New config/code:**
- `screening_roles` section in `risk_framework.json` (pep_indicators, interpol_indicators, sanctions config)
- `xml_list_routing` in `entity_resolution.json` screening section
- `FrameworkIndicators` class + `load_framework_indicators()` validated loader in `entity_config.py`
- Fail-fast validation for all indicator references

### Pipeline Observability

**Execution trace:**
- Structured summary of pipeline execution: which nodes ran, duration, short-circuit/fallback events
- Feeds into investigation notes appendix in the report (existing Phase 8 design decision)

**Pre-compute hit summary:**
- Visible in CLI progress display: "Pre-compute: 11 country indicators loaded, 2 sanctions hits found, 1 PEP match"
- Immediate signal before LLM agents start

**Progress display:**
- All nodes visible in Rich progress table (6-7 rows): Pre-compute, Identity, Adverse Media, Disclosure, Scoring, Narrative (+ Gap Filler if triggered)
- Parallel nodes (adverse media + disclosure) show as two active rows with simultaneous spinners
- Pre-compute appears as its own visible node -- reinforces architectural separation, makes short-circuit path clear

**Token usage:** Per-agent breakdown in usage tracking. Report shows tokens used by each agent (Identity: 25k, Adverse Media: 35k, etc.) for tuning.

### Plan Sequencing

This phase is large — target 4-5 plans, sequenced so each builds on the previous and is independently committable and testable:

1. **Config extraction** (03-03 subsumption) — screening_roles in risk_framework.json, xml_list_routing in entity_resolution.json, FrameworkIndicators loader, refactor screening.py to zero hardcoded indicators. Must land first because everything else touches screening.
2. **AgentRunner + pre-compute node** — extract retry/fallback into AgentRunner pattern, build pre_compute node (country lookups + resolve_entity), wire into graph before research. Existing research agent still runs after pre-compute.
3. **Agent split + graph rewiring** — split research agent into identity, adverse_media, disclosure, gap_filler. Rewire graph to new pipeline shape with parallel fan-in and conditional gap-filler routing. Remove old monolithic research agent.
4. **Sanctions alert + sub-agent prompts** — dedicated sanctions alert report template for short-circuit path. Per-agent prompt templates in prompts.json with pre-compute awareness, scope constraints, stop conditions.
5. **Observability + testing** — execution trace, pre-compute hit summary, progress display updates for new nodes, per-agent token breakdown, integration tests for new graph scenarios.

### Testing Strategy

- Unit test each agent wrapper independently (mock tools, verify store reads/writes) -- same pattern as v1
- Integration test graph routing using `_build_test_graph()` helper with injectable mock wrappers
- Test scenarios: normal flow, short-circuit on sanctions match, confidence C → gap-filler → scoring retry, parallel execution of adverse_media + disclosure
- Keep existing E2E test (Foxconn/TW/Electronics) -- exercises new graph shape

### Claude's Discretion

- Exact recursion limits per agent (identity, adverse media, disclosure, gap-filler)
- Finding ID prefix conventions per agent
- Exact prompt text for each sub-agent
- Implementation details of the execution trace data structure

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Pipeline architecture
- `srmf/agents/graph.py` -- Current graph wiring (START → research → scoring → narrative → END)
- `srmf/agents/research_agent.py` -- Current research wrapper with pre-persist logic, Mode A resolution, country findings
- `srmf/agents/scoring_agent.py` -- Current scoring wrapper with retry/fallback
- `srmf/agents/narrative_agent.py` -- Current narrative wrapper with retry/fallback
- `srmf/agents/state.py` -- PipelineState TypedDict, route_after_scoring

### Screening and indicators
- `srmf/tools/screening.py` -- ScreenEntityTool with 6 hardcoded coupling points (03-03 scope)
- `srmf/tools/entity_config.py` -- EntityResolutionConfig, load_entity_resolution_config, load_screening_config
- `srmf/tools/entity_resolver.py` -- resolve_entity() (moving to pre-compute)
- `srmf/conf/risk_framework.json` -- Theme/indicator definitions, scoring rules, will get screening_roles section
- `srmf/conf/entity_resolution.json` -- Screening config, dataset_routing, will get xml_list_routing

### Store and data
- `srmf/store/base.py` -- DataStore ABC, accessor classes, ScoringOutcome
- `srmf/store/file_store.py` -- FileDataStore implementation (in-memory persist, file-based curated data reads)
- `srmf/tools/findings.py` -- build_finding_record()
- `srmf/tools/registry.py` -- Toolsets, tool registration

### CLI and observability
- `srmf/cli.py` -- CLI entry point, Rich progress display
- `srmf/observability.py` -- AgentCallback, UsageTracker, create_emit, StreamWriter
- `srmf/conf/prompts.json` -- Agent prompt templates

### Scoring methodology
- `docs/FRAMEWORK.md` -- Scoring methodology, point tables, traffic-light bands
- `docs/DATA_REFERENCE.md` -- External data source details

### Unexecuted plan being subsumed
- `.planning/phases/03-sanctions-compliance/03-03-PLAN.md` -- Config-driven indicator mapping plan with detailed must_haves, coupling points, and task breakdown

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `_build_findings_summary()` in research_agent.py -- ~200 token summary of store state. Reuse for downstream agent prompt injection.
- `create_emit()` / `AgentCallback` / `UsageTracker` in observability.py -- existing progress event infrastructure. Extend for new nodes.
- `build_finding_record()` in findings.py -- validated FindingRecord construction. All agents use this.
- `resolve_entity()` in entity_resolver.py -- GLEIF + Yente resolution. Moving to pre-compute, keeping function intact.

### Established Patterns
- Agent wrappers: create fresh agent per call, invoke, read results from DataStore (not agent return)
- Store-based communication: agents write to store, downstream reads from store. No state passing via PipelineState for findings.
- Retry pattern: GraphRecursionError (break), transient errors (retry once), ValueError (fallback model). Identical across all 3 wrappers.
- Pre-persist before agent: country data and entity resolution are persisted before LLM agent invocation for crash-safety.

### Integration Points
- `build_graph()` in graph.py -- needs new nodes added, parallel edges, conditional short-circuit
- `cli.py` progress display -- needs new node rows, parallel spinner support
- `prompts.json` -- needs new prompt templates for identity, adverse_media, disclosure, gap_filler agents
- `Toolsets` in registry.py -- needs new tool groupings per sub-agent

</code_context>

<specifics>
## Specific Ideas

- OpenSanctions entity link (`https://opensanctions.org/entities/{entity_id}/`) must appear in sanctions alert report -- entity_id is already captured in YenteMatch and ScreenEntityMatch
- Pre-compute summary line in progress display: "11 country indicators loaded, 2 sanctions hits found"
- 03-03's must_haves (zero hardcoded indicator IDs, FrameworkIndicators loader, fail-fast validation) carry over as requirements

</specifics>

<deferred>
## Deferred Ideas

- Cost estimation (token usage x model pricing per assessment) -- nice-to-have, not in scope
- Cross-run tool failure analytics (success/failure rates per tool) -- needs persistent storage, v2+
- Confidence grade trajectory tracking (before/after gap-filler) -- could be added later
- FileDataStore rename (misleading name since findings are in-memory) -- cosmetic, not worth it now

</deferred>

---

*Phase: 09-pipeline-refinement*
*Context gathered: 2026-03-19*
