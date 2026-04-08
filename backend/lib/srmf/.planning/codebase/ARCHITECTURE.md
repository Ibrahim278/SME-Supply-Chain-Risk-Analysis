# Architecture

**Analysis Date:** 2026-03-14

## Pattern Overview

**Overall:** Agentic 3-tier pipeline with LangGraph ReAct agents + in-memory tool-based store

**Key Characteristics:**
- **Three-agent ReAct pipeline:** Research → Scoring → Narrative agents, each with dedicated tool sets
- **Tool abstraction layer:** Generic `ToolBase[I, O]` ABC with `ToolResult[O]` envelope; tools wrapped via `make_tool()` factory for LangGraph compatibility
- **Centralized configuration-driven system:** All scoring rules, indicators, weights, trust tiers, and red flags loaded from `risk_framework.json` and `source_catalog.json` at runtime — zero hardcoded logic
- **Per-request state machine:** `PipelineState` flows through agents with conditional feedback loop (Scoring → Research if confidence grade is C)
- **Dependency injection pattern:** Tools receive `store` and `http_client` via `ToolDeps` dataclass; agents receive `Toolsets` and `DataStore` as keyword arguments
- **In-memory data store:** `FileDataStore` implements `DataStore` ABC, caching config and curated data in memory, persisting findings/profiles to an in-memory per-request store

## Layers

**Configuration Layer:**
- Purpose: Load and provide runtime access to framework metadata, source registry, and curated datasets
- Location: `srmf/store/base.py`, `srmf/store/file_store.py`
- Contains: `DataStore` ABC, `FileDataStore` implementation, accessor classes (`RiskFramework`, `SourceTrustCatalog`, `CpiData`, `IlabData`, etc.)
- Depends on: Config files (`srmf/conf/risk_framework.json`, `srmf/conf/source_catalog.json`), curated data (`data/curated/*.json`)
- Used by: All tools, agents, scoring engine

**Tool Layer:**
- Purpose: Implement domain-specific data access and research capabilities
- Location: `srmf/tools/`
- Contains: 24 tool classes organized by domain (identity, sanctions, labor, environment, governance, web, findings store, scoring, narrative)
- Depends on: `DataStore`, `httpx.AsyncClient`, Pydantic models
- Used by: Agent wrappers (via `Toolsets` and `make_tool()`)

**Agent Layer:**
- Purpose: Orchestrate tool invocation sequences with LLM-driven reasoning
- Location: `srmf/agents/` (under development)
- Contains: Three `create_react_agent` instances wrapped as `run_research()`, `run_scoring()`, `run_narrative()` functions
- Depends on: `Toolsets`, `DataStore`, `PipelineState`, LLM client (via `get_llm()`)
- Used by: Parent state graph

**Graph / Orchestration Layer:**
- Purpose: Manage state flow, conditional routing, and agent invocation
- Location: `srmf/agents/graph.py` (not yet created)
- Contains: Parent `StateGraph`, `initial_state()` factory, `route_after_scoring()` conditional router
- Depends on: All three agent wrappers, `PipelineState`, `build_toolsets()`
- Used by: CLI entry point (`srmf/cli.py`)

**Foundation Utilities (planned):**
- `srmf/entity.py` — Country helpers (ISO code resolution, region mapping)
- `srmf/llm.py` — LLM factory singleton (`get_llm()`)
- `srmf/http.py` — HTTP client singleton (shared `httpx.AsyncClient` with retry/timeout defaults)
- Note: These modules are planned but not yet created

**Prompts:**
- `srmf/conf/prompts.json` — Agent prompt templates loaded via `load_prompt()` (planned)

## Data Flow

**End-to-End Assessment Pipeline:**

1. **Initialization:** CLI receives supplier name, country, sector. Calls `build_toolsets(deps)` to instantiate all tools, then `build_graph()` to compile parent graph.

2. **Initial State:** `initial_state(supplier_name, country, sector)` creates `PipelineState` with empty findings, entity profile, profiles, zero loop count.

3. **Research Phase:** Parent graph invokes `run_research(state)` → Research agent uses tools (GLEIF, Yente, OpenCorporates, sanctions, labor, environment, web) to gather findings. Agent syncs findings to `FileDataStore` collections. Wrapper returns dict with `findings`, `entity_profile`, `identified_persons`, `metadata`, `loop_count++`, `research_gaps=[]` (reset). Parent updates state (overwrite semantics).

4. **Scoring Phase:** Parent graph invokes `run_scoring(state)` → Scoring agent reads findings from store via `get_findings`, evaluates each theme using `calculate_theme_score`, applies scoring rules from `risk_framework.json`, assesses confidence grade (A/B/C) via `assess_confidence`, checks red flags via `check_red_flags`, saves outcome via `save_scoring_outcome`. Returns `theme_scores`, `composite_score`, `confidence_grade`, `red_flags`, `research_gaps` (if gap identified).

5. **Feedback Decision:** Router `route_after_scoring(state)` checks if `confidence_grade == "C"` and `loop_count < max_iterations`. If true, route back to Research with populated `research_gaps`. Otherwise, proceed to Narrative.

6. **Narrative Phase:** Parent graph invokes `run_narrative(state)` → Narrative agent reads scores and findings, assembles theme assessments, generates executive summary and key gaps, renders final report (markdown + JSON). Returns `report_markdown`, `report_json`.

7. **Output:** CLI returns final report to user or API caller.

**State Management:**

- `PipelineState` is a TypedDict (for LangGraph StateGraph compatibility, defined in Phase 1) with fields: `supplier_name`, `country`, `sector`, `findings`, `entity_profile`, `identified_persons`, `theme_scores`, `composite_score`, `confidence_grade`, `red_flags`, `research_gaps`, `loop_count`, `report_markdown`, `report_json`
- State flows through parent graph with **overwrite semantics** (each agent returns a dict; parent replaces matching fields, no `operator.add`)
- Each agent discards internal LLM messages; only domain fields propagate

## Key Abstractions

**ToolBase[I, O]:**
- Purpose: Generic base class for all tools
- Examples: `GleifLookupTool`, `ScreenSanctionsFilesTool`, `CalculateThemeScoreTool`, `RenderReportTool`
- Pattern: Subclass declares `input_model` (ClassVar), `source_id`, `name`, `description` as class attributes; implements `async def run(inp: I) -> ToolResult[O]`. Returns `ToolResult[O]` via `self.success(data)` or `self.failure(error)`

**ToolResult[O]:**
- Purpose: Generic envelope for all tool returns
- Fields: `ok` (bool), `source_id` (str), `data` (O | None), `error` (str | None)
- Pattern: Used by all 24 tools; standardizes return shape for LangGraph

**make_tool(tool_obj):**
- Purpose: Adapt ToolBase instance to LangGraph-compatible `@tool` function
- Pattern: Wraps `tool_obj.run()` to parse kwargs into `input_model`, invoke async, and serialize result to dict via `model_dump(mode="json")`

**ToolDeps:**
- Purpose: Frozen dataclass containing `store: DataStore` and `http_client: httpx.AsyncClient`. Injected into all tools via constructor. Defined in `srmf/tools/deps.py`.

**Toolsets:**
- Purpose: Immutable container of tool lists grouped by agent phase
- Fields: `research: list`, `scoring: list`, `narrative: list`
- Factory: `build_toolsets(deps: ToolDeps) -> Toolsets` instantiates all 24 tools with injected `store` and `http_client`

**DataStore & Accessors:**
- Purpose: Provide runtime access to configuration and curated data with lazy loading and caching
- Examples: `RiskFramework`, `SourceTrustCatalog`, `CpiData`, `IlabData`, `EpiIndex`, `ItucIndex`, `GsiIndex`, `TipIndex`
- Pattern: Accessor classes wrap JSON/CSV data; implement query methods (e.g., `RiskFramework.indicators_for_theme(theme_id)`, `SourceTrustCatalog.domain_tier(domain)`)
- Caching: `FileDataStore._cache` dict holds loaded accessors; invalidated explicitly only by data refresh operations

**FindingRecord:**
- Purpose: Canonical model for research findings
- Fields: `finding_id`, `source_id`, `source_url`, `source_tier`, `source_type` (api|curated|web_search|web_scrape), `theme_tags`, `indicator_ids`, `category`, `summary`, `raw_data`, `confidence`, `timestamp`, `status` (confirmed|alleged|negative|needs_review)
- Pattern: Persisted to store collections; deduplicated by deterministic `finding_id`

**PipelineState:**
- Purpose: Shared state container flowing through parent graph
- Fields: Supplier identity (name, country, sector), research artifacts (findings, entity_profile, identified_persons), scoring results (theme_scores, composite_score, confidence_grade, red_flags), narrative outputs (report_markdown, report_json), control flow (research_gaps, loop_count)
- Pattern: TypedDict; agents return dict subsets; parent updates via overwrite semantics

## Entry Points

**CLI Entry Point:**
- Location: `srmf/cli.py` (not yet created)
- Triggers: User runs `srmf assess --supplier-name <name> --country <code> --sector <sector>`
- Responsibilities: Parse CLI args, initialize `ToolDeps` (store + http_client), call `build_toolsets(deps)`, call `build_graph(toolsets)`, invoke graph with `await graph.ainvoke(initial_state())`, return report

**Graph Build Entry Point:**
- Location: `srmf/agents/graph.py` (not yet created)
- Function: `build_graph(toolsets: Toolsets, store: DataStore) -> CompiledStateGraph`
- Responsibilities: Create parent `StateGraph`, add node for each agent wrapper (partially applied with `toolsets` and `store`), add router node, set entry point, compile

**Tool Instantiation:**
- Location: `srmf/tools/registry.py`
- Function: `build_toolsets(deps: ToolDeps) -> Toolsets`
- Responsibilities: Instantiate all 24 tool classes with injected `store` and `http_client`, wrap each via `make_tool()`, organize into `Toolsets` dataclass

## Error Handling

**Strategy:** Tool-level and agent-level error handling with confidence downgrade

**Patterns:**
- **Tool failures:** Tools catch exceptions, return `ToolResult(ok=False, error=<message>)`. Agent continues with next tool call; `metadata.failed_sources` list tracks failed source IDs.
- **Confidence downgrade:** If sources fail or tier distribution is poor, `assess_confidence()` returns grade C, triggering feedback loop.
- **LLM errors:** If agent invocation fails (rate limit, API error), exception bubbles to CLI. CLI logs and exits gracefully.

## Cross-Cutting Concerns

**Logging:**
- Framework-agnostic approach: Tools log via standard `logging` module. Each tool imports `import logging; logger = logging.getLogger(__name__)` and logs at `DEBUG` level on tool entry, `INFO` on success, `ERROR` on failure.
- Agents log ReAct step counts, tool calls, and final state at `INFO` level.
- CLI configures root logger at startup.

**Validation:**
- Input validation via Pydantic models (all `Input` models in `srmf/tools/models.py` have `ConfigDict(extra="forbid")`)
- Output validation via `ToolResult[O]` + `Data` models; agent wrappers validate returned dict matches `PipelineState` schema
- Framework metadata validation: `RiskFramework` lazily builds indicator index on first query; raises `KeyError` if theme/indicator not found

**Authentication & Secrets:**
- API keys loaded from `.env` via `dotenv.load_dotenv()` in `srmf/config.py`
- `OPENROUTER_API_KEY`, `BRIGHTDATA_MCP_URL`, `COMPANIES_HOUSE_API_KEY` checked at tool instantiation time; if missing, tool skips or returns `ok=False`
- No secrets logged; tool errors sanitize API responses before returning

---

*Architecture analysis: 2026-03-14*
