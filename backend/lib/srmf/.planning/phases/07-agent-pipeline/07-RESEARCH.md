# Phase 7: Agent Pipeline - Research

**Researched:** 2026-03-18
**Domain:** LangGraph ReAct agents, parent StateGraph orchestration, async store refactoring
**Confidence:** HIGH

## Summary

Phase 7 wires three ReAct agents (Research, Scoring, Narrative) into a parent StateGraph with a conditional feedback loop. The research confirms the installed LangGraph v1.1.2 / langchain v1.2.12 stack supports two agent factories: the deprecated `create_react_agent` from `langgraph.prebuilt` and its replacement `create_agent` from `langchain.agents`. Both produce `CompiledStateGraph` instances with identical capabilities. The new `create_agent` uses `system_prompt` instead of `prompt` and replaces node name `"agent"` with `"model"`. Given that `create_react_agent` is deprecated (removed in LangGraph v2.0), the project should use `langchain.agents.create_agent` from the start.

The wrapper pattern is verified: each wrapper creates a fresh agent, invokes it with `ainvoke({"messages": [user_msg]}, config={"recursion_limit": N})`, reads results from the DataStore (not from the agent return), and returns a dict of PipelineState field updates. The parent StateGraph uses overwrite semantics -- no `messages` field on PipelineState, no message accumulation. Agent message isolation is achieved by having each wrapper create a fresh agent per call.

The async store refactor is straightforward: `persist`, `fetch`, `fetch_many`, and `all` on `DataStore` ABC and `FileDataStore` become async. Eight call sites across tools (findings, scoring, summarize, report) need `await` added. The entity resolver refactor removes OC from `resolve_entity()`, leaving only GLEIF + Yente in parallel with `resolution_depth` limited to `"lei"` or `"name_only"`. Approximately 12 entity_resolver tests need updating.

**Primary recommendation:** Use `from langchain.agents import create_agent` (not the deprecated `langgraph.prebuilt.create_react_agent`). Pass `system_prompt=str`, `name=str`. Use `config={"recursion_limit": N}` on `ainvoke()` for step budgets. Read all results from DataStore, not from agent return dict.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Orchestration Mode
- Mode A (orchestrator): `run_research()` calls slimmed `resolve_entity()` on first pass only (`loop_count == 0`) -- GLEIF + Yente in parallel. Agent gets pre-populated profile with LEI, legal name, screening results, `needs_web_fallback` flag. Results persisted to store AND injected as minimal summary into agent prompt via `{existing_findings_summary}`.
- Mode B (agent-sequenced): `run_research()` skips `resolve_entity()`. Agent calls GLEIF/Yente/OC tools itself. Toggle in `entity_resolution.json` -> `orchestration_mode` field.
- Both modes fully implemented and tested.
- `resolve_entity()` refactored: remove OC call, OC merging, OC disambiguation logic. Becomes GLEIF + Yente only. ~12 existing tests updated/deleted as part of Phase 7.
- Identity tools (GLEIF, Yente, OC) stay in `toolsets.research` in both modes.
- OC is a search tool, not a resolver. Country registries always agent-driven.
- SC #6 reinterpreted: OC disambiguation = agent reads `disambiguation` config to guide how many leads to investigate.
- `needs_web_fallback` and `web_fallback_fields` kept on resolver result.
- Mode A's value is determinism, not speed.
- Yente dual purpose: entity-level screening in Mode A pre-resolution, person screening by research agent.
- `resolution_depth="registry"` path disappears from resolve_entity().
- Mode A pre-persistence: research wrapper MUST persist entity profile + GLEIF/Yente findings to store BEFORE starting the agent.
- OC disambiguation mechanism: agent receives `disambiguation` config values via prompt context. Uses thefuzz `token_sort_ratio` for name similarity. `top_match_wins` vs `needs_review` modes.
- Edge cases for entity resolution: 0/1/multiple OC matches, GLEIF+OC, all sources fail.

#### Agent Wrapper Pattern
- Fresh agent per call. No reuse across invocations.
- Config-driven recursion limits: `RESEARCH_MAX_STEPS`, `SCORING_MAX_STEPS`, `NARRATIVE_MAX_STEPS` in `config.py`.
- File naming: `research_agent.py`, `scoring_agent.py`, `narrative_agent.py`.
- Error handling: retry once with backoff for transient errors, then fail fast.
- Message handling: wrapper ignores agent return dict entirely. Reads from DataStore.
- Per-agent LLM model: `RESEARCH_LLM_MODEL`, `SCORING_LLM_MODEL`, `NARRATIVE_LLM_MODEL` in `config.py`.
- Minimal findings summary: ~200 tokens.
- Agent tracks `failed_sources`.
- Recursion limit starting ranges: Research 30-50, Scoring 15-20, Narrative 10-15.
- Sequential tool calls within agents. No locking needed.

#### Wrapper Return Signatures
- Research: `findings, entity_profile, identified_persons, metadata, loop_count, research_gaps`
- Scoring: `theme_scores, composite_score, confidence_grade, red_flags, research_gaps`
- Narrative: `report_markdown, report_json`

#### Store-to-State Field Mapping
- findings/identified_persons via `store.all()` (in-memory)
- entity_profile/scoring_outcome/report via file-backed typed methods

#### Store-to-State Sync
- Raw data with defaults. Scoring reads from store directly.
- Store accumulates across feedback loop passes.
- Wrapper-level delta metadata.
- `research_gaps: []` reset is CRITICAL.
- Pre-resolution first pass only (loop_count == 0).
- `failed_sources` accumulate in store.
- Dual storage design is intentional.

#### Async Store Refactor
- Make `persist`, `fetch`, `fetch_many`, `all` async on `DataStore` ABC and `FileDataStore`.
- ~8 call sites across tools need `await` added.

#### Feedback Loop Behavior
- Research gaps format: theme + indicator + context level.
- Explicit second-pass instruction injected.
- Trust tools + LLM for gap identification.
- Feedback loop capped at 2 (`GRAPH_MAX_ITERATIONS = 2`).
- `route_after_scoring` reads from state, not store.
- Scoring outcome overwrite on pass 2.

#### Comprehensive Spike (07-01)
- Must verify all assumptions before production agent code.
- One comprehensive spike script, not separate mini-spikes.

### Claude's Discretion
- Exact prompt wording for second-pass research instructions
- How to structure the minimal findings summary (~200 tokens)
- Default values for recursion limit configs (starting points based on spike findings)
- Test strategy details (mock LLM patterns, fixture design)

### Deferred Ideas (OUT OF SCOPE)
- Making findings file-backed (for resumability or cross-run comparison) -- v2
- Pass-1 vs pass-2 scoring outcome comparison (for observability) -- v2
- `pass_index` field on FindingRecord -- only if needed beyond wrapper-level delta tracking
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| PIPE-01 | Research agent wrapper with 16+ tools using create_agent | Verified `create_agent` from `langchain.agents` works with ChatOpenAI, async tools, system_prompt param. 19 research tools in `toolsets.research`. Wrapper pattern: create fresh agent, ainvoke with messages + recursion_limit, read results from store. |
| PIPE-02 | Scoring agent wrapper with 6 tools using create_agent | 6 scoring tools in `toolsets.scoring`. Same wrapper pattern. Scoring reads findings from store, returns theme_scores/composite_score/confidence_grade/red_flags/research_gaps. |
| PIPE-03 | Narrative agent wrapper with report/narrative tools | 3 narrative tools in `toolsets.narrative`. Same wrapper pattern. Returns report_markdown and report_json from store. |
| PIPE-04 | Parent StateGraph orchestrating Research -> Scoring -> Narrative | Verified `StateGraph(PipelineState)` compiles with conditional edges and overwrite semantics. `route_after_scoring` already tested in `tests/test_state.py`. `build_graph()` uses `functools.partial` to inject toolsets+store into wrappers. |
| PIPE-05 | Conditional feedback loop: Scoring -> Research when confidence grade C (max 1 retry) | `route_after_scoring` returns `"research"` when confidence_grade == "C" and loop_count < GRAPH_MAX_ITERATIONS (2). Research wrapper increments loop_count and resets research_gaps. Second pass prompt instructs agent to focus on gaps. |
| PIPE-06 | Overwrite semantics on all state transitions (no message accumulation) | PipelineState is a TypedDict with NO `messages` field and NO Annotated reducers. Each wrapper returns a partial dict -- LangGraph overwrites matching keys, keeps unmentioned keys unchanged. Verified via StateGraph compilation test. |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| langchain | 1.2.12 | `create_agent` factory for ReAct agents | New API replacing deprecated `create_react_agent`. Uses `system_prompt` param. |
| langgraph | 1.1.2 | `StateGraph`, `START`, `END` for parent pipeline | Core orchestration. PipelineState as TypedDict with overwrite semantics. |
| langgraph-prebuilt | 1.0.8 | `AgentState` TypedDict (used internally by create_agent) | Provides `messages` + `remaining_steps` for agent-level state. |
| langchain-openai | 1.1.11 | `ChatOpenAI` for OpenRouter LLM access | Already used in `srmf/llm.py`. Stateless -- safe to share across agents. |
| langchain-core | 1.2.19 | `@tool` decorator, `BaseMessage`, `HumanMessage` | Tool wrapping via `make_tool()` already established. |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| thefuzz | 0.22+ | Name similarity for OC disambiguation | Already used for UFLPA matching. Agent uses `token_sort_ratio`. |
| pydantic | 2.x | Tool I/O models, config models | All tools use `ToolBase[I, O]` pattern with Pydantic models. |
| httpx | 0.27+ | Async HTTP client for external APIs | Passed via `ToolDeps` to tools. |

### Key API Changes: create_react_agent vs create_agent

| Aspect | `create_react_agent` (deprecated) | `create_agent` (current) |
|--------|-------------------------------------|--------------------------|
| Import | `from langgraph.prebuilt import create_react_agent` | `from langchain.agents import create_agent` |
| Prompt param | `prompt="..."` | `system_prompt="..."` |
| Node names | `agent`, `tools` | `model`, `tools` |
| Deprecation | Deprecated in LangGraph v1.0, removed in v2.0 | Current recommended API |
| Return type | `CompiledStateGraph` | `CompiledStateGraph` |
| Behavior | Identical | Identical (plus middleware support) |

**Installation:** No new packages needed. All dependencies already in `requirements.txt`.

## Architecture Patterns

### Recommended Project Structure
```
srmf/agents/
    __init__.py            # Package init
    state.py               # PipelineState, initial_state(), route_after_scoring() [EXISTS]
    prompts.py             # load_prompt() template loader [EXISTS]
    graph.py               # build_graph() parent StateGraph [NEW]
    research_agent.py      # run_research() wrapper [NEW]
    scoring_agent.py       # run_scoring() wrapper [NEW]
    narrative_agent.py     # run_narrative() wrapper [NEW]

srmf/
    llm.py                 # get_llm() needs per-model extension [MODIFY]
    config.py              # Add per-agent config constants [MODIFY]

srmf/store/
    base.py                # DataStore ABC: make persist/fetch/all async [MODIFY]
    file_store.py           # FileDataStore: make persist/fetch/all async [MODIFY]

srmf/tools/
    entity_resolver.py     # Remove OC, keep GLEIF+Yente only [MODIFY]
    findings.py            # await store.persist/all [MODIFY]
    scoring.py             # await store.all [MODIFY]
    summarize.py           # await store.fetch/persist [MODIFY]
    report.py              # await store.all [MODIFY]
```

### Pattern 1: Agent Wrapper Pattern
**What:** Each agent wrapper creates a fresh `create_agent` instance, invokes it, reads results from the DataStore (not from agent return), and returns a PipelineState update dict.
**When to use:** All three agent wrappers follow this pattern.
**Example:**
```python
# Source: Verified against langgraph 1.1.2, langchain 1.2.12
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage

async def run_research(state: PipelineState, *, toolsets: Toolsets, store: DataStore, llm_factory) -> dict:
    prompt_text = _build_research_prompt(state)
    llm = llm_factory("research")

    agent = create_agent(
        model=llm,
        tools=toolsets.research,
        system_prompt=prompt_text,
        name="research",
    )

    user_msg = f"Assess supplier: {state['supplier_name']} in {state['supplier_country']}, sector: {state['supplier_sector']}"

    await agent.ainvoke(
        {"messages": [HumanMessage(content=user_msg)]},
        config={"recursion_limit": config.RESEARCH_MAX_STEPS},
    )

    # Read from store, NOT from agent return
    findings = store.all("findings")  # will be async after refactor
    entity_profile = await store.entity_profile() or {}
    identified_persons = store.all("identified_persons")  # will be async after refactor

    return {
        "findings": findings,
        "entity_profile": entity_profile,
        "identified_persons": identified_persons,
        "metadata": {**state.get("metadata", {}), "failed_sources": [...]},
        "loop_count": state["loop_count"] + 1,
        "research_gaps": [],  # CRITICAL: reset gaps
    }
```

### Pattern 2: Parent StateGraph with Conditional Edges
**What:** Parent graph connects three wrapper nodes with a conditional feedback loop.
**When to use:** The single `build_graph()` function in `graph.py`.
**Example:**
```python
# Source: Verified compilation against langgraph 1.1.2
from functools import partial
from langgraph.graph import StateGraph, START, END

def build_graph(*, toolsets: Toolsets, store: DataStore, llm_factory) -> CompiledStateGraph:
    pipeline = StateGraph(PipelineState)
    pipeline.add_node("research", partial(run_research, toolsets=toolsets, store=store, llm_factory=llm_factory))
    pipeline.add_node("scoring", partial(run_scoring, toolsets=toolsets, store=store, llm_factory=llm_factory))
    pipeline.add_node("narrative", partial(run_narrative, toolsets=toolsets, store=store, llm_factory=llm_factory))

    pipeline.add_edge(START, "research")
    pipeline.add_edge("research", "scoring")
    pipeline.add_conditional_edges("scoring", route_after_scoring, {
        "research": "research",
        "narrative": "narrative",
    })
    pipeline.add_edge("narrative", END)

    return pipeline.compile()
```

### Pattern 3: Per-Agent LLM Factory
**What:** `get_llm()` extended to accept optional `model` parameter with per-model caching.
**When to use:** Each agent wrapper calls the factory to get the right model.
**Example:**
```python
# Source: Existing srmf/llm.py pattern extended
_llm_cache: dict[str, ChatOpenAI] = {}

def get_llm(model: str | None = None) -> ChatOpenAI:
    model = model or config.LLM_MODEL
    if model not in _llm_cache:
        _llm_cache[model] = ChatOpenAI(
            model=model,
            openai_api_key=config.OPENROUTER_API_KEY,
            openai_api_base=config.OPENROUTER_BASE_URL,
            temperature=0.0,
        )
    return _llm_cache[model]
```

### Pattern 4: Mode A Pre-Resolution in Wrapper
**What:** Research wrapper checks `loop_count == 0` and `orchestration_mode == "orchestrator"` to run `resolve_entity()` before starting the agent.
**When to use:** Only in `run_research()` on first pass in Mode A.
**Example:**
```python
if state["loop_count"] == 0 and er_config.orchestration_mode == "orchestrator":
    resolution = await resolve_entity(name, country, http_client, config=er_config)
    await store.save_entity_profile(resolution.profile.model_dump())
    # Also persist GLEIF/Yente findings to store
    # Build existing_findings_summary for prompt injection
```

### Anti-Patterns to Avoid
- **Passing messages between parent and child agents:** PipelineState has NO `messages` field. Each agent gets fresh messages. Never accumulate.
- **Using `operator.add` on state fields:** Causes 4x duplication at subgraph boundaries. All fields use plain overwrite.
- **Reading agent return dict for results:** Agent returns `{"messages": [...]}`. Wrapper MUST read from DataStore instead. Agent results live in the store.
- **Omitting `research_gaps: []` from research wrapper return:** Without explicit reset, stale gaps persist from previous scoring pass due to overwrite semantics (absent keys keep old values).
- **Reusing agent instances across calls:** Each call to `run_<agent>()` creates a new agent. No shared state, no context leakage.
- **Using `create_react_agent`:** Deprecated in LangGraph v1.0. Use `create_agent` from `langchain.agents` instead.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| ReAct agent loop | Custom tool-calling loop | `create_agent` from `langchain.agents` | Handles tool invocation, message management, remaining_steps tracking, graceful degradation |
| State graph routing | Manual if/else orchestration | `StateGraph.add_conditional_edges` with `route_after_scoring` | Already implemented and tested in `state.py` |
| Tool wrapping | Manual function-to-tool conversion | `make_tool()` from `srmf/tools/base.py` | Already wraps ToolBase instances for LangGraph compatibility |
| Prompt templating | f-strings with manual escaping | `load_prompt()` from `srmf/agents/prompts.py` | Uses `format_map(defaultdict(str))` to handle missing vars safely |
| Name similarity | Custom string matching | `thefuzz.fuzz.token_sort_ratio` | Already used for UFLPA. Order-independent, well-tested. |
| Recursion limiting | Custom step counter | `config={"recursion_limit": N}` on `ainvoke()` | Built into LangGraph. Returns graceful "need more steps" message. |

## Common Pitfalls

### Pitfall 1: Stale research_gaps Causing Infinite Loop
**What goes wrong:** If research wrapper omits `research_gaps` from its return dict, the scoring-pass gaps persist in state, causing `route_after_scoring` to keep routing back to research even after gaps are filled.
**Why it happens:** PipelineState uses overwrite semantics -- absent keys keep their old values. If research_gaps is not explicitly reset, old values survive.
**How to avoid:** Research wrapper MUST always return `"research_gaps": []` in its return dict.
**Warning signs:** Graph loops back to research despite research agent completing successfully.

### Pitfall 2: Message Accumulation in Parent State
**What goes wrong:** If PipelineState had a `messages` field, messages from all three agents would accumulate, blowing up context windows and causing incorrect behavior.
**Why it happens:** LangGraph's `add_messages` reducer concatenates message lists across state updates.
**How to avoid:** PipelineState has NO `messages` field. Each agent wrapper creates a fresh agent with its own message history. Messages are discarded after the wrapper reads store results.
**Warning signs:** Growing memory usage, context window errors.

### Pitfall 3: Reading Results from Agent Return Instead of Store
**What goes wrong:** Agent's `ainvoke()` returns `{"messages": [...]}` -- a list of BaseMessage objects. This does NOT contain the structured domain data (findings, scores, etc.) that tools wrote to the DataStore.
**Why it happens:** Confusion between agent-level state (messages) and domain-level state (DataStore).
**How to avoid:** Wrapper always reads from `store.all("findings")`, `await store.scoring_outcome()`, etc. Agent return is ignored.
**Warning signs:** Wrapper returns empty/incomplete state updates.

### Pitfall 4: Recursion Limit Too Low
**What goes wrong:** Agent hits step limit and returns "Sorry, need more steps to process this request." instead of completing its work.
**Why it happens:** Each tool call + LLM response costs 2 steps. Research agent with 16+ tools needs at least 30+ steps.
**How to avoid:** Use generous starting values: Research 40, Scoring 20, Narrative 15. Tune based on spike findings. The spike MUST measure actual step usage.
**Warning signs:** Agent response contains "need more steps" text. Partial results in store.

### Pitfall 5: resolve_entity() OC References After Refactor
**What goes wrong:** Tests or code still reference `resolution_depth="registry"`, `oc_candidates`, or `opencorporates` source_results after OC is removed from `resolve_entity()`.
**Why it happens:** OC was deeply integrated into entity_resolver.py. Removing it requires updating both the function AND ~12 tests.
**How to avoid:** Systematically search for all OC references in entity_resolver.py and test_entity_resolver.py. After refactor, only `"lei"` and `"name_only"` resolution depths remain.
**Warning signs:** Test failures mentioning `registry`, `oc_candidates`, or `opencorporates`.

### Pitfall 6: Async Store Refactor Breaking Call Sites
**What goes wrong:** Making `persist`/`fetch`/`all`/`fetch_many` async on DataStore changes the call contract. Every call site must add `await`.
**Why it happens:** Sync-to-async migration requires updating all callers.
**How to avoid:** Systematic grep for `.persist(`, `.fetch(`, `.fetch_many(`, `.all(` across tools and tests. Update each to `await`. Run full test suite after.
**Call sites to update:**
1. `srmf/tools/findings.py` -- `persist` (x2), `all` (x1)
2. `srmf/tools/scoring.py` -- `all` (x2)
3. `srmf/tools/summarize.py` -- `fetch` (x1), `persist` (x1)
4. `srmf/tools/report.py` -- `all` (x1)
5. `tests/test_findings_store.py` -- `persist` (x2), `all` (x2)
6. `tests/test_phase6_integration.py` -- `persist` (x1)
7. `tests/test_confidence_redflags.py` -- `persist` (x3)
**Warning signs:** `RuntimeWarning: coroutine was never awaited`.

### Pitfall 7: Deprecation Warning Spam from create_react_agent
**What goes wrong:** Using `from langgraph.prebuilt import create_react_agent` emits `LangGraphDeprecatedSinceV10` warnings on every call.
**Why it happens:** Function is deprecated in LangGraph v1.0, scheduled for removal in v2.0.
**How to avoid:** Use `from langchain.agents import create_agent` with `system_prompt` parameter instead of `prompt`.
**Warning signs:** Noisy deprecation warnings in test output and production logs.

## Code Examples

### Creating a Fresh Agent per Wrapper Call
```python
# Source: Verified against langchain 1.2.12, langgraph 1.1.2
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage

async def run_scoring(state: PipelineState, *, toolsets: Toolsets, store: DataStore, llm_factory) -> dict:
    prompt_text = load_prompt("scoring", {
        "supplier_name": state["supplier_name"],
    })

    agent = create_agent(
        model=llm_factory("scoring"),
        tools=toolsets.scoring,
        system_prompt=prompt_text,
        name="scoring",
    )

    user_msg = f"Score the supplier {state['supplier_name']} based on the research findings."

    await agent.ainvoke(
        {"messages": [HumanMessage(content=user_msg)]},
        config={"recursion_limit": config.SCORING_MAX_STEPS},
    )

    outcome = await store.scoring_outcome()
    if outcome is None:
        return {
            "theme_scores": {},
            "composite_score": 0.0,
            "confidence_grade": "C",
            "red_flags": [],
            "research_gaps": [],
        }

    return {
        "theme_scores": outcome.theme_scores,
        "composite_score": outcome.composite_score,
        "confidence_grade": outcome.confidence_grade,
        "red_flags": [rf for rf in outcome.red_flags],
        "research_gaps": outcome.research_gaps,
    }
```

### Async Store Method Conversion
```python
# Source: Existing srmf/store/base.py + file_store.py patterns

# DataStore ABC -- before:
def persist(self, collection: str, id: str, obj: Any) -> None: ...
def fetch(self, collection: str, id: str) -> Any | None: ...
def all(self, collection: str) -> dict[str, Any]: ...

# DataStore ABC -- after:
async def persist(self, collection: str, id: str, obj: Any) -> None: ...
async def fetch(self, collection: str, id: str) -> Any | None: ...
async def all(self, collection: str) -> dict[str, Any]: ...

# FileDataStore -- after (trivial -- in-memory dict operations wrapped in async):
async def persist(self, collection: str, id: str, obj: Any) -> None:
    self._objects.setdefault(collection, {})[id] = obj

async def fetch(self, collection: str, id: str) -> Any | None:
    return self._objects.get(collection, {}).get(id)

async def all(self, collection: str) -> dict[str, Any]:
    return dict(self._objects.get(collection, {}))
```

### Entity Resolver Refactor (OC Removal)
```python
# Source: Existing srmf/tools/entity_resolver.py

# After refactor: resolve_entity() runs GLEIF + Yente only in parallel
async def resolve_entity(
    name: str, country: str, http_client: httpx.AsyncClient,
    config: EntityResolutionConfig | None = None,
) -> EntityResolutionResult:
    # Remove: oc_tool, oc_result, oc_data, oc_candidates
    # Remove: OC classify, OC merge, registry_id, registry_found
    # Remove: resolution_depth = "registry"
    # Keep: gleif_tool + yente_tool in parallel via asyncio.gather
    # Keep: profile building, screening, web fallback check
    # resolution_depth: only "lei" or "name_only" remain

    gleif_result, yente_result = await asyncio.gather(
        gleif_tool.run(GleifLookupInput(name=name, country=country)),
        yente_tool.run(YenteMatchInput(name=name, country=country)),
        return_exceptions=True,
    )
    # ... classify, merge, return
```

### Mock LLM Pattern for Tests
```python
# Source: Standard langchain testing pattern
from unittest.mock import AsyncMock, MagicMock, patch
from langchain_core.messages import AIMessage

# Mock create_agent to return a mock agent that calls no LLM
def _mock_agent_factory(store, expected_tool_calls=None):
    """Create a mock agent that simulates tool calling."""
    mock_agent = MagicMock()

    async def mock_ainvoke(messages_dict, config=None):
        # Simulate agent work: write expected data to store
        # This is what tools would do during a real run
        if expected_tool_calls:
            for call in expected_tool_calls:
                await call(store)
        return {"messages": [AIMessage(content="Done")]}

    mock_agent.ainvoke = AsyncMock(side_effect=mock_ainvoke)
    return mock_agent
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `create_react_agent` from `langgraph.prebuilt` | `create_agent` from `langchain.agents` | LangGraph v1.0 (current) | Use `system_prompt` instead of `prompt`. Node name `model` instead of `agent`. |
| `GraphRecursionError` on step limit | Graceful "need more steps" message via `remaining_steps` | LangGraph v1.0 | Agent degrades gracefully instead of raising exception. |
| `prompt` parameter (str/SystemMessage/Callable) | `system_prompt` parameter (str/SystemMessage only) | langchain 1.2.x | Simplified API. Callable/Runnable prompts via middleware instead. |

**Deprecated/outdated:**
- `create_react_agent` from `langgraph.prebuilt`: Deprecated in LangGraph v1.0, to be removed in v2.0. Use `create_agent` from `langchain.agents`.

## Open Questions

1. **Exact recursion_limit defaults**
   - What we know: Research needs 30-50 (16+ tools, many saves), Scoring 15-20 (6 tools), Narrative 10-15 (3 tools). Each tool call costs ~2 steps (LLM call + tool execution).
   - What's unclear: Exact step counts until measured by the spike.
   - Recommendation: Use 40/20/15 as starting defaults. Spike measures actual usage and adjusts.

2. **Retry behavior on transient errors**
   - What we know: CONTEXT.md says "retry once with backoff for transient errors (rate limit, timeout), then fail fast."
   - What's unclear: Whether to wrap the entire `ainvoke()` in a retry or handle within the wrapper more granularly.
   - Recommendation: Wrap `ainvoke()` in a single try/except with one retry for `httpx.TimeoutException`, `openai.RateLimitError`, and similar transient errors.

3. **How wrapper detects "need more steps" gracefully**
   - What we know: When `remaining_steps < 2` and tool_calls present, agent returns AI message with "Sorry, need more steps to process this request." content.
   - What's unclear: Exact string to check for, whether to rely on string matching or check step count.
   - Recommendation: After `ainvoke()`, check if store has expected data. If missing/incomplete, log warning with "recursion limit may have been reached". Return partial results from store regardless.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x + pytest-asyncio (asyncio_mode = auto) |
| Config file | `pytest.ini` |
| Quick run command | `.venv/bin/python -m pytest tests/ -x --tb=short` |
| Full suite command | `.venv/bin/python -m pytest tests/ --tb=short` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PIPE-01 | Research agent wrapper invokes tools, reads store, returns state update | unit | `.venv/bin/python -m pytest tests/test_research_agent.py -x` | Wave 0 |
| PIPE-02 | Scoring agent wrapper reads findings, returns scores | unit | `.venv/bin/python -m pytest tests/test_scoring_agent.py -x` | Wave 0 |
| PIPE-03 | Narrative agent wrapper generates report from scores | unit | `.venv/bin/python -m pytest tests/test_narrative_agent.py -x` | Wave 0 |
| PIPE-04 | Parent StateGraph routes Research -> Scoring -> Narrative | unit+integration | `.venv/bin/python -m pytest tests/test_graph.py -x` | Wave 0 |
| PIPE-05 | Feedback loop: Scoring -> Research when confidence C | integration | `.venv/bin/python -m pytest tests/test_e2e_graph.py -x` | Wave 0 |
| PIPE-06 | Overwrite semantics on all state transitions | unit | `.venv/bin/python -m pytest tests/test_state.py -x` | Exists (7 tests) |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ --tb=short`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_research_agent.py` -- covers PIPE-01 (mock LLM, verify store reads, state return)
- [ ] `tests/test_scoring_agent.py` -- covers PIPE-02 (mock LLM, verify scoring outcome read)
- [ ] `tests/test_narrative_agent.py` -- covers PIPE-03 (mock LLM, verify report read)
- [ ] `tests/test_graph.py` -- covers PIPE-04 (graph compilation, node enumeration)
- [ ] `tests/test_e2e_graph.py` -- covers PIPE-05 (mocked E2E with feedback loop traversal)
- [ ] Update `tests/test_entity_resolver.py` -- ~12 tests need OC removal updates
- [ ] Update `tests/test_findings_store.py`, `tests/test_confidence_redflags.py`, `tests/test_phase6_integration.py` -- async store call sites

## Sources

### Primary (HIGH confidence)
- Installed package introspection: `langgraph 1.1.2`, `langchain 1.2.12`, `langchain-core 1.2.19`, `langchain-openai 1.1.11`, `langgraph-prebuilt 1.0.8`
- `inspect.signature(create_react_agent)` -- verified full parameter list
- `inspect.getdoc(create_react_agent)` -- verified deprecation notice and migration path
- `from langchain.agents import create_agent` -- verified compilation with ChatOpenAI, async tools, system_prompt
- `StateGraph(PipelineState)` compilation test -- verified with conditional edges and route_after_scoring
- Existing codebase: `srmf/agents/state.py`, `srmf/tools/registry.py`, `srmf/store/base.py`, `srmf/tools/entity_resolver.py`

### Secondary (MEDIUM confidence)
- `create_react_agent` docstring deprecation warning -- points to `langchain.agents.create_agent`
- `AgentState.__annotations__` -- confirmed `messages` + `remaining_steps` fields

### Tertiary (LOW confidence)
- None -- all findings verified against installed packages.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- verified against installed packages via import and introspection
- Architecture: HIGH -- parent graph compilation verified, wrapper pattern confirmed against API
- Pitfalls: HIGH -- derived from CONTEXT.md locked decisions and verified API behavior
- Async refactor: HIGH -- call sites systematically identified via grep

**Research date:** 2026-03-18
**Valid until:** 2026-04-18 (stable -- installed versions pinned)
