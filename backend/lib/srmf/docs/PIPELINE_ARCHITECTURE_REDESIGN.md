# Pipeline Architecture Redesign

Design document produced from multi-round Codex discussion (2026-03-20).

## Problem Statement

LangGraph's `recursion_limit` counts ALL graph node transitions equally. Internal store operations (`save_finding`, `get_scoring_rules`) consume the same budget as expensive external calls (`search_engine`, `scrape_as_markdown`). Agents exhaust their step budgets on research and never persist results. `AgentRunner` silently swallows `GraphRecursionError`, making failures invisible. Stale store data from previous runs masked these issues until `clear_run_state()` was added.

See `docs/PIPELINE_E2E_ISSUES.md` for the full issue breakdown.

## Core Insight

You cannot make specific tools "free" under LangGraph's built-in `recursion_limit`. That limit is enforced at the graph runtime level. If a tool call executes inside the agent graph, it counts.

**The fix is architectural: stop sending deterministic internal work through the agent graph.**

## Design Principles

- **Agent responsibilities:** search, scrape, summarize, extract, interpret evidence
- **Node responsibilities:** validate schema, persist findings, compute scores, check completeness
- **LLM decides:** WHICH sources to search, HOW to interpret results, WHAT findings to extract
- **LLM does NOT decide:** WHETHER to save a finding (always), HOW to score themes (deterministic), WHETHER to save outcomes (always)

---

## Phase 9 Hotfixes (Immediate)

Patch the current pipeline without changing the graph shape.

### 1. Stop silent success on recursion exhaustion

**File:** `srmf/agents/runner.py`

Change `AgentRunner.run(...) -> None` to return explicit result:

```python
@dataclass
class AgentRunResult:
    status: Literal["completed", "recursion_exhausted", "transient_failed", "provider_failed"]
    error: str | None = None
```

### 2. Add wrapper-level completion checks

**Files:** All agent wrappers (`identity_agent.py`, `adverse_media_agent.py`, `disclosure_agent.py`, `gap_filler_agent.py`, `scoring_agent.py`)

After `AgentRunner.run()`, validate required artifacts exist in store. If missing, return explicit failure metadata in state.

Add to `srmf/agents/state.py`:
```python
agent_statuses: dict[str, str]   # e.g. {"identity": "completed", "scoring": "recursion_exhausted"}
agent_errors: dict[str, str]
```

### 3. Fix negative-status scoring semantics

**File:** `srmf/tools/scoring.py` (`calculate_theme_score`)

Current (broken):
```python
scorable = [f for f in matched if f.status in ("confirmed", "alleged")]
```

Fix: `negative` is the correct status for absence findings (e.g., "no LEI found"). Absence-based indicators like `T1_NO_LEI` must consume negative findings. Do NOT relabel the finding as `confirmed`.

Rule:
- `confirmed`, `alleged`, `negative` are scorable
- `needs_review` goes to judgment
- `dismissed` is excluded

### 4. Raise recursion limits (temporary)

**File:** `srmf/config.py`

Increase all `*_MAX_STEPS` values as a stopgap while Phase 10 removes the root cause.

### 5. Surface incomplete agents in CLI

**File:** `srmf/cli.py`

If any agent status is not `completed`, print/log clearly. Empty output must never look like success.

---

## Phase 10 Design (Next Phase)

Refactor agent boundaries so only open-ended research stays agentic.

### Target Architecture

Graph shape stays the same:
```
START -> pre_compute -> conditional(scoring|identity)
identity -> [adverse_media, disclosure] (parallel fan-out)
[adverse_media, disclosure] -> scoring (fan-in)
scoring -> conditional(gap_filler|narrative)
gap_filler -> scoring (feedback loop)
narrative -> END
```

Node internals change:

| Node | Before | After |
|------|--------|-------|
| identity, adverse_media, disclosure, gap_filler | ReAct with internal + external tools | ReAct with external tools + one terminal `submit_findings` |
| scoring | ReAct agent with 6 tools | Deterministic Python service + optional 1 LLM call for judgments |
| narrative | ReAct agent | May remain agentic (synthesis, not bookkeeping) |

### Research Agents: Terminal Commit Pattern

**Allowed tools:** `search_engine`, `search_engine_batch`, `scrape_as_markdown`, `scrape_as_html`, `opencorporates_lookup`, `summarize`, `summarize_batch`, `submit_findings`

**Removed from research toolsets:** `save_finding`, `get_findings`, `save_entity_profile`, `get_entity_profile`, `save_identified_person`

**Contract:**
- Agent researches using external tools
- When done, calls `submit_findings` exactly once with all results
- Wrapper validates commit marker exists after agent returns
- If no commit, node is marked `incomplete`

**Why `submit_findings` over `with_structured_output()`:**
- Works with any model via OpenRouter (no JSON mode dependency)
- Agent has full research context when it calls the tool
- Schema validation at tool boundary
- No hallucination risk from a second extraction pass

### `submit_findings` Schema

```python
class SubmitFindingsInput(BaseModel):
    entity_profile: EntityProfile | None = None
    identified_people: list[IdentifiedPerson] = []
    findings: list[FindingRecord] = []
    unresolved_questions: list[str] = []
    no_findings_reason: str | None = None

class SubmitFindingsResult(BaseModel):
    findings_saved: int
    people_saved: int
    entity_saved: bool
    committed: bool
```

Validation rules:
- At least one of: findings, entity_profile, identified_people, or no_findings_reason
- Each finding must have source provenance (`source_url` or `source_domain`)
- Reject duplicate commits from same agent execution
- Persist everything atomically

### Scoring Service (Replaces Scoring Agent)

**New file:** `srmf/scoring/service.py`

```python
async def score_all_themes(store: DataStore, *, llm: Any | None = None) -> ScoringOutcome:
    findings = await store.all("findings")
    framework = await store.risk_framework()

    # Step 1: Deterministic scoring
    computation = compute_deterministic_scores(findings, framework)

    # Step 2: Judgment resolution (if needed)
    if computation.judgment_candidates and llm:
        overrides = await resolve_judgment_candidates(computation.judgment_candidates, llm=llm)
    else:
        overrides = []

    # Step 3: Finalize
    outcome = finalize_scoring_outcome(computation, overrides, store)
    await store.save_scoring_outcome(outcome)
    return outcome
```

The scoring agent wrapper becomes a thin passthrough that calls `score_all_themes()` and maps the result into PipelineState.

### Store Additions

```python
async def record_agent_commit(self, agent_name: str, summary: dict) -> None: ...
async def agent_commit_status(self, agent_name: str) -> dict | None: ...
```

### Prompt Changes

Research prompts rewritten to:
- Use external tools for research
- Do NOT call incremental save tools
- Call `submit_findings` exactly once when done
- Include negative findings where appropriate
- Include `no_findings_reason` if nothing material found

Scoring prompt may be removed entirely. If judgment LLM needed, add `scoring_judgment` prompt.

### Migration Steps

1. Add `AgentRunResult` and wrapper completion checks
2. Fix negative-status scoring semantics
3. Add store commit marker support
4. Implement `submit_findings` tool and tests
5. Remove incremental persistence tools from research toolsets
6. Update research prompts to use terminal commit
7. Pilot with `disclosure` agent (smallest scope)
8. Verify recursion behavior and payload quality
9. Migrate `identity`, `adverse_media`, `gap_filler`
10. Replace ReAct scoring with deterministic scoring service
11. Add optional one-shot judgment resolution LLM call
12. Update CLI/reporting to expose incomplete nodes
13. Remove obsolete internal tools from agent registries
14. Full pipeline E2E tests

---

## Risk Assessment

### Phase 9 Risks

| Risk | Mitigation |
|------|-----------|
| Runner return type change breaks wrappers | Update all wrappers together, test each handles non-completed status |
| Negative-status fix over-scores unrelated findings | Score only by explicit `indicator_ids`, add targeted tests |
| Raised limits increase cost/latency | Temporary — Phase 10 removes root cause |

### Phase 10 Risks

| Risk | Mitigation |
|------|-----------|
| `submit_findings` not reached (agent still burns budget) | Only 1 internal tool remains; tighten prompts; completion check |
| Low-quality commit payloads | Strict Pydantic validation; require evidence per finding |
| Deterministic scoring diverges from old behavior | Reuse existing scoring logic; port existing tests |
| Judgment LLM gives inconsistent point assignments | Narrow structured input; validate points within ranges |
| Prompt migration drift (old prompts reference removed tools) | Update prompts and registry together; test tool names match prompts |
