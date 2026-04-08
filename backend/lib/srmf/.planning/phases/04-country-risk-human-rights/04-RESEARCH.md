# Phase 4: Country Risk & Human Rights - Research

**Researched:** 2026-03-16
**Domain:** Country risk indices, forced labor screening, modern slavery registries, beneficial ownership transparency
**Confidence:** HIGH

## Summary

Phase 4 implements 5 new agent-facing tools plus 1 extension to the existing GleifLookupTool, covering 7 country risk indices (CPI, WGI, EPI, ITUC, GSI, TIP, child labor), forced labor screening (ILAB by sector, UFLPA curated fallback), modern slavery registries (UK/AU/CA), and beneficial ownership transparency via GLEIF Level 2. Most tools read from curated JSON files already loaded by the DataStore layer with lazy-loading cache. The AU/CA modern slavery checks use BrightData MCP scraping (already implemented in Phase 2). The GLEIF ownership check extends the existing gleif.py with Level 2 relationship resolution.

The data layer is largely in place: `FileDataStore` already has working accessors for `epi()`, `ituc()`, `gsi()`, `tip()`, `cpi()`, `ilab()`, and `uk_modern_slavery()` with lazy-loading caching. Two new store methods are needed: `wgi()` and `child_labor()` for the WorldbankEsgTool (currently a stub that takes `httpx.AsyncClient`, but per CONTEXT.md will be changed to read from DataStore). A `uflpa()` store method is also needed for the curated fallback. All curated data files exist on disk with known structures verified by this research.

**Primary recommendation:** Implement in three plans as specified in CONTEXT.md: (04-01) store prep + config + country index tools, (04-02) ILAB + modern slavery, (04-03) BO transparency + UFLPA fallback + cross-cutting patterns. Leverage existing store/tool patterns from Phases 2-3. The biggest implementation risk is AU/CA modern slavery scraping, which depends on BrightData MCP and HTML/markdown parsing of external sites.

<user_constraints>

## User Constraints (from CONTEXT.md)

### Locked Decisions

**Data Source Strategy:**
- All country indices (CPI, WGI, EPI, ITUC, GSI, TIP, child labor) read from curated JSON files on disk -- no runtime API calls
- WorldbankEsgTool constructor changed from httpx.AsyncClient to DataStore (reads wgi_scores.json and wb_cl_rates.json)
- CPI uses existing store.cpi() accessor with lazy-loading cache
- API queries (GLEIF Level 2, BrightData scraping) are acceptable -- live lookups, not bulk downloads

**Input Standardization:**
- All Phase 4 tools accept ISO-2 country codes (matching EntityProfile.country)
- Tools convert ISO-2 to ISO-3 internally where needed (CPI, WB data keyed by ISO-3)
- ILAB tool converts ISO-2 to full country name internally via pycountry

**Country Indices Tool Design:**
- Combined CountryIndicesTool returns all 4 indices (EPI, ITUC, GSI, TIP) in one call
- WGI returns latest average + per-indicator breakdowns
- GSI returns prevalence_per_1000 + govt_response_total (skip vulnerability sub-scores)
- CPI model fields: found, cpi_score, rank, year, country (no sources/confidence intervals)
- EPI year from top-level metadata (single-year dataset, 2024)
- TIP tier stored as string label ("Tier 1", "Tier 2 Watch List", etc.)
- ITUC "5+" stored as score=6, label="5+"
- Missing country code in any index = null for that index (not tool failure)
- WGI with partial indicators: average whichever indicators have values, include count
- Trust curated data -- no range validation in tools

**ILAB Forced Labor:**
- Strict sector-to-goods matching via config-driven mapping in sector_goods_mapping.json
- Sector field is required (not optional)
- No fallback to all-country goods when sector doesn't match
- Tool converts ISO-2 to country name internally

**UFLPA:**
- Yente is primary source (via screen_entity routing us_dhs_uflpa -> T3_UFLPA)
- Curated uflpa_entities.json is fallback only -- runs when Yente was unavailable
- CheckUflpaTool folded into screen_entity fallback logic (not agent-facing)
- Tiered matching: >=90 confirmed, 80-89 needs_review
- Match against all entity names + aliases

**Modern Slavery Registries:**
- All three registries (UK, AU, CA) implemented with real lookups
- Country-scoped: only search the registry matching the entity's country
- Non-matching country returns not_applicable
- UK: fuzzy match against CSV using thefuzz token_sort_ratio, tiered threshold (>=90 confirmed, 80-89 needs_review)
- UK: search all available years (2020-2026), return the most recent match
- UK: extract all quality booleans
- AU: BrightData MCP scrape search results page + follow to detail page
- CA: BrightData MCP scrape catalogue page
- One flexible ModernSlaveryHit model with optional quality_indicators field
- Constructor takes DataStore (for UK CSV) + BrightData MCP client (for AU/CA)
- Scrape failure for AU/CA: return found=False + error note, tool returns ok=True overall

**Beneficial Ownership (HRTS-04):**
- Extend existing GleifLookupTool with ownership check mode (no new tool)
- Query GLEIF Level 2 for both direct parent and ultimate parent
- Three-state output: ownership_status = "disclosed" | "exempt" | "unknown"
- No LEI = ownership_status: "not_applicable"
- Mix of GLEIF Level 2 (structured) + agent web search

**Cross-Cutting Patterns:**
- suggested_followup: standard optional field on tool outputs
- Indicator hints: tools include applicable indicator IDs from interpretation_rules
- Agent decides indicators: tools return raw data, Research agent maps to indicator_ids
- Error handling: missing/corrupt curated files -> ToolResult ok=False

**Store Layer Changes:**
- Add new store methods: wgi(), child_labor(), uflpa()
- Full data model classes -- not simple type aliases
- UK modern slavery: store.uk_modern_slavery() returns all years combined
- All new store methods use lazy-loading cache

**Plan Split:**
- 04-01: Store prep + config changes + country index tools
- 04-02: ILAB + modern slavery (UK/AU/CA) tools
- 04-03: BO transparency (GLEIF extension) + UFLPA curated fallback + cross-cutting

**Testing Strategy:**
- Mock + integration split for all tools
- UK modern slavery: fixture CSV for unit tests
- AU/CA modern slavery: mock BrightData MCP responses
- GLEIF Level 2: mock API responses for 3 ownership states
- All integration tests marked @pytest.mark.integration

**Agent-Facing Tool Count (5 new + 1 extension):**
1. CpiLookupTool (cpi.py)
2. CountryIndicesTool -- EPI/ITUC/GSI/TIP (country_indices.py)
3. WorldbankEsgTool -- WGI/child labor (country_indices.py)
4. CheckForcedLaborTool -- ILAB (forced_labor.py)
5. CheckModernSlaveryTool -- UK/AU/CA (modern_slavery.py)
6. GleifLookupTool extension -- BO check (gleif.py, existing)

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

### Deferred Ideas (OUT OF SCOPE)
None -- discussion stayed within phase scope

</user_constraints>

<phase_requirements>

## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| CTRY-01 | CPI score lookup from curated data | CpiLookupTool reads store.cpi() -> CpiData.latest(iso3). Data: cpi_data.json, 2494 records keyed by iso3, latest() returns most recent year. |
| CTRY-02 | WGI 6-indicator lookup from curated data | WorldbankEsgTool reads store.wgi() (NEW). Data: wgi_scores.json keyed by ISO-2 with wgi_avg and 6 indicator time series. Tool returns latest year values + average. |
| CTRY-03 | EPI score lookup from curated data | CountryIndicesTool reads store.epi() -> EpiIndex.score(iso2). Data: epi_scores.json, single-year (2024), scores keyed by ISO-2. |
| CTRY-04 | ITUC rating lookup from curated data | CountryIndicesTool reads store.ituc() -> ItucIndex.rating(iso2). Data: ituc_ratings.json, year 2025, ratings keyed by ISO-2, "5+" stored as string. |
| CTRY-05 | GSI score lookup from curated data | CountryIndicesTool reads store.gsi() -> GsiIndex. Data: gsi_scores.json, countries keyed by ISO-2, returns prevalence_per_1000 + govt_response_total. |
| CTRY-06 | TIP tier lookup from curated data | CountryIndicesTool reads store.tip() -> TipIndex.tier(iso2). Data: tip_tiers.json, year 2024, tiers as string labels keyed by ISO-2. |
| CTRY-07 | Child labor rate lookup from curated data | WorldbankEsgTool reads store.child_labor() (NEW). Data: wb_cl_rates.json keyed by ISO-2 with latest_year, rate, and all_years. |
| HRTS-01 | UFLPA entity list check from curated data | CheckUflpaTool (internal, inside screen_entity fallback). Data: uflpa_entities.json, list of entities with name+aliases+basis. Fuzzy match via thefuzz. |
| HRTS-02 | DOL ILAB forced labor goods check by country/sector | CheckForcedLaborTool reads store.ilab() -> IlabData. Data: ilab_goods.json with country+good+child_labor+forced_labor. Sector mapping via sector_goods_mapping.json (NEW config). |
| HRTS-03 | Modern slavery registry check (UK/AU/CA) | CheckModernSlaveryTool. UK: fuzzy match against CSV via store.uk_modern_slavery(). AU: BrightData scrape of modernslaveryregister.gov.au. CA: BrightData scrape of publicsafety.gc.ca catalogue. |
| HRTS-04 | Beneficial ownership transparency check via GLEIF Level 2 | GleifLookupTool extension. Queries /direct-parent and /ultimate-parent endpoints. Handles 3 states: disclosed (parent found), exempt (reporting exception), unknown (no data). |

</phase_requirements>

## Standard Stack

### Core (Already in Project)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| pydantic | v2 | Tool I/O models with ConfigDict(extra="forbid") | Project-wide standard for all data models |
| httpx | latest | Async HTTP client for GLEIF Level 2 API calls | Shared singleton via DI, already established |
| thefuzz | latest | Fuzzy string matching for UFLPA + UK modern slavery | Already used in sanctions screening (Phase 3) |
| pycountry | latest | ISO-2/ISO-3/country name conversion | Already used in entity.py, confirmed working |
| langchain-mcp-adapters | 0.2.1 | BrightData MCP client for AU/CA scraping | Already implemented in brightdata_mcp.py |
| pytest / pytest-asyncio | latest | Test framework with async support | asyncio_mode=auto configured in pytest.ini |

### Supporting (May Need)

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| csv (stdlib) | - | UK modern slavery CSV reading | Already used in file_store.py _load_uk_modern_slavery |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| thefuzz for UFLPA matching | rapidfuzz | rapidfuzz is faster but thefuzz is already established in the project |
| BrightData for AU/CA | Direct httpx scrape | BrightData handles anti-bot, but adds MCP dependency. Project decision is BrightData. |

**Installation:** No new packages needed. All dependencies already in requirements.txt.

## Architecture Patterns

### Recommended Project Structure (Phase 4 Changes)

```
srmf/
  store/
    base.py             # Add WgiIndex, ChildLaborIndex, UflpaData classes + abstract methods
    file_store.py        # Add wgi(), child_labor(), uflpa() implementations
  tools/
    cpi.py              # Implement CpiLookupTool.run()
    country_indices.py   # Implement CountryIndicesTool.run() + WorldbankEsgTool.run()
    forced_labor.py      # Implement CheckForcedLaborTool.run() + CheckUflpaTool.run()
    modern_slavery.py    # Implement CheckModernSlaveryTool.run() (UK/AU/CA)
    gleif.py            # Extend GleifLookupTool with ownership_check mode
    screening.py         # Add UFLPA curated fallback to screen_entity
    models.py           # Update input/output models (ISO-2 inputs, suggested_followup, quality_indicators)
  conf/
    risk_framework.json  # Add indicator_ids to interpretation_rules entries
    sector_goods_mapping.json  # NEW: sector-to-ILAB-goods mapping
  entity.py             # Existing ISO helpers (country_iso3, country_name_to_iso2)
```

### Pattern 1: Store-Backed Tool (Curated Data Lookup)

**What:** Tools reading curated JSON data via DataStore accessor methods with lazy-loading cache.
**When to use:** All country index tools (CPI, EPI, ITUC, GSI, TIP, WGI, child labor), ILAB, UK modern slavery, UFLPA.
**Example:**

```python
# Pattern established in existing store/tool architecture
class CpiLookupTool(ToolBase[CpiLookupInput, CpiLookupData]):
    input_model = CpiLookupInput
    source_id = "cpi"
    name = "cpi_lookup"
    description = "Look up the latest CPI score for a country."

    def __init__(self, store: DataStore) -> None:
        self._store = store

    async def run(self, inp: CpiLookupInput) -> ToolResult[CpiLookupData]:
        try:
            cpi = await self._store.cpi()
            record = cpi.latest(inp.country_iso3.upper())
            if not record:
                return self.success(CpiLookupData(found=False))
            return self.success(CpiLookupData(
                found=True,
                cpi_score=record.get("score"),
                rank=record.get("rank"),
                year=record.get("year"),
                country=record.get("country"),
            ))
        except Exception as e:
            return self.failure(str(e))
```

### Pattern 2: ISO-2 to Internal Key Conversion

**What:** Tools accept ISO-2 (matching EntityProfile.country) but convert internally to ISO-3 or country name as needed.
**When to use:** CPI (ISO-3 keyed), WGI/child labor (ISO-2 keyed in curated data), ILAB (country name keyed).
**Example:**

```python
# For CPI: ISO-2 -> ISO-3 conversion
from srmf.entity import country_iso3
iso3 = country_iso3(inp.country_iso2)  # "BD" -> "BGD"
if iso3 is None:
    return self.failure(f"Invalid country code: {inp.country_iso2}")

# For ILAB: ISO-2 -> country name conversion
import pycountry
c = pycountry.countries.get(alpha_2=inp.country.upper())
country_name = getattr(c, 'common_name', None) or c.name  # "Bolivia" not "Bolivia, Plurinational State of"
```

### Pattern 3: BrightData MCP Scraping (AU/CA Modern Slavery)

**What:** Use existing brightdata_mcp.py functions for web scraping with error handling.
**When to use:** AU and CA modern slavery registry lookups.
**Example:**

```python
from srmf.tools.brightdata_mcp import brightdata_scrape, BrightDataError

async def _check_au(self, name: str) -> ModernSlaveryHit:
    try:
        url = f"https://modernslaveryregister.gov.au/statements/?q={name}"
        content = await brightdata_scrape(url)
        # Parse content to extract matches...
        return ModernSlaveryHit(found=True, ...)
    except BrightDataError as e:
        return ModernSlaveryHit(found=False)  # Tool ok=True, partial failure
```

### Pattern 4: GLEIF Level 2 Ownership Resolution

**What:** Query GLEIF API for direct-parent and ultimate-parent relationships.
**When to use:** BO transparency check (HRTS-04).

GLEIF Level 2 API structure (verified via live API):
- **Parent exists:** `relationships.direct-parent.links` contains `relationship-record` and `lei-record` URLs
- **Reporting exception:** `relationships.direct-parent.links` contains `reporting-exception` URL
- **No data:** Neither relationship-record/lei-record nor reporting-exception present

```python
# Three states from GLEIF Level 2:
# 1. DISCLOSED: direct-parent has relationship-record/lei-record links
dp_links = relationships.get("direct-parent", {}).get("links", {})
if "relationship-record" in dp_links or "lei-record" in dp_links:
    # Fetch parent LEI record for name
    parent_resp = await fetch(client, "GET", dp_links["lei-record"])
    ownership_status = "disclosed"

# 2. EXEMPT: direct-parent has reporting-exception link
elif "reporting-exception" in dp_links:
    # Fetch exception to get reason (NATURAL_PERSONS, NON_CONSOLIDATING, etc.)
    exc_resp = await fetch(client, "GET", dp_links["reporting-exception"])
    reason = exc_resp.json()["data"]["attributes"]["reason"]
    ownership_status = "exempt"

# 3. UNKNOWN: no direct-parent data at all
else:
    ownership_status = "unknown"
```

### Pattern 5: Store Data Model Class (New Accessors)

**What:** Full wrapper classes for curated data with typed accessor methods.
**When to use:** WgiIndex, ChildLaborIndex, UflpaData (new store methods).
**Example:**

```python
# In store/base.py -- follows EpiIndex, GsiIndex, etc. pattern
class WgiIndex:
    def __init__(self, data: dict):
        self._data = data

    def country(self, iso2: str) -> dict | None:
        return self._data.get(iso2.upper())

    def wgi_avg(self, iso2: str) -> float | None:
        c = self.country(iso2)
        return c.get("wgi_avg") if c else None

    def indicators(self, iso2: str) -> dict[str, dict] | None:
        c = self.country(iso2)
        return c.get("indicators") if c else None

    def latest_values(self, iso2: str) -> dict[str, float] | None:
        c = self.country(iso2)
        if not c:
            return None
        result = {}
        for ind_name, years in c.get("indicators", {}).items():
            latest_year = c.get("latest_year")
            if latest_year and str(latest_year) in years:
                result[ind_name] = years[str(latest_year)]
        return result
```

### Anti-Patterns to Avoid

- **Never download data at runtime** -- CLAUDE.md explicitly forbids this. All country indices, ILAB, UFLPA data is on disk. Only GLEIF Level 2 and BrightData scraping are live API calls.
- **Never validate curated data ranges** -- CONTEXT.md says "Trust curated data -- no range validation in tools." Accept whatever values are in the JSON.
- **Don't create separate tools for each country index** -- CountryIndicesTool combines EPI/ITUC/GSI/TIP into one call per CONTEXT.md.
- **Don't make CheckUflpaTool agent-facing** -- It's internal to screen_entity fallback logic only.
- **Don't use operator.add on state lists** -- Known pitfall from CLAUDE.md, use overwrite semantics.
- **Don't use httpx.AsyncClient for WorldbankEsgTool** -- CONTEXT.md explicitly changes constructor from httpx.AsyncClient to DataStore.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Fuzzy string matching | Custom edit distance | `thefuzz.fuzz.token_sort_ratio` | Already established in project, handles tokenization edge cases |
| ISO country code conversion | Manual lookup tables | `pycountry.countries.get()` | Already in entity.py, 249 countries, handles edge cases |
| BrightData web scraping | Direct httpx scrape of AU/CA registries | `brightdata_scrape()` from `brightdata_mcp.py` | Handles anti-bot, captcha detection, circuit breaker, MCP normalization |
| UK CSV reading | Manual file parsing | `csv.DictReader` with `encoding="utf-8-sig"` | Already implemented in file_store.py `_load_uk_modern_slavery` |
| Lazy-loading data cache | Custom memoization | `FileDataStore._acached()` pattern | Established caching pattern across all store methods |
| Tool wrapping for LangGraph | Manual function definition | `make_tool(tool_instance)` from base.py | Handles model_dump serialization, args_schema binding |

**Key insight:** Phase 4's complexity is in the number of tools and data sources, not in novel infrastructure. Every pattern needed is already established in Phases 1-3. The implementation is mostly "fill in the stubs with the established patterns."

## Common Pitfalls

### Pitfall 1: CPI Input Model Uses ISO-3, Not ISO-2

**What goes wrong:** CpiLookupInput currently has `country_iso3: str` field, but CONTEXT.md says all Phase 4 tools accept ISO-2. The CPI data is keyed by ISO-3 internally.
**Why it happens:** CPI data (cpi_data.json) uses ISO-3 codes. The input model was created before the ISO-2 standardization decision.
**How to avoid:** Either (a) update CpiLookupInput to accept ISO-2 and convert internally, or (b) keep ISO-3 input but document that the agent must convert. CONTEXT.md says "all Phase 4 tools accept ISO-2" -- so option (a) is correct.
**Warning signs:** If agent prompt says "pass BD" but tool expects "BGD", lookups will fail silently (found=False).

### Pitfall 2: WorldbankEsgInput Uses ISO-3, Needs Update

**What goes wrong:** WorldbankEsgInput currently has `country_iso3: str` but curated WGI data (wgi_scores.json) is keyed by ISO-2. CONTEXT.md says accept ISO-2.
**Why it happens:** Original stub was designed for live World Bank API (which uses ISO-3). Decision changed to curated data (ISO-2 keyed).
**How to avoid:** Update WorldbankEsgInput to use `country_iso2: str`. No ISO-3 conversion needed since curated data uses ISO-2 keys.
**Warning signs:** Input model field name mismatch with actual data key format.

### Pitfall 3: ITUC "5+" Needs Special Handling

**What goes wrong:** ITUC ratings include "5+" as a string value, but tool output may need a numeric score for the scoring engine.
**Why it happens:** ITUC's "no guarantee of rights" category goes beyond the 1-5 scale.
**How to avoid:** Per CONTEXT.md: "ITUC '5+' stored as score=6, label='5+'". The CountryIndexEntry value field is `float | str | None`, so store the raw string. The ordinal_map in risk_framework.json already handles "5+" -> 20 points.
**Warning signs:** If value is stored as 5 instead of "5+", the ordinal scoring lookup will give wrong points (15 instead of 20).

### Pitfall 4: GSI Govt Response Total May Be Null

**What goes wrong:** For some countries (e.g., Afghanistan), `govt_response_total` is null in gsi_scores.json.
**Why it happens:** Walk Free Foundation didn't score government response for all countries.
**How to avoid:** Handle null gracefully. Return prevalence_per_1000 (which is always present) and govt_response_total as optional/nullable. Per CONTEXT.md: "missing country code = null for that index (not tool failure)."
**Warning signs:** Tool crashes on `dict["govt_response_total"]` for countries with null value.

### Pitfall 5: UK Modern Slavery CSV BOM Encoding

**What goes wrong:** UK CSV files have UTF-8 BOM (byte order mark). Reading with plain utf-8 encoding leaves BOM character in first column name.
**Why it happens:** UK Government publishes CSVs with BOM.
**How to avoid:** Already handled in file_store.py: `encoding="utf-8-sig"` strips the BOM. The ModernSlaveryUkData is loaded correctly.
**Warning signs:** First column key is "\ufeffStatementYear" instead of "StatementYear".

### Pitfall 6: UFLPA Fallback Must Not Duplicate Yente Results

**What goes wrong:** If Yente succeeds for UFLPA (us_dhs_uflpa dataset), screen_entity already has matches with indicator T3_UFLPA. If the curated fallback also runs, results are doubled.
**Why it happens:** UFLPA fallback should only run when Yente was unavailable for the UFLPA check.
**How to avoid:** Per CONTEXT.md: "curated uflpa_entities.json is fallback only -- runs when Yente was unavailable." Check if Yente succeeded before running curated fallback. The fallback is self-contained inside screen_entity.
**Warning signs:** Duplicate T3_UFLPA matches in ScreenEntityData.matches.

### Pitfall 7: AU/CA Modern Slavery URLs and Content Structure

**What goes wrong:** AU/CA registry pages change structure or return different content than expected.
**Why it happens:** Government websites update their HTML/layout periodically.
**How to avoid:** Design parsers to be resilient -- look for key patterns rather than exact selectors. Return found=False + error note on parse failure (tool ok=True overall). Mark as failed_source for confidence.
**Warning signs:** All AU/CA lookups returning found=False despite known entities being in the registries.

### Pitfall 8: GLEIF Level 2 -- Absence of Data Does Not Mean Opacity

**What goes wrong:** Scoring assigns T1_NO_BO penalty to every entity without Level 2 data, including legitimately independent companies.
**Why it happens:** Many entities are independent (no parent company). Absence of Level 2 data is normal for these.
**How to avoid:** Per CONTEXT.md: "many entities legitimately have no parent (independent companies) -- absence of Level 2 data does NOT automatically imply opacity." The ownership_status "unknown" should NOT trigger red flag #8 by itself. Agent web search is the fallback for "unknown" entities.
**Warning signs:** High false positive rate on T1_NO_BO indicator.

## Code Examples

### Country Index Lookup (Store-Backed)

```python
# CountryIndicesTool.run() -- reads 4 indices in one call
async def run(self, inp: CountryIndicesInput) -> ToolResult[CountryIndicesData]:
    try:
        iso2 = inp.country_iso2.upper()
        epi_idx = await self._store.epi()
        ituc_idx = await self._store.ituc()
        gsi_idx = await self._store.gsi()
        tip_idx = await self._store.tip()

        epi_score = epi_idx.score(iso2)
        epi_entry = CountryIndexEntry(value=epi_score, year=epi_idx.year) if epi_score is not None else None

        ituc_rating = ituc_idx.rating(iso2)
        ituc_entry = CountryIndexEntry(value=ituc_rating, year=ituc_idx.year) if ituc_rating is not None else None

        gsi_country = gsi_idx.country(iso2)
        gsi_entry = None
        if gsi_country:
            gsi_entry = CountryIndexEntry(
                value=gsi_country.get("prevalence_per_1000"),
                year=gsi_idx.year,
            )

        tip_tier = tip_idx.tier(iso2)
        tip_entry = CountryIndexEntry(value=tip_tier, year=tip_idx.year) if tip_tier is not None else None

        return self.success(CountryIndicesData(
            epi=epi_entry, ituc=ituc_entry, gsi=gsi_entry, tip=tip_entry,
        ))
    except Exception as e:
        return self.failure(str(e))
```

### GLEIF Level 2 Ownership Check (Three States)

```python
# Verified against live GLEIF API -- relationship structure:
# Entity WITH parent: relationships.direct-parent.links has "relationship-record" + "lei-record"
# Entity WITH reporting exception: relationships.direct-parent.links has "reporting-exception"
# Entity with NEITHER: relationships.direct-parent.links is empty or missing

# JPMorgan Chase Bank (7H6GLXDRUGQFU57RNE97) -- has parent (8I5DZWZKVSZI1NUHU748 = JPMORGAN CHASE & CO.)
# Apple Inc (HWUPKR0MPOU8FGXBT394) -- has reporting exception (reason: NATURAL_PERSONS)

# Reporting exception reasons from GLEIF:
# NATURAL_PERSONS -- parent is natural person(s), cannot have LEI
# NON_CONSOLIDATING -- entity prepares financial statements but is not consolidated
# NON_PUBLIC -- parent information is not publicly available (legal restriction)
# NO_KNOWN_PERSON -- no known natural person controls the entity
```

### ILAB Sector-to-Goods Matching

```python
# sector_goods_mapping.json structure (NEW config file):
# Maps sector labels to ILAB goods that are relevant to that sector
{
    "textiles": ["Cotton", "Garments", "Textiles", "Thread/Yarn"],
    "agriculture": ["Cattle", "Coffee", "Cocoa", "Fish", "Rice", "Sugar", "Tobacco"],
    "electronics": ["Electronics", "Gold", "Tin", "Tungsten", "Tantalum"],
    "mining": ["Coal", "Cobalt", "Diamonds", "Gold", "Iron", "Tin"],
    # ...
}

# Tool flow:
# 1. Convert ISO-2 -> country name via pycountry
# 2. Look up country in ILAB data (IlabData.search(country_name))
# 3. Load sector_goods_mapping.json
# 4. Filter ILAB goods to only those matching the sector
# 5. Return matched_goods list (may be empty if sector doesn't match)
```

### UK Modern Slavery Fuzzy Match

```python
# UK CSV columns of interest:
# OrganisationName, StatementYear, StatementURL, PDFURL,
# StatementIncludesPolicies, StatementIncludesRisksAssessment,
# StatementIncludesDueDiligence, StatementIncludesTraining,
# ILOIndicatorsInStatement

from thefuzz import fuzz

quality_cols = [
    "StatementIncludesPolicies",
    "StatementIncludesRisksAssessment",
    "StatementIncludesDueDiligence",
    "StatementIncludesTraining",
    "ILOIndicatorsInStatement",
]

# Search all years, keep best (most recent) match
best_match = None
for record in uk_data.all_records:
    score = fuzz.token_sort_ratio(name, record.get("OrganisationName", ""))
    if score >= 80:  # threshold for needs_review
        year = int(record.get("StatementYear", 0))
        if best_match is None or year > best_match["year"]:
            best_match = {
                "score": score,
                "year": year,
                "name": record["OrganisationName"],
                "url": record.get("StatementURL") or record.get("PDFURL"),
                "quality": {col: record.get(col, "") == "Yes" for col in quality_cols},
            }
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| WorldbankEsgTool uses live API | Reads curated wgi_scores.json and wb_cl_rates.json | Phase 4 CONTEXT.md decision | No httpx dependency for WB, faster, offline-capable |
| CpiLookupInput takes ISO-3 | All Phase 4 tools accept ISO-2 | Phase 4 CONTEXT.md decision | Input model update needed, internal conversion |
| CheckUflpaTool is agent-facing | Internal to screen_entity fallback | Phase 4 CONTEXT.md decision | Reduces agent tool count |
| AU/CA modern slavery returns stub | Real BrightData MCP scraping | Phase 4 CONTEXT.md decision | Full registry coverage |
| GleifLookupTool returns parent_lei only | Adds ownership_status (disclosed/exempt/unknown) | Phase 4 CONTEXT.md decision | Enables T1_NO_BO scoring |

**Deprecated/outdated:**
- WorldbankEsgTool with httpx.AsyncClient constructor: replaced by DataStore constructor per CONTEXT.md
- CpiLookupInput.country_iso3 field: needs update to country_iso2 for ISO-2 standardization (or keep ISO-3 if planner decides otherwise based on CPI data being ISO-3 keyed -- but CONTEXT.md says "all Phase 4 tools accept ISO-2")

## Open Questions

1. **CPI Input Model: ISO-2 vs ISO-3**
   - What we know: CPI data is keyed by ISO-3 (AFG, BGD, etc.). CONTEXT.md says "all Phase 4 tools accept ISO-2." CpiLookupInput currently has `country_iso3`.
   - What's unclear: Should CpiLookupInput be updated to `country_iso2` with internal conversion, or kept as-is since it's a special case?
   - Recommendation: Update to `country_iso2` for consistency. Convert internally using `country_iso3()` from entity.py. This matches the "all tools accept ISO-2" decision.

2. **ModernSlaveryHit Model Enhancement**
   - What we know: Current model has `found, matched_name, match_score, statement_url, year`. CONTEXT.md says add `quality_indicators: dict[str, bool]` field.
   - What's unclear: Exact field name and whether to add `match_status` (confirmed/needs_review) like screening matches.
   - Recommendation: Add `quality_indicators: dict[str, bool] | None = None` and `match_status: str | None = None` to ModernSlaveryHit. Add `registry: str | None = None` for source identification.

3. **GleifLookupTool Extension Approach**
   - What we know: Need to add ownership check mode to existing tool. Current tool does LEI lookup + parent_lei resolution.
   - What's unclear: Whether to add a new method, a mode parameter, or extend the existing output model.
   - Recommendation: Add new fields to GleifLookupData: `ownership_status`, `parent_name`, `ultimate_parent_lei`, `ultimate_parent_name`, `reporting_exception_reason`. The existing `run()` method already resolves direct parent -- extend to also check ultimate parent and reporting exceptions.

4. **sector_goods_mapping.json Content**
   - What we know: Need config-driven mapping from sectors to ILAB goods categories.
   - What's unclear: Exact sector labels and goods mappings.
   - Recommendation: Create mapping based on ILAB goods list in data/curated/ilab_goods.json. Use common sector labels from source_catalog.json and EntityProfile.sector values. This is a new config file.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + pytest-asyncio (asyncio_mode=auto) |
| Config file | pytest.ini |
| Quick run command | `.venv/bin/python -m pytest tests/ -x --tb=short -q` |
| Full suite command | `.venv/bin/python -m pytest tests/ --tb=short` |

### Phase Requirements -> Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| CTRY-01 | CPI lookup returns score for valid ISO-2, found=False for invalid | unit | `.venv/bin/python -m pytest tests/test_cpi.py -x` | No -- Wave 0 |
| CTRY-02 | WGI lookup returns 6 indicators + average for valid ISO-2 | unit | `.venv/bin/python -m pytest tests/test_worldbank.py -x` | No -- Wave 0 |
| CTRY-03 | EPI score returned via CountryIndicesTool for valid ISO-2 | unit | `.venv/bin/python -m pytest tests/test_country_risk.py -x` | No -- Wave 0 |
| CTRY-04 | ITUC rating returned, including "5+" handling | unit | `.venv/bin/python -m pytest tests/test_country_risk.py -x` | No -- Wave 0 |
| CTRY-05 | GSI prevalence_per_1000 + govt_response_total returned | unit | `.venv/bin/python -m pytest tests/test_country_risk.py -x` | No -- Wave 0 |
| CTRY-06 | TIP tier returned as string label | unit | `.venv/bin/python -m pytest tests/test_country_risk.py -x` | No -- Wave 0 |
| CTRY-07 | Child labor rate returned for valid ISO-2, None for missing | unit | `.venv/bin/python -m pytest tests/test_worldbank.py -x` | No -- Wave 0 |
| HRTS-01 | UFLPA curated fallback matches entity names with fuzzy scoring | unit | `.venv/bin/python -m pytest tests/test_uflpa.py -x` | No -- Wave 0 |
| HRTS-02 | ILAB goods check returns matches by country + sector | unit | `.venv/bin/python -m pytest tests/test_forced_labor.py -x` | No -- Wave 0 |
| HRTS-03 | Modern slavery check returns UK match + AU/CA results | unit | `.venv/bin/python -m pytest tests/test_modern_slavery.py -x` | No -- Wave 0 |
| HRTS-04 | GLEIF ownership check returns disclosed/exempt/unknown | unit | `.venv/bin/python -m pytest tests/test_gleif.py -x` | Exists (extend) |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -x --tb=short -q`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ --tb=short`
- **Phase gate:** Full suite green before /gsd:verify-work

### Wave 0 Gaps
- [ ] `tests/test_cpi.py` -- covers CTRY-01 (CPI lookup)
- [ ] `tests/test_country_risk.py` -- covers CTRY-03, CTRY-04, CTRY-05, CTRY-06 (CountryIndicesTool)
- [ ] `tests/test_worldbank.py` -- covers CTRY-02, CTRY-07 (WorldbankEsgTool with DataStore)
- [ ] `tests/test_forced_labor.py` -- covers HRTS-02 (ILAB sector matching)
- [ ] `tests/test_uflpa.py` -- covers HRTS-01 (UFLPA curated fallback)
- [ ] `tests/test_modern_slavery.py` -- covers HRTS-03 (UK/AU/CA)
- [ ] `tests/test_gleif.py` (extend existing) -- covers HRTS-04 (BO ownership check)

*(Test files will be created as part of each plan's implementation tasks)*

## Data Structures Reference

### Curated Data Formats (Verified)

**wgi_scores.json** (ISO-2 keyed):
```json
{
  "BD": {
    "latest_year": 2023,
    "wgi_avg": -0.812,
    "indicators": {
      "control_of_corruption": {"2023": -1.154, "2022": -1.183, ...},
      "government_effectiveness": {"2023": -0.987, ...},
      "political_stability": {"2023": -1.267, ...},
      "regulatory_quality": {"2023": -0.945, ...},
      "rule_of_law": {"2023": -0.649, ...},
      "voice_and_accountability": {"2023": -0.852, ...}
    }
  }
}
```

**wb_cl_rates.json** (ISO-2 keyed):
```json
{
  "BD": {
    "latest_year": 2013,
    "rate": 4.3,
    "all_years": {"2006": 12.8, "2013": 4.3}
  }
}
```

**uflpa_entities.json** (list):
```json
[
  {
    "name": "Hoshine Silicon Industry Co., Ltd.",
    "aliases": ["Hoshine Silicon Industry Co Ltd", "Hesheng Silicon Industry"],
    "added": "2022-06-21",
    "basis": "UFLPA Strategy"
  }
]
```

**ilab_goods.json** (goods list with country names):
```json
{
  "source": "DOL ILAB",
  "goods": [
    {"country": "Bangladesh", "good": "Bricks", "child_labor": true, "forced_labor": true},
    {"country": "Bangladesh", "good": "Garments", "child_labor": true, "forced_labor": false}
  ]
}
```

**gsi_scores.json** (ISO-2 keyed):
```json
{
  "countries": {
    "BD": {
      "country_name": "Bangladesh",
      "prevalence_per_1000": 6.62,
      "govt_response_total": 42.5,
      "vulnerability_total": 67.8,
      ...
    }
  }
}
```

### GLEIF Level 2 API Response Formats (Verified via Live API)

**Direct parent relationship record** (`/direct-parent-relationship`):
```json
{
  "data": {
    "attributes": {
      "relationship": {
        "startNode": {"id": "CHILD_LEI", "type": "LEI"},
        "endNode": {"id": "PARENT_LEI", "type": "LEI"},
        "type": "IS_DIRECTLY_CONSOLIDATED_BY",
        "status": "ACTIVE"
      }
    }
  }
}
```

**Reporting exception** (`/direct-parent-reporting-exception`):
```json
{
  "data": {
    "attributes": {
      "lei": "ENTITY_LEI",
      "category": "DIRECT_ACCOUNTING_CONSOLIDATION_PARENT",
      "reason": "NATURAL_PERSONS"
    }
  }
}
```
Returns 404 if no reporting exception exists.

**Parent LEI record** (`/direct-parent`):
Returns standard LEI record with `attributes.lei` and `attributes.entity.legalName.name`.

### UK Modern Slavery CSV Structure (Verified)

75 columns. Key columns for tool use:
- `OrganisationName` -- fuzzy match target
- `StatementYear` -- for "most recent match" logic
- `StatementURL` / `PDFURL` -- links to statement
- `StatementIncludesPolicies` -- "Yes"/"No"/empty
- `StatementIncludesRisksAssessment` -- "Yes"/"No"/empty
- `StatementIncludesDueDiligence` -- "Yes"/"No"/empty
- `StatementIncludesTraining` -- "Yes"/"No"/empty
- `ILOIndicatorsInStatement` -- "Yes"/"No"/empty
- `CompanyNumber` -- potential cross-reference
- `SectorType` -- "Private"/"Public"
- `Turnover` -- revenue band string

7 CSV files on disk (2020-2026), all loaded combined by `store.uk_modern_slavery()`.

## Sources

### Primary (HIGH confidence)
- Curated data files: verified structure via direct Python inspection of all 9 JSON files
- GLEIF API v1: live API queries confirmed Level 2 relationship endpoints, reporting exception format, and parent resolution
- UK Modern Slavery CSV: verified 75-column structure and key fields from fixture file
- Existing codebase: all tool stubs, store classes, models, base patterns verified by reading source

### Secondary (MEDIUM confidence)
- [GLEIF Level 2 Data Overview](https://www.gleif.org/en/lei-data/access-and-use-lei-data/level-2-data-who-owns-whom) - Relationship types and ownership data model
- [GLEIF Reporting Exceptions](https://www.gleif.org/en/lei-data/access-and-use-lei-data/level-2-data-reporting-exceptions-2-1-format) - Exception reasons and format
- [GLEIF API Documentation](https://www.gleif.org/en/lei-data/gleif-api) - API overview and capabilities

### Tertiary (LOW confidence)
- AU Modern Slavery Register HTML structure: inferred from DATA_REFERENCE.md description (Django-rendered, 20 results/page). Actual structure needs BrightData scrape to verify.
- CA S-211 Catalogue structure: inferred from DATA_REFERENCE.md description (library catalogue search UI). Actual structure needs BrightData scrape to verify.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - all libraries already in project, verified available
- Architecture: HIGH - all patterns established in Phases 1-3, tool stubs exist
- Curated data structures: HIGH - verified via direct Python inspection
- GLEIF Level 2 API: HIGH - verified via live API queries
- UK modern slavery: HIGH - fixture CSV verified, store accessor exists
- AU/CA modern slavery scraping: MEDIUM - URL patterns known but HTML parsing approach TBD (Claude's discretion)
- Pitfalls: HIGH - based on direct code reading and data inspection

**Research date:** 2026-03-16
**Valid until:** 2026-04-15 (30 days - stable domain, curated data unlikely to change)
