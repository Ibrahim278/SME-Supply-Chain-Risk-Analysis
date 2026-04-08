# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Is

SRMF (Supplier Risk Management Framework) is an AI-powered supplier risk assessment pipeline. Given a supplier name, country (ISO-2), and sector, it runs a multi-agent LangGraph pipeline that researches the entity across sanctions lists, corporate registries, adverse media, forced labor databases, and ESG indices, then scores the supplier across 7 risk themes (T1-T7) and generates a markdown + JSON report.

## Commands

```bash
# Run assessment
.venv/bin/python -m srmf assess -n "Acme Corp" -c US -s "Manufacturing"
.venv/bin/python -m srmf assess -n "Acme Corp" -c US -s "Manufacturing" -v  # verbose (shows LLM reasoning)
.venv/bin/python -m srmf assess -n "Acme Corp" -c US -s "Manufacturing" --debug  # debug logging + tracebacks

# Run all tests (717 tests, ~12s)
.venv/bin/python -m pytest tests/ -q

# Run a single test file
.venv/bin/python -m pytest tests/test_gleif.py -q

# Run a single test
.venv/bin/python -m pytest tests/test_gleif.py::test_gleif_lookup_success -q

# Run tests with printed output (tests use --show-output flag)
.venv/bin/python -m pytest tests/test_gleif.py --show-output

# Tests requiring live external services (skip in CI)
.venv/bin/python -m pytest tests/test_pipeline_live.py -q  # needs OpenSanctions + BrightData
.venv/bin/python -m pytest tests/test_e2e_graph.py -q      # needs all services
```

## Architecture

### Pipeline Graph (LangGraph StateGraph)

```
START -> pre_compute -> [identity | scoring*]
                              |
                    [adverse_media, disclosure]  (parallel fan-out)
                              |
                           scoring  (fan-in)
                              |
                    [gap_filler | narrative]
                              |
                             END

*Short-circuit path: exact sanctions match skips straight to scoring -> narrative
```

Key routing logic in `srmf/agents/state.py`:
- `route_after_precompute`: short-circuit on sanctions match → scoring, else → identity
- `route_after_scoring`: confidence grade C with fillable gaps (T3-T7) → gap_filler loop, else → narrative

### Core Layers

**Pipeline state** (`srmf/agents/state.py`): `PipelineState` is a TypedDict with plain overwrite semantics — no `Annotated` reducers. This is intentional to avoid a 4x duplication bug at subgraph boundaries.

**Agent wrappers** (`srmf/agents/*_agent.py`): Each pipeline node has a wrapper that creates a ReAct agent, invokes it via `AgentRunner`, reads results from the `AssessmentStore` (not agent return values), and returns a partial state update dict. Agents communicate through the store, not through state keys.

**AgentRunner** (`srmf/agents/runner.py`): Standardized retry/fallback loop handling GraphRecursionError (use partial results), transient HTTP errors (retry), and ValueError/provider errors (fallback model).

**Context management** (`srmf/agents/middleware.py`): `@before_model` middleware prevents context overflow. Monitors token count before each LLM call; when over 80% of the model's context window, trims old messages: strips AIMessage content (keeps `tool_calls` metadata), replaces ToolMessage content with a compact summary, stashes originals in-memory. Agents can call `recall_tool_result(tool_call_id=...)` to retrieve trimmed data. Context window sizes are auto-detected from OpenRouter's `/api/v1/models` endpoint; override with `CONTEXT_WINDOW_TOKENS` env var (0 = auto-detect). All agent wrappers use `create_managed_agent` which injects the middleware and recall tool.

**Tool system** (`srmf/tools/base.py`): `ToolBase` ABC with typed Pydantic input/output models. `make_tool()` wraps them as LangGraph-compatible `@tool` functions. Every tool returns `ToolResult[O]` with `ok`, `source_id`, `data`, `error`.

**Tool DI** (`srmf/tools/registry.py`): `build_toolsets()` constructs all tool instances once per run and returns a `Toolsets` dataclass with per-agent tool lists (each agent gets <10 tools). Tools get dependencies via `ToolDeps` (run_context, assessment_store, http_client, llm, embeddings, supplier_country).

**Snapshots & Providers** (`srmf/snapshots.py`, `srmf/interfaces.py`, `srmf/providers/`): Config, prompts, and reference data are frozen into immutable snapshots at run start (`AssessmentConfigSnapshot`, `PromptSnapshot`, `ReferenceDataSnapshot`), bundled into a `RunContext`. Tools read config synchronously from snapshots. Mutable per-run state (findings, entity profile, scoring outcome, report) goes through `AssessmentStore` (`srmf/interfaces.py` protocol, `srmf/providers/store.py` file-backed implementation). Reference data (CPI, WGI, sanctions, forced labor) is loaded via `ReferenceDataProvider` (`srmf/providers/reference_data.py`).

**Domain models** (`srmf/models.py`): Shared type aliases and accessor classes — `RiskFramework`, `SourceTrustCatalog`, `ScoringOutcome`, `EntityProfile`, `PipelineInput`, etc.

**LLM** (`srmf/llm.py` + `srmf/providers/llm.py`): All LLM calls go through OpenRouter via `ChatOpenAI`. `srmf/llm.py` contains pure helper functions (`create_llm`, `create_embeddings`, `_reasoning_kwargs`, `cosine_similarity_top_k`). Per-model caching lives in `DefaultLlmProvider` (`srmf/providers/llm.py`), keyed by (model, api_key, base_url). Per-agent model overrides configurable via env vars (e.g., `IDENTITY_LLM_MODEL`). Separate summarize LLM and embeddings model.

**Observability** (`srmf/observability.py` + `srmf/events.py`): 11 typed event dataclasses (`AssessmentEvent` base + `AssessmentStarted`, `NodeStarted`, `NodeCompleted`, `ToolCalled`, `ToolCompleted`, `ToolFailed`, `LlmCompleted`, `RunWarning`, `RunCompleted`, `RunFailed`, `RunCancelled`). `AgentCallback` (LangChain AsyncCallbackHandler) emits typed events via `EventSink`. `UsageTracker` accumulates token counts. Service streams graph with `stream_mode=["updates"]` and emits `NodeCompleted` from update chunks.

### Config Files (srmf/conf/)

- `risk_framework.json`: 7 risk themes (T1-T7), indicators, scoring rules, traffic light bands, confidence grades, red flag triggers
- `source_catalog.json`: source trust tiers, domain trust ratings, country-specific source directories
- `prompts.json`: system prompts for all 7 agents (identity, adverse_media, disclosure, gap_filler, scoring, narrative, research)
- `entity_resolution.json`: GLEIF/OC resolution chain config
- `sector_goods_mapping.json`: sector → goods mapping for forced labor checks

### External Dependencies

- **OpenRouter** (required): LLM inference — all models via `OPENROUTER_API_KEY`
- **OpenSanctions/Yente** (required): Self-hosted at `YENTE_BASE_URL`, entity matching and sanctions screening
- **BrightData MCP** (required for web research): Web search and scraping via `BRIGHTDATA_MCP_URL`
- **OpenCorporates**: Corporate registry lookups (scraped listing page only)
- **GLEIF**: LEI lookups (free public API)
- **Transparency International CPI API**: Corruption Perception Index
- **World Bank API**: WGI governance indicators, ESG data

## Testing Conventions

- Tests use pytest with async support. Most tests mock HTTP responses and don't require live services.
- Test fixtures live in `tests/fixtures/` as JSON/XML files. Load with `conftest.load_fixture("name")`.
- The `show_output` fixture + `--show-output` flag enables printing tool results for manual inspection.
- `conftest.py` auto-resets `scrape_failed_domains` between tests.
- Every test should print actual results (not just assert silently) when `--show-output` is passed.

## Coding Standards

- **Spike before implement**: When a task involves an unfamiliar library API or the plan makes a claim about how something works (parameter names, method signatures, config format), run a small throwaway test script first to verify. Don't trust plan snippets blindly.
- Use Pydantic models from `srmf/tools/models.py` for tool I/O and `srmf/models.py` for shared domain models (e.g., `EntityProfile`).
- Use `srmf/config.py` for all paths, endpoints, and config values — never hardcode.
- Verify new modules import cleanly: `.venv/bin/python -c "from srmf.<module> import <thing>"`

### Code Quality

Follow **SOLID** and **DRY** principles:

- **Single responsibility** — each module, class, and method does one thing. Well-separated units enable clean cross-cutting concerns (timing, logging, retries) via decorators instead of inline clutter.
- **Open/closed** — extend behavior through composition (decorators, new classes) rather than modifying existing working code.
- **Liskov substitution** — subtypes must be drop-in replacements. Don't override methods with incompatible signatures or surprising side effects.
- **Interface segregation** — don't force consumers to depend on methods they don't use. Keep interfaces small and focused.
- **Dependency inversion** — depend on abstractions, not concretions. Use typed dataclasses, `Protocol`, or concrete types for dependency injection. No `deps: Any` with duck typing.
- **DRY** — if the same logic appears 3+ times, extract it. But don't abstract prematurely — three copies is the threshold, not two.

Additional rules:

- **Intentional exception handling** — catch the narrowest exception that makes sense. Never list specific exceptions alongside a catch-all.
- **Hoist loop-invariant work** — don't repeat expensive calls (API, DB, IO) inside loops when the result doesn't change per iteration.
- **No runtime metaprogramming workarounds** — if you need `type()`, `setattr()`, or similar hacks to satisfy an interface, the interface is wrong. Fix it.
- **Performance instrumentation belongs in production code** — use decorators on methods that call external services. No manual timing scattered inside method bodies.

## Code Review

- **External AI reviewers** (Codex, Gemini) will review all work after each phase. Write clean, correct code the first time — don't leave sloppiness for reviewers to catch. Assume every module, interface, and test will be scrutinized for correctness, consistency, and adherence to project conventions.

## Git

- Do NOT add `Co-Authored-By` lines to commits. A `prepare-commit-msg` hook strips them automatically.
- Stage only relevant files — no log files, `.pyc`, `.env`, etc.

## MCP Tools Available

- **context7** — Use `resolve-library-id` then `query-docs` to look up library documentation before writing code that uses unfamiliar APIs (LangGraph, LangChain, Pydantic, etc.).
- **brightdata** — `search_engine`, `search_engine_batch`, `scrape_as_markdown`, `scrape_as_html`, `scrape_batch`, `session_stats`. For web research when needed.
- **codebase-memory** — `index_repository`, `search_graph`, `search_code`, `query_graph`, `get_architecture`, `get_code_snippet`, `trace_call_path`, `detect_changes`, `manage_adr`. For codebase exploration, call tracing, and impact analysis.

## Key Reference Files

- `docs/FRAMEWORK.md` — Scoring methodology, point tables, traffic-light bands.
- `docs/DATA_REFERENCE.md` — External data source endpoints, formats, fields, access details.
- `.env.example` — Environment variable reference.

## Key Patterns

- **Agents read results from AssessmentStore, not return values.** The wrapper reads store after agent invocation (e.g., `assessment_store.scoring_outcome()`), then maps to state update dict.
- **External call budgets** (`srmf/tools/budget.py`): Per-agent caps on expensive external tool calls (BrightData, etc.), configured via env vars like `IDENTITY_EXTERNAL_BUDGET`.
- **BrightData circuit breaker**: Auto-disables after `BRIGHTDATA_MAX_CONNECT_FAILURES` connection failures.
- **Scrape fallback** (`srmf/tools/scrape.py`): Falls back to direct httpx fetch when BrightData is unavailable, with per-domain failure tracking.
- **Finding records**: Structured evidence units persisted to AssessmentStore with theme, source_id, trust tier, and content. The scoring engine reads findings to compute indicator scores.
