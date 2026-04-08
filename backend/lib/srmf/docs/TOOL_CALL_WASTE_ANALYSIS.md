# Tool Call Waste Analysis

**Source:** `logs/foxconn_20260321_031650.log` (Foxconn, TW, Electronics)
**Run date:** 2026-03-21 03:17–04:11 (~54 min)
**Estimated waste:** ~15-16 external calls out of ~40-50 total (~30-35%)

## Fixed Issues

### F1. OC tool allowed LLM to override country (FIXED)

**What happened:** Identity agent called `opencorporates_lookup` 3 times — "Foxconn" (TW), "Hon Hai Precision Industry" (TW), "Foxconn" (empty country). TW has no OC data. Third call with empty country errored with "Invalid jurisdiction code".

**Root cause:** `OpenCorporatesLookupInput.country_code` was a free LLM parameter.

**Fix applied:** Country baked into tool at construction via `ToolDeps.supplier_country`. LLM can only provide `supplier_name`. Commits pending.

### F2. Budget did not cap BrightData search tools (FIXED)

**What happened:** `EXTERNAL_TOOL_NAMES` listed MCP-level names (`search_engine`, `search_engine_batch`) but agent-facing LangChain tools are named `brightdata_search`, `brightdata_batch_search`. Searches ran unbounded.

**Fix applied:** Updated `EXTERNAL_TOOL_NAMES` to use LangChain tool names. Removed MCP-level scrape names (agents don't call scrape tools directly — summarize wraps them).

---

## Open Issues — Identity Agent

### I1. WSJ page scraped for WRONG Foxconn entity

**Wasted:** 1 summarize call (= 1 scrape + 1 LLM summarization)

**What happened:** Agent summarized `https://www.wsj.com/market-data/quotes/TW/XTAI/2354/company-people` — extracting directors of Foxconn Technology Co., Ltd. (2354.TW), a subsidiary, not the parent Hon Hai Precision Industry Co., Ltd. (2317.TW). The agent even noted "Foxconn Technology Co., Ltd. (TWSE: 2354) is a subsidiary?" — but scraped anyway.

**Data quality impact:** Finding `foxconn_entity_identity_002` contains directors of the wrong entity.

**Prevention:** Prompt fix — "Verify the ticker/entity matches the target BEFORE scraping detail pages. If ambiguous, confirm identity first."

### I2. Yente screened same person under two names

**Wasted:** 1 yente_match call

**What happened:**
- `yente_match({'name': 'Tai Ming Kuo', 'country': 'TW', 'schema_': 'Person'})` → 0 matches
- `yente_match({'name': 'Terry Gou', 'country': 'TW', 'schema_': 'Person'})` → 0 matches

Agent already knew "Tai Ming Kuo (Terry Gou)" is the same person (12.48% beneficial owner). Yente does fuzzy matching, so the second call was redundant.

**Prevention:** Prompt fix — "When screening a person with known aliases, submit the most common/formal name only. Do not screen the same person under multiple name variants."

### I3. Budget exhaustion left directors unscreened (consequence of above)

**Impact:** 5 directors unscreened because budget (12) was exhausted. If issues F1 (3 wasted OC calls), I1 (1 wasted summarize), and I2 (1 wasted yente) were avoided, the agent would have had 5 more calls — enough to screen all remaining directors.

---

## Open Issues — Adverse Media Agent

### I4. Two empty batch searches before individual fallback

**Wasted:** 2 brightdata_batch_search calls

**What happened:**
- Batch 1: `brightdata_batch_search({'queries': ['Foxconn forced labor Taiwan', 'Foxconn environmental violation Taiwan', 'Foxconn corruption bribery Taiwan']})` → empty for all 3
- Batch 2: `brightdata_batch_search({'queries': ['Foxconn labor allegations', 'Foxconn environmental incident', 'Foxconn corruption scandal']})` → empty for all 3 again

Then individual `brightdata_search` calls succeeded with similar queries.

**Prevention:** Two options:
1. **Prompt fix:** "If `brightdata_batch_search` returns empty for all queries, immediately fall back to individual `brightdata_search`. Do not retry the batch."
2. **Tool investigation:** `brightdata_batch_search` may have a bug causing empty returns for certain query patterns — investigate why batch fails when individual succeeds.

### I5. summarize_batch on paywalled pages

**Wasted:** 1 summarize_batch call (partial — some URLs returned content)

**What happened:** First batch summarized labourreview.org, chinalaborwatch.org, bbc.com — all returned "Page had no usable content". BBC and CNBC are paywalled. Agent eventually used search-result snippets as evidence anyway.

**Prevention:** Prompt fix — "Do not scrape/summarize URLs from paywalled domains (bbc.com, wsj.com, cnbc.com, ft.com, nytimes.com, etc.). Use search result snippets from these sources directly."

### I6. Searched for "Foxconn official website"

**Wasted:** 1 brightdata_search call

**What happened:** Agent searched `brightdata_search({'query': 'Foxconn official website'})` despite foxconn.com/honhai.com already being known from the identity agent's findings in the store.

**Prevention:** Prompt fix — "Check existing findings and entity profile for known URLs before searching for the company website."

---

## Open Issues — Disclosure Agent

### I7. Duplicate check_modern_slavery calls

**Wasted:** 1 check_modern_slavery call

**What happened:**
- `check_modern_slavery({'name': 'Foxconn'})` → no statement found
- `check_modern_slavery({'name': 'Hon Hai Technology Group'})` → no statement found

Agent already knew Foxconn = Hon Hai. One call with the legal name would suffice.

**Prevention:** Prompt fix — "Call `check_modern_slavery` once with the legal entity name. Do not retry with trade names or aliases."

### I8. Six summarize calls on foxconn.com subpages

**Wasted:** ~3 excess summarize calls

**What happened:** Agent scraped:
1. `foxconn.com/en-us/` — homepage (just nav links, low value)
2. `foxconn.com/en-us/CSR/supply-chain-management-report` — landing page for PDF download
3. `image.honhai.com/reports/CSR/supplier/2024年供應商責任報告書_英文_0804.pdf` — actual PDF
4. `foxconn.com/en-us/CSR/third-party-audit-summary-report` — audit report
5. `foxconn.com/en-us/CSR/social-responsibility-implementation` — implementation page (richest content)
6. `foxconn.com/en-us/CSR/esg-policy-documents` — ESG policies

The homepage and download landing page were low-value scrapes. The social-responsibility-implementation page contained most of the needed data.

**Prevention:** Prompt fix — "For company CSR/ESG research, prioritize the most detailed policy or implementation page. Skip homepages and download landing pages."

---

## Open Issues — Scoring Agent

### I9. save_scoring_outcome schema failure and retry

**Wasted:** 1 failed tool call + LLM retry tokens

**What happened:** First `save_scoring_outcome` failed with Pydantic validation: "Input should be a valid dictionary" for `indicators_fired` entries. Agent passed indicator IDs as strings instead of objects. Succeeded on second attempt.

**Prevention:** Improve tool description to include example of expected `indicators_fired` format: `{"T1_NO_LEI": [{"indicator_id": "T1_NO_LEI", "points": 5, ...}]}`.

---

## Open Issues — Narrative Agent

### I10. Duplicate get_findings call

**Wasted:** 1 get_findings call (internal, not budget-impacting but adds latency)

**What happened:** Narrative agent called `get_findings({})` despite scoring agent having already fetched the same data. Findings hadn't changed.

**Prevention:** Pass findings forward in graph state so downstream agents don't re-fetch.

### I11. render_report schema failure and retry

**Wasted:** 1 failed tool call + LLM retry tokens

**What happened:** First `render_report` failed — missing `traffic_light`, `narrative` fields; extra `theme`/`assessment` fields not permitted. Succeeded on second attempt.

**Prevention:** Improve tool description with expected `theme_assessments` format.

---

## Priority Matrix

| Priority | Issues | Impact | Fix Type |
|----------|--------|--------|----------|
| **Done** | F1, F2 | ~5 calls saved | Code fix |
| **High** | I1, I2, I4 | ~4 calls saved, data quality | Prompt fix |
| **Medium** | I5, I6, I7, I8 | ~5 calls saved | Prompt fix |
| **Low** | I9, I10, I11 | ~2 calls + latency | Tool description |

**Total preventable waste:** ~16 external calls per run if all issues addressed.
