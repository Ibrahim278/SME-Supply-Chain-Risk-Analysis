# Phase 1: Foundation - Context

**Gathered:** 2026-03-14
**Status:** Ready for planning

<domain>
## Phase Boundary

All shared infrastructure so that tool implementations can import and use PipelineState, HTTP client, LLM factory, EntityProfile, and prompt templates without building their own. Covers INFR-01 through INFR-05 plus config validation and test infrastructure.

</domain>

<decisions>
## Implementation Decisions

### EntityProfile Scope
- Claude's discretion on field set — use old plan model as starting point, adjust based on what tools actually need
- Claude's discretion on tracking input name vs resolved name (input name already in PipelineState.supplier_name)
- CLI accepts ISO-2 country codes; design entity helpers so they can also resolve full country names later (FastAPI will need that)
- Claude's discretion on whether directors/beneficial_owners use PersonRecord or stay as dicts

### Failure Resilience
- Always continue on API failure — never abort the pipeline due to a single source being down
- Track failed sources in the store, lower confidence grade, and note gaps in the report
- HTTP client does client-level retry: 3 retries with exponential backoff on transient errors (429, 502, 503, 504)
- Failed sources surfaced in a "Data Gaps" section of the final report — full transparency

### Agent Prompt Templates
- Single prompts.json file with keys per agent (research, scoring, narrative), {variable} substitution
- Scoring agent prompt must include heuristics for judgemental indicators: severity -> upper range, recency <=12mo -> upper third, 2+ independent sources -> upper half, tier 4 -> lower half
- Claude's discretion on overall prompt content — use old plan prompts as starting point, adjust based on what works
- Claude's discretion on whether to include explicit search query patterns in Research prompt

### PipelineState Contract
- Claude's discretion on field set — use old plan TypedDict as starting point, adjust if needed
- Store-based architecture confirmed: tools write to DataStore during execution, agent wrappers sync store -> PipelineState after each run
- Track timing/duration per agent node in metadata (for Rich progress output in Phase 8)
- Overwrite semantics on all state fields — no operator.add (causes 4x duplication at subgraph boundaries)
- Claude's discretion on feedback loop max iterations (old plan uses GRAPH_MAX_ITERATIONS=2, meaning 1 retry)

### Claude's Discretion
- EntityProfile field choices and typing (PersonRecord vs dict for nested people)
- Prompt content details beyond the locked decisions above
- PipelineState field additions/removals beyond the core contract
- Feedback loop iteration limit
- Whether to include search query patterns in Research prompt
- Test infrastructure patterns (fixtures, async test setup)

</decisions>

<specifics>
## Specific Ideas

- "Use what's best for CLI" for country input (ISO-2), but design so FastAPI can accept full names later
- Scoring heuristics should be in the prompt, not left to pure LLM judgment — consistency across runs matters
- Failed sources must be visible in the report, not just silently affect confidence

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/config.py`: All HTTPX timeout values, OpenRouter config, LLM model, API URLs already defined
- `srmf/tools/base.py`: ToolBase ABC, ToolResult generic envelope, make_tool factory — complete
- `srmf/tools/models.py`: All 50+ Pydantic input/output/helper models — complete
- `srmf/tools/deps.py`: ToolDeps dataclass (store + http_client) — complete
- `srmf/tools/registry.py`: Tool registry exists
- `srmf/store/base.py`: DataStore ABC + RiskFramework, SourceTrustCatalog, and 7 index accessor classes — complete
- `srmf/store/file_store.py`: FileDataStore implementation — complete

### Established Patterns
- Pydantic v2 with `ConfigDict(extra="forbid")` on all models
- Async-first: all tool methods are `async def run()`
- Generic envelope: `ToolResult[O]` wraps every tool return
- Lazy accessor caching in store (e.g., `_indicator_index`, `_sorted_domains`)
- DI via ToolDeps frozen dataclass — tools get store + http_client at construction

### Integration Points
- `srmf/agents/` package does not exist yet — needs __init__.py, state.py
- `srmf/models.py` does not exist yet — EntityProfile goes here
- `srmf/llm.py` does not exist yet — LLM factory singleton
- `srmf/http.py` does not exist yet — HTTP client singleton
- `srmf/conf/prompts.json` does not exist yet — agent prompt templates
- `srmf/entity.py` does not exist yet — country/entity resolution helpers
- Config already has PROMPTS_PATH pointing to `srmf/conf/prompts.json`

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 01-foundation*
*Context gathered: 2026-03-14*
