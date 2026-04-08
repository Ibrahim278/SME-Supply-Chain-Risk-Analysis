# Phase 2: Entity Resolution - Context

**Gathered:** 2026-03-15
**Status:** Ready for planning

<domain>
## Phase Boundary

Given a supplier name and country, resolve entity identity through GLEIF, Yente, OpenCorporates, and web fallback, producing a verified EntityProfile. Covers ENTY-01 through ENTY-04. GLEIF and OpenCorporates serve entity **identification** (who is this company?). Yente serves entity **matching against risk datasets** (does this entity appear in OpenSanctions?). These are distinct operations that both feed into EntityProfile.

</domain>

<decisions>
## Implementation Decisions

### Resolution Chain Logic
- Always query all sources regardless of early matches — more data = richer EntityProfile and better confidence grade
- GLEIF + OpenCorporates + country registries run in parallel (asyncio.gather); Yente runs independently (separate concern, always executes)
- GLEIF-first priority for merging: GLEIF is the golden source for legal name, LEI, jurisdiction. OpenCorporates/registries fill registry_id, officers, status. Yente confirms entity presence in OpenSanctions but doesn't override GLEIF identity fields
- Failed sources tracked in store, lower confidence, pipeline never aborts (carried forward from Phase 1)

### Match Confidence & Disambiguation
- Match thresholds pulled from `entity_resolution.json` config — NOT hardcoded. Default: 90+ confirmed, 70-89 needs_review, below 70 discarded
- Disambiguation is config-toggleable (boolean in `entity_resolution.json`): mode A = top match wins (prefer country-matching candidate on tie), mode B = flag as needs_review if top two candidates are within configurable score margin
- Same config-driven disambiguation approach applies across all sources (GLEIF uses record status ISSUED > LAPSED > RETIRED as tiebreaker since it doesn't return scores)
- needs_review matches included in EntityProfile with flag — pipeline continues, confidence grading downgrades accordingly, report surfaces the ambiguity

### OpenCorporates Access
- Already defined in DATA_REFERENCE.md: three-step BrightData strategy (no API key needed)
  1. Scrape OC search page via BrightData to get company names, numbers, jurisdictions
  2. Web search per match via BrightData to find detail pages and additional sources (OC detail pages are login-gated)
  3. Web scrape the most relevant search results to extract richer data (officers, status, filings)
- Country-specific registries from source_catalog.json are also valid identity sources — not limited to OpenCorporates

### Web Fallback
- Triggers when key EntityProfile fields remain empty after GLEIF + registry lookups — configurable field list in `entity_resolution.json` (e.g., `["directors", "parent_name"]`)
- Priority order: country-specific registries from source_catalog.json playbooks first (higher trust tier), then generic BrightData web search
- Raw scraped text, LLM extracts entity fields (no per-registry structured parsers — avoids brittle maintenance)
- Configurable scrape cap per entity in `entity_resolution.json` (default ~3-5 pages)
- Web-sourced identity data auto-tagged with source_type `web_scrape` and trust tier from source_catalog.json domain_trust mapping — confidence grading naturally downgrades
- LLM-generated search queries (Research agent crafts targeted queries based on missing fields in Phase 7)

### Orchestration Mode
- Both approaches built, toggleable in `entity_resolution.json`:
  - Mode A: Single `resolve_entity()` orchestrator function — runs GLEIF+OC in parallel, checks gaps, triggers web fallback, runs Yente, returns populated EntityProfile. Agent calls one tool.
  - Mode B: Agent sequences individual tools (gleif_lookup, opencorporates_lookup, web search, yente_match) and merges results itself.
- Keep whichever works best after testing

### New Config File: entity_resolution.json
- Match thresholds (confirmed, needs_review, discard)
- Disambiguation mode toggle + score margin
- Web fallback trigger field list
- Scrape cap per entity
- Orchestration mode toggle
- Located in `srmf/conf/entity_resolution.json`

### Claude's Discretion
- resolution_depth hierarchy and labeling (lei > registry > web > name_only or similar)
- Max candidates returned per source
- Caching strategy (if any) for v1
- Exact entity_resolution.json schema and field naming
- Config scope (whether to include source list/order or just thresholds)

</decisions>

<specifics>
## Specific Ideas

- "OpenCorporates is one registry among many — don't tunnel vision into OC only. Country-level registries from source_catalog.json are equally valid."
- "GLEIF/OpenCorporates = entity identification. Yente = entity matching against risk datasets. Completely different purposes."
- "Both orchestrator and agent-sequenced modes — build both, toggle, keep whichever works best."
- "Thresholds and disambiguation in config, not hardcoded — consistent with project's zero-hardcoded-logic principle."

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/tools/gleif.py`: GleifLookupTool stub — accepts GleifLookupInput (name, country ISO-2), returns GleifLookupData (found, lei, legal_name, address, status, parent_lei, parent_name)
- `srmf/tools/yente.py`: YenteMatchTool — accepts YenteMatchInput (name, schema_, country REQUIRED), returns YenteMatchData (matches list with entity_id/name/score/score_basis/datasets/topics)
- `srmf/tools/opencorporates.py`: OpenCorporatesLookupTool — accepts OpenCorporatesLookupInput (supplier_name, country_code ISO-2 lowercase), returns OpenCorporatesLookupData (query, country_code, matches list with name/company_number/jurisdiction)
- `srmf/models.py`: EntityProfile model with all target fields (legal_name, lei, registry_id, resolution_depth, parent_lei, directors, beneficial_owners, sanctions_hits, pep_hits, shell_risk, screening: ScreeningResult | None)
- `srmf/http.py`: HTTP client singleton + fetch() with retry on 429/502/503/504 — ready to use
- `srmf/tools/base.py`: ToolBase ABC + ToolResult envelope + make_tool factory — established pattern
- `srmf/tools/deps.py`: ToolDeps (store + http_client) for DI
- `srmf/config.py`: GLEIF_API_URL, YENTE_BASE_URL, YENTE_MATCH_URL already defined

### Established Patterns
- Pydantic v2 with ConfigDict(extra="forbid") on all models
- Async-first: all tool methods are async def run()
- Generic envelope: ToolResult[O] wraps every tool return
- DI via ToolDeps frozen dataclass
- Tool stubs accept httpx.AsyncClient in __init__ (GLEIF, Yente) or use ToolDeps

### Integration Points
- `srmf/conf/entity_resolution.json` — NEW config file to create
- `srmf/conf/source_catalog.json` — country playbooks with registry URLs for web fallback
- `docs/DATA_REFERENCE.md` §1.1-1.2 — exact GLEIF and Yente API contracts
- `srmf/tools/findings.py` — SaveFindingTool / SaveEntityProfileTool for persisting results to store
- BrightData tools (Phase 5) — web search/scrape used by OpenCorporates and web fallback. Phase 2 may need to implement or stub these dependencies.

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 02-entity-resolution*
*Context gathered: 2026-03-15*
