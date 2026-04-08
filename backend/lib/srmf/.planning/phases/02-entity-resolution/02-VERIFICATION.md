---
phase: 02-entity-resolution
verified: 2026-03-15T14:00:00Z
status: gaps_found
score: 17/19 must-haves verified
re_verification:
  previous_status: passed
  previous_score: 19/19
  gaps_closed:
    - "OC search URL uses /companies/country/{code} (verified in opencorporates.py line 80)"
    - "OC regex handles markdown link titles (test_oc_parses_markdown_with_link_titles passes)"
    - "OC regex excludes /companies/country/ filter links via (?!country/) negative lookahead"
    - "OC results deduped by (jurisdiction, company_number) before ranking"
    - "OC results ranked by fuzz.ratio with legal suffix normalization BEFORE truncating"
    - "Resolver passes oc_candidates through on EntityResolutionResult"
    - "Resolver uses single OC match when unambiguous (len==1), never overwrites GLEIF"
    - "GLEIF tool returns all candidates on GleifLookupData.candidates"
    - "Resolver passes gleif_candidates through on EntityResolutionResult"
    - "EntityResolutionResult has gleif_candidates and oc_candidates fields"
  gaps_remaining:
    - "gleif_candidates passthrough has no test asserting populated data reaches EntityResolutionResult"
    - "Multiple OC candidates (len > 1) resolver behavior: no test verifying profile.registry_id is NOT set when OC returns multiple matches"
  regressions: []
gaps:
  - truth: "GLEIF candidates passthrough is tested end-to-end through the resolver"
    status: failed
    reason: "_gleif_success() helper in test_entity_resolver.py does not populate GleifLookupData.candidates, so result.gleif_candidates is always [] in all resolver tests — the passthrough wiring is untested"
    artifacts:
      - path: "tests/test_entity_resolver.py"
        issue: "_gleif_success() factory omits candidates=[...] — no resolver test asserts result.gleif_candidates is non-empty"
      - path: "tests/test_gleif.py"
        issue: "No test asserts result.data.candidates is populated or checks the list contents"
    missing:
      - "Add candidates=[GleifCandidate(...)] to _gleif_success() factory and assert len(result.gleif_candidates) >= 1 in at least one resolver test"
      - "Or add a test in test_gleif.py that asserts result.data.candidates is non-empty after a successful GLEIF lookup"
  - truth: "Resolver skips setting registry_id when OC returns multiple ambiguous matches"
    status: failed
    reason: "Code is implemented correctly (len==1 guard at entity_resolver.py line 180), but no test verifies the negative case: when OC returns 2+ matches, profile.registry_id should remain None"
    artifacts:
      - path: "tests/test_entity_resolver.py"
        issue: "No test calls resolve_entity with _oc_success(matches=[match1, match2]) and asserts profile.registry_id is None"
    missing:
      - "Add test: _oc_success with two OcMatch objects, assert result.profile.registry_id is None and len(result.oc_candidates) == 2"
---

# Phase 2: Entity Resolution Verification Report

**Phase Goal:** Given a supplier name and country, the system can resolve entity identity through GLEIF, Yente, OpenCorporates, and web fallback, producing a verified EntityProfile
**Verified:** 2026-03-15T14:00:00Z
**Status:** gaps_found
**Re-verification:** Yes — after significant post-execution fixes to OC URL, regex, deduplication, ranking, and EntityResolutionResult fields

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|---------|
| 1 | GLEIF lookup returns LEI, legal name, registration status, and jurisdiction for a known entity | VERIFIED | `gleif.py` lines 109-119: populates `GleifLookupData` with `lei`, `legal_name`, `address`, `status`; 8 tests pass |
| 2 | GLEIF lookup resolves parent LEI via follow-up relationship endpoint | VERIFIED | `gleif.py` lines 122-146: follows `direct-parent.links.relationship-record`; `gleif_parent_response.json` fixture used; test passes |
| 3 | GLEIF disambiguation selects best match using config-driven status priority and country preference | VERIFIED | `gleif.py` `_select_best_match()` reads `config.gleif_status_priority`; config test passes |
| 4 | GLEIF tool returns all candidates on `GleifLookupData.candidates` | VERIFIED | `gleif.py` lines 80-95: builds `candidates` list for all records; `GleifLookupData.candidates` field present in models.py line 421 |
| 5 | Yente match returns scored candidates with match confidence, datasets, topics, entity_id, and score_basis | VERIFIED | `yente.py`: extracts `features` dict for `score_basis`, captures `entity_id`; builds `YenteMatch`; 10 tests pass |
| 6 | Yente match discards candidates below config threshold; thresholds from entity_resolution.json | VERIFIED | `yente.py` line 25: `load_entity_resolution_config()`; threshold comparison using `score * 100 >= config.thresholds.discard_below`; no hardcoded values |
| 7 | OpenCorporates lookup uses correct search URL `/companies/country/{code}` | VERIFIED | `opencorporates.py` line 80: `f"https://opencorporates.com/companies/country/{country_code}"`; test asserts `"/companies/country/gb"` in URL |
| 8 | OpenCorporates regex handles markdown link titles and excludes /companies/country/ filter links | VERIFIED | `opencorporates.py` line 30: `(?!country/)` negative lookahead; `[^)]*` handles title attributes; `test_oc_parses_markdown_with_link_titles` passes |
| 9 | OpenCorporates results deduped by (jurisdiction, company_number) before ranking | VERIFIED | `opencorporates.py` lines 119-127: `seen` set deduplicates on `(m.jurisdiction, m.company_number)` |
| 10 | OpenCorporates results ranked by fuzz.ratio with legal suffix normalization BEFORE truncating to max_candidates | VERIFIED | `opencorporates.py` lines 129-135: `matches.sort(key=lambda m: fuzz.ratio(...), reverse=True)` then `matches = matches[:config.max_candidates_per_source]` |
| 11 | OpenCorporates lookup uses `brightdata_scrape()` (not direct httpx) | VERIFIED | `opencorporates.py` line 21: `from srmf.tools.brightdata_mcp import BrightDataError, brightdata_scrape`; line 73: `return await brightdata_scrape(url)` |
| 12 | Composite resolver chains GLEIF + OC + Yente in parallel, merging into EntityProfile with GLEIF-first priority | VERIFIED | `entity_resolver.py` line 103: `await asyncio.gather(...)`; lines 161-188: GLEIF-first merge; `EntityProfile` constructed |
| 13 | Resolver uses single OC match when unambiguous (exactly 1 result), never overwrites GLEIF | VERIFIED | `entity_resolver.py` line 180: `if len(oc_data.matches) == 1:` guard; line 184: `if not gleif_found:` guard |
| 14 | Resolver passes `oc_candidates` through on `EntityResolutionResult` for agent disambiguation | VERIFIED | `entity_resolver.py` lines 177-179: `oc_candidates = list(oc_data.matches)`; line 253: `oc_candidates=oc_candidates` in return; resolver tests assert `result.oc_candidates` |
| 15 | Resolver passes `gleif_candidates` through on `EntityResolutionResult` | PARTIAL | `entity_resolver.py` line 172: `gleif_candidates = list(gleif_data.candidates)` wired correctly; `EntityResolutionResult.gleif_candidates` field present — but all resolver tests use `_gleif_success()` which omits `candidates=[]`, so `result.gleif_candidates` is always `[]` in tests — passthrough is wired but untested with real data |
| 16 | Composite resolver sets resolution_depth correctly (lei > registry > name_only) | VERIFIED | `entity_resolver.py` lines 171, 188, 195: sets `"lei"`, `"registry"`, `"name_only"` based on available data; 3 dedicated tests pass |
| 17 | Composite resolver handles source failures gracefully and triggers web fallback for missing trigger fields | VERIFIED | `entity_resolver.py` lines 242-248: checks `web_fallback.trigger_fields`; sets `needs_web_fallback` and `web_fallback_fields`; test `test_resolve_entity_web_fallback_triggered` passes |
| 18 | `EntityResolutionResult` has `gleif_candidates` and `oc_candidates` fields | VERIFIED | `entity_resolver.py` lines 45-46: both fields declared; `model_fields` confirmed at runtime |
| 19 | Multiple OC candidates (len > 1) resolver behavior: profile.registry_id NOT set, all candidates passed through | PARTIAL | Code is correct (`len == 1` guard at line 180), but no test covers the negative case — no test passes 2+ OC matches and asserts `registry_id is None` |

**Score:** 17/19 truths verified (2 PARTIAL — wired but lacking test coverage)

### Required Artifacts

| Artifact | Min Lines | Actual Lines | Status | Details |
|----------|-----------|--------------|--------|---------|
| `srmf/conf/entity_resolution.json` | — | present | VERIFIED | Contains `thresholds`, `gleif_status_priority`, `web_fallback`, `orchestration_mode`, `max_candidates_per_source` |
| `srmf/tools/gleif.py` | — | 149 | VERIFIED | Exports `GleifLookupTool`; substantive `run()` with disambiguation and candidates list |
| `srmf/tools/yente.py` | — | present | VERIFIED | Exports `YenteMatchTool`; substantive `run()` with score filtering and `score_basis` extraction |
| `srmf/tools/opencorporates.py` | — | 144 | VERIFIED | Exports `OpenCorporatesLookupTool`; uses `brightdata_scrape()`; `/companies/country/` URL; dedup + fuzz ranking |
| `srmf/tools/entity_resolver.py` | — | 259 | VERIFIED | Exports `resolve_entity`, `EntityResolutionResult`; `gleif_candidates` and `oc_candidates` fields; GLEIF-first merge |
| `srmf/tools/brightdata_mcp.py` | — | 233 | VERIFIED | Exports `brightdata_scrape`, `brightdata_search`, `BrightDataError`; asyncio.Lock singleton; circuit breaker; normalization |
| `srmf/tools/entity_config.py` | — | present | VERIFIED | Exports `load_entity_resolution_config()`; imported by gleif, yente, entity_resolver |
| `srmf/tools/models.py` | — | present | VERIFIED | `GleifCandidate`, `GleifLookupData.candidates`, `ScreeningMatch`, `ScreeningResult`, `OcMatch` all present |
| `srmf/models.py` | — | present | VERIFIED | `EntityProfile` has `screening: ScreeningResult | None` field |
| `tests/test_gleif.py` | 80 | 181 | VERIFIED | 8 tests; covers GLEIF behaviors including parent resolution, disambiguation, config |
| `tests/test_yente.py` | 60 | 244 | VERIFIED | 10 tests covering all Yente behaviors including threshold filtering |
| `tests/test_opencorporates.py` | 50 | 256 | VERIFIED | 8 tests including `test_oc_parses_markdown_with_link_titles`, URL check, BrightDataError, max candidates |
| `tests/test_entity_resolver.py` | 100 | 820+ | VERIFIED | 21 tests; covers parallel execution, GLEIF-first, resolution_depth, web fallback, oc_candidates passthrough |
| `tests/test_brightdata_mcp.py` | 80 | 249 | VERIFIED | 21 tests across 5 classes: scrape, search, normalization, captcha, circuit breaker |
| `tests/fixtures/gleif_parent_response.json` | — | present | VERIFIED | GLEIF parent relationship API fixture |

### Key Link Verification

| From | To | Via | Status | Evidence |
|------|----|-----|--------|---------|
| `srmf/tools/gleif.py` | `srmf/http.py` | `fetch()` for GLEIF API calls | WIRED | Line 6: `from srmf.http import fetch`; line 63: `await fetch(...)` |
| `srmf/tools/gleif.py` | `srmf/conf/entity_resolution.json` | config-driven disambiguation and status priority | WIRED | Line 8: `from srmf.tools.entity_config import load_entity_resolution_config`; line 54: used in `run()` |
| `srmf/tools/yente.py` | `srmf/http.py` | `fetch()` for Yente POST API calls | WIRED | `from srmf.http import fetch`; `await fetch(...)` in `run()` |
| `srmf/tools/yente.py` | `srmf/conf/entity_resolution.json` | config-driven score thresholds | WIRED | `from srmf.tools.entity_config import load_entity_resolution_config`; used in `run()` |
| `srmf/tools/entity_resolver.py` | `srmf/tools/gleif.py` | `GleifLookupTool` instantiation and invocation | WIRED | Line 22: imported; line 97: `GleifLookupTool(http_client)` instantiated; line 104: called |
| `srmf/tools/entity_resolver.py` | `srmf/tools/yente.py` | `YenteMatchTool` instantiation and invocation | WIRED | Line 36: imported; line 98: instantiated; line 105: called |
| `srmf/tools/entity_resolver.py` | `srmf/tools/opencorporates.py` | `OpenCorporatesLookupTool` instantiation and invocation | WIRED | Line 35: imported; line 99: instantiated; line 106: called |
| `srmf/tools/entity_resolver.py` | `srmf/models.py` | `EntityProfile` construction and population | WIRED | Line 19: `from srmf.models import EntityProfile`; line 144: `profile = EntityProfile()` |
| `srmf/tools/opencorporates.py` | `srmf/tools/brightdata_mcp.py` | `brightdata_scrape()` in `_scrape_oc_search()` | WIRED | Line 21: `from srmf.tools.brightdata_mcp import BrightDataError, brightdata_scrape`; line 73: `return await brightdata_scrape(url)` |
| `srmf/tools/brightdata_mcp.py` | `srmf/config.py` | `BRIGHTDATA_MCP_URL`, `BRIGHTDATA_ENABLED`, `BRIGHTDATA_MAX_CONNECT_FAILURES` | WIRED | Lines 10-14: all three imported; used at lines 119, 155, 159 |
| `srmf/tools/brightdata_mcp.py` | `langchain_mcp_adapters` | `MultiServerMCPClient` for MCP connection | WIRED | Line 8: `from langchain_mcp_adapters.client import MultiServerMCPClient`; line 116: instantiated with `streamable_http` transport |
| `srmf/tools/entity_resolver.py` | `srmf/tools/models.py` | `ScreeningMatch`, `ScreeningResult` construction | WIRED | Lines 30-32: imported; lines 199-238: `ScreeningMatch` objects built, `ScreeningResult` assigned to `profile.screening` |

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|-------------|-------------|--------|---------|
| ENTY-01 | 02-01 | GLEIF LEI lookup returns legal entity data and registration status | SATISFIED | `GleifLookupTool.run()` implemented; returns `GleifLookupData` with `lei`, `legal_name`, `status`, `address`, `parent_lei`, `candidates`; 8 tests pass; REQUIREMENTS.md marked `[x]` |
| ENTY-02 | 02-01 | Yente fuzzy entity matching returns scored candidates from OpenSanctions | SATISFIED | `YenteMatchTool.run()` implemented; returns `YenteMatchData` with scored `YenteMatch` objects including `entity_id`, `score_basis`, `topics`, `datasets`; `ScreeningResult` attached to `EntityProfile.screening`; 10 tests pass; REQUIREMENTS.md marked `[x]` |
| ENTY-03 | 02-02, 02-03 | OpenCorporates lookup returns company registry data | SATISFIED | `OpenCorporatesLookupTool.run()` implemented; uses `brightdata_scrape()` (captcha bypass); `/companies/country/` URL; dedup + fuzz ranking; markdown title-attribute regex; 8 tests pass; REQUIREMENTS.md marked `[x]` |
| ENTY-04 | 02-02 | Composite entity resolution chains GLEIF -> Yente -> OpenCorporates -> web fallback | SATISFIED | `resolve_entity()` implemented; parallel `asyncio.gather`; GLEIF-first merge; `resolution_depth` set; `web_fallback` trigger logic; `gleif_candidates` and `oc_candidates` passed through; 21 resolver tests pass; REQUIREMENTS.md marked `[x]` |

No orphaned requirements. REQUIREMENTS.md traceability table shows all four ENTY requirements as "Complete" (lines 136-139).

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| None | — | — | — | — |

Scanned all five production modules (`brightdata_mcp.py`, `opencorporates.py`, `gleif.py`, `yente.py`, `entity_resolver.py`) for TODO, FIXME, NotImplementedError, empty returns, stub handlers. None found.

### Human Verification Required

None. All behaviors are covered by automated unit tests using mocked external services.

### Gaps Summary

Two PARTIAL truths, both in the category of new post-fix fields (`gleif_candidates`, `oc_candidates`) lacking assertion-level test coverage:

**Gap 1 — `gleif_candidates` passthrough untested:** The `_gleif_success()` factory in `test_entity_resolver.py` creates a `GleifLookupData` without populating `candidates=[]`, so every resolver test gets `result.gleif_candidates == []`. The wiring is correct in production code (`entity_resolver.py` line 172), but no test can catch a regression because no test asserts `result.gleif_candidates` is non-empty. Fix: add `candidates=[GleifCandidate(...)]` to the factory and a single assertion.

**Gap 2 — Multiple OC candidates negative case untested:** The resolver correctly skips setting `profile.registry_id` when OC returns more than one match (`len == 1` guard at line 180). But no resolver test exercises this path. Fix: add a test with `_oc_success(matches=[match1, match2])` asserting `result.profile.registry_id is None` and `len(result.oc_candidates) == 2`.

Neither gap blocks the functional goal (all 4 ENTY requirements are satisfied by the implementation), but both represent untested logic paths introduced by the post-execution fixes that were the subject of this re-verification.

---

_Verified: 2026-03-15T14:00:00Z_
_Verifier: Claude (gsd-verifier)_
_Covers: Plans 02-01, 02-02, 02-03 (re-verification after post-execution OC/resolver fixes)_
