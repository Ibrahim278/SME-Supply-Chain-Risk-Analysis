# Phase 9: Pipeline Refinement - Research

**Researched:** 2026-03-19
**Domain:** LangGraph pipeline architecture, agent splitting, config externalization, observability
**Confidence:** HIGH

## Summary

Phase 9 is a large internal refactor of the existing assessment pipeline. The pipeline (agents, tools, graph, CLI) is fully functional from Phases 1-8 -- this phase restructures execution order, splits the monolithic research agent into focused sub-agents, DRYs up retry/fallback logic via AgentRunner, externalizes hardcoded indicator mappings (subsuming unexecuted plan 03-03), adds a sanctions alert report for the short-circuit path, and improves observability.

The codebase is well-structured with established patterns: agents write findings to DataStore, downstream reads from DataStore (not PipelineState); agents are created fresh per invocation; retry/fallback patterns are identical across all 3 wrappers (~40 lines of duplicated logic). The existing graph is linear: `START -> research -> scoring -> [research|narrative] -> END`. Phase 9 transforms this into a branching graph with parallel fan-out and conditional routing.

**Primary recommendation:** Follow the 5-plan sequencing exactly as specified in CONTEXT.md. Each plan builds on the previous and is independently committable. The critical spike result (LangGraph parallel semantics) is documented below and must inform the graph rewiring plan.

<user_constraints>

## User Constraints (from CONTEXT.md)

### Locked Decisions

**Pre-compute Stage:**
- New graph node `pre_compute` runs before any LLM agent
- Two concurrent workstreams via asyncio.gather: (1) country/curated lookups (zero API calls), (2) entity resolution + screening via resolve_entity() (single function call)
- Deduplication: primary entity screened exactly once inside resolve_entity(). Identity agent does NOT re-screen primary entity, only newly discovered directors/BOs/aliases
- Multiple Yente matches: pre-compute persists ALL matches. Identity agent (LLM) disambiguates. Short-circuit only on single unambiguous exact match (score >= 99)
- Disambiguation persistence: identity agent sets rejected matches to status: "rejected" in store
- Error handling: Yente unreachable -> retry, degrade to XML-only. Missing curated data -> skip and warn. Degraded screening must not produce false "clear" -- persist failed_sources entry
- Store contract: same FindingRecord schema, no new fields
- Short-circuit on exact sanctions match (T2_EXACT_MATCH): skip identity/adverse_media/disclosure agents, go to scoring -> narrative. Produces dedicated sanctions alert report

**Agent Architecture -- Split Research into Sub-Agents:**
- Pipeline shape: `START -> pre_compute -> identity -> [adverse_media, disclosure] -> scoring -> (grade C?) -> gap_filler -> scoring -> narrative -> END`
- Short-circuit path: `START -> pre_compute -> (exact match?) -> scoring -> narrative -> END`
- Identity agent: OC disambiguation, web fallback, BO/director discovery, screen discovered persons. Tools: OpenCorporatesLookupTool, BrightData, YenteMatchTool
- Adverse media agent (parallel with disclosure): T3_ALLEGATION, T4_INCIDENT, T5_CORRUPTION. Tools: BrightData search/scrape, SummarizeTool, SummarizeBatchTool, SourceCatalogTool
- Disclosure agent (parallel with adverse media): T3_MITIGATING, T4_SECTOR_BASE, T4_PERMITS, T7 indicators. Tools: BrightData search/scrape, SummarizeTool, CheckModernSlaveryTool
- Gap-filler agent (conditional, grade C only): reduced tool set, low recursion limit. Route by gap type, not just grade -- skip if gaps are only T1 (identity)
- Parallel fan-in: store-only communication, no PipelineState conflict. Each parallel agent returns ONLY non-overlapping PipelineState keys

**AgentRunner Pattern:**
- AgentRunSpec dataclass + AgentRunner class in new srmf/agents/runner.py
- Invocation dataclass: agent, user_message, recursion_limit
- AgentContext dataclass: state, toolsets, store, llm_factory, emit, tracker
- AgentRunSpec: name, build_initial (async hook), build_fallback (async hook), max_transient_retries, fallback_model
- Each wrapper provides build_initial and build_fallback async hooks

**Sub-Agent Prompt Design:**
- Each sub-agent gets its own prompt. Hybrid: base template in prompts.json, dynamic context injected by prompt builder
- Shared principles: pre-compute awareness, scope constraints, stop conditions, findings summary injection
- Gap-filler prompt receives natural language descriptions of gaps (not theme IDs)

**Config-Driven Indicator Mapping (03-03 subsumption):**
- 6 coupling points to eliminate in screening.py
- screening_roles section in risk_framework.json
- xml_list_routing in entity_resolution.json
- FrameworkIndicators class + load_framework_indicators() in entity_config.py
- Fail-fast validation for all indicator references

**Pipeline Observability:**
- Execution trace: which nodes ran, duration, short-circuit/fallback events
- Pre-compute hit summary in CLI progress display
- All nodes visible in Rich progress table (6-7 rows) with parallel spinners
- Per-agent token usage breakdown

**Plan Sequencing:**
1. Config extraction (03-03 subsumption)
2. AgentRunner + pre-compute node
3. Agent split + graph rewiring
4. Sanctions alert + sub-agent prompts
5. Observability + testing

### Claude's Discretion

- Exact recursion limits per agent (identity, adverse media, disclosure, gap-filler)
- Finding ID prefix conventions per agent
- Exact prompt text for each sub-agent
- Implementation details of the execution trace data structure

### Deferred Ideas (OUT OF SCOPE)

- Cost estimation (token usage x model pricing per assessment)
- Cross-run tool failure analytics (success/failure rates per tool)
- Confidence grade trajectory tracking (before/after gap-filler)
- FileDataStore rename (misleading name since findings are in-memory)

</user_constraints>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| langgraph | 1.1.2 | Pipeline StateGraph with fan-out/fan-in | Already installed; fan-out via multiple edges from same source node verified working |
| langchain | 1.2.12 | create_agent, ChatOpenAI, tool wrapping | Already installed; create_agent confirmed as current API |
| pydantic | 2.x | Config models (FrameworkIndicators, AgentRunSpec) | Already used throughout; ConfigDict(extra="forbid") pattern established |
| rich | (installed) | Progress display with parallel spinners | Already used in cli.py; Table + Live + Layout patterns established |
| httpx | (installed) | HTTP client for entity resolution, Yente | Already used throughout |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| asyncio | stdlib | Concurrent pre-compute workstreams | asyncio.gather for country lookups + resolve_entity |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Plain dataclass for AgentRunSpec | Pydantic model | Dataclass is lighter; AgentRunSpec is internal, not serialized |
| Annotated[dict, operator.add] for metadata | Separate state keys per agent | Separate keys avoids operator.add duplication bug (CLAUDE.md rule) |

**No new packages required.** All libraries are already in the project.

## Architecture Patterns

### Recommended Project Structure (new/modified files)
```
srmf/
  agents/
    runner.py           # NEW: AgentRunner + AgentRunSpec + AgentContext + Invocation
    graph.py            # MODIFIED: new pipeline shape with fan-out/fan-in
    state.py            # MODIFIED: new PipelineState keys for parallel agents
    research_agent.py   # MODIFIED: becomes identity_agent wrapper (or removed)
    identity_agent.py   # NEW: identity sub-agent wrapper
    adverse_media_agent.py  # NEW: adverse media sub-agent wrapper
    disclosure_agent.py     # NEW: disclosure sub-agent wrapper
    gap_filler_agent.py     # NEW: gap-filler sub-agent wrapper
    pre_compute.py      # NEW: deterministic pre-compute node
    scoring_agent.py    # MODIFIED: uses AgentRunner
    narrative_agent.py  # MODIFIED: uses AgentRunner
    prompts.py          # UNCHANGED
  tools/
    entity_config.py    # MODIFIED: FrameworkIndicators, load_framework_indicators
    screening.py        # MODIFIED: config-driven indicators
    report.py           # MODIFIED: sanctions alert report mode
    registry.py         # MODIFIED: per-agent toolsets
  conf/
    risk_framework.json    # MODIFIED: screening_roles section
    entity_resolution.json # MODIFIED: xml_list_routing
    prompts.json           # MODIFIED: 4 new agent prompt templates
  cli.py               # MODIFIED: new node rows, parallel spinners
  observability.py     # MODIFIED: execution trace
```

### Pattern 1: LangGraph Parallel Fan-Out / Fan-In

**What:** Multiple nodes execute concurrently from the same source, converging at a join node.

**When to use:** adverse_media and disclosure agents run in parallel after identity.

**Critical spike result:** LangGraph 1.1.2 with plain overwrite semantics (TypedDict, no Annotated reducers) has a strict constraint: **two parallel nodes CANNOT write to the same state key**. Doing so raises `InvalidUpdateError: At key 'X': Can receive only one value per step`.

**Solution:** Each parallel agent returns ONLY unique state keys:
```python
# adverse_media returns:
{"adverse_media_done": True, "adverse_media_timing": 12.3}

# disclosure returns:
{"disclosure_done": True, "disclosure_timing": 8.7}

# Neither returns 'findings', 'entity_profile', 'metadata', etc.
```

Findings are written to DataStore (store.persist), not PipelineState. Scoring reads from store.

**Verified behavior (spiked):**
- Fan-out compiles: `add_edge('identity', 'adverse_media')` + `add_edge('identity', 'disclosure')` -- works
- Fan-in blocks: join node waits for ALL incoming parallel edges to complete -- verified
- Stream events: both parallel branches emit custom events visible via `astream(stream_mode=["updates", "custom"])` -- verified
- Same-key conflict: writing to same key from parallel nodes raises `InvalidUpdateError` -- confirmed, must avoid

```python
# Graph wiring pattern (verified via spike):
pipeline.add_edge("identity", "adverse_media")
pipeline.add_edge("identity", "disclosure")
pipeline.add_edge("adverse_media", "scoring")
pipeline.add_edge("disclosure", "scoring")
# scoring blocks until BOTH adverse_media AND disclosure complete
```

### Pattern 2: AgentRunner with Hook-Based Customization

**What:** Extract shared retry/fallback/error logic into a reusable runner class. Each agent provides two async hooks (build_initial, build_fallback) that the runner calls.

**When to use:** All 6 agent wrappers (identity, adverse_media, disclosure, gap_filler, scoring, narrative).

**Example:**
```python
@dataclass
class Invocation:
    agent: Any  # compiled ReAct agent
    user_message: str
    recursion_limit: int

@dataclass
class AgentContext:
    state: PipelineState
    toolsets: Toolsets
    store: DataStore
    llm_factory: Any
    emit: Any      # emit function from create_emit
    tracker: UsageTracker | None

@dataclass
class AgentRunSpec:
    name: str
    build_initial: Callable[[AgentContext], Awaitable[Invocation]]
    build_fallback: Callable[[AgentContext, Invocation, Exception], Awaitable[Invocation]]
    max_transient_retries: int = 1
    fallback_model: str = ""

class AgentRunner:
    @staticmethod
    async def run(spec: AgentRunSpec, ctx: AgentContext) -> None:
        """Execute agent with standardized retry/fallback logic.

        Handles:
        - GraphRecursionError: break (log warning, use partial results)
        - Transient errors (httpx.TimeoutException, ConnectError): retry up to max
        - ValueError (LLM provider errors): call build_fallback hook, retry once
        """
        inv = await spec.build_initial(ctx)
        callbacks = [AgentCallback(spec.name, emit_fn=ctx.emit, tracker=ctx.tracker)]
        retries = 0
        while True:
            try:
                await inv.agent.ainvoke(
                    {"messages": [HumanMessage(content=inv.user_message)]},
                    config={"recursion_limit": inv.recursion_limit, "callbacks": callbacks},
                )
                break
            except GraphRecursionError:
                logger.warning("%s hit recursion limit", spec.name)
                break
            except _TRANSIENT_ERRORS as exc:
                if retries < spec.max_transient_retries:
                    retries += 1
                    await asyncio.sleep(2)
                else:
                    break
            except ValueError as exc:
                if spec.fallback_model and retries == 0:
                    retries += 1
                    inv = await spec.build_fallback(ctx, inv, exc)
                    continue
                break
```

### Pattern 3: Conditional Short-Circuit Routing

**What:** After pre_compute, check for exact sanctions match. If found, skip identity/adverse_media/disclosure and go straight to scoring.

**Verified via spike:**
```python
def route_after_precompute(state: PipelineState) -> str:
    if state.get("short_circuit"):
        return "scoring"
    return "identity"

pipeline.add_conditional_edges("pre_compute", route_after_precompute, {
    "scoring": "scoring",
    "identity": "identity",
})
```

### Pattern 4: Gap-Filler Conditional Routing

**What:** After first scoring, check confidence grade and gap themes. Route to gap_filler only if grade C AND gaps are in fillable themes (T3-T7), not just T1.

```python
def route_after_scoring(state: PipelineState) -> str:
    if state["confidence_grade"] != "C":
        return "narrative"
    if state["loop_count"] >= config.GRAPH_MAX_ITERATIONS:
        return "narrative"
    # Check if gaps are fillable (not just T1 identity gaps)
    gaps = state.get("research_gaps", [])
    fillable_themes = {"T3", "T4", "T5", "T6", "T7"}
    has_fillable = any(
        any(t in gap for t in fillable_themes)
        for gap in gaps
    )
    if not has_fillable:
        return "narrative"  # Only T1 gaps, gap-filler can't help
    return "gap_filler"
```

### Pattern 5: Pre-Compute Node (Deterministic, No LLM)

**What:** A plain async function (not an agent) that runs all deterministic lookups concurrently.

```python
async def run_pre_compute(state: PipelineState, *, store, http_client, ...) -> dict:
    iso2 = state["supplier_country"].strip().upper()

    # Two independent workstreams
    country_task = _fetch_all_country_indicators(store, iso2)
    entity_task = resolve_entity(state["supplier_name"], iso2, http_client)

    country_results, entity_result = await asyncio.gather(
        country_task, entity_task, return_exceptions=True
    )

    # Persist findings to store
    # ... (country findings, entity profile, screening results)

    # Check for short-circuit
    short_circuit = _check_exact_sanctions_match(entity_result)

    return {
        "entity_profile": entity_result.profile.model_dump(),
        "short_circuit": short_circuit,
        "loop_count": 0,
        # ... metadata
    }
```

### Anti-Patterns to Avoid

- **Returning overlapping PipelineState keys from parallel nodes:** Will crash with `InvalidUpdateError`. Each parallel branch must write to unique state keys.
- **Using operator.add on state lists:** Causes 4x duplication at subgraph boundaries (CLAUDE.md rule).
- **Passing findings via PipelineState between agents:** Use DataStore instead. Agents write findings to store, downstream reads from store.
- **Re-screening primary entity in identity agent:** Entity is already screened in pre-compute. Identity agent only screens NEW persons.
- **Hardcoding indicator IDs in Python code:** All indicator references must come from config via FrameworkIndicators.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Config validation for indicator IDs | Custom string matching | Pydantic models + fail-fast ValueError | Pydantic handles parsing; validation logic is the custom part but keep it declarative |
| Agent retry/fallback | Copy-paste across 6 wrappers | AgentRunner with hooks | Current pattern duplicates ~40 lines per wrapper; extract once |
| Parallel execution | Manual asyncio.gather in graph node | LangGraph fan-out edges | LangGraph handles fan-out/fan-in natively with proper state merging |
| Progress display for parallel nodes | Custom threading | Rich Live + Table (existing) | Just add rows; Rich handles concurrent updates |

**Key insight:** The project already has well-established patterns (store-based communication, create_agent, retry loops). Phase 9 extracts and reorganizes rather than inventing new patterns.

## Common Pitfalls

### Pitfall 1: InvalidUpdateError on Parallel State Writes
**What goes wrong:** Two parallel nodes (adverse_media, disclosure) both return `{"metadata": {...}}`. LangGraph raises `InvalidUpdateError`.
**Why it happens:** LangGraph overwrite channels accept exactly one value per step from parallel writers.
**How to avoid:** Each parallel node returns ONLY unique state keys. Use `adverse_media_done`, `disclosure_done` as separate bool keys in PipelineState.
**Warning signs:** `InvalidUpdateError` at runtime during parallel fan-in.

### Pitfall 2: Pre-Compute False "Clear" on Degraded Screening
**What goes wrong:** Yente is down, XML-only screening runs. PEP/Interpol checks are missing. Scoring interprets absence as "entity is clear."
**Why it happens:** No explicit record of which screening sources failed.
**How to avoid:** Pre-compute must persist `failed_sources` entry (e.g., "yente"). Confidence assessment tool already reads failed_sources -- it should treat missing screening as a gap.
**Warning signs:** Entity gets low risk score despite incomplete screening coverage.

### Pitfall 3: Alias Re-Screening Duplication
**What goes wrong:** Identity agent discovers "Foxconn Technology Co Ltd" as alias for "Foxconn" and re-screens it. Produces duplicate sanctions findings.
**Why it happens:** Agent doesn't distinguish primary entity aliases from genuinely new persons.
**How to avoid:** Identity agent prompt explicitly states: do NOT re-screen aliases/trade names of primary entity. Only screen genuinely NEW persons (directors, BOs).
**Warning signs:** Duplicate sanctions findings for the same entity under different names.

### Pitfall 4: Gap-Filler Wasting Tokens on Unfillable Gaps
**What goes wrong:** Confidence is C due to T1 (identity) gaps. Gap-filler runs but has no GLEIF/Yente tools. Spends tokens without improving grade.
**Why it happens:** Route-to-gap-filler checks only grade, not gap types.
**How to avoid:** Routing function inspects `research_gaps` theme IDs. Only dispatches gap-filler when gaps are in themes it can fill (T3-T7 web research).
**Warning signs:** Gap-filler invoked but grade stays C.

### Pitfall 5: lru_cache Poisoning in Tests
**What goes wrong:** Test modifies risk_framework.json or entity_resolution.json, but lru_cache returns stale config.
**Why it happens:** `load_framework_indicators()` is cached. Tests need to clear cache between runs.
**How to avoid:** Provide `reset_framework_indicators()` function. Call in test teardown. Mock at call site, not at file read level.
**Warning signs:** Tests pass individually but fail when run together.

### Pitfall 6: Metadata Merge After Parallel Agents
**What goes wrong:** CONTEXT.md mentions both agents returning `{"metadata": {...}}`. The spike proves this crashes.
**Why it happens:** The CONTEXT.md identified this as "an implementation detail to resolve during planning."
**How to avoid:** Do NOT use shared `metadata` dict for parallel agent outputs. Add distinct PipelineState keys: `adverse_media_done: bool`, `adverse_media_timing: float`, `disclosure_done: bool`, `disclosure_timing: float`. Or use a lightweight join node that reads agent outputs from store and builds merged metadata.
**Warning signs:** `InvalidUpdateError` in production runs.

## Code Examples

### Pre-Compute Country Indicators (existing code to extract)

The existing `run_research()` already has country-level pre-persist logic (lines 334-381 in research_agent.py). This moves into the new `pre_compute` node:

```python
# Source: srmf/agents/research_agent.py lines 105-109
_COUNTRY_FINDINGS = [
    {"finding_id": "cpi_country",     "source_id": "cpi",             "category": "governance",      "fetcher": _fetch_cpi_raw_data},
    {"finding_id": "country_indices", "source_id": "country_indices", "category": "country_context", "fetcher": _fetch_country_indices_raw_data},
    {"finding_id": "worldbank_esg",   "source_id": "worldbank_esg",   "category": "country_context", "fetcher": _fetch_worldbank_esg_raw_data},
]
```

These fetchers and the entity resolution logic move verbatim from `run_research()` into `run_pre_compute()`.

### Findings Summary Injection (existing reusable asset)

```python
# Source: srmf/agents/research_agent.py lines 112-154
async def _build_findings_summary(store: DataStore) -> str:
    """Build a compact summary (~200 tokens) of existing findings and entity profile."""
    # Already exists, reuse for downstream agents (adverse_media, disclosure)
```

### ScreeningConfig with xml_list_routing (new)

```python
# Source: srmf/tools/entity_config.py (after Plan 1)
class ScreeningConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pep_thresholds: PepThresholds = PepThresholds()
    sanctions_dedup: str = "per_list"
    dataset_routing: dict[str, str] = {}
    xml_fuzzy_threshold: int = 85
    xml_list_routing: dict[str, str] = {}  # NEW: maps xml list keys to indicators
```

### PipelineState Extension for Parallel Agents

```python
# Source: srmf/agents/state.py (modified in Plan 3)
class PipelineState(TypedDict):
    # ... existing fields ...

    # Pre-compute outputs
    short_circuit: bool

    # Parallel agent completion flags (unique per agent, no overlap)
    adverse_media_done: bool
    adverse_media_timing: float
    disclosure_done: bool
    disclosure_timing: float
```

### Toolsets Extension for Sub-Agents

```python
# Source: srmf/tools/registry.py (modified in Plan 3)
@dataclass(frozen=True)
class Toolsets:
    identity: list       # OC, BrightData, Yente, save_finding, save_entity_profile, etc.
    adverse_media: list   # BrightData search/scrape, Summarize, SourceCatalog, save_finding
    disclosure: list      # BrightData search/scrape, Summarize, CheckModernSlavery, save_finding
    gap_filler: list      # BrightData search/scrape, Summarize, CheckModernSlavery, save_finding
    scoring: list         # unchanged
    narrative: list       # unchanged
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Monolithic research agent (190k+ tokens) | Focused sub-agents (<10 tools, ~20-30k each) | Phase 9 | ~50-60% token reduction per assessment |
| Pre-persist in research wrapper | Dedicated pre_compute graph node | Phase 9 | Clear architectural separation, enables short-circuit |
| Copy-paste retry/fallback per wrapper | AgentRunner with hooks | Phase 9 | DRY, consistent error handling across 6 agents |
| Hardcoded indicator IDs in screening.py | Config-driven via FrameworkIndicators | Phase 9 (subsuming 03-03) | Framework config becomes truly user-editable |
| Full report for all paths | Sanctions alert report for short-circuit | Phase 9 | Dedicated format for exact sanctions match |

## Open Questions

1. **Recursion limits per agent**
   - What we know: Current research agent uses RESEARCH_MAX_STEPS=40. Scoring=20, Narrative=15.
   - What's unclear: Optimal limits for identity (~20?), adverse_media (~20?), disclosure (~15?), gap_filler (~10?).
   - Recommendation: Start with identity=25, adverse_media=20, disclosure=15, gap_filler=10. Tune based on E2E test runs. Add env var overrides like existing pattern.

2. **Finding ID prefix conventions**
   - What we know: Current findings use prefixes like "gleif_lei", "yente_0", "cpi_country".
   - What's unclear: Should each sub-agent use a prefix (e.g., "am_" for adverse_media, "disc_" for disclosure)?
   - Recommendation: Yes, use agent prefixes for web-sourced findings. Keeps findings traceable to their source agent. Pre-compute findings keep existing IDs.

3. **Execution trace data structure**
   - What we know: Needs to capture which nodes ran, duration, short-circuit/fallback events.
   - What's unclear: Exact schema, where to persist (metadata dict? separate store collection?).
   - Recommendation: Add to metadata dict as `execution_trace: list[dict]` where each dict is `{node: str, start: float, end: float, status: str, events: list[str]}`. Lightweight, feeds into investigation notes appendix.

4. **Sanctions alert report -- new function vs mode in render_report**
   - What we know: Short-circuit path skips research agents, has no theme_assessments. Existing render_report expects full theme data.
   - What's unclear: Cleanest implementation approach.
   - Recommendation: New function `render_sanctions_alert()` in report.py. Separate template, separate input model. Keep render_report unchanged for the normal path. Narrative agent (or a lightweight render step) calls the appropriate renderer based on short_circuit flag.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest with pytest-asyncio (asyncio_mode=auto) |
| Config file | pytest.ini |
| Quick run command | `.venv/bin/python -m pytest tests/ -x --tb=short -q` |
| Full suite command | `.venv/bin/python -m pytest tests/ -x --tb=short` |

### Phase Requirements -> Test Map

Phase 9 has no formal requirement IDs (field is null in the phase spec). Tests map to success criteria instead:

| Success Criterion | Behavior | Test Type | Automated Command | File Exists? |
|---|---|---|---|---|
| SC-1: Config-driven indicators | FrameworkIndicators loader validates all indicator refs | unit | `.venv/bin/python -m pytest tests/test_entity_config.py -x` | Wave 0 |
| SC-1: Zero hardcoded IDs | screening.py has no hardcoded T1_/T2_/T3_ strings | unit | `.venv/bin/python -c "import re; ..."` (grep check) | Wave 0 |
| SC-2: Pre-compute node | Country + resolve_entity run before agents | unit + integration | `.venv/bin/python -m pytest tests/test_pre_compute.py -x` | Wave 0 |
| SC-3: AgentRunner | Shared retry/fallback logic works for all agents | unit | `.venv/bin/python -m pytest tests/test_runner.py -x` | Wave 0 |
| SC-4: Agent split | 4 sub-agents with <10 tools each | unit | `.venv/bin/python -m pytest tests/test_identity_agent.py tests/test_adverse_media_agent.py tests/test_disclosure_agent.py tests/test_gap_filler_agent.py -x` | Wave 0 |
| SC-5: Graph shape | Parallel fan-in, conditional routing | integration | `.venv/bin/python -m pytest tests/test_e2e_graph.py -x` | Exists (needs update) |
| SC-6: Sanctions alert | Short-circuit -> dedicated report | unit | `.venv/bin/python -m pytest tests/test_report.py -x` | Exists (needs addition) |
| SC-7: Per-agent prompts | prompts.json has 4 new templates | unit | `.venv/bin/python -m pytest tests/test_prompts.py -x` | Exists (needs addition) |
| SC-8: Progress display | New nodes visible with parallel spinners | manual | Visual inspection during E2E run | N/A |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -x --tb=short -q`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_entity_config.py` -- FrameworkIndicators loader validation tests (14+ tests per 03-03 plan)
- [ ] `tests/test_pre_compute.py` -- pre-compute node unit tests
- [ ] `tests/test_runner.py` -- AgentRunner retry/fallback tests
- [ ] `tests/test_identity_agent.py` -- identity agent wrapper tests
- [ ] `tests/test_adverse_media_agent.py` -- adverse media agent wrapper tests
- [ ] `tests/test_disclosure_agent.py` -- disclosure agent wrapper tests
- [ ] `tests/test_gap_filler_agent.py` -- gap-filler agent wrapper tests
- [ ] Update `tests/test_e2e_graph.py` -- new graph shape scenarios (parallel, short-circuit, gap-filler)
- [ ] Update `tests/test_graph.py` -- new node structure validation
- [ ] Update `tests/test_screening.py` -- framework fixture for config-driven indicators
- [ ] Update `tests/test_report.py` -- sanctions alert report test

## Sources

### Primary (HIGH confidence)
- Codebase analysis: Direct reading of all 20+ source files listed in canonical_refs
- LangGraph spike: Custom spike scripts verifying fan-out/fan-in, parallel state writes, streaming, conditional routing (run in .venv with langgraph 1.1.2)
- Unexecuted 03-03 plan: `.planning/phases/03-sanctions-compliance/03-03-PLAN.md` -- detailed task breakdown being subsumed

### Secondary (MEDIUM confidence)
- LangGraph error messages: `InvalidUpdateError` documentation referenced in error output
- Established project patterns: 504 passing tests, 8 completed phases of consistent architecture

### Tertiary (LOW confidence)
- None. All findings verified against running code or spikes.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- all libraries already installed and in use; no new deps needed
- Architecture: HIGH -- parallel fan-out/fan-in verified via spike; overwrite constraint confirmed
- Pitfalls: HIGH -- critical parallel-write bug confirmed via spike; all other pitfalls from established patterns
- Config externalization: HIGH -- 03-03 plan provides detailed implementation spec with validated design decisions

**Research date:** 2026-03-19
**Valid until:** 2026-04-19 (stable -- internal refactor of established patterns)
