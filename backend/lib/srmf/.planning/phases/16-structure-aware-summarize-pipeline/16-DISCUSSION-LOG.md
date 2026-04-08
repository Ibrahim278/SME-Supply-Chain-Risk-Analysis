# Phase 16: Structure-aware Summarize Pipeline - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-26
**Phase:** 16-structure-aware-summarize-pipeline
**Areas discussed:** HTML acquisition, Scope boundary, Input contract, Ranking approach, Output migration, Batch tool impact, Boilerplate removal, Testing approach, Evidence budget, Extraction prompt design, Observability hooks, Embedding task instructions, PDF integration, Confidence scoring, Answers field semantics, Cache structure, Module structure, Scrape interface change, Backward compat for links, Extraction LLM model, HTML fallback trigger, New model locations, Broken heading hierarchy, BrightData provider wiring, Short content bypass, paragraph_pack fate, LLM parse failure handling, Existing test migration, Settings vs hardcoded, Section content scope, Vague anchor handling, Link dedup strategy

---

## Round 1

### HTML Acquisition

| Option | Description | Selected |
|--------|-------------|----------|
| HTML-first + md fallback | Add scrape_as_html to scrape layer. Use HTML for DOM parsing when available, fall back to existing markdown path. One MCP call per URL. | ✓ |
| Markdown-only heuristic | Parse structure from markdown using heading patterns. No scrape layer changes. Simpler but loses DOM semantics. | |
| Dual-scrape both formats | Fetch both HTML and markdown per URL. Maximum flexibility but double the scrape cost. | |

**User's choice:** HTML-first + md fallback
**Notes:** Aligns with spec's "prefer HTML/DOM as source of truth"

### Scope Boundary

| Option | Description | Selected |
|--------|-------------|----------|
| All in Phase 16 | One phase, multiple plans. Planner breaks into 4-6 ordered plans. Clean before/after boundary. | ✓ |
| Split into 2 phases | Phase 16: parsing + ranking. Phase 17: prompt + output + tests. Smaller chunks but temporary incomplete state. | |
| Split into 3+ phases | Maximum granularity. High overhead for a single tool refactor. | |

**User's choice:** All in Phase 16
**Notes:** Spec modifies one tool — splitting creates artificial seams.

### Input Contract

| Option | Description | Selected |
|--------|-------------|----------|
| Via ToolDeps/RunContext | Read supplier identity from run-scoped context. Keeps SummarizeInput simple. Matches v2.0 provider pattern. | ✓ |
| Add to SummarizeInput | Explicit fields on input model. Agent LLM must pass them each call. | |
| Optional input + ToolDeps fallback | Optional fields with fallback. Dual source of truth. | |

**User's choice:** Via ToolDeps/RunContext
**Notes:** Supplier identity is run-level context, not per-invocation data.

### Ranking Approach

| Option | Description | Selected |
|--------|-------------|----------|
| Full hybrid, hardcoded weights | All scoring signals from start. Hardcoded weights, tuned via code. | ✓ |
| Embedding + lexical first | Two signals only. Add boosts later. | |
| Full hybrid, configurable weights | All signals with weights in config. | |

**User's choice:** Full hybrid, hardcoded weights
**Notes:** Supplier-context improvement is the key differentiator — shipping without it defeats the purpose.

---

## Round 2

### Output Migration

| Option | Description | Selected |
|--------|-------------|----------|
| Extend SummarizeData | Add evidence_used, relevant_links, answers, gaps, extraction_confidence as optional fields. Zero breaking changes. | ✓ |
| New ExtractionResult + adapter | Clean new model with adapter shim. Two models to maintain. | |
| Replace SummarizeData entirely | Breaking change — all callers updated at once. | |

**User's choice:** Extend SummarizeData
**Notes:** Existing summary + links stay populated. No adapter needed.

### Batch Tool Impact

| Option | Description | Selected |
|--------|-------------|----------|
| Batch stays markdown | Uses markdown fallback path. Keeps batch MCP efficiency. | ✓ |
| Batch calls single scrape per URL | Full HTML pipeline per URL. Consistent but loses batch efficiency. | |
| You decide | Let Claude choose. | |

**User's choice:** Batch stays markdown
**Notes:** BrightData MCP's scrape_batch only returns markdown — no HTML batch equivalent.

### Boilerplate Removal

| Option | Description | Selected |
|--------|-------------|----------|
| Combined: main-content + tag removal | Try main/article/[role=main] first, tag-based removal fallback. BeautifulSoup4. | ✓ |
| Tag-based removal only | Remove known boilerplate tags. Simpler. | |
| You decide | Let Claude choose. | |

**User's choice:** Combined approach with BeautifulSoup4

### Testing Approach

| Option | Description | Selected |
|--------|-------------|----------|
| Synthetic + real snippets | Synthetic fixtures for unit tests. 2-3 trimmed real snippets for regression. Quality assertions. | ✓ |
| All synthetic fixtures | Maximum control. May miss edge cases. | |
| Record live scrapes | Most realistic but large. | |

**User's choice:** Synthetic + real snippets

---

## Round 3

### Evidence Budget

| Option | Description | Selected |
|--------|-------------|----------|
| Moderate: 10/15/5k | Top 10 sections, 15 links, 5k max section. ~15-20k chars typical. | ✓ |
| Conservative: 5/10/3k | Lower cost, highly selective. | |
| You decide | Start moderate, adjust. | |

**User's choice:** Moderate

### Extraction Prompt Design

| Option | Description | Selected |
|--------|-------------|----------|
| Structured markdown + IDs | Sections as markdown with ID headers. Links as reference table. LLM cites IDs. | ✓ |
| JSON evidence bundle | Full JSON objects. Verbose. | |
| You decide | Let Claude design. | |

**User's choice:** Structured markdown + IDs

### Observability Hooks

| Option | Description | Selected |
|--------|-------------|----------|
| Standard logging | logger.info() for key metrics, logger.debug() for details. | ✓ |
| Typed EventSink events | New event dataclasses. More code. | |
| You decide | Let Claude choose. | |

**User's choice:** Standard logging

### Embedding Task Instructions

| Option | Description | Selected |
|--------|-------------|----------|
| Claude's discretion | Verify support, add if available. Implementation detail. | ✓ |
| Always add task prefixes | Mandate prefixes regardless. | |
| No task instructions | Keep simple. | |

**User's choice:** Claude's discretion

---

## Round 4

### PDF Integration

| Option | Description | Selected |
|--------|-------------|----------|
| Through markdown fallback | PDF text fed into markdown section parser. | ✓ |
| Stay as raw content | Keep current behavior. | |
| You decide | Let Claude choose. | |

**User's choice:** Through markdown fallback

### Confidence Scoring

| Option | Description | Selected |
|--------|-------------|----------|
| LLM + heuristic floor | LLM self-assesses. Floor: <2 sections = medium, 0 = low. | ✓ |
| LLM self-assessment only | Trust LLM. May be overconfident. | |
| Heuristic only | Section count, scores. No LLM judgment. | |

**User's choice:** LLM + heuristic floor

### Answers Field Semantics

| Option | Description | Selected |
|--------|-------------|----------|
| Keep, LLM populates freely | Natural sub-answer keys. Returns {} if nothing. | ✓ |
| Drop the field | Summary is sufficient. | |
| You decide | Let Claude decide. | |

**User's choice:** Keep, LLM populates freely

### Cache Structure

| Option | Description | Selected |
|--------|-------------|----------|
| Cache raw content only | Cache scrape, re-parse each time. | |
| Cache section records + embeddings | Full structured cache. Avoids re-parsing and re-embedding. | ✓ |
| Remove page_cache entirely | No caching. URLs rarely revisited. | |

**User's choice:** Cache section records + embeddings
**Notes:** User chose against recommendation (cache raw content only). Full structured cache preferred.

---

## Round 5

### Module Structure

| Option | Description | Selected |
|--------|-------------|----------|
| Separate modules | page_parser.py, evidence_ranker.py alongside summarize.py. | ✓ |
| All in summarize.py | One file. Could grow to 600-800+ lines. | |
| Subpackage srmf/tools/summarize/ | Package with __init__.py. | |

**User's choice:** Separate modules

### Scrape Interface Change

| Option | Description | Selected |
|--------|-------------|----------|
| New scrape_url_html() | Parallel function. Calls scrape_as_html. Same domain tracking. | ✓ |
| Typed ScrapeResult return | Dataclass with format field. Breaking change. | |
| You decide | Let Claude design. | |

**User's choice:** New scrape_url_html()

### Backward Compat for Links

| Option | Description | Selected |
|--------|-------------|----------|
| Populate both | links mapped from relevant_links. Zero breakage. | |
| Deprecate links field | links empty. New callers use relevant_links only. Agent prompts updated. | ✓ |
| Make links computed property | Auto-maps from relevant_links. | |

**User's choice:** Deprecate links field
**Notes:** User chose against recommendation (populate both). Cleaner but requires agent prompt updates. Follow-up confirmed: agent prompt updates included in Phase 16 scope.

### Extraction LLM Model

| Option | Description | Selected |
|--------|-------------|----------|
| Keep summarize_llm | Already configurable via env var. No new config. | ✓ |
| New extraction LLM config | Separate EXTRACTION_LLM_MODEL. Adds complexity. | |
| You decide | Let Claude choose. | |

**User's choice:** Keep summarize_llm

---

## Round 6

### HTML Fallback Trigger

| Option | Description | Selected |
|--------|-------------|----------|
| 0 sections after parsing | Parse HTML, if 0 sections fall back to markdown. Parser is quality gate. | ✓ |
| Content node count < 3 | Heuristic before parsing. Earlier detection. | |
| You decide | Let Claude define. | |

**User's choice:** 0 sections after parsing

### New Model Locations

| Option | Description | Selected |
|--------|-------------|----------|
| srmf/tools/models.py | Follow existing convention. All models in one file. | ✓ |
| New page_models.py | Dedicated file. | |
| In page_parser.py | Co-located with parser. | |

**User's choice:** srmf/tools/models.py

### Broken Heading Hierarchy

| Option | Description | Selected |
|--------|-------------|----------|
| Normalize boundaries | Any heading = section boundary. heading_path tracks actual level. | ✓ |
| Accept as-is | Use exact heading levels. Gaps produce deep nesting. | |
| You decide | Let Claude handle. | |

**User's choice:** Normalize boundaries

### BrightData Provider Wiring

| Option | Description | Selected |
|--------|-------------|----------|
| New scrape_html() method | Parallel to scrape(). Calls scrape_as_html MCP tool. | ✓ |
| Format param on scrape() | scrape(url, format='html'). One method. | |
| You decide | Let Claude choose. | |

**User's choice:** New scrape_html() method

---

## Round 7

### Short Content Bypass

| Option | Description | Selected |
|--------|-------------|----------|
| Parse all, skip ranking for short | Always parse into sections. <10k: include ALL sections without ranking. Long: rank and select top-N. | ✓ |
| Always parse and rank | Full pipeline for all. Unnecessary embedding cost for short pages. | |
| Keep short bypass | Short <10k straight to LLM as today. Two code paths. | |

**User's choice:** Parse all, skip ranking for short

### paragraph_pack Fate

| Option | Description | Selected |
|--------|-------------|----------|
| Replace everywhere, delete it | Markdown section parser becomes universal. paragraph_pack() is dead code. | ✓ |
| Keep for batch only | Batch keeps paragraph_pack. Two parsing paths. | |
| You decide | Let Claude decide. | |

**User's choice:** Replace everywhere, delete it

### LLM Parse Failure Handling

| Option | Description | Selected |
|--------|-------------|----------|
| Lenient parsing + defaults | Parse available fields, fill missing with defaults. No retry. | ✓ |
| Strict parsing + retry | Validate all fields. Retry once on failure. | |
| Lenient + degraded flag | Parse + fill defaults + set degraded flag. | |

**User's choice:** Lenient parsing + defaults

### Existing Test Migration

| Option | Description | Selected |
|--------|-------------|----------|
| Update in place | Delete removed function tests. Update changed behavior. Add new tests. New test files for new modules. | ✓ |
| Rewrite test file | Fresh start. Risk losing coverage. | |
| Keep old + add new | Duplicate coverage. | |

**User's choice:** Update in place

---

## Round 8

### Settings vs Hardcoded

| Option | Description | Selected |
|--------|-------------|----------|
| Core in Settings, details hardcoded | evidence_max_sections/links/chars, summarize_short_threshold in SrmfSettings. Weights/selectors hardcoded. Remove unused page_chunk_size/page_retrieval_top_k. | ✓ |
| All hardcoded | Simple. No new settings. | |
| All in Settings | Full configurability. | |

**User's choice:** Core in Settings, details hardcoded

### Section Content Scope

| Option | Description | Selected |
|--------|-------------|----------|
| All elements + table conversion | Paragraphs, lists, tables (pipe-delimited), blockquotes, short pre/code. Tables high-value for risk data. | ✓ |
| Paragraphs + lists only | Clean but misses tables with critical risk data. | |
| You decide | Let Claude determine. | |

**User's choice:** All elements + table conversion

### Vague Anchor Handling

| Option | Description | Selected |
|--------|-------------|----------|
| Hardcoded list, full-match | ~10-15 known vague phrases. Full anchor match only. | ✓ |
| Short anchor length penalty | Penalize <15 chars. False positives on legitimate short anchors. | |
| You decide | Let Claude define. | |

**User's choice:** Hardcoded list, full-match

### Link Dedup Strategy

| Option | Description | Selected |
|--------|-------------|----------|
| Dedup by href, keep best | One LinkRecord per URL. Keep richest context occurrence. | ✓ |
| Keep all occurrences | Each scored independently. Wastes evidence budget. | |
| Dedup by href, merge contexts | Merge anchor texts and contexts. Complex. | |

**User's choice:** Dedup by href, keep best

---

## Claude's Discretion

- Embedding task instruction prefixes (verify model support, add if available)
- Exact ranking weight values
- Exact boilerplate CSS selector patterns
- Exact vague anchor phrase list
- Section ID format
- Link same-domain detection logic
- Table-to-text conversion format details
- LLM extraction system prompt wording
- Error message phrasing
- BeautifulSoup4 parser configuration
- Cache serialization format

## Deferred Ideas

None — discussion stayed within phase scope
