---
phase: 04-country-risk-human-rights
verified: 2026-03-16T07:00:10Z
status: passed
score: 5/5 success criteria verified
must_haves:
  truths:
    - "All 7 country index lookups (CPI, WGI, EPI, ITUC, GSI, TIP, child labor) return correct scores from curated data for a given ISO country code"
    - "UFLPA entity list check correctly identifies entities on the forced labor entity list"
    - "DOL ILAB goods check returns forced labor goods for a given country and sector combination"
    - "Modern slavery registry check queries UK, AU, and CA registries for entity presence"
    - "Beneficial ownership transparency check queries GLEIF Level 2 for ownership chain data"
  artifacts:
    - path: "srmf/store/base.py"
      status: verified
    - path: "srmf/store/file_store.py"
      status: verified
    - path: "srmf/tools/models.py"
      status: verified
    - path: "srmf/tools/cpi.py"
      status: verified
    - path: "srmf/tools/country_indices.py"
      status: verified
    - path: "srmf/tools/forced_labor.py"
      status: verified
    - path: "srmf/tools/modern_slavery.py"
      status: verified
    - path: "srmf/tools/gleif.py"
      status: verified
    - path: "srmf/tools/screening.py"
      status: verified
    - path: "srmf/conf/sector_goods_mapping.json"
      status: verified
    - path: "srmf/conf/risk_framework.json"
      status: verified
    - path: "tests/test_cpi.py"
      status: verified
    - path: "tests/test_country_risk.py"
      status: verified
    - path: "tests/test_worldbank.py"
      status: verified
    - path: "tests/test_forced_labor.py"
      status: verified
    - path: "tests/test_modern_slavery.py"
      status: verified
    - path: "tests/test_store_accessors.py"
      status: verified
    - path: "tests/test_gleif.py"
      status: verified
    - path: "tests/test_uflpa.py"
      status: verified
    - path: "tests/test_screening.py"
      status: verified
requirements:
  - id: CTRY-01
    status: satisfied
  - id: CTRY-02
    status: satisfied
  - id: CTRY-03
    status: satisfied
  - id: CTRY-04
    status: satisfied
  - id: CTRY-05
    status: satisfied
  - id: CTRY-06
    status: satisfied
  - id: CTRY-07
    status: satisfied
  - id: HRTS-01
    status: satisfied
  - id: HRTS-02
    status: satisfied
  - id: HRTS-03
    status: satisfied
  - id: HRTS-04
    status: satisfied
---

# Phase 4: Country Risk & Human Rights Verification Report

**Phase Goal:** The system can assess a country's risk profile across all governance, environmental, and labor indices, and screen entities for forced labor, modern slavery, and beneficial ownership transparency concerns
**Verified:** 2026-03-16T07:00:10Z
**Status:** PASSED
**Re-verification:** No -- initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | All 7 country index lookups (CPI, WGI, EPI, ITUC, GSI, TIP, child labor) return correct scores from curated data for a given ISO country code | VERIFIED | CpiLookupTool (3 tests), CountryIndicesTool (4 tests), WorldbankEsgTool (3 tests), plus 17 store accessor tests -- all 27 pass. Implementations read from DataStore with lazy-cached accessors, no hardcoded data. |
| 2 | UFLPA entity list check correctly identifies entities on the forced labor entity list | VERIFIED | CheckUflpaTool uses thefuzz.token_sort_ratio with 80/90 thresholds. 5 tests pass (exact, fuzzy, alias, no-match, below-threshold). screen_entity UFLPA curated fallback only fires when Yente is unavailable (2 screening tests verify). |
| 3 | DOL ILAB goods check returns forced labor goods for a given country and sector combination | VERIFIED | CheckForcedLaborTool uses pycountry ISO-2 to country name, lru_cache sector mapping from sector_goods_mapping.json. 7 tests pass (match, no-sector-match, no-country-match, ISO-2 conversion, flag aggregation, invalid code, unknown sector). |
| 4 | Modern slavery registry check queries UK, AU, and CA registries for entity presence | VERIFIED | CheckModernSlaveryTool dispatches to _check_uk (thefuzz fuzzy CSV match), _check_au (BrightData scrape), _check_ca (BrightData scrape). 9 tests pass (UK found/not-found/best-year/quality/confirmed-vs-review, not-applicable, AU success/failure, CA success). |
| 5 | Beneficial ownership transparency check queries GLEIF Level 2 for ownership chain data | VERIFIED | GleifLookupTool extended with 3-state ownership_status (disclosed/exempt/unknown), reporting_exception_reason resolution, ultimate parent resolution. 5 new ownership tests pass (disclosed, exempt, unknown, not_applicable, ultimate parent). 8 pre-existing tests still pass (13 total). |

**Score:** 5/5 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `srmf/store/base.py` | WgiIndex, ChildLaborIndex, UflpaData classes + abstract wgi(), child_labor(), uflpa() methods | VERIFIED | Classes at lines 248-301, abstract methods at lines 382-388 |
| `srmf/store/file_store.py` | wgi(), child_labor(), uflpa() FileDataStore implementations with lazy caching | VERIFIED | Implementations at lines 105-118, using _acached pattern |
| `srmf/tools/models.py` | CpiLookupInput(country_iso2), WorldbankEsgInput(country_iso2), ownership fields on GleifLookupData, match_status on CheckUflpaData, quality_indicators on ModernSlaveryHit | VERIFIED | All fields present and correctly typed |
| `srmf/tools/cpi.py` | CpiLookupTool with ISO-2 input, ISO-3 internal conversion | VERIFIED | 61 lines, uses country_iso3() from srmf.entity, no stubs |
| `srmf/tools/country_indices.py` | CountryIndicesTool + WorldbankEsgTool reading from DataStore | VERIFIED | 135 lines, both tools read from store (no httpx), partial WGI avg computed |
| `srmf/tools/forced_labor.py` | CheckForcedLaborTool + CheckUflpaTool | VERIFIED | 124 lines, sector mapping via lru_cache, pycountry for ISO-2, CheckUflpaTool with thefuzz fuzzy matching |
| `srmf/tools/modern_slavery.py` | CheckModernSlaveryTool with UK/AU/CA dispatch | VERIFIED | 229 lines, UK fuzzy CSV + AU/CA BrightData scrape with error tolerance |
| `srmf/tools/gleif.py` | GleifLookupTool with ownership_status, reporting exception, ultimate parent | VERIFIED | 236 lines, 3-state ownership determination, exception reason fetch, ultimate parent resolution |
| `srmf/tools/screening.py` | ScreenEntityTool with optional store param and UFLPA curated fallback | VERIFIED | UFLPA fallback at lines 145-166, inside `if not yente_ok` block, store param is optional (None default) |
| `srmf/conf/sector_goods_mapping.json` | Sector-to-ILAB-goods mapping with 5+ sectors | VERIFIED | 9 sectors (textiles, agriculture, electronics, mining, construction, food_processing, automotive, chemicals, forestry) with goods names verified against actual ILAB data |
| `srmf/conf/risk_framework.json` | indicator_ids on all interpretation_rules + tip_tier entry | VERIFIED | All 8 rules have indicator_ids. tip_tier entry present with T3_TIP indicator. |
| `tests/test_cpi.py` | CPI tool tests (3+) | VERIFIED | 3 tests, all pass |
| `tests/test_country_risk.py` | CountryIndices tool tests (3+) | VERIFIED | 4 tests, all pass |
| `tests/test_worldbank.py` | WorldbankEsg tool tests (3+) | VERIFIED | 3 tests, all pass |
| `tests/test_forced_labor.py` | Forced labor tool tests (4+) | VERIFIED | 7 tests, all pass |
| `tests/test_modern_slavery.py` | Modern slavery tool tests (7+) | VERIFIED | 9 tests, all pass |
| `tests/test_store_accessors.py` | Store accessor tests | VERIFIED | 17 tests, all pass |
| `tests/test_gleif.py` | GLEIF ownership tests (3+) | VERIFIED | 13 tests total (8 pre-existing + 5 new ownership), all pass |
| `tests/test_uflpa.py` | UFLPA curated fallback tests (4+) | VERIFIED | 5 tests, all pass |
| `tests/test_screening.py` | Screening UFLPA fallback tests (2+) | VERIFIED | 54 tests total (52 pre-existing + 2 UFLPA fallback), all pass |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `srmf/tools/cpi.py` | `srmf/store/base.py` | `store.cpi()` accessor | WIRED | Line 38: `cpi = await self._store.cpi()` |
| `srmf/tools/country_indices.py` | `srmf/store/base.py` | `store.epi()`, `store.ituc()`, `store.gsi()`, `store.tip()` | WIRED | Lines 31-34: all 4 store accessors called |
| `srmf/tools/country_indices.py` | `srmf/store/base.py` | `store.wgi()`, `store.child_labor()` | WIRED | Lines 87-88: both store accessors called in WorldbankEsgTool |
| `srmf/tools/forced_labor.py` | `srmf/store/base.py` | `store.ilab()` accessor | WIRED | Line 46: `ilab = await self._store.ilab()` |
| `srmf/tools/forced_labor.py` | `srmf/conf/sector_goods_mapping.json` | `json.load` config file | WIRED | Lines 20-24: `_load_sector_mapping()` with lru_cache loads from conf path |
| `srmf/tools/forced_labor.py` (CheckUflpaTool) | `srmf/store/base.py` | `store.uflpa()` accessor | WIRED | Line 102: `uflpa = await self._store.uflpa()` |
| `srmf/tools/modern_slavery.py` | `srmf/store/base.py` | `store.uk_modern_slavery()` accessor | WIRED | Line 76: `uk_data = await self._store.uk_modern_slavery()` |
| `srmf/tools/modern_slavery.py` | `srmf/tools/brightdata_mcp.py` | `brightdata_scrape()` for AU/CA | WIRED | Line 8 import + lines 123, 149, 200 calls |
| `srmf/tools/gleif.py` | GLEIF API | httpx fetch to `/direct-parent-relationship` and `/direct-parent-reporting-exception` | WIRED | Lines 127-191: dp_links used for parent resolution + ownership status + exception fetch |
| `srmf/tools/screening.py` | `srmf/tools/forced_labor.py` | `CheckUflpaTool` import for curated fallback | WIRED | Line 148: dynamic import inside fallback block |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| CTRY-01 | 04-01 | CPI score lookup from curated data | SATISFIED | CpiLookupTool reads from DataStore.cpi(), returns score/rank/year. 3 tests pass. |
| CTRY-02 | 04-01 | WGI 6-indicator lookup from curated data | SATISFIED | WorldbankEsgTool reads from DataStore.wgi(), returns 6 indicators + wgi_avg + wgi_indicator_count. 3 tests pass. |
| CTRY-03 | 04-01 | EPI score lookup from curated data | SATISFIED | CountryIndicesTool reads from DataStore.epi(). 4 tests include EPI verification. |
| CTRY-04 | 04-01 | ITUC rating lookup from curated data | SATISFIED | CountryIndicesTool reads from DataStore.ituc(), passes raw value including "5+". Test verifies ITUC 5+ handling. |
| CTRY-05 | 04-01 | GSI score lookup from curated data | SATISFIED | CountryIndicesTool reads from DataStore.gsi(), returns prevalence + govt_response. Test verifies gsi_govt_response. |
| CTRY-06 | 04-01 | TIP tier lookup from curated data | SATISFIED | CountryIndicesTool reads from DataStore.tip(). Tests verify TIP tier presence. |
| CTRY-07 | 04-01 | Child labor rate lookup from curated data | SATISFIED | WorldbankEsgTool reads from DataStore.child_labor(), returns rate + year. 3 tests pass. |
| HRTS-01 | 04-03 | UFLPA entity list check from curated data | SATISFIED | CheckUflpaTool with thefuzz fuzzy matching (>=90 confirmed, 80-89 needs_review). screen_entity UFLPA fallback on Yente failure. 5 + 2 tests pass. |
| HRTS-02 | 04-02 | DOL ILAB forced labor goods check by country/sector | SATISFIED | CheckForcedLaborTool with pycountry ISO-2 conversion, config-driven sector mapping. 7 tests pass. |
| HRTS-03 | 04-02 | Modern slavery registry check (UK/AU/CA) | SATISFIED | CheckModernSlaveryTool with UK fuzzy CSV, AU/CA BrightData scrape, country-scoped dispatch. 9 tests pass. |
| HRTS-04 | 04-03 | Beneficial ownership transparency check via GLEIF Level 2 | SATISFIED | GleifLookupTool extended with ownership_status (disclosed/exempt/unknown/not_applicable), reporting_exception_reason, ultimate_parent resolution. 5 new tests pass. |

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `srmf/tools/models.py` | 541-544 | Duplicate `suggested_followup` and `indicator_hints` field declarations in `CheckModernSlaveryData` | Warning | No runtime impact (Python silently uses last declaration), but code quality issue. Does not block goal. |

### Human Verification Required

No items require human verification. All tool behaviors are testable via unit tests with mocked data, and all 253 tests pass. The AU/CA BrightData scrape implementations cannot be verified end-to-end without live BrightData access, but the mock-based tests verify the parsing logic and error handling patterns adequately.

### Gaps Summary

No gaps found. All 5 success criteria from the roadmap are verified:
1. All 7 country index lookups work correctly with curated data (27 tests)
2. UFLPA entity list check with fuzzy matching (5 tests + 2 screening integration tests)
3. ILAB goods check with sector mapping (7 tests)
4. Modern slavery registry check for UK/AU/CA (9 tests)
5. GLEIF Level 2 ownership transparency check (5 new tests, 13 total)

Full test suite: 253 tests passing with zero regressions. All 10 commits verified in git history.

---

_Verified: 2026-03-16T07:00:10Z_
_Verifier: Claude (gsd-verifier)_
