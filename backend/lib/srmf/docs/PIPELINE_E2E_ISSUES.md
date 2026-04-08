# Pipeline E2E Issues — Discovered During Phase 9 Verification

These are pre-existing issues exposed when `clear_run_state()` stopped masking failures with stale data.

## Issue 1: Research agents never call `save_finding`

**Symptom:** All 4 research agents (identity, adverse_media, disclosure, gap_filler) hit their recursion limits without ever calling `save_finding`. The store ends up with only 3 pre-compute findings (cpi_country, country_indices, gleif_none).

**Root cause:** LangGraph's `recursion_limit` counts ALL graph node transitions equally. Each tool call (whether a 10-second BrightData scrape or a microsecond `save_finding` dict write) costs the same budget. Agents spend their entire budget on web research and never get to persistence.

**Step budgets:**
- identity: 25 steps
- adverse_media: 20 steps
- disclosure: 15 steps
- gap_filler: 10 steps
- scoring: 20 steps
- narrative: 15 steps

**Impact:** Scoring agent has almost nothing to score. Cascade failure through scoring → narrative → no report.

## Issue 2: `calculate_theme_score` drops "negative" status findings

**Location:** `srmf/tools/scoring.py` line ~129

```python
scorable = [f for f in matched if f.status in ("confirmed", "alleged")]
```

**Symptom:** The `gleif_none` finding (no LEI found) has `status="negative"`. Indicator T1_NO_LEI is a deterministic "fixed 15 points" penalty for missing LEI, but it never fires because the finding is filtered out.

**Impact:** T1 scores 0 despite having a T1_NO_LEI finding. Scoring agent gets confused, burns steps debugging, never reaches `save_scoring_outcome`.

## Issue 3: Scoring agent exhausts 20-step recursion limit

**Symptom:** Scoring agent needs ~16+ minimum tool calls: 1 `get_findings` + 7 `get_scoring_rules` + 7 `calculate_theme_score` + 1 `save_scoring_outcome` = 16 calls minimum. With the agent→tool→agent cycle costing 2 steps each, 20 steps ≈ 10 tool calls — not enough.

**Impact:** Never reaches `assess_confidence`, `check_red_flags`, or `save_scoring_outcome`.

## Issue 4: AgentRunner silently swallows recursion limit errors

**Location:** `srmf/agents/runner.py` lines 80-85

```python
except GraphRecursionError:
    logger.warning(
        "%s hit recursion limit (%d steps). Reading partial results.",
        spec.name, inv.recursion_limit,
    )
    break
```

**Impact:** Agent "completes" normally. Graph continues. CLI only discovers failure at the end when checking for output.

## Issue 5: Stale store data masked all of the above (FIXED)

**Status:** Fixed in commit `5b1657b`. `clear_run_state()` now deletes `scoring_outcome.json`, `report.json`, `entity_profile.json`, `pipeline_input.json` between runs.

## Relationship Between Issues

```
Issue 1 (agents don't save findings)
  ↓ caused by: recursion limits too tight for the number of tool calls needed
  ↓ exacerbated by: internal tools (save_finding, get_findings) counting same as external

Issue 2 (negative status filtered)
  ↓ independent bug, but makes Issue 3 worse

Issue 3 (scoring exhausts limit)
  ↓ caused by: too many sequential tool calls needed (16+) for 20-step budget
  ↓ exacerbated by: Issue 2 causing confusion loops

Issue 4 (silent swallow)
  ↓ makes all above invisible — agents "succeed" with no output

Issue 5 (stale data) [FIXED]
  ↓ was masking Issues 1-4 by providing data from previous runs
```

## Key Architectural Observation

The core tension: LangGraph's `recursion_limit` is a blunt instrument that counts ALL node transitions equally. Internal store operations (`save_finding`, `get_findings`, `get_scoring_rules`) consume the same budget as expensive external calls (`search_engine`, `scrape_as_markdown`). This means agents must choose between researching thoroughly OR persisting results — they can't reliably do both within their budget.
