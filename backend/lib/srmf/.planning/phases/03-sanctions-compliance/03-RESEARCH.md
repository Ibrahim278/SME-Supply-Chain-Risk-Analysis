# Phase 3: Sanctions & Compliance - Research

**Researched:** 2026-03-15
**Domain:** Sanctions screening, XML parsing, config-driven routing, fuzzy matching
**Confidence:** HIGH

## Summary

Phase 3 builds the `screen_entity` orchestrator tool that unifies Yente-based sanctions/PEP screening with XML fallback screening across OFAC SDN, UN, EU, and UK sanctions lists. The existing `YenteMatchTool` (Phase 2) provides the core Yente API integration; this phase wraps it with dataset-to-indicator routing, score-to-quality classification, fuzzy match capping, PEP-specific thresholds, batch person screening, and XML fallback when Yente is unavailable.

The key technical challenges are: (1) correctly parsing four distinct XML formats with different namespaces and name structures, (2) implementing config-driven dataset routing that maps Yente datasets to framework indicators, (3) managing the fuzzy match cap (1 per sanctions list for needs_review), and (4) orchestrating parallel person screening with partial failure tolerance.

**Primary recommendation:** Build incrementally: config schema + loader first, then XML parsers (OFAC is most complex), then the screen_entity orchestrator, then comprehensive testing. Pre-build and cache name indexes from XML at tool construction time to avoid per-query parsing overhead.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- XML file screening is **fallback only** -- runs only when Yente is unavailable (connection refused, timeout, HTTP 5xx after retry exhaustion, or malformed response)
- When fallback triggers, screen **all 4 XML lists** (OFAC, UN, EU, UK) -- no partial fallback
- Full XML implementation: proper namespace handling per DATA_REFERENCE.md section 2, fuzzy matching via thefuzz, all 4 formats
- OFAC ADVANCED_XML: match against **all aliases** (every DocumentedName under every Alias for each DistinctParty), not just primary name
- UN XML exists at `data/cache/consolidatedLegacyByPRN.xml` -- DATA_REFERENCE.md 404 note is stale, parse it like the other 3
- XML files loaded once at tool construction, cached in memory (files are static, refreshed offline)
- XML fallback applies to **both Person and LegalEntity** schemas -- XML files contain both individuals and entities
- XML parser filters by entry type (Individual vs Entity) to match the schema param
- XML findings use same indicators as Yente (T2_EXACT_MATCH, T2_FUZZY_HIGH, etc.), distinguished by source_id ("yente" vs "ofac_xml", "un_xml", etc.)
- Fallback decision lives in the **screen_entity orchestrator tool** -- transparent to the agent
- Dedup built into orchestrator (handles overlap if both sources produce results)
- Dataset-to-indicator routing is **config-driven** via `screening.dataset_routing` map in entity_resolution.json -- code reads it at runtime
- Routing map uses **simple pattern matching**: exact dataset name match first, then suffix/prefix patterns (e.g., `*_peps` matches any PEP dataset)
- Routes **all known Yente datasets**: OFAC/UN/EU/UK to T2 sanctions, BIS to T2_BIS, World Bank/SAM to T2_MDB, INTERPOL to T1_INTERPOL, UFLPA to T3_UFLPA, PEPs to T1_PEP_HIT
- Unknown datasets (not in config map): skip + log warning
- One finding per **distinct indicator** (a match spanning [us_bis_denied, worldbank_debarred] creates 2 findings: T2_BIS + T2_MDB)
- Score-to-quality tiers **reuse entity_resolution.json thresholds** (90+ confirmed, 70-89 needs_review, <70 discard)
- PEP threshold selection **inferred from indicator**: if mapped indicator contains 'PEP' then use pep_thresholds, otherwise use standard thresholds
- Tool returns **data only** -- Research agent uses save_finding to persist
- Results returned as **flat list** with indicator field per match (not grouped by indicator)
- Summary fields included alongside matches: {any_sanctions_hit, confirmed_count, review_count, pep_hit, interpol_hit, ...}
- Confirmed sanctions dedup is **configurable** in entity_resolution.json (`sanctions_dedup: "per_list"` vs `"merged"`), default `per_list`
- New orchestrator tool in **srmf/tools/screening.py** (wraps yente.py + sanctions_files.py)
- Accepts **schema param** (Person vs LegalEntity) -- adjusts Yente query schema + indicator routing accordingly
- Accepts **optional persons list** (directors + BOs) for batch person screening -- agent can call with entity only, persons only, or both
- Person screening includes **role** from EntityProfile (director, beneficial_owner) in results for report narrative
- Person screenings run in **parallel** (asyncio.gather) -- Yente is self-hosted, no rate limit
- Person country included in Yente query if available (fall back to entity's country if unknown)
- Dual PEP + sanctions hits on same person generate **separate findings** for T1 and T2 themes (independent scoring)
- PEP thresholds **stricter** than sanctions: new `pep_thresholds` section in entity_resolution.json (defaults: confirmed: 95, needs_review: 80, discard_below: 80 -- configurable)
- INTERPOL Red Notice routing flows through same screen_entity -- no separate tool
- Fuzzy matches (score 70-89) capped at **1 per sanctions list** (best score wins) -- cap applies to sanctions lists only, not PEPs
- needs_review findings scored at **reduced weight** using T2_FUZZY_PARTIAL indicator (+10 points per FRAMEWORK.md)
- needs_review findings do **NOT trigger EDD red flag** (#1) -- only confirmed matches trigger EDD
- Report displays needs_review matches in a **dedicated "Requires Verification" section**
- **Mock tests for CI**: mock httpx responses for Yente, use XML fixture files for fallback tests -- deterministic, fast
- **Integration tests for dev**: run against live Yente at 192.168.144.47:8002, marked with `@pytest.mark.integration` -- skip in CI
- Partial person screening failures: **return partial results** -- successful screenings returned normally, failed ones logged as failed_sources with error flag
- Both Yente and XML fail: return **ToolResult with ok=False**, error message explaining both failures
- Keep **entity_resolution.json** filename -- screening is a natural extension of resolution
- New sections **nested under 'screening' key**: `{screening: {pep_thresholds: {...}, sanctions_dedup: "per_list", dataset_routing: {...}}}`
- Existing top-level keys stay at top level for backward compatibility
- **Separate config loader**: new `load_screening_config()` in entity_config.py

### Claude's Discretion
- Exact Pydantic model schema for screen_entity input/output
- Internal dedup algorithm (entity name + list matching)
- XML parser implementation details (ElementTree vs lxml)
- XML fuzzy matching threshold value (old plan used 85 with thefuzz token_sort_ratio)
- Exact summary field names and types
- XML fixture test depth (snippets vs full files for integration)

### Deferred Ideas (OUT OF SCOPE)
None -- all proposed gray areas were discussed.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| SNCT-01 | Yente sanctions match screens against OFAC SDN, UN, EU, UK sanctions lists | Config-driven dataset_routing maps Yente datasets to T2 indicators; YenteMatchTool already implements the Yente POST API; screen_entity orchestrator wraps it with routing logic |
| SNCT-02 | OFAC XML screening parses ADVANCED_XML format DistinctParties | XML parsing research: namespace `https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ADVANCED_XML`, path `DistinctParty/Profile/Identity/Alias/DocumentedName/NamePartValue`, PartySubTypeID 3=Entity 4=Individual, 18706 parties, 78216 name parts |
| SNCT-03 | UN/EU/UK sanctions file screening from curated data | XML format details documented: UN uses FIRST_NAME + ENTITY_ALIAS/ALIAS_NAME (no namespace), EU uses nameAlias wholeName (namespace `http://eu.europa.ec/fpi/fsd/export`), UK uses Name1-Name6 concatenation (no namespace). All files exist in data/cache/ |
| SNCT-04 | Fuzzy match findings capped and flagged as needs_review when Yente score < 90 | Score tiers from existing thresholds (90+ confirmed, 70-89 needs_review), fuzzy cap at 1 per sanctions list (best score wins), T2_FUZZY_PARTIAL indicator at +10 points |
| SNCT-05 | PEP screening via Yente OpenSanctions PEP datasets | PEP datasets matched by `*_peps` pattern in routing config, stricter thresholds (95/80/80), routed to T1_PEP_HIT indicator, screen entity + all directors + beneficial owners |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| xml.etree.ElementTree | stdlib | XML parsing for all 4 sanctions formats | Already in stdlib, sufficient for read-only parsing, no extra dependency |
| thefuzz[speedup] | 0.22.1 | Fuzzy string matching for XML name comparison | Already in requirements.txt, uses python-Levenshtein C extension for speed |
| httpx | 0.27+ | HTTP client for Yente API calls | Already used by YenteMatchTool, shared singleton via srmf.http |
| pydantic | 2.0+ | Config models and I/O models | Project standard, ConfigDict(extra="forbid") on all models |
| asyncio | stdlib | Parallel person screening via asyncio.gather | Native async support, no rate limit on self-hosted Yente |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| respx | 0.21+ | Mock httpx responses in unit tests | Already in requirements.txt, used by test_yente.py |
| pytest | 8.0+ | Test framework | Already configured with asyncio_mode=auto |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| ElementTree | lxml | lxml is faster for large XML, but ElementTree is sufficient (4s parse for 118MB OFAC is acceptable since loaded once at startup) |
| thefuzz token_sort_ratio | rapidfuzz | rapidfuzz is faster (C implementation) but thefuzz is already a dependency and 0.5s for 78K names is acceptable |

## Architecture Patterns

### Recommended Project Structure
```
srmf/tools/
    screening.py          # NEW: ScreenEntityTool orchestrator
    sanctions_files.py    # MODIFY: implement XML parsing (currently stub)
    yente.py              # EXISTING: reused as-is
    entity_config.py      # MODIFY: add ScreeningConfig + load_screening_config()
    models.py             # MODIFY: add screen_entity I/O models
srmf/conf/
    entity_resolution.json  # MODIFY: add screening section
tests/
    test_screening.py       # NEW: orchestrator tests
    test_sanctions_files.py # NEW: XML parsing tests
    fixtures/
        ofac_snippet.xml    # EXISTING
        un_snippet.xml      # EXISTING
        eu_snippet.xml      # EXISTING
        uk_snippet.xml      # EXISTING
```

### Pattern 1: Config-Driven Dataset Routing
**What:** A JSON map in entity_resolution.json that maps Yente dataset names to framework indicator IDs. Code reads the map at runtime -- adding a new dataset is a config change, not a code change.
**When to use:** When processing Yente match results to determine which indicator to fire.
**Example:**
```python
# entity_resolution.json screening.dataset_routing section:
{
    "screening": {
        "dataset_routing": {
            "us_ofac_sdn": "T2_SANCTIONS",
            "un_sc_sanctions": "T2_SANCTIONS",
            "eu_fsf": "T2_SANCTIONS",
            "gb_fcdo_sanctions": "T2_SANCTIONS",
            "us_bis_denied": "T2_BIS",
            "us_trade_csl": "T2_BIS",
            "worldbank_debarred": "T2_MDB",
            "us_sam_exclusions": "T2_MDB",
            "interpol_red_notices": "T1_INTERPOL",
            "us_dhs_uflpa": "T3_UFLPA",
            "*_peps": "T1_PEP_HIT"
        },
        "pep_thresholds": {
            "confirmed": 95,
            "needs_review": 80,
            "discard_below": 80
        },
        "sanctions_dedup": "per_list"
    }
}
```

**Routing algorithm:**
```python
def resolve_indicator(dataset: str, routing: dict[str, str]) -> str | None:
    # 1. Exact match
    if dataset in routing:
        return routing[dataset]
    # 2. Pattern match (suffix/prefix with *)
    for pattern, indicator in routing.items():
        if "*" in pattern:
            prefix, _, suffix = pattern.partition("*")
            if dataset.startswith(prefix) and dataset.endswith(suffix):
                return indicator
    # 3. Unknown -- log warning, return None
    return None
```

### Pattern 2: Score-to-Quality Tier Classification
**What:** Classify Yente match scores into confirmed/needs_review/discard based on config thresholds. PEP matches use stricter thresholds.
**When to use:** After receiving Yente results, before creating findings.
**Example:**
```python
def classify_match(score_pct: float, indicator: str, config) -> str | None:
    thresholds = config.pep_thresholds if "PEP" in indicator else config.base_thresholds
    if score_pct >= thresholds.confirmed:
        return "confirmed"
    elif score_pct >= thresholds.needs_review:
        return "needs_review"
    else:
        return None  # discard

def score_to_indicator(score_pct: float, thresholds) -> str:
    if score_pct >= 100:
        return "T2_EXACT_MATCH"
    elif score_pct >= thresholds.confirmed:
        return "T2_FUZZY_HIGH"
    else:
        return "T2_FUZZY_PARTIAL"
```

### Pattern 3: XML Name Index Pre-building
**What:** At tool construction, parse all 4 XML files and build in-memory name indexes (list of (entity_id, name_string, entity_type) tuples). Cache for the process lifetime.
**When to use:** XML files are static (refreshed offline), so parse once and reuse.
**Performance data (verified):**
- OFAC: 118MB, 18706 parties, 78216 name parts -- parses in ~4s
- UN: 2MB, 730 individuals + 272 entities
- EU: 24MB, 4341 persons + 1519 entities
- UK: 20MB, 3874 individuals + 1527 entities
- Fuzzy matching 78K names with thefuzz: ~0.5s per query

**Recommended approach:**
```python
# Pre-build at tool construction
NameEntry = namedtuple("NameEntry", ["entity_id", "name", "entity_type", "list_name"])

class SanctionsIndex:
    def __init__(self):
        self.entries: list[NameEntry] = []

    def search(self, query: str, entity_type: str, threshold: int = 85) -> list[SanctionsMatch]:
        hits = []
        for entry in self.entries:
            if entry.entity_type != entity_type:
                continue
            score = fuzz.token_sort_ratio(query, entry.name)
            if score >= threshold:
                match_type = "exact" if score == 100 else "fuzzy"
                hits.append(SanctionsMatch(
                    list_name=entry.list_name,
                    matched_name=entry.name,
                    match_type=match_type,
                    score=float(score),
                ))
        return hits
```

### Pattern 4: Orchestrator with Fallback
**What:** screen_entity tries Yente first, falls back to XML on failure, deduplicates results, applies routing and capping.
**When to use:** The orchestrator pattern -- single entry point, transparent fallback.
**Flow:**
```
screen_entity(name, schema, country, persons=[])
    |
    +-- 1. Try Yente for primary entity
    |       Success? -> route datasets to indicators
    |       Failure? -> try XML fallback for all 4 lists
    |       Both fail? -> return ToolResult(ok=False)
    |
    +-- 2. If persons provided, screen each in parallel
    |       asyncio.gather(*[screen_person(p) for p in persons])
    |       Partial failures -> log, continue with successful results
    |
    +-- 3. Apply fuzzy cap (1 per sanctions list for needs_review)
    |
    +-- 4. Dedup across sources (if both Yente and XML returned results)
    |
    +-- 5. Build summary (any_sanctions_hit, confirmed_count, etc.)
    |
    +-- 6. Return flat list of matches with indicators
```

### Anti-Patterns to Avoid
- **Hardcoding dataset-to-indicator mapping in code:** The user explicitly required config-driven routing. All dataset mappings must live in entity_resolution.json, not in Python code.
- **Parsing XML on every query:** XML files are static. Parse once at construction, cache in memory. Parsing OFAC takes 4 seconds -- unacceptable per-query latency.
- **Using operator.add on state lists:** Project-wide prohibition (CLAUDE.md). Use overwrite semantics.
- **Downloading data at runtime:** Project-wide prohibition (CLAUDE.md). XML files are pre-downloaded in data/cache/.
- **Raising exceptions from tools:** ToolBase pattern requires returning ToolResult(ok=False), never raising.
- **Creating separate tools for each list:** Single screen_entity orchestrator handles everything -- transparent to the agent.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Fuzzy string matching | Custom edit distance | `thefuzz.fuzz.token_sort_ratio` | Handles word reordering, case insensitive, C-accelerated via python-Levenshtein |
| XML namespace handling | String manipulation of tags | `ElementTree.findall('.//ns:Tag', namespaces)` | Proper namespace resolution, avoids brittle tag string matching |
| HTTP retry logic | Custom retry loop | `srmf.http.fetch()` with tenacity | Already handles 429/502/503/504 with exponential backoff |
| Parallel async execution | Threading or manual task management | `asyncio.gather(*tasks, return_exceptions=True)` | Native async, exception isolation per task |
| Config loading with caching | Global variable + manual caching | `@lru_cache` pattern from entity_config.py | Thread-safe, single-load-per-process, established pattern |

**Key insight:** The XML parsing is the novel work. Everything else (HTTP, fuzzy matching, config loading, async orchestration) uses existing infrastructure.

## Common Pitfalls

### Pitfall 1: OFAC Namespace Omission
**What goes wrong:** ElementTree `find()`/`findall()` returns empty results because OFAC XML uses a default namespace.
**Why it happens:** Default namespace `xmlns="https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ADVANCED_XML"` applies to all elements. Without namespace in queries, nothing matches.
**How to avoid:** Always pass namespace dict: `ns = {'ns': 'https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ADVANCED_XML'}` and use `root.findall('.//ns:DistinctParty', ns)`.
**Warning signs:** Tests return empty match lists when they should find entries.

### Pitfall 2: OFAC Individual vs Entity Confusion
**What goes wrong:** Screening a LegalEntity returns individual matches (or vice versa) because PartySubType filtering is wrong.
**Why it happens:** OFAC uses `PartySubTypeID` not `PartyTypeID` on Profile elements. The mapping is: PartySubTypeID=3 means PartyType=Entity, PartySubTypeID=4 means PartyType=Individual. PartySubTypeID 1=Vessel, 2=Aircraft.
**How to avoid:** Build the PartySubType-to-PartyType mapping from the ReferenceValueSets section, or hardcode the verified mapping (3->Entity, 4->Individual).
**Warning signs:** Entity screening returns person names (or vice versa).

### Pitfall 3: OFAC Multi-Part Names
**What goes wrong:** Name comparison fails because OFAC splits names across multiple `NamePartValue` elements within a single `DocumentedName`.
**Why it happens:** For individuals, first name and last name are separate `NamePartValue` elements under different `DocumentedNamePart` entries. For entities, the full name is typically a single `NamePartValue`.
**How to avoid:** Join all `NamePartValue` texts within each `DocumentedName` with spaces to form the complete name string.
**Warning signs:** Individual name fuzzy matches always fail even for exact names.

### Pitfall 4: EU Namespace Same Pattern as OFAC
**What goes wrong:** EU XML parsing returns nothing because namespace is not specified.
**Why it happens:** EU uses `xmlns="http://eu.europa.ec/fpi/fsd/export"` as default namespace.
**How to avoid:** Same pattern as OFAC: `ns = {'eu': 'http://eu.europa.ec/fpi/fsd/export'}`.
**Warning signs:** EU parser returns zero entities.

### Pitfall 5: UN XML Has No Default Namespace
**What goes wrong:** Adding namespace prefix to UN XML queries breaks them.
**Why it happens:** UN XML (`consolidatedLegacyByPRN.xml`) has no default namespace -- it uses `xsi:noNamespaceSchemaLocation`. Elements are accessed directly without namespace prefix.
**How to avoid:** For UN XML, use plain paths: `root.findall('.//ENTITY')`, not `root.findall('.//ns:ENTITY', ns)`.
**Warning signs:** UN parser suddenly stops finding any entries after adding namespace handling.

### Pitfall 6: UK Name Part Concatenation
**What goes wrong:** UK entity names are incomplete because only `Name6` is checked.
**Why it happens:** UK XML distributes names across `Name1` through `Name6` elements. For individuals, parts are spread across multiple fields. For entities, `Name6` often has the full name, but some use `Name1`.
**How to avoid:** Concatenate all non-empty Name1 through Name6 fields with spaces.
**Warning signs:** UK entity names are truncated or missing first/middle names.

### Pitfall 7: Yente Score Scale Mismatch
**What goes wrong:** All Yente matches are discarded because scores appear below threshold.
**Why it happens:** Yente returns scores as 0.0-1.0 floats, but thresholds in config are integers 0-100. Must multiply by 100 before comparing. The existing `YenteMatchTool` already does this correctly (`raw_score * 100`).
**How to avoid:** The screen_entity orchestrator must also use the same scale conversion when classifying matches. Ensure consistency with YenteMatchTool's approach.
**Warning signs:** No matches survive threshold filtering even for known sanctioned entities.

### Pitfall 8: lru_cache Prevents Test Isolation
**What goes wrong:** Config changes in one test leak to another because `load_entity_resolution_config()` uses `@lru_cache`.
**Why it happens:** lru_cache persists across test function calls within the same process.
**How to avoid:** Use `unittest.mock.patch` to replace the config loader function in tests, not the cache. Or call `load_screening_config.cache_clear()` in test teardown.
**Warning signs:** Tests pass individually but fail when run together.

### Pitfall 9: ElementTree DeprecationWarning on Truth Test
**What goes wrong:** Python warns about testing Element truth value.
**Why it happens:** `if element:` is deprecated for Elements (will raise in future Python). Empty elements are truthy if they have attributes.
**How to avoid:** Always use `if element is not None:` instead of `if element:` for ElementTree elements.
**Warning signs:** DeprecationWarning in test output.

## Code Examples

Verified patterns from existing codebase and XML fixture analysis:

### OFAC ADVANCED_XML Parsing
```python
# Verified against data/cache/sdn_advanced.xml and tests/fixtures/ofac_snippet.xml
import xml.etree.ElementTree as ET
from collections import namedtuple

OFAC_NS = {'ns': 'https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ADVANCED_XML'}
# PartySubTypeID mapping (verified from ReferenceValueSets):
#   3 -> Entity (PartyTypeID=2)
#   4 -> Individual (PartyTypeID=1)
#   1 -> Vessel, 2 -> Aircraft (skip for screening)

def parse_ofac(xml_path: str, entity_type: str = "Entity") -> list[tuple[str, str]]:
    """Return list of (entity_id, name) tuples from OFAC ADVANCED_XML."""
    target_subtype = "3" if entity_type == "Entity" else "4"
    tree = ET.parse(xml_path)
    root = tree.getroot()
    results = []
    for party in root.findall('.//ns:DistinctParty', OFAC_NS):
        profile = party.find('ns:Profile', OFAC_NS)
        if profile is None or profile.get('PartySubTypeID') != target_subtype:
            continue
        entity_id = party.get('FixedRef', '')
        for alias in profile.findall('.//ns:Alias', OFAC_NS):
            for doc_name in alias.findall('ns:DocumentedName', OFAC_NS):
                parts = doc_name.findall('ns:DocumentedNamePart', OFAC_NS)
                name_parts = []
                for part in parts:
                    npv = part.find('ns:NamePartValue', OFAC_NS)
                    if npv is not None and npv.text:
                        name_parts.append(npv.text)
                if name_parts:
                    full_name = ' '.join(name_parts)
                    results.append((entity_id, full_name))
    return results
```

### UN XML Parsing
```python
# Verified against data/cache/consolidatedLegacyByPRN.xml and tests/fixtures/un_snippet.xml
# UN XML has NO default namespace -- use plain element names

def parse_un(xml_path: str, entity_type: str = "Entity") -> list[tuple[str, str]]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    results = []
    if entity_type == "Entity":
        for entity in root.findall('.//ENTITY'):
            data_id = entity.findtext('DATAID', '')
            # Primary name in FIRST_NAME element
            name = entity.findtext('FIRST_NAME', '')
            if name:
                results.append((data_id, name))
            # Aliases
            for alias in entity.findall('ENTITY_ALIAS'):
                alias_name = alias.findtext('ALIAS_NAME', '').strip()
                if alias_name:
                    results.append((data_id, alias_name))
    else:  # Individual
        for indiv in root.findall('.//INDIVIDUAL'):
            data_id = indiv.findtext('DATAID', '')
            parts = [
                indiv.findtext('FIRST_NAME', ''),
                indiv.findtext('SECOND_NAME', ''),
                indiv.findtext('THIRD_NAME', ''),
                indiv.findtext('FOURTH_NAME', ''),
            ]
            name = ' '.join(p for p in parts if p).strip()
            if name:
                results.append((data_id, name))
            for alias in indiv.findall('INDIVIDUAL_ALIAS'):
                alias_name = alias.findtext('ALIAS_NAME', '').strip()
                if alias_name:
                    results.append((data_id, alias_name))
    return results
```

### EU XML Parsing
```python
# Verified against data/cache/eu_sanctions.xml and tests/fixtures/eu_snippet.xml
EU_NS = {'eu': 'http://eu.europa.ec/fpi/fsd/export'}

def parse_eu(xml_path: str, entity_type: str = "Entity") -> list[tuple[str, str]]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    results = []
    target_code = "E" if entity_type == "Entity" else "P"
    for entity in root.findall('.//eu:sanctionEntity', EU_NS):
        subject_type = entity.find('eu:subjectType', EU_NS)
        if subject_type is None:
            continue
        if subject_type.get('classificationCode') != target_code:
            continue
        entity_id = entity.get('logicalId', '')
        for name_alias in entity.findall('eu:nameAlias', EU_NS):
            whole_name = name_alias.get('wholeName', '').strip()
            if whole_name:
                results.append((entity_id, whole_name))
    return results
```

### UK XML Parsing
```python
# Verified against data/cache/uk_sanctions.xml and tests/fixtures/uk_snippet.xml
# UK XML has NO default namespace

def parse_uk(xml_path: str, entity_type: str = "Entity") -> list[tuple[str, str]]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    results = []
    target_type = "Entity" if entity_type == "Entity" else "Individual"
    for desig in root.findall('.//Designation'):
        ie_ship = desig.findtext('IndividualEntityShip', '')
        if ie_ship != target_type:
            continue
        entity_id = desig.findtext('UniqueID', '')
        for name_elem in desig.findall('.//Names/Name'):
            # Concatenate Name1 through Name6
            parts = []
            for i in range(1, 7):
                val = name_elem.findtext(f'Name{i}', '').strip()
                if val:
                    parts.append(val)
            if parts:
                full_name = ' '.join(parts)
                results.append((entity_id, full_name))
    return results
```

### ToolBase Pattern (existing convention)
```python
# Source: srmf/tools/base.py + srmf/tools/yente.py
class ScreenEntityTool(ToolBase[ScreenEntityInput, ScreenEntityData]):
    input_model = ScreenEntityInput
    source_id = "screening"
    name = "screen_entity"
    description = "Screen entity and persons against sanctions lists and PEP datasets."

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._yente = YenteMatchTool(client)
        self._xml_index = self._build_xml_index()

    async def run(self, inp: ScreenEntityInput) -> ToolResult[ScreenEntityData]:
        try:
            # ... orchestration logic ...
            return self.success(ScreenEntityData(...))
        except Exception as exc:
            return self.failure(f"Screening failed: {exc}")
```

### Config Loader Pattern (existing convention)
```python
# Source: srmf/tools/entity_config.py
# Add alongside existing loader

class PepThresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: int = 95
    needs_review: int = 80
    discard_below: int = 80

class ScreeningConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pep_thresholds: PepThresholds = PepThresholds()
    sanctions_dedup: str = "per_list"
    dataset_routing: dict[str, str] = {}

@lru_cache(maxsize=1)
def load_screening_config() -> ScreeningConfig:
    path = CONFIG_DIR / "entity_resolution.json"
    with open(path) as f:
        raw = json.load(f)
    screening_raw = raw.get("screening", {})
    return ScreeningConfig(**screening_raw)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `gb_hmt_sanctions` dataset | `gb_fcdo_sanctions` dataset | Jan 2026 | Must use new dataset name in routing config (DATA_REFERENCE.md note) |
| Legacy OFAC `<sdnEntry>` format | ADVANCED_XML with DistinctParties | Current | CLAUDE.md explicitly warns about this -- use ADVANCED_XML path |
| Hardcoded dataset-to-indicator map | Config-driven routing | This phase | User decision: adding new datasets = config change, not code change |

**Deprecated/outdated:**
- `gb_hmt_sanctions`: replaced by `gb_fcdo_sanctions` in Yente as of Jan 2026
- Legacy OFAC SDN XML format (`<sdnEntry>`): do NOT use. The file is `sdn_advanced.xml` with ADVANCED_XML schema

## Open Questions

1. **OFAC PartySubType "Unknown" label**
   - What we know: PartySubTypeID 3 and 4 both display as "Unknown" in ReferenceValueSets, but 3->PartyType=Entity and 4->PartyType=Individual (verified)
   - What's unclear: Whether there are edge cases where the label matters
   - Recommendation: Use the PartyTypeID mapping (verified), ignore the misleading "Unknown" label

2. **XML fuzzy matching threshold**
   - What we know: Old plan used 85 with thefuzz token_sort_ratio. CONTEXT.md leaves this to Claude's discretion
   - What's unclear: Whether 85 is optimal -- lower catches more potential matches but increases false positives
   - Recommendation: Use 85 as default (consistent with old plan), make it a config parameter in ScreeningConfig for future tuning

3. **XML file load timing**
   - What we know: Parsing OFAC takes ~4s, others are fast. Files should be loaded once at construction
   - What's unclear: Whether lazy loading (on first fallback) or eager loading (at construction) is better
   - Recommendation: Lazy loading with caching -- only pay the 4s cost if Yente actually fails. Use a module-level cache so the index persists across tool instances

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.0+ with pytest-asyncio (asyncio_mode=auto) |
| Config file | pytest.ini (existing) |
| Quick run command | `.venv/bin/python -m pytest tests/test_screening.py tests/test_sanctions_files.py -x --tb=short` |
| Full suite command | `.venv/bin/python -m pytest tests/ -x --tb=short` |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SNCT-01 | Yente screens against OFAC/UN/EU/UK via dataset routing | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_yente_sanctions_routing -x` | Wave 0 |
| SNCT-01 | Exhaustive dataset routing (every known dataset) | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_dataset_routing_exhaustive -x` | Wave 0 |
| SNCT-02 | OFAC ADVANCED_XML parsing with namespace + alias traversal | unit | `.venv/bin/python -m pytest tests/test_sanctions_files.py::test_ofac_parsing -x` | Wave 0 |
| SNCT-03 | UN XML parsing (FIRST_NAME + aliases) | unit | `.venv/bin/python -m pytest tests/test_sanctions_files.py::test_un_parsing -x` | Wave 0 |
| SNCT-03 | EU XML parsing (nameAlias wholeName + namespace) | unit | `.venv/bin/python -m pytest tests/test_sanctions_files.py::test_eu_parsing -x` | Wave 0 |
| SNCT-03 | UK XML parsing (Name1-Name6 concatenation) | unit | `.venv/bin/python -m pytest tests/test_sanctions_files.py::test_uk_parsing -x` | Wave 0 |
| SNCT-04 | Fuzzy cap: 3 OFAC fuzzies -> only best survives | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_fuzzy_cap -x` | Wave 0 |
| SNCT-04 | PEP threshold divergence: score 92 -> needs_review for PEP, confirmed for sanctions | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_pep_threshold_divergence -x` | Wave 0 |
| SNCT-05 | PEP screening for persons (directors + BOs) | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_person_pep_screening -x` | Wave 0 |
| SNCT-05 | Parallel person screening with partial failure | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_partial_person_failure -x` | Wave 0 |
| ALL | XML fallback triggers on Yente failure | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_xml_fallback_trigger -x` | Wave 0 |
| ALL | Both Yente and XML fail -> ok=False | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_both_fail -x` | Wave 0 |
| ALL | Config loads correctly with new screening section | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_screening_config -x` | Wave 0 |
| ALL | Integration: live Yente screening | integration | `.venv/bin/python -m pytest tests/test_screening.py -m integration -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/test_screening.py tests/test_sanctions_files.py -x --tb=short`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_screening.py` -- covers SNCT-01, SNCT-04, SNCT-05, fallback, config
- [ ] `tests/test_sanctions_files.py` -- covers SNCT-02, SNCT-03
- [ ] Existing test infrastructure (conftest.py, pytest.ini, fixtures/) is already in place

## Sources

### Primary (HIGH confidence)
- `data/cache/sdn_advanced.xml` -- verified OFAC ADVANCED_XML structure, namespace, PartySubType mapping, name paths (18706 parties, 78216 name parts)
- `data/cache/consolidatedLegacyByPRN.xml` -- verified UN XML structure (730 individuals, 272 entities, no namespace)
- `data/cache/eu_sanctions.xml` -- verified EU XML structure (4341 persons, 1519 entities, namespace `http://eu.europa.ec/fpi/fsd/export`)
- `data/cache/uk_sanctions.xml` -- verified UK XML structure (3874 individuals, 1527 entities, Name1-Name6 pattern)
- `tests/fixtures/*.xml` -- verified fixture files match real file structures
- `srmf/tools/yente.py` -- verified existing YenteMatchTool implementation (POST to /match/default, score filtering, feature extraction)
- `srmf/tools/entity_config.py` -- verified existing config loader pattern (lru_cache, Pydantic model)
- `srmf/conf/entity_resolution.json` -- verified current config structure (thresholds, disambiguation, etc.)
- `srmf/conf/risk_framework.json` -- verified T1/T2 indicator IDs and point values, sanctions_match interpretation rules
- `docs/DATA_REFERENCE.md` -- verified Yente API endpoint, indexed datasets, XML format details
- `docs/FRAMEWORK.md` -- verified T2 scoring indicators and point values

### Secondary (MEDIUM confidence)
- `docs/plan/phase-3-research-tools.md` Task 14 -- dataset-to-indicator routing table (reference for mapping, not authoritative)
- `docs/plan/phase-3-research-tools.md` Task 20 -- XML parsing details (reference, patterns verified against actual files)

### Tertiary (LOW confidence)
- None

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- all libraries already in requirements.txt and verified in venv
- Architecture: HIGH -- patterns verified against existing codebase (yente.py, entity_config.py, base.py)
- XML parsing: HIGH -- all 4 XML files examined, namespace/structure/counts verified with actual data
- Pitfalls: HIGH -- all pitfalls discovered through actual XML inspection and code analysis
- Config routing: HIGH -- design locked in CONTEXT.md, implementation pattern follows existing entity_config.py

**Research date:** 2026-03-15
**Valid until:** 2026-04-15 (stable domain -- XML formats and Yente API don't change frequently)
