# Phase 4: Country Risk & Human Rights - Context

**Gathered:** 2026-03-16
**Status:** Ready for planning

<domain>
## Phase Boundary

Assess a country's risk profile across all governance, environmental, and labor indices (CPI, WGI, EPI, ITUC, GSI, TIP, child labor), and screen entities for forced labor (UFLPA, ILAB), modern slavery (UK/AU/CA registries), and beneficial ownership transparency (GLEIF Level 2). Covers CTRY-01 through CTRY-07 and HRTS-01 through HRTS-04.

</domain>

<decisions>
## Implementation Decisions

### Data Source Strategy
- All country indices (CPI, WGI, EPI, ITUC, GSI, TIP, child labor) read from curated JSON files on disk — no runtime API calls
- WorldbankEsgTool constructor changed from httpx.AsyncClient to DataStore (reads wgi_scores.json and wb_cl_rates.json)
- CPI uses existing store.cpi() accessor with lazy-loading cache
- API queries (GLEIF Level 2, BrightData scraping) are acceptable — they are live lookups, not bulk downloads

### Input Standardization
- All Phase 4 tools accept ISO-2 country codes (matching EntityProfile.country)
- Tools convert ISO-2 to ISO-3 internally where needed (CPI, WB data keyed by ISO-3)
- ILAB tool converts ISO-2 to full country name internally via pycountry (ILAB data uses "Bangladesh" not "BD")

### Country Indices Tool Design
- Combined CountryIndicesTool returns all 4 indices (EPI, ITUC, GSI, TIP) in one call — fewer tool calls for the agent
- WGI returns latest average + per-indicator breakdowns (scoring uses avg, narrative can reference weak indicators)
- GSI returns prevalence_per_1000 + govt_response_total (skip vulnerability sub-scores)
- CPI model fields: found, cpi_score, rank, year, country (no sources/confidence intervals)
- EPI year from top-level metadata (single-year dataset, 2024)
- TIP tier stored as string label ("Tier 1", "Tier 2 Watch List", etc.) — scoring engine uses ordinal_map
- ITUC "5+" stored as score=6, label="5+"
- Missing country code in any index = null for that index (not tool failure)
- WGI with partial indicators: average whichever indicators have values, include count for completeness
- Trust curated data — no range validation in tools

### ILAB Forced Labor
- Strict sector-to-goods matching via config-driven mapping in `srmf/conf/sector_goods_mapping.json`
- Sector field is required (not optional)
- No fallback to all-country goods when sector doesn't match — clean no-match returned
- Tool converts ISO-2 to country name internally

### UFLPA
- Yente is primary source for UFLPA (via screen_entity routing us_dhs_uflpa → T3_UFLPA)
- Curated uflpa_entities.json is fallback only — runs when Yente was unavailable
- CheckUflpaTool **folded into screen_entity** fallback logic (not an agent-facing tool). screen_entity checks internally whether Yente succeeded for UFLPA — self-contained fallback, not agent-orchestrated
- CheckUflpaTool kept as internal module in forced_labor.py (testable independently, imported by screening.py)
- Tiered matching: >=90 confirmed, 80-89 needs_review
- Match against all entity names + aliases (best score across all wins)

### Modern Slavery Registries
- All three registries (UK, AU, CA) implemented with real lookups via BrightData MCP
- **Country-scoped**: only search the registry matching the entity's country (UK supplier → UK only)
- Non-matching country returns not_applicable (no error, just no data)
- UK: fuzzy match against CSV using thefuzz token_sort_ratio, tiered threshold (>=90 confirmed, 80-89 needs_review)
- UK: search all available years (2020-2026), return the most recent match
- UK: extract all quality booleans (StatementIncludesPolicies, StatementIncludesRisksAssessment, StatementIncludesDueDiligence, StatementIncludesTraining, ILOIndicatorsInStatement)
- AU: BrightData MCP scrape search results page + follow to detail page for full fields (PDF link, revenue band, sectors)
- CA: BrightData MCP scrape catalogue page — return filing exists + PDF link + year
- One flexible ModernSlaveryHit model with optional quality_indicators: dict[str, bool] field
- Constructor takes DataStore (for UK CSV); BrightData used via module-level `brightdata_scrape()` function (singleton with circuit breaker, no DI needed)
- Scrape failure for AU/CA: return found=False + error note, tool returns ok=True overall (partial results)

### Beneficial Ownership (HRTS-04)
- Extend existing GleifLookupTool with ownership check mode (no new tool)
- Query GLEIF Level 2 for both direct parent and ultimate parent
- Three-state output: ownership_status = "disclosed" (parent found) | "exempt" (reporting exception filed — legitimate reason for no parent) | "unknown" (no data). Note: many entities legitimately have no parent (independent companies) — absence of Level 2 data does NOT automatically imply opacity
- No LEI = ownership_status: "not_applicable" (T1_NO_LEI already handles missing LEI penalty separately)
- Mix of GLEIF Level 2 (structured) + agent web search (for entities without LEIs)

### Cross-Cutting Patterns
- **suggested_followup**: standard optional field on tool outputs when an actionable gap is detected (e.g., BO unknown → "search web for ownership disclosures"). Lightweight nudge for the agent across all tools
- **Indicator hints**: tools include applicable indicator IDs from `interpretation_rules[source_id].indicator_ids` in risk_framework.json. Agent uses hints when calling save_finding
- **Agent decides indicators**: tools return raw data, Research agent maps to indicator_ids for save_finding (tools provide hints, not bindings)
- **Error handling**: missing/corrupt curated files → ToolResult ok=False with descriptive error. Trust data ranges, no validation

### Store Layer Changes
- Add new store methods: wgi(), child_labor(), uflpa() to DataStore ABC and FileDataStore
- Full data model classes (like existing EpiIndex, ItucIndex) — not simple type aliases
- UK modern slavery: store.uk_modern_slavery() returns all years combined (one big list), tool handles "return latest match" logic
- All new store methods use lazy-loading cache (consistent with existing pattern)

### Plan Split (3 plans)
- **04-01**: Store prep + config changes + country index tools (CPI, WGI, EPI, ITUC, GSI, TIP, child labor) — includes all new store methods, data model classes, risk_framework.json indicator_ids, sector_goods_mapping.json
- **04-02**: ILAB + modern slavery (UK/AU/CA) tools
- **04-03**: BO transparency (GLEIF extension) + UFLPA curated fallback (screen_entity modification) + cross-cutting (suggested_followup pattern)

### Error Propagation to Confidence
- Failed/partial tool results tracked via session.failed_sources (existing Phase 3 pattern)
- Confidence tool reads failed_sources and downgrades grade accordingly
- No data available (null index for small territory) ≠ source failure — confidence grading counts available sources, not expected ones
- BrightData scrape failure for AU/CA → added to failed_sources → lowers confidence

### Testing Strategy
- Mock + integration split for all tools (same Phase 3 pattern)
- UK modern slavery: fixture CSV (5-10 rows) for unit tests
- AU/CA modern slavery: mock BrightData MCP responses for unit tests, live registry hits for integration tests
- GLEIF Level 2: mock API responses for 3 ownership states, live GLEIF for integration
- All integration tests marked @pytest.mark.integration

### Agent-Facing Tool Count
Phase 4 delivers 5 new agent-facing tools + 1 extension:
1. CpiLookupTool (cpi.py)
2. CountryIndicesTool — EPI/ITUC/GSI/TIP (country_indices.py)
3. WorldbankEsgTool — WGI/child labor (country_indices.py)
4. CheckForcedLaborTool — ILAB (forced_labor.py)
5. CheckModernSlaveryTool — UK/AU/CA (modern_slavery.py)
6. GleifLookupTool extension — BO check (gleif.py, existing)

Internal only (not agent-facing):
- CheckUflpaTool (fallback inside screen_entity)

### Claude's Discretion
- AU/CA scraped content extraction approach (HTML parsing, markdown parsing, or LLM extraction)
- WGI indicator field names in output model
- Exact Pydantic model additions for ownership check output
- Internal implementation of UFLPA fallback within screen_entity
- suggested_followup message wording per tool
- Store data model class API design (method signatures)
- Lazy-loading cache implementation for new store methods

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Country Indices
- `docs/DATA_REFERENCE.md` §4 — Static country index files: EPI, ITUC, GSI, TIP scales, fields, years
- `docs/DATA_REFERENCE.md` §1.5 — World Bank WGI and child labor indicator IDs, API response format (for understanding curated data structure)
- `docs/DATA_REFERENCE.md` §1.6 — CPI fields, scale, update frequency
- `docs/FRAMEWORK.md` §3 T4-T6 — Scoring indicators consuming country index data (EPI→T4, CPI→T5+T6, WGI→T5, ITUC→T6, GSI→T6, TIP→T3, child labor→T6)
- `srmf/conf/risk_framework.json` → `interpretation_rules` — Thresholds, scales, and feeds_themes for all indices

### Human Rights & Labor
- `docs/DATA_REFERENCE.md` §3 — DOL ILAB data fields (country, good, child_labor, forced_labor)
- `docs/DATA_REFERENCE.md` §1.3 — UFLPA entity list source and fields
- `docs/DATA_REFERENCE.md` §7 — Modern slavery registries: UK CSV columns, AU search URL + HTML structure, CA catalogue URL + fields
- `docs/FRAMEWORK.md` §3 T3 — Labour & Human Rights indicators (UFLPA, ILAB, TIP, modern slavery)
- `docs/FRAMEWORK.md` §3 T7 — Disclosure indicators (modern slavery statement quality)
- `docs/FRAMEWORK.md` §5 — Red-flag triggers #2 (UFLPA), #4 (TIP Tier 3 + commodity), #5 (forced labor allegation)

### Beneficial Ownership
- `docs/DATA_REFERENCE.md` §1.1 — GLEIF API, parent relationship resolution, reporting exceptions
- `docs/FRAMEWORK.md` §3 T1 — Identity & Ownership indicators (BO undisclosed, missing LEI)
- `docs/FRAMEWORK.md` §5 — Red-flag trigger #8 (BO opacity)

### Existing Code
- `srmf/tools/cpi.py` — CpiLookupTool stub
- `srmf/tools/country_indices.py` — CountryIndicesTool + WorldbankEsgTool stubs
- `srmf/tools/forced_labor.py` — CheckForcedLaborTool + CheckUflpaTool stubs
- `srmf/tools/modern_slavery.py` — CheckModernSlaveryTool stub
- `srmf/tools/gleif.py` — GleifLookupTool (implemented, has parent_lei resolution)
- `srmf/tools/screening.py` — screen_entity orchestrator (Phase 3, will receive UFLPA fallback)
- `srmf/tools/models.py` — All input/output Pydantic models
- `srmf/store/base.py` — DataStore ABC with epi(), ituc(), gsi(), tip(), cpi(), ilab(), uk_modern_slavery() methods
- `srmf/store/file_store.py` — FileDataStore implementations
- `docs/plan/phase-3-research-tools.md` §Tasks 15-19 — Old plan reference for CPI, country indices, WB ESG, forced labor, modern slavery

### Curated Data Files
- `data/curated/cpi_data.json` — CPI scores keyed by ISO-3
- `data/curated/epi_scores.json` — EPI scores keyed by ISO-2
- `data/curated/wgi_scores.json` — WGI 6-indicator scores keyed by ISO-2, historical
- `data/curated/wb_cl_rates.json` — Child labor rates keyed by ISO-2
- `data/curated/ituc_ratings.json` — ITUC ratings keyed by ISO-2 (includes "5+")
- `data/curated/gsi_scores.json` — GSI prevalence, vulnerability, govt_response
- `data/curated/tip_tiers.json` — TIP tiers keyed by ISO-2
- `data/curated/ilab_goods.json` — ILAB goods by country name + good
- `data/curated/uflpa_entities.json` — UFLPA entity list with aliases

### Configuration
- `srmf/conf/risk_framework.json` → `interpretation_rules` — Enhance with indicator_ids per source
- `srmf/conf/sector_goods_mapping.json` — NEW: sector-to-ILAB-goods mapping for strict matching

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/store/file_store.py`: All curated data accessors already implemented (epi, ituc, gsi, tip, cpi, ilab, uk_modern_slavery) with lazy-loading caching
- `srmf/tools/gleif.py`: GleifLookupTool with parent_lei resolution — extend for Level 2 ownership check
- `srmf/tools/screening.py`: screen_entity orchestrator — extend with UFLPA curated fallback
- `srmf/tools/base.py`: ToolBase ABC + ToolResult envelope + make_tool factory
- `srmf/tools/models.py`: CountryIndexEntry model for index results, ModernSlaveryHit for registry results
- `srmf/tools/entity_config.py`: lru_cache config loading pattern
- `srmf/tools/brightdata_mcp.py`: BrightData MCP client (already implemented in Phase 2)
- `srmf/entity.py`: pycountry helpers for country code conversion

### Established Patterns
- Pydantic v2 with ConfigDict(extra="forbid") on all models
- Async-first: all tool methods are async def run()
- Generic envelope: ToolResult[O] wraps every tool return
- DI via constructor injection (DataStore or httpx.AsyncClient)
- Mock + integration test split (@pytest.mark.integration)
- Config loaded via lru_cache for single-load-per-process
- thefuzz for fuzzy matching (token_sort_ratio)

### Integration Points
- `srmf/conf/risk_framework.json` — Add indicator_ids to interpretation_rules entries
- `srmf/conf/sector_goods_mapping.json` — New config file for ILAB sector mapping
- `srmf/tools/screening.py` — Add UFLPA curated fallback to screen_entity
- `srmf/tools/gleif.py` — Add Level 2 ownership check mode
- `srmf/tools/models.py` — Update input models to ISO-2, add suggested_followup, enhance ModernSlaveryHit

</code_context>

<specifics>
## Specific Ideas

- "Its brightdata MCP, which has already been implemented" — AU/CA modern slavery uses existing BrightData MCP, no new infrastructure needed
- "everything is limited by country. a uk supplier should only be searched in the uk list" — country-scoped registry checks, not global
- "what happens when you give an agent 100 tools?" — tool count awareness drove UFLPA consolidation into screen_entity
- "ok but if the agent has a big prompt, it might forget. isnt a reminder/hint useful?" — led to suggested_followup standard pattern on tool outputs
- "why cant a mix be used? why does web-based be restricted to opencorporates?" — BO check should use GLEIF Level 2 + agent web search, not restricted to any single source

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 04-country-risk-human-rights*
*Context gathered: 2026-03-16*
