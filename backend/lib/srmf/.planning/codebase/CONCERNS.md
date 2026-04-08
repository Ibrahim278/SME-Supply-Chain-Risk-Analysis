# Codebase Concerns

**Analysis Date:** 2026-03-14

## Tech Debt

### Type Safety Gaps in Input/Output Models

**Issue:** Multiple model classes use `dict[str, Any]` when the actual structure should be strongly typed.

**Files:**
- `srmf/tools/models.py` lines 29, 301, 312, 317, 331-332, 350, 364, 504, 526

**Impact:** Late-stage data validation errors; no IDE completion; difficult to refactor API contracts.

**Tracked TODOs:**
- Line 29: `raw_data: dict[str, Any]` — should be typed per `source_id`
- Line 301: `SaveFindingInput.finding` — should accept `FindingRecord` directly
- Line 350: `SaveScoringOutcomeInput.red_flags` — should be `list[RedFlag]`
- Line 364: `RenderReportInput.theme_assessments` — should be `list[ThemeAssessment]`
- Line 504: `GetFindingsData.findings` — should be `list[FindingRecord]`
- Line 526: `GetScoringRulesData.indicators` — should be typed by scoring type

**Fix approach:**
1. Define missing concrete model classes: `ThemeAssessment`, `RedFlag` (partially exists in `models.py`)
2. Create `SourceRawData` union type keyed by `source_id`
3. Replace all `dict[str, Any]` with specific Pydantic models
4. Update tools to ensure outputs match new types

---

### Pydantic Input Classes with No Fields

**Files:**
- `srmf/tools/models.py` lines 335-342: `AssessConfidenceInput` and `CheckRedFlagsInput` contain only `pass # reads from store`

**Impact:** These inputs are underspecified. If LLM-driven agents try to invoke these without arguments, schema validation may fail. Unclear whether tool should read entity context from agent state.

**Fix approach:**
- Document whether these tools are called by agents or only by graph nodes
- If agent-callable: add explicit context parameters (entity_id, run_id, etc.)
- If node-only: remove from agent toolset, wire directly in graph

---

## Known Gaps from Plan Documentation

### Evidence Disambiguation Pipeline Missing

**Files:** `docs/plan/gap-report.md` section 4.1

**Issue:** Plan describes a critical 4-node subgraph (disambiguate → classify_allegations → filter_matches → link_themes) that is **completely absent** from current implementation. Without this:
- Fuzzy sanctions matches (score 70-90) will be treated as confirmed
- Namesake false positives will pollute scoring
- Tier 4 web-sourced persons will count at full weight instead of 0.5x

**Impact:** HIGH — Scoring will be inflated by ~10-30% due to false positives in evidence chain.

**Files affected:**
- Missing from `srmf/tools/` — needs 4 new tool implementations
- LangGraph state missing evidence metadata (confidence, credibility, reasoning)

**Fix approach:** Create `disambiguate.py`, `classify_allegations.py`, `filter_matches.py`, `link_themes.py` tools. Implement 4-node subgraph in Phase 5.

---

### LLM Narrative Generation Has No Fallback Chain

**Files:** `docs/plan/gap-report.md` section 4.2

**Issue:** Plan calls for 3-level fallback:
1. Retry `function_calling`
2. Fall back to `json_mode`, parse `raw.content` with Pydantic
3. Minimal fallback (scores-only, no narrative)

**Current implementation:** `srmf/tools/report.py` is a stub — no fallback strategy defined.

**Impact:** MEDIUM — If OpenRouter LLM fails or returns malformed JSON, entire report generation fails. No graceful degradation.

**Fix approach:** When implementing `render_report`, add try-except around JSON parsing with 2 retry attempts, then return minimal report.

---

### "Enough Evidence" Threshold Undefined

**Files:** `docs/plan/gap-report.md` section 1.5

**Issue:** Plan says clear/low-risk indicators fire when "theme has enough evidence AND no higher-risk indicator fired." Definition of "enough" missing.

**Impact:** MEDIUM — Scoring is non-deterministic. Same supplier profile may score differently on repeat runs if source order or sampling varies.

**Fix approach:** Define in `risk_framework.json`:
- Minimum number of sources checked per theme
- Minimum number of deterministic (non-judgmental) indicators per theme
- Or: minimum confidence floor (A/B/C) before firing `*_CLEAR` indicators

---

## Security Considerations

### `.env` File Access at Startup

**Files:** `srmf/config.py` line 8

**Issue:** `load_dotenv()` reads `.env` without validation. If `.env` is checked into git (unlikely but possible), secrets leak.

**Current mitigation:** `.gitignore` excludes `.env`, `.env.example` present as reference.

**Recommendations:**
- Add assert in `config.py` verifying `.env` is not in version control (use git hook)
- Document in README that `.env` must never be committed
- Add optional `SRMF_ENV_VERIFY` mode that fails if running without `.env`

---

## Fragile Areas

### FileDataStore Caching Without Invalidation Hook

**Files:** `srmf/store/file_store.py` lines 43-55

**Issue:** Cache keys are hardcoded strings (e.g., "risk_framework", "cpi"). No mechanism to invalidate cache if config files change at runtime. If user updates `risk_framework.json`, old in-memory version still used.

**Current approach:** `_cache` dict + `_invalidate()` method exist but are never called from tools.

**Impact:** MEDIUM — Multi-run sessions (batch profiling) will use stale config if it changes mid-session.

**Fix approach:**
- Add file modification time tracking
- Implement auto-invalidate on file change
- Or: document that cache invalidation requires app restart

---

### Store Abstraction with Single Implementation

**Files:** `srmf/store/base.py` (ABC) and `srmf/store/file_store.py` (only impl)

**Issue:** `DataStore` is an abstract class but has only one implementation. No test mock exists. Tests cannot inject fake data without writing to disk.

**Impact:** MEDIUM — Unit tests will create temporary data files; integration tests slow.

**Fix approach:**
- Create `InMemoryDataStore` for testing
- Move to `srmf/store/memory.py`
- Update `conftest.py` to use memory store in tests

---

### Traffic Light Band Coverage Unchecked

**Files:** `srmf/store/base.py` lines 62-72

**Issue:** `traffic_light()` and `traffic_light_label()` raise `ValueError` if score falls outside defined bands. If composer generates score 105 (violates score_cap), exception thrown mid-pipeline.

**Current config:** `risk_framework.json` defines bands 0-30, 31-50, 51-80, 81-100. Score cap is 100. But if range interpolation produces 101, crash.

**Recommendations:**
- Add validation in `risk_framework.json` schema to verify bands cover [score_floor, score_cap]
- In scoring tools, clamp final score to [score_floor, score_cap]
- Log warning if clamping occurs

---

## Performance Bottlenecks

### XML File Parsing in Synchronous Path

**Files:** `srmf/store/file_store.py` (when implemented for sanctions)

**Issue:** OFAC XML is ~250MB. Parsing must use `asyncio.to_thread()` to avoid blocking event loop.

**Current implementation:** Approach not yet coded (sanctionsfiles.py is stub).

**Recommendations:**
- Use `lxml` for streaming XML parse (not `xml.etree.ElementTree`)
- Implement lazy loading: parse only on first access, cache result
- Consider pre-processing XML to binary format (.sqlite) for faster lookups

---

### CPI Data Refresh Inefficiency

**Files:** `docs/plan/gap-report.md` section 3.9; `srmf/tools/cpi.py` (stub)

**Issue:** Single CPI API call returns all 182 countries × 14 years (~364KB). No caching strategy defined. If tool called 5 times per run, API called 5 times.

**Fix approach:**
- In `CpiLookupTool`, fetch once → save via `store.save_cpi_data()`
- Check cache before API call
- Refresh if >30 days old (track timestamp in `cpi_data.json`)

---

## Scaling Limits

### LangGraph Iteration Limit Low

**Files:** `srmf/config.py` line 50: `GRAPH_MAX_ITERATIONS = 2`

**Issue:** If agents need to loop for evidence gathering (e.g., Research agent calls tool → needs clarity → loops again), 2 iterations may be insufficient.

**Current mitigation:** None — hardcoded to 2.

**Recommendations:**
- Test with real entity profiles to determine safe limit
- Make configurable via env var `SRMF_MAX_ITERATIONS`
- Add loop counter and log if limit reached

---

### Concurrent Tool Invocation Not Governed

**Files:** `docs/plan/gap-report.md` section 4.10; `srmf/config.py`

**Issue:** Plan calls for `max_concurrency` as top-level `RunnableConfig` key. Not wired in graph.

**Current impact:** Tools may invoke APIs in uncontrolled parallel, overwhelming downstream services.

**Fix approach:**
- Add `GRAPH_MAX_CONCURRENCY` to `config.py`
- Pass via `await app.ainvoke(state, config={"max_concurrency": N})`
- Set to 5-10 to be safe with external APIs

---

## Test Coverage Gaps

### No Integration Tests for External APIs

**Files:** None (missing)

**Risk:** Yente, GLEIF, World Bank integrations cannot be validated without real API calls.

**Recommendations:**
- Create `tests/integration/` with mocked responses using `unittest.mock.patch`
- Use `tests/fixtures/` (already present) for response data
- Mark with `@pytest.mark.integration` for optional CI runs

---

### Async Test Infrastructure Not Configured

**Files:** `docs/plan/gap-report.md` section 2.3; missing `pyproject.toml`

**Issue:** No `pyproject.toml` with `asyncio_mode = "auto"` for pytest. Async tests will fail.

**Fix approach:**
- Create `pyproject.toml` with:
  ```toml
  [tool.pytest.ini_options]
  asyncio_mode = "auto"
  ```
- Install `pytest-asyncio`
- All tool tests use `async def test_*()` with `await`

---

## Dependencies at Risk

### Potential LangChain/LangGraph Incompatibility

**Files:** `requirements.txt` (not readable, using inferred versions)

**Risk:** LangChain, LangGraph, and OpenRouter SDK are rapidly evolving. Pin versions may lag security updates or introduce incompatibilities.

**Recommendations:**
- Run `pip list` quarterly and check for CVEs
- Test with latest minor versions in separate branch
- Document minimum versions in README

---

### OFAC XML Format Assumption

**Files:** `docs/plan/gap-report.md` section (Known pitfalls); `srmf/store/file_store.py` (when implemented)

**Issue:** Code assumes OFAC uses ADVANCED_XML format (`<DistinctParties>/<DistinctParty>`). If format changes or data source switches, parsing fails silently.

**Recommendations:**
- Document expected XML schema in comments
- Add schema validation (xsd check) on load
- Log warnings if XML structure unexpected

---

## Decision Points Pending User Input

### Evidence Context in Store-Only Tools

**Issue:** `AssessConfidenceInput` and `CheckRedFlagsInput` have no parameters. Unclear if these are:
- Agent-callable (need explicit context parameters)
- Node-only (context passed via graph state)

**Fix:** Document in implementation plan before coding Phase 5 agents.

---

## Summary by Severity

**HIGH (affects scoring accuracy):**
- Type safety gaps in models
- Enough evidence threshold undefined
- Evidence disambiguation pipeline missing

**MEDIUM (affects robustness):**
- LLM narrative generation has no fallback
- Store caching without invalidation
- Concurrent tool invocation not governed
- No integration tests
- Async test infrastructure not configured

**LOW (tech debt, refactoring):**
- Single DataStore implementation (no test mock)
- Traffic light band validation missing
- CPI caching strategy incomplete
- XML file parsing in synchronous path
- .env file validation

---

*Concerns audit: 2026-03-14*
