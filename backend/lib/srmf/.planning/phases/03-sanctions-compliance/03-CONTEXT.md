# Phase 3: Sanctions & Compliance - Context

**Gathered:** 2026-03-15
**Status:** Ready for planning

<domain>
## Phase Boundary

Screen any entity against all major sanctions lists (OFAC SDN, UN, EU, UK) and PEP datasets, returning structured findings with match confidence and review flags. Covers SNCT-01 through SNCT-05. The primary screening source is Yente (OpenSanctions); XML files serve as fallback when Yente is unavailable. A single orchestrator tool (`screen_entity`) handles all Yente-based screening, dataset-to-indicator routing, PEP checks, and XML fallback logic.

</domain>

<decisions>
## Implementation Decisions

### Yente vs XML Overlap
- XML file screening is **fallback only** — runs only when Yente is unavailable (connection refused, timeout, HTTP 5xx after retry exhaustion, or malformed response)
- When fallback triggers, screen **all 4 XML lists** (OFAC, UN, EU, UK) — no partial fallback
- Full XML implementation: proper namespace handling per DATA_REFERENCE.md §2, fuzzy matching via thefuzz, all 4 formats
- OFAC ADVANCED_XML: match against **all aliases** (every DocumentedName under every Alias for each DistinctParty), not just primary name
- UN XML exists at `data/cache/consolidatedLegacyByPRN.xml` — DATA_REFERENCE.md 404 note is stale, parse it like the other 3
- XML files loaded once at tool construction, cached in memory (files are static, refreshed offline)
- XML fallback applies to **both Person and LegalEntity** schemas — XML files contain both individuals and entities
- XML parser filters by entry type (Individual vs Entity) to match the schema param
- XML findings use same indicators as Yente (T2_EXACT_MATCH, T2_FUZZY_HIGH, etc.), distinguished by source_id ("yente" vs "ofac_xml", "un_xml", etc.)
- Fallback decision lives in the **screen_entity orchestrator tool** — transparent to the agent
- Dedup built into orchestrator (handles overlap if both sources produce results, future-proofing for dual-source mode)

### Sanctions Finding Routing
- Dataset-to-indicator routing is **config-driven** via `screening.dataset_routing` map in entity_resolution.json — code reads it at runtime
- Routing map uses **simple pattern matching**: exact dataset name match first, then suffix/prefix patterns (e.g., `*_peps` matches any PEP dataset)
- Routes **all known Yente datasets**: OFAC/UN/EU/UK → T2 sanctions, BIS → T2_BIS, World Bank/SAM → T2_MDB, INTERPOL → T1_INTERPOL, UFLPA → T3_UFLPA, PEPs → T1_PEP_HIT
- Unknown datasets (not in config map): skip + log warning
- One finding per **distinct indicator** (a match spanning [us_bis_denied, worldbank_debarred] creates 2 findings: T2_BIS + T2_MDB)
- Score-to-quality tiers **reuse entity_resolution.json thresholds** (90+ confirmed, 70-89 needs_review, <70 discard)
- PEP threshold selection **inferred from indicator**: if mapped indicator contains 'PEP' → use pep_thresholds, otherwise use standard thresholds
- Tool returns **data only** — Research agent uses save_finding to persist (screening tool screens, findings tool persists)
- Results returned as **flat list** with indicator field per match (not grouped by indicator)
- Summary fields included alongside matches: {any_sanctions_hit, confirmed_count, review_count, pep_hit, interpol_hit, ...}
- Confirmed sanctions dedup is **configurable** in entity_resolution.json (`sanctions_dedup: "per_list"` vs `"merged"`), default `per_list`

### screen_entity Tool Design
- New orchestrator tool in **srmf/tools/screening.py** (wraps yente.py + sanctions_files.py)
- Accepts **schema param** (Person vs LegalEntity) — adjusts Yente query schema + indicator routing accordingly
- Accepts **optional persons list** (directors + BOs) for batch person screening — agent can call with entity only, persons only, or both
- Person screening includes **role** from EntityProfile (director, beneficial_owner) in results for report narrative
- Person screenings run in **parallel** (asyncio.gather) — Yente is self-hosted, no rate limit
- Person country included in Yente query if available (fall back to entity's country if unknown)
- Dual PEP + sanctions hits on same person → **separate findings** for T1 and T2 themes (independent scoring)

### PEP Screening
- Screen supplier entity (LegalEntity) + **all** directors and beneficial owners (Person) — no cap on persons screened
- PEP thresholds **stricter** than sanctions: new `pep_thresholds` section in entity_resolution.json (defaults: confirmed: 95, needs_review: 80, discard_below: 80 — configurable like all other thresholds)
- INTERPOL Red Notice routing flows through same screen_entity — no separate tool

### Needs-Review Workflow
- Fuzzy matches (score 70-89) capped at **1 per sanctions list** (best score wins) — cap applies to sanctions lists only, not PEPs
- needs_review findings scored at **reduced weight** using T2_FUZZY_PARTIAL indicator (+10 points per FRAMEWORK.md)
- needs_review findings do **NOT trigger EDD red flag** (#1) — only confirmed matches trigger EDD
- Report displays needs_review matches in a **dedicated "Requires Verification" section** with scores, matched names, and source lists

### Testing Strategy
- **Mock tests for CI**: mock httpx responses for Yente, use XML fixture files for fallback tests — deterministic, fast
- **Integration tests for dev**: run against live Yente at 192.168.144.47:8002, marked with `@pytest.mark.integration` — skip in CI with `pytest -m 'not integration'`
- Integration tests use **both** real sanctioned entity names (verify hit path) and synthetic names (verify no-hit path) — don't assert specific datasets, just hit/no-hit
- **Dedicated person screening tests**: PEP hit, INTERPOL hit, person with/without country, multiple persons in parallel, role included in results
- **Exhaustive dataset routing tests**: test every known dataset in the routing table — catches typos and routing gaps
- **Dedicated fuzzy cap test** (SNCT-04): mock 3 OFAC fuzzy matches (scores 82, 75, 71) → verify only 82 survives; fuzzy matches across different lists all kept
- **PEP threshold divergence test**: PEP match at score 92 → needs_review (below PEP's 95 confirmed), same score on sanctions → confirmed (above 90)
- **XML fallback trigger tests**: both unit test (fallback decision logic) and end-to-end test (mock Yente failure → verify XML results returned)
- **Dedup test**: simulate both Yente and XML returning same entity → verify dedup removes duplicate
- **sanctions_dedup config test**: test both per_list and merged modes

### Error Handling & Resilience
- Partial person screening failures: **return partial results** — successful screenings returned normally, failed ones logged as failed_sources with error flag. Pipeline never aborts (Phase 1 principle)
- Both Yente and XML fail: return **ToolResult with ok=False**, error message explaining both failures. Log to failed_sources. Sanctions gap noted in confidence grading and report
- ToolBase already catches exceptions (returns ok=False, never raises) — orchestrator checks `result.ok` on each call
- Defensive **try/except around asyncio.gather** for truly unexpected errors (cancellation, memory). Return self.failure() if catastrophic
- **Orchestrator tracks failed sources** centrally — checks each sub-result's ok status and includes failed_sources list in output for the agent to persist
- **Structured logging**: INFO for normal flow (sources queried, response times, hit count), WARNING for fallback events, ERROR for failures
- Malformed Yente response (HTTP 200 but unexpected format) **triggers XML fallback** — same as unavailability
- **Global HTTP timeout** — no screening-specific timeout override; Yente calls use the shared HTTP client timeout from Phase 1

### Config Structure
- Keep **entity_resolution.json** filename — screening is a natural extension of resolution. No rename
- New sections **nested under 'screening' key**: `{screening: {pep_thresholds: {...}, sanctions_dedup: "per_list", dataset_routing: {...}}}`
- Existing top-level keys (thresholds, disambiguation, etc.) stay at top level for backward compatibility
- Sanctions score tiers **reference existing top-level 'thresholds' key** — no duplication
- **Separate config loader**: new `load_screening_config()` in entity_config.py (reads same JSON file, returns different config model). Existing `load_entity_resolution_config()` unchanged
- **No cross-validation** between PEP and base thresholds — trust the config
- dataset_routing map is **config-driven and code-read**: adding a new dataset is a config change, not a code change. Consistent with zero-hardcoded-logic principle

### Claude's Discretion
- Exact Pydantic model schema for screen_entity input/output
- Internal dedup algorithm (entity name + list matching)
- XML parser implementation details (ElementTree vs lxml)
- XML fuzzy matching threshold value (old plan used 85 with thefuzz token_sort_ratio)
- Exact summary field names and types
- XML fixture test depth (snippets vs full files for integration)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Sanctions & Screening
- `docs/DATA_REFERENCE.md` §1.2 — Yente API endpoint, request/response structure, indexed datasets table
- `docs/DATA_REFERENCE.md` §2 — XML format details for OFAC (ADVANCED_XML namespace + alias path), UN, EU, UK
- `docs/FRAMEWORK.md` §3 T2 — Sanctions & Watchlists scoring indicators and point values
- `docs/FRAMEWORK.md` §3 T1 — Identity & Ownership indicators (PEP, INTERPOL)
- `docs/FRAMEWORK.md` §5 — Red-flag triggers (#1 sanctions hit, #11 INTERPOL)

### Configuration
- `srmf/conf/entity_resolution.json` — Match thresholds, new screening section (pep_thresholds, sanctions_dedup, dataset_routing)
- `srmf/conf/risk_framework.json` — interpretation_rules.sanctions_match for score-to-quality tiers

### Existing Code
- `srmf/tools/yente.py` — YenteMatchTool (implemented in Phase 2, reused by screen_entity)
- `srmf/tools/sanctions_files.py` — ScreenSanctionsFilesTool (stub, implements XML fallback)
- `srmf/tools/models.py` — YenteMatch, ScreeningMatch, ScreeningResult, SanctionsMatch, ScreenSanctionsFilesInput/Data
- `srmf/tools/base.py` — ToolBase ABC, ToolResult envelope (ok/error pattern), make_tool factory
- `srmf/tools/entity_config.py` — load_entity_resolution_config() with lru_cache
- `docs/plan/phase-3-research-tools.md` §Task 14 — Old plan dataset-to-indicator routing table (reference for mapping)
- `docs/plan/phase-3-research-tools.md` §Task 20 — Old plan XML parsing details and test fixtures

### Test Fixtures
- `tests/fixtures/ofac_snippet.xml` — OFAC ADVANCED_XML sample
- `tests/fixtures/un_snippet.xml` — UN consolidated list sample
- `tests/fixtures/eu_snippet.xml` — EU sanctions sample
- `tests/fixtures/uk_snippet.xml` — UK sanctions sample

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/tools/yente.py`: YenteMatchTool fully implemented — POST to Yente, score filtering, feature extraction. screen_entity wraps this.
- `srmf/tools/sanctions_files.py`: ScreenSanctionsFilesTool stub — needs implementation for XML fallback
- `srmf/tools/models.py`: All Pydantic models exist (YenteMatch, SanctionsMatch, ScreeningMatch, ScreeningResult, ScreenSanctionsFilesInput/Data)
- `srmf/tools/entity_config.py`: load_entity_resolution_config() with lru_cache — reuse for threshold loading
- `srmf/http.py`: fetch() with retry on 429/502/503/504 — Yente calls go through this
- `srmf/tools/base.py`: ToolBase ABC + ToolResult envelope + make_tool factory
- `data/cache/*.xml`: All 4 XML files already downloaded (sdn_advanced.xml, consolidatedLegacyByPRN.xml, eu_sanctions.xml, uk_sanctions.xml)

### Established Patterns
- Pydantic v2 with ConfigDict(extra="forbid") on all models
- Async-first: all tool methods are async def run()
- Generic envelope: ToolResult[O] wraps every tool return — ok=False on failure, never raises
- DI via constructor injection (httpx.AsyncClient or DataStore)
- Config loaded via lru_cache for single-load-per-process

### Integration Points
- `srmf/tools/screening.py` — NEW file for screen_entity orchestrator tool
- `srmf/conf/entity_resolution.json` — Add screening section (pep_thresholds, sanctions_dedup, dataset_routing)
- `srmf/tools/entity_config.py` — Add new load_screening_config() loader alongside existing loader
- `srmf/models.py` — EntityProfile.directors and EntityProfile.beneficial_owners provide persons list for PEP screening
- `srmf/tools/findings.py` — SaveFindingTool for persisting screening results (agent calls this after screen_entity)

</code_context>

<specifics>
## Specific Ideas

- "screen_entity should take a param whether it is a person or company/legalentity then decide what to do"
- "Why not provide the agent the option for both?" — tool accepts single entity, persons list, or both; agent has full flexibility
- "Can we make this configurable?" — sanctions dedup (per_list vs merged) is config-driven
- "Why can't we make the code read it?" — dataset routing moved from hardcoded to config-driven after user pointed out it should be readable by code, not just documentation
- UN XML exists and works — ignore the stale 404 note in DATA_REFERENCE.md
- XML files contain both individuals and entities — filter by type when screening

</specifics>

<deferred>
## Deferred Ideas

None — all proposed gray areas were discussed

</deferred>

---

*Phase: 03-sanctions-compliance*
*Context gathered: 2026-03-15*
