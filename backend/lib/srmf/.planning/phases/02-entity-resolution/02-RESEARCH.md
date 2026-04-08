# Phase 2: Entity Resolution - Research

**Researched:** 2026-03-15
**Domain:** Entity identification and matching via GLEIF, Yente, OpenCorporates, and web fallback
**Confidence:** HIGH

## Summary

Phase 2 implements four tool stubs (GLEIF, Yente, OpenCorporates) and a composite resolution orchestrator. The tool class hierarchy, input/output models, HTTP client, and test infrastructure are all established from Phase 1 -- this phase fills in the `run()` methods and adds a new `entity_resolution.json` config file plus a `resolve_entity()` orchestrator function.

The three external APIs have been verified live: GLEIF returns JSON:API responses with LEI records, Yente returns scored match results via POST to `/match/default`, and OpenCorporates search pages are scrapeable via BrightData. Parent LEI resolution requires a follow-up GLEIF API call to the `direct-parent-relationship` endpoint where the parent LEI is at `data.attributes.relationship.endNode.id`. The existing test fixtures (`gleif_response.json`, `yente_response.json`, `companies_house_response.json`) provide realistic response payloads for mocked tests.

**Primary recommendation:** Implement tools in dependency order (GLEIF first, then Yente, then OpenCorporates/web fallback), with the composite resolver last. Use `respx` for all HTTP mocking in tests. Create `entity_resolution.json` config early as tools will reference thresholds from it.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- Always query all sources regardless of early matches -- more data = richer EntityProfile and better confidence grade
- GLEIF + OpenCorporates + country registries run in parallel (asyncio.gather); Yente runs independently (separate concern, always executes)
- GLEIF-first priority for merging: GLEIF is the golden source for legal name, LEI, jurisdiction. OpenCorporates/registries fill registry_id, officers, status. Yente confirms entity presence in OpenSanctions but doesn't override GLEIF identity fields
- Failed sources tracked in store, lower confidence, pipeline never aborts
- Match thresholds pulled from `entity_resolution.json` config -- NOT hardcoded. Default: 90+ confirmed, 70-89 needs_review, below 70 discarded
- Disambiguation is config-toggleable (boolean in `entity_resolution.json`): mode A = top match wins (prefer country-matching candidate on tie), mode B = flag as needs_review if top two candidates are within configurable score margin
- Same config-driven disambiguation approach applies across all sources (GLEIF uses record status ISSUED > LAPSED > RETIRED as tiebreaker since it doesn't return scores)
- needs_review matches included in EntityProfile with flag -- pipeline continues, confidence grading downgrades accordingly, report surfaces the ambiguity
- OpenCorporates: three-step BrightData strategy (no API key needed): 1) Scrape OC search page via BrightData, 2) Web search per match via BrightData, 3) Web scrape most relevant results
- Country-specific registries from source_catalog.json are also valid identity sources -- not limited to OpenCorporates
- Web fallback triggers when key EntityProfile fields remain empty after GLEIF + registry lookups -- configurable field list in `entity_resolution.json`
- Priority order for web fallback: country-specific registries from source_catalog.json first (higher trust tier), then generic BrightData web search
- Raw scraped text, LLM extracts entity fields (no per-registry structured parsers)
- Configurable scrape cap per entity in `entity_resolution.json` (default ~3-5 pages)
- Web-sourced identity data auto-tagged with source_type `web_scrape` and trust tier from source_catalog.json domain_trust mapping
- Both orchestration modes built and toggleable in `entity_resolution.json`: Mode A (single resolve_entity() orchestrator) and Mode B (agent sequences individual tools)
- New config file: `srmf/conf/entity_resolution.json` with thresholds, disambiguation mode, web fallback trigger fields, scrape cap, orchestration mode

### Claude's Discretion
- resolution_depth hierarchy and labeling (lei > registry > web > name_only or similar)
- Max candidates returned per source
- Caching strategy (if any) for v1
- Exact entity_resolution.json schema and field naming
- Config scope (whether to include source list/order or just thresholds)

### Deferred Ideas (OUT OF SCOPE)
None -- discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| ENTY-01 | GLEIF LEI lookup returns legal entity data and registration status | GLEIF API verified live; JSON:API response structure documented; parent LEI via follow-up relationship endpoint; existing stub, input/output models, and test fixture ready |
| ENTY-02 | Yente fuzzy entity matching returns scored candidates from OpenSanctions | Yente POST API verified live; response path `responses.q1.results[]` with score, datasets, topics fields; existing stub and fixture ready |
| ENTY-03 | OpenCorporates lookup returns company registry data | Three-step BrightData scrape strategy documented in DATA_REFERENCE.md; OC detail pages are login-gated so only search page scraping is viable; stub ready |
| ENTY-04 | Composite entity resolution chains GLEIF -> Yente -> OpenCorporates -> web fallback | All source tools feed into EntityProfile model (already defined); orchestrator needs entity_resolution.json config for thresholds and mode toggle |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| httpx | 0.28.1 | Async HTTP client for GLEIF and Yente API calls | Already integrated via `srmf/http.py` singleton with retry logic |
| pydantic | 2.x | Input/output model validation | Established pattern: ConfigDict(extra="forbid") on all models |
| thefuzz | 0.22.1 | Fuzzy string matching for entity name comparison | Already in requirements.txt; useful for OpenCorporates result matching |
| pycountry | 24.x | Country code resolution (ISO-2/ISO-3) | Already used in `srmf/entity.py` |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| respx | 0.22.0 | HTTP request mocking for async tests | All tool tests that call external APIs |
| pytest-asyncio | 0.23+ | Async test support | All tool tests (async def run() methods) |
| asyncio | stdlib | Parallel execution of GLEIF + OC lookups | resolve_entity() orchestrator using asyncio.gather |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| thefuzz for name matching | rapidfuzz | rapidfuzz is faster but thefuzz already in requirements; no perf concern at entity-level volume |
| Manual HTTP calls | aiohttp | httpx already integrated project-wide; no reason to switch |

**Installation:**
No new packages needed. All dependencies already in `requirements.txt`.

## Architecture Patterns

### Recommended Project Structure
```
srmf/
  conf/
    entity_resolution.json     # NEW - thresholds, disambiguation, fallback config
  tools/
    gleif.py                   # Fill in run() method
    yente.py                   # Fill in run() method
    opencorporates.py          # Fill in run() method, add BrightData dep
    entity_resolver.py         # NEW - resolve_entity() orchestrator
  entity.py                    # Existing country helpers (extend if needed)
  models.py                    # EntityProfile already defined
tests/
  test_gleif.py                # NEW
  test_yente.py                # NEW
  test_opencorporates.py       # NEW
  test_entity_resolver.py      # NEW
  fixtures/
    gleif_response.json        # EXISTS
    gleif_parent_response.json # NEW - parent relationship fixture
    yente_response.json        # EXISTS
```

### Pattern 1: Tool Implementation (fill stub)
**What:** Each tool class extends ToolBase with concrete `run()` method
**When to use:** For every tool in this phase
**Example:**
```python
# Source: existing srmf/tools/gleif.py stub + verified GLEIF API
class GleifLookupTool(ToolBase[GleifLookupInput, GleifLookupData]):
    input_model = GleifLookupInput
    source_id = "gleif"
    name = "gleif_lookup"
    description = "Look up a legal entity in the GLEIF LEI registry by name and country."

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def run(self, inp: GleifLookupInput) -> ToolResult[GleifLookupData]:
        from srmf.http import fetch
        params = {
            "filter[entity.legalName]": inp.name,
            "filter[entity.legalAddress.country]": inp.country.upper(),
            "page[size]": "5",
        }
        resp = await fetch(self._client, "GET", GLEIF_API_URL, params=params)
        if resp.status_code != 200:
            return self.failure(f"GLEIF API returned {resp.status_code}")
        data = resp.json().get("data", [])
        if not data:
            return self.success(GleifLookupData(found=False))
        # Parse best match...
        record = data[0]  # disambiguation logic selects best
        attrs = record["attributes"]
        entity = attrs["entity"]
        return self.success(GleifLookupData(
            found=True,
            lei=attrs["lei"],
            legal_name=entity["legalName"]["name"],
            address=GleifAddress(
                country=entity["legalAddress"]["country"],
                city=entity["legalAddress"].get("city", ""),
            ),
            status=attrs["registration"]["status"],
            # parent_lei resolved via follow-up call
        ))
```

### Pattern 2: Composite Orchestrator (resolve_entity)
**What:** Single async function that runs all sources, merges results into EntityProfile
**When to use:** Mode A orchestration (configurable)
**Example:**
```python
# Source: CONTEXT.md decisions
async def resolve_entity(
    name: str,
    country: str,
    http_client: httpx.AsyncClient,
    config: EntityResolutionConfig,
) -> EntityProfile:
    # Run identity sources in parallel
    gleif_task = gleif_lookup(name, country, http_client)
    oc_task = opencorporates_lookup(name, country)
    yente_task = yente_match(name, country, http_client)

    # GLEIF + OC parallel, Yente independent (also parallel, separate concern)
    gleif_result, oc_result, yente_result = await asyncio.gather(
        gleif_task, oc_task, yente_task,
        return_exceptions=True,
    )

    # Merge with GLEIF-first priority
    profile = EntityProfile()
    # ... merge logic, check for gaps, trigger web fallback if needed
    return profile
```

### Pattern 3: Config-Driven Thresholds
**What:** All match thresholds and behavior modes read from entity_resolution.json
**When to use:** Disambiguation, match classification, web fallback triggers
**Example:**
```python
# Recommended entity_resolution.json schema
{
    "thresholds": {
        "confirmed": 90,
        "needs_review": 70,
        "discard_below": 70
    },
    "disambiguation": {
        "enabled": true,
        "mode": "top_match_wins",
        "score_margin": 5
    },
    "gleif_status_priority": ["ISSUED", "LAPSED", "RETIRED"],
    "web_fallback": {
        "trigger_fields": ["directors", "parent_name"],
        "scrape_cap": 3
    },
    "orchestration_mode": "orchestrator",
    "max_candidates_per_source": 5,
    "resolution_depth_labels": {
        "lei": "LEI verified via GLEIF",
        "registry": "Registry match via OpenCorporates or country registry",
        "web": "Web-sourced identity data",
        "name_only": "Name match only, no authoritative verification"
    }
}
```

### Pattern 4: Test Mocking with respx
**What:** Use respx context manager to mock external HTTP calls
**When to use:** All tool tests
**Example:**
```python
# Source: verified with respx 0.22.0 + httpx 0.28.1
import respx
from httpx import Response

@pytest.mark.asyncio
async def test_gleif_lookup_found():
    fixture = load_fixture("gleif_response")
    with respx.mock:
        respx.get("https://api.gleif.org/api/v1/lei-records").respond(
            200, json=fixture
        )
        async with httpx.AsyncClient() as client:
            tool = GleifLookupTool(client=client)
            result = await tool.run(GleifLookupInput(name="BMW", country="GB"))
            assert result.ok
            assert result.data.found
            assert result.data.lei == "2138005CD4S1SP96MD71"
```

### Anti-Patterns to Avoid
- **Hardcoded thresholds:** All match thresholds MUST come from entity_resolution.json, never inline constants
- **Sequential HTTP calls:** GLEIF, OC, and Yente should run in parallel via asyncio.gather; sequential execution wastes time
- **Parsing OC detail pages directly:** Detail pages at `/companies/{jurisdiction}/{number}` are login-gated; always use search page + BrightData web search fallback
- **Aborting on source failure:** Per user decision, pipeline NEVER aborts on failed sources; track failure in metadata, continue with available data
- **operator.add on state lists:** Forbidden per CLAUDE.md -- use overwrite semantics only
- **Downloading data at runtime:** Forbidden per CLAUDE.md -- never download sanctions XMLs or other data files during pipeline execution

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Fuzzy entity name matching | Custom string similarity | `thefuzz.fuzz.token_sort_ratio` | Handles word order, abbreviations, accented characters |
| Country code conversion | Manual lookup table | `pycountry.countries.get(alpha_2=)` | Already integrated in `srmf/entity.py`, handles edge cases |
| HTTP retry logic | Custom retry loop | `srmf/http.py` `fetch()` with tenacity | Already handles 429/502/503/504 with exponential backoff |
| HTTP mocking in tests | Custom mock classes | `respx` (already in requirements.txt) | Verified working with httpx 0.28.1 AsyncClient |
| JSON:API response parsing | Generic JSON parser | Direct dict access on GLEIF response | Response structure is stable: `data[].attributes.entity.*` |
| Domain trust tier resolution | Hardcoded tier mapping | `SourceTrustCatalog.domain_tier()` | Already implemented in `srmf/store/base.py`, handles longest-suffix-match |

**Key insight:** The tool system (ToolBase, ToolResult, make_tool) and HTTP infrastructure are fully established from Phase 1. This phase is purely about implementing the `run()` method logic for three tools and adding a coordinator.

## Common Pitfalls

### Pitfall 1: GLEIF Parent Relationship Is a Separate API Call
**What goes wrong:** Assuming parent LEI is in the main lei-records response
**Why it happens:** `relationships.direct-parent` in the main response contains only `links`, NOT `data.id`
**How to avoid:** If `relationships.direct-parent.links` contains `relationship-record` or `lei-record` keys (not just `reporting-exception`), make a follow-up GET to the `direct-parent-relationship` URL. Parent LEI is at `response.data.attributes.relationship.endNode.id`
**Warning signs:** `parent_lei` is always None; KeyError on `relationships["direct-parent"]["data"]["id"]`

### Pitfall 2: GLEIF Registration Status vs Entity Status
**What goes wrong:** Confusing `entity.status` (ACTIVE/INACTIVE) with `registration.status` (ISSUED/LAPSED/RETIRED)
**Why it happens:** Two different status fields with different meanings
**How to avoid:** Use `registration.status` for disambiguation (ISSUED > LAPSED > RETIRED priority). Use `entity.status` for entity liveness check
**Warning signs:** Active companies showing as LAPSED (because registration lapsed, but entity is still active)

### Pitfall 3: Yente Response Path Nesting
**What goes wrong:** Accessing results at wrong JSON path
**Why it happens:** Response wraps results inside `responses.{query_key}.results` (two levels of nesting)
**How to avoid:** Always access via `response["responses"]["q1"]["results"]` where "q1" is the query key you sent. Total count at `response["responses"]["q1"]["total"]["value"]`
**Warning signs:** Empty results when matches exist; KeyError on `response["results"]`

### Pitfall 4: Yente topics vs datasets
**What goes wrong:** Checking `datasets` for sanction type instead of `topics`
**Why it happens:** `datasets` lists source dataset IDs (e.g., `us_ofac_sdn`), `topics` lists entity classifications (e.g., `sanction`, `debarment`, `export.control`)
**How to avoid:** Use `properties.topics` to classify the match type. Use `datasets` to identify which lists matched. Both are important for EntityProfile
**Warning signs:** Missing sanctions classification; confusing dataset membership with match type

### Pitfall 5: OpenCorporates Detail Pages Are Login-Gated
**What goes wrong:** Trying to scrape `/companies/{jurisdiction}/{number}` directly returns login page
**Why it happens:** OC paywalls detail pages for free users
**How to avoid:** Only scrape the search results page. Use BrightData web search for `"{entity_name}" "{company_number}"` to find alternative public sources with richer data
**Warning signs:** Getting HTML with login forms instead of company data; HTTP 403

### Pitfall 6: respx with srmf/http.py fetch() Function
**What goes wrong:** respx mocking doesn't intercept calls made through the shared HTTP client singleton
**Why it happens:** The singleton client in `srmf/http.py` is created outside respx mock context
**How to avoid:** Either (a) create a fresh `httpx.AsyncClient()` in tests and pass directly to tool constructors, or (b) call `reset_http_client()` before entering respx mock context. Tools accept client in `__init__`, so option (a) is cleaner
**Warning signs:** Tests hitting real APIs instead of mocks; respx `UnmockedRequestError`

### Pitfall 7: OpenCorporates Country Code Format
**What goes wrong:** Passing uppercase ISO-2 code to OpenCorporates URL
**Why it happens:** `OpenCorporatesLookupInput.country_code` is documented as "ISO-2 lowercase" but other tools use uppercase
**How to avoid:** Always `.lower()` the country code before constructing OC URLs. The model docstring says lowercase but enforce it in the tool
**Warning signs:** OC returning no results for valid companies; 404 from OC search page

## Code Examples

### GLEIF API Response Parsing (verified from live API + fixture)
```python
# Source: verified live API call + tests/fixtures/gleif_response.json
# Response is JSON:API format
data = resp.json()["data"]  # list of lei-records
if not data:
    return GleifLookupData(found=False)

# Best match selection with disambiguation
best = select_best_gleif_match(data, country=inp.country, config=er_config)
attrs = best["attributes"]
entity = attrs["entity"]

result = GleifLookupData(
    found=True,
    lei=attrs["lei"],
    legal_name=entity["legalName"]["name"],
    address=GleifAddress(
        country=entity["legalAddress"]["country"],
        city=entity["legalAddress"].get("city", ""),
    ),
    status=attrs["registration"]["status"],  # ISSUED, LAPSED, RETIRED
)

# Parent LEI: check if direct-parent has relationship-record link
dp_links = best.get("relationships", {}).get("direct-parent", {}).get("links", {})
if "relationship-record" in dp_links or "lei-record" in dp_links:
    parent_url = dp_links.get("relationship-record") or dp_links.get("lei-record")
    # Follow-up request to get parent LEI
    parent_resp = await fetch(client, "GET", parent_url)
    if parent_resp.status_code == 200:
        parent_data = parent_resp.json().get("data", {})
        end_node = parent_data.get("attributes", {}).get("relationship", {}).get("endNode", {})
        result.parent_lei = end_node.get("id")  # Parent LEI string
```

### Yente Match API Call (verified from live API)
```python
# Source: verified live Yente instance at 192.168.144.47:8002
payload = {
    "queries": {
        "q1": {
            "schema": inp.schema_,  # "LegalEntity" or "Person"
            "properties": {
                "name": [inp.name],
            },
        }
    }
}
if inp.country:
    payload["queries"]["q1"]["properties"]["country"] = [inp.country]

resp = await fetch(self._client, "POST", YENTE_MATCH_URL, json=payload)
results = resp.json()["responses"]["q1"]["results"]
total = resp.json()["responses"]["q1"]["total"]["value"]

matches = []
for r in results:
    score = r["score"]
    if score < config.thresholds.discard_below / 100:
        continue
    matches.append(YenteMatch(
        name=r["caption"],  # or r["properties"]["name"][0]
        score=score,
        datasets=r.get("datasets", []),
        topics=r.get("properties", {}).get("topics", []),
    ))
```

### OpenCorporates Search Scraping (BrightData approach)
```python
# Source: DATA_REFERENCE.md section 5
# Step 1: Construct search URL
oc_url = f"https://opencorporates.com/companies/{country_code.lower()}?q={quote(supplier_name)}&type=companies&utf8=%E2%9C%93"

# Step 2: Scrape via BrightData MCP (scrape_as_markdown)
# The search page returns company names (link text) and company numbers (URL path)
# Parse results to extract: name, company_number, jurisdiction
# Pattern in URL: /companies/{jurisdiction}/{company_number}

# Step 3: For each match, web search for additional data
# Agent uses brightdata_search: '"{entity_name}" "{company_number}"'
# Then scrapes results for officers, status, filings
```

### Entity Resolution Config Loading
```python
# Source: project pattern from srmf/config.py + srmf/store/base.py
import json
from pathlib import Path
from pydantic import BaseModel, ConfigDict

class EntityResolutionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    class Thresholds(BaseModel):
        model_config = ConfigDict(extra="forbid")
        confirmed: int = 90
        needs_review: int = 70
        discard_below: int = 70

    class Disambiguation(BaseModel):
        model_config = ConfigDict(extra="forbid")
        enabled: bool = True
        mode: str = "top_match_wins"  # "top_match_wins" or "flag_close_matches"
        score_margin: int = 5

    class WebFallback(BaseModel):
        model_config = ConfigDict(extra="forbid")
        trigger_fields: list[str] = ["directors", "parent_name"]
        scrape_cap: int = 3

    thresholds: Thresholds = Thresholds()
    disambiguation: Disambiguation = Disambiguation()
    gleif_status_priority: list[str] = ["ISSUED", "LAPSED", "RETIRED"]
    web_fallback: WebFallback = WebFallback()
    orchestration_mode: str = "orchestrator"  # "orchestrator" or "agent"
    max_candidates_per_source: int = 5
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| GLEIF API v1 with `fuzzycompletions` | GLEIF API v1 with `filter[entity.legalName]` | Current | Name filter is exact substring match; no fuzzy built-in. Use multiple query variations if needed |
| Yente nomenklatura v3 matching | Yente nomenklatura v4.6+ matching (logic_v2) | 2025 | Improved domain-aware matching (e.g., TECH domain for "Technologies"); score explanations available |
| OpenCorporates free API | OpenCorporates API gated behind paywall | ~2023 | Must use BrightData scraping of search page; detail pages login-gated |
| `gb_hmt_sanctions` dataset | `gb_fcdo_sanctions` dataset | Jan 2026 | Old dataset ID deprecated; Yente now indexes FCDO sanctions |

**Deprecated/outdated:**
- `gb_hmt_sanctions`: Replaced by `gb_fcdo_sanctions` in Yente (Jan 2026)
- OpenCorporates free REST API: No longer available for unauthenticated access; scraping only
- GLEIF legacy API: v1 is current and stable; no v2 announced

## Open Questions

1. **GLEIF Name Matching Quality**
   - What we know: GLEIF `filter[entity.legalName]` does substring matching, not fuzzy matching
   - What's unclear: How well this handles abbreviated/variant company names (e.g., "BMW" vs "Bayerische Motoren Werke")
   - Recommendation: Try the exact name first; if no results, try known variations. The fixture shows 106 results for "BMW" which includes related but different entities -- disambiguation logic is critical

2. **BrightData MCP Tool Availability for Phase 2**
   - What we know: BrightData tools (brightdata_search, summarize_page) are stubs in Phase 5 (Web Intelligence)
   - What's unclear: Whether Phase 2 should implement a minimal BrightData scraping function or stub it
   - Recommendation: OpenCorporates tool and web fallback depend on BrightData. Implement a minimal scraping function within the OC tool that calls BrightData MCP directly (scrape_as_markdown), or create a shared helper. Don't wait for Phase 5 -- the OC tool needs it now. Alternatively, the OC tool can return partial data (search page results only) and defer detail scraping to the agent

3. **Yente Score Scale**
   - What we know: Yente returns scores between 0 and 1 (e.g., 0.9588, 0.8333)
   - What's unclear: Whether config thresholds should be 0-100 (percentage) or 0-1 (raw)
   - Recommendation: Store thresholds as integers 0-100 in config for human readability. Multiply Yente raw scores by 100 when comparing against thresholds. Document this convention clearly

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x + pytest-asyncio 0.23+ |
| Config file | `pytest.ini` (asyncio_mode = auto) |
| Quick run command | `.venv/bin/python -m pytest tests/ -x --tb=short -q` |
| Full suite command | `.venv/bin/python -m pytest tests/ --tb=short` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| ENTY-01 | GLEIF lookup returns LEI, legal name, status, jurisdiction for known entity | unit | `.venv/bin/python -m pytest tests/test_gleif.py -x` | No -- Wave 0 |
| ENTY-01 | GLEIF parent LEI resolution via follow-up API call | unit | `.venv/bin/python -m pytest tests/test_gleif.py::test_parent_lei_resolution -x` | No -- Wave 0 |
| ENTY-01 | GLEIF returns found=False for unknown entity | unit | `.venv/bin/python -m pytest tests/test_gleif.py::test_gleif_not_found -x` | No -- Wave 0 |
| ENTY-02 | Yente match returns scored candidates with datasets and topics | unit | `.venv/bin/python -m pytest tests/test_yente.py -x` | No -- Wave 0 |
| ENTY-02 | Yente discards matches below threshold | unit | `.venv/bin/python -m pytest tests/test_yente.py::test_below_threshold_discarded -x` | No -- Wave 0 |
| ENTY-03 | OpenCorporates returns company matches for known entity | unit | `.venv/bin/python -m pytest tests/test_opencorporates.py -x` | No -- Wave 0 |
| ENTY-04 | Composite resolver produces populated EntityProfile | unit | `.venv/bin/python -m pytest tests/test_entity_resolver.py -x` | No -- Wave 0 |
| ENTY-04 | Composite resolver handles source failures gracefully | unit | `.venv/bin/python -m pytest tests/test_entity_resolver.py::test_source_failure_resilience -x` | No -- Wave 0 |
| ENTY-04 | Composite resolver sets resolution_depth correctly | unit | `.venv/bin/python -m pytest tests/test_entity_resolver.py::test_resolution_depth -x` | No -- Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -x --tb=short -q`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ --tb=short`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_gleif.py` -- covers ENTY-01 (GLEIF lookup, disambiguation, parent LEI)
- [ ] `tests/test_yente.py` -- covers ENTY-02 (Yente match, threshold filtering)
- [ ] `tests/test_opencorporates.py` -- covers ENTY-03 (OC search scraping)
- [ ] `tests/test_entity_resolver.py` -- covers ENTY-04 (composite resolution, fallback, depth)
- [ ] `tests/fixtures/gleif_parent_response.json` -- parent relationship fixture
- [ ] `srmf/conf/entity_resolution.json` -- config file (must exist before tools reference it)

## Sources

### Primary (HIGH confidence)
- GLEIF API v1 -- verified live: `https://api.gleif.org/api/v1/lei-records` (response structure, parent relationship endpoint confirmed)
- Yente API -- verified live: `http://192.168.144.47:8002/match/default` (POST, response nesting confirmed)
- Existing codebase -- `srmf/tools/gleif.py`, `srmf/tools/yente.py`, `srmf/tools/opencorporates.py` stubs, `srmf/tools/models.py` models, `srmf/http.py` client
- Test fixtures -- `tests/fixtures/gleif_response.json`, `tests/fixtures/yente_response.json`, `tests/fixtures/companies_house_response.json`
- `docs/DATA_REFERENCE.md` -- sections 1.1 (GLEIF), 1.2 (Yente), 5 (OpenCorporates), 6 (Country Registries)

### Secondary (MEDIUM confidence)
- `srmf/conf/source_catalog.json` -- domain trust tiers, country-specific registry URLs
- respx 0.22.0 -- verified working with httpx 0.28.1 AsyncClient in test spike

### Tertiary (LOW confidence)
- OpenCorporates search page structure -- documented in DATA_REFERENCE.md but HTML parsing will need verification during implementation spike

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - all libraries already in requirements.txt and verified working
- Architecture: HIGH - tool stubs, models, and patterns fully established from Phase 1
- API contracts: HIGH - GLEIF and Yente verified live; response structures match fixtures
- OpenCorporates: MEDIUM - BrightData scraping approach documented but not yet tested; HTML structure may vary
- Pitfalls: HIGH - parent relationship caveat documented and verified; Yente nesting confirmed

**Research date:** 2026-03-15
**Valid until:** 2026-04-15 (APIs are stable; GLEIF v1 and Yente have not changed recently)
