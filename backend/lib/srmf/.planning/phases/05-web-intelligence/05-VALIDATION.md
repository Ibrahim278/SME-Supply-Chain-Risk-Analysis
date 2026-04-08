---
phase: 5
slug: web-intelligence
status: complete
nyquist_compliant: true
wave_0_complete: true
created: 2026-03-17
updated: 2026-03-17
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.0+ with pytest-asyncio (asyncio_mode=auto) |
| **Config file** | pytest.ini |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_brightdata_search.py tests/test_summarize.py tests/test_source_catalog.py tests/test_batch_tools.py -x --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -x --tb=short` |
| **Integration tests** | `.venv/bin/python -m pytest tests/test_web_intelligence_integration.py -m integration -x --tb=short -s` |
| **Show output** | Add `-s --show-output` to any command |
| **Actual runtime** | 1.6 seconds (52 unit tests) |

---

## Sampling Rate

- **After every task commit:** Run quick run command
- **After every plan wave:** Run full suite command
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 2 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 05-01-01 | 01 | 1 | WEBX-01 | unit | `.venv/bin/python -m pytest tests/test_brightdata_search.py -x` | ✅ | ✅ green |
| 05-01-02 | 01 | 1 | WEBX-02 | unit | `.venv/bin/python -m pytest tests/test_brightdata_mcp.py -x` | ✅ | ✅ green |
| 05-01-03 | 01 | 1 | WEBX-03 | unit | `.venv/bin/python -m pytest tests/test_summarize.py -x` | ✅ | ✅ green |
| 05-01-04 | 01 | 1 | WEBX-05 | unit | `.venv/bin/python -m pytest tests/test_brightdata_search.py tests/test_summarize.py -k tier -x` | ✅ | ✅ green |
| 05-02-01 | 02 | 1 | WEBX-04 | unit | `.venv/bin/python -m pytest tests/test_source_catalog.py -x` | ✅ | ✅ green |
| 05-02-02 | 02 | 1 | WEBX-05 | unit | `.venv/bin/python -m pytest tests/test_source_catalog.py -k tier -x` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Requirement Coverage Detail

### WEBX-01: BrightData search returns ranked results
- `test_brightdata_search.py::test_search_returns_ranked_results` — structured SearchHit list
- `test_brightdata_search.py::test_search_no_results` — empty results handling
- `test_brightdata_search.py::test_search_brightdata_error` — error propagation
- `test_brightdata_search.py::test_search_geo_location_passed` — geo forwarding
- `test_brightdata_search.py::test_search_engine_parameter` — engine forwarding
- `test_brightdata_search.py::test_batch_search_returns_per_query_results` — batch variant

### WEBX-02: BrightData scrape extracts page content
- `test_summarize.py::test_short_content_direct_to_llm` — scrape -> short pipeline
- `test_summarize.py::test_long_content_chunks_and_retrieves` — scrape -> long pipeline
- `test_summarize.py::test_scrape_failure_returns_error` — scrape error handling
- `test_summarize.py::test_pdf_fallback_on_thin_content` — PDF fallback on thin BrightData
- `test_summarize.py::test_pdf_fallback_success` — PDF extraction via pypdf
- `test_batch_tools.py::test_batch_summarize_multiple_urls` — batch scrape path
- `test_batch_tools.py::test_batch_fallback_on_batch_error` — batch -> individual fallback

### WEBX-03: summarize_page extracts risk-relevant evidence via LLM
- `test_summarize.py::test_short_content_direct_to_llm` — short path to LLM
- `test_summarize.py::test_long_content_chunks_and_retrieves` — chunk+embed+cosine+LLM
- `test_summarize.py::test_llm_extracts_links` — structured JSON with PageLinks
- `test_summarize.py::test_llm_returns_invalid_json` — fallback on bad JSON
- `test_summarize.py::test_no_risk_content_found` — empty summary handling
- `test_summarize.py::test_min_content_threshold` — minimum content check
- `test_summarize.py::test_page_cache_reuse` — page cache persist/fetch
- `test_summarize.py::test_no_llm_returns_raw_excerpt` — no-LLM fallback
- `test_summarize.py::test_paragraph_pack_basic` — chunking algorithm
- `test_summarize.py::test_paragraph_pack_oversized_paragraph` — sentence splitting

### WEBX-04: Source catalog routes to country-specific sources
- `test_source_catalog.py::test_discovery_mode_no_category` — list categories
- `test_source_catalog.py::test_discovery_mode_with_country` — country-specific categories
- `test_source_catalog.py::test_lookup_sanctions_screening` — global sources with tiers
- `test_source_catalog.py::test_lookup_country_sources` — country sources (DIFE)
- `test_source_catalog.py::test_lookup_with_tips` — general_tips
- `test_source_catalog.py::test_lookup_with_certifications` — certifications (GOTS)
- `test_source_catalog.py::test_fuzzy_category_match` — fuzzy matching
- `test_source_catalog.py::test_unknown_country_code_returns_empty` — graceful degradation
- `test_source_catalog.py::test_malformed_country_code_returns_empty` — robustness

### WEBX-05: Web evidence tiered by domain trust
- `test_brightdata_search.py::test_search_tier_tagging` — reuters.com -> tier 3
- `test_brightdata_search.py::test_search_tier4_unknown_domain` — unknown -> tier 4
- `test_brightdata_search.py::test_batch_search_tier_tagging` — treasury.gov -> tier 1
- `test_summarize.py::test_tier_tagging_from_url` — summarize tier tagging
- `test_summarize.py::test_tier4_unknown_domain` — summarize tier 4
- `test_batch_tools.py::test_batch_tier_tagging` — batch summarize tier tagging

---

## Wave 0 Requirements

- [x] `tests/test_brightdata_search.py` — 10 tests covering WEBX-01, WEBX-05
- [x] `tests/test_summarize.py` — 20 tests covering WEBX-02, WEBX-03, WEBX-05
- [x] `tests/test_source_catalog.py` — 13 tests covering WEBX-04
- [x] `tests/test_batch_tools.py` — 9 tests covering batch search, batch summarize, registry
- [x] `.venv/bin/pip install numpy pypdf` — dependencies installed
- [x] `requirements.txt` updated with numpy, pypdf

---

## Manual-Only Verifications

*All phase behaviors have automated verification.*

Integration tests (`tests/test_web_intelligence_integration.py`, 8 tests) provide live verification against BrightData + OpenRouter APIs when run with `-m integration`.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 15s (actual: 1.6s)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** complete

---

## Validation Audit 2026-03-17

| Metric | Count |
|--------|-------|
| Requirements audited | 5 (WEBX-01 through WEBX-05) |
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
| Total tests | 52 unit + 8 integration |
