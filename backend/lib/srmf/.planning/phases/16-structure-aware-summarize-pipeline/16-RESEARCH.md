# Phase 16: Structure-aware Summarize Pipeline - Research

**Researched:** 2026-03-26
**Domain:** HTML parsing, structured evidence extraction, hybrid ranking, LLM extraction prompts
**Confidence:** HIGH

## Summary

Phase 16 replaces the naive long-page RAG path (paragraph_pack -> embed -> cosine top-k) in SummarizeTool with a structure-aware evidence extraction pipeline. The existing codebase is well-structured with clear separation of concerns: SummarizeTool orchestrates, scrape.py acquires content, models.py defines I/O types, and brightdata.py/brightdata_mcp.py handle MCP communication. The refactoring target is well-contained.

The primary new dependency is BeautifulSoup4 (4.14.3), which is NOT currently installed but is a mature, zero-dependency (with html.parser backend) library. Two new modules will be created: `page_parser.py` for HTML/markdown section and link parsing, and `evidence_ranker.py` for hybrid scoring. The existing summarize.py stays as the orchestrator. The existing embedding infrastructure (qwen3-embedding-8b via OpenRouter) supports task instruction prefixes for queries (`Instruct: {task}\nQuery: {text}`) but not for documents, which aligns with the ranking architecture.

**Primary recommendation:** Implement as an incremental refactor of summarize.py with two new supporting modules, adding beautifulsoup4 to dependencies. The SummarizeBatchTool reuses the markdown fallback parser. Agent prompt updates for adverse_media and identity agents are minor wording changes to reference `relevant_links` instead of `links`.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** HTML-first via BrightData `scrape_as_html`, markdown fallback when HTML is unavailable or degraded. One MCP call per URL in the normal path.
- **D-02:** New `scrape_url_html()` function in `scrape.py`, parallel to existing `scrape_url()`. Calls `scrape_as_html`. Same domain tracking and circuit breaker. Existing markdown path untouched.
- **D-03:** New `scrape_html()` method on BrightData provider (`srmf/providers/brightdata.py`), parallel to existing `scrape()`. Calls `scrape_as_html` MCP tool. `NullBrightDataClient` gets matching method. Module-level `brightdata_scrape_html()` wrapper in `brightdata_mcp.py`.
- **D-04:** HTML fallback trigger: if HTML section parser produces 0 sections (empty after boilerplate removal), fall back to markdown path. Parser itself is the quality gate. Parsing is fast.
- **D-05:** Combined approach: try main-content extraction first (`<main>`, `<article>`, `[role=main]`). If found, parse only within it. If not found, do tag-based removal (`<nav>`, `<header>`, `<footer>`, `<aside>`, cookie/banner/social/share/newsletter class patterns) on full document.
- **D-06:** Use BeautifulSoup4 with `html.parser` backend. Already in dependency tree via langchain ecosystem. Easy CSS selector API.
- **D-07:** Normalize heading boundaries: any heading tag (h1-h6) = section boundary. heading_path tracks nesting by actual level. No attempt to "fix" broken hierarchy (h1->h4->h2).
- **D-08:** Pages with no headings: treat entire main content as single section, or split on paragraph boundaries if content exceeds max section size (5k chars).
- **D-09:** Section text includes all text-bearing HTML elements: paragraphs, lists, tables (converted to pipe-delimited text), blockquotes, short pre/code blocks (<500 chars). Longer pre/code blocks excluded (likely source code). Tables are high-value for risk data (sanctions lists, board members, financials).
- **D-10:** Max section size: 5k chars. Oversized sections sub-split at paragraph boundaries while preserving heading metadata.
- **D-11:** PDF text flows through the markdown fallback parser. Picks up headings if present, falls back to paragraph boundaries if not.
- **D-12:** `paragraph_pack()` deleted entirely. Markdown section parser replaces it everywhere, including the batch tool's markdown path.
- **D-13:** Extract links from HTML DOM with context: href, anchor_text, surrounding_text, nearest_heading, heading_path, rel attributes, is_same_domain, source_section_id.
- **D-14:** Fallback: extract markdown links and infer nearby section/context from markdown path.
- **D-15:** Filter junk links: javascript:, empty anchors, mailto:, tel:, pure fragment links unless clearly useful, repeated nav/footer links.
- **D-16:** Vague anchor detection: hardcoded list of ~10-15 known vague phrases ("learn more", "click here", "read more", etc.). Full-match only -- "Click here to view SEC filing" is NOT vague because it has substantive text beyond the phrase.
- **D-17:** Link deduplication: dedup by normalized href, keep the occurrence with the richest surrounding context (longest surrounding_text + most specific anchor).
- **D-18:** Full hybrid scoring from the start with hardcoded weights. All signals: embedding similarity, lexical overlap, heading boost, exact supplier name hits, country/sector hits, risk-keyword hits, boilerplate down-ranking.
- **D-19:** Separate ranking tracks for sections and links, then merge. Top N sections + top M links.
- **D-20:** Short content optimization: always parse into sections. Content <10k chars total: include ALL sections without running embedding/ranking. Long content: rank and select top-N/M.
- **D-21:** Supplier context (name, country, sector) read from ToolDeps/RunContext, not added to SummarizeInput. Supplier identity is run-level context, not per-invocation data. Matches v2.0 provider pattern.
- **D-22:** Extend SummarizeData in-place with optional new fields: `evidence_used`, `relevant_links`, `answers`, `gaps`, `extraction_confidence`. Existing `summary` field stays and is always populated.
- **D-23:** Deprecate `SummarizeData.links` field. New callers use `relevant_links` only. Agent prompts (adverse_media, identity) updated in Phase 16 to read `relevant_links`.
- **D-24:** `answers` dict: kept, LLM populates freely with natural sub-answer keys from extraction goal. Returns `{}` if nothing to break down.
- **D-25:** Structured markdown with section IDs for the evidence bundle. Sections as `## [S-03] Heading Path > Subheading` followed by text. Links as a reference table. LLM cites IDs in structured JSON response.
- **D-26:** Evidence budget: moderate -- top 10 sections, top 15 links, max 5k chars per section. 50k LLM safety limit stays.
- **D-27:** Keep using `summarize_llm` (already configurable via `SUMMARIZE_LLM_MODEL` env var). No separate extraction model config.
- **D-28:** LLM parse failure: lenient parsing with defaults. Parse available fields, fill missing with defaults (empty lists, "low" confidence). `summary` is the only field where absence triggers raw text fallback. No retry on malformed JSON.
- **D-29:** LLM self-assessment with heuristic floor. LLM provides confidence in JSON output. Heuristic floor: <2 relevant sections caps at medium, 0 relevant sections forces low. Prevents hallucinated high-confidence from sparse pages.
- **D-30:** SummarizeBatchTool stays markdown-only. Uses the markdown fallback path of the new pipeline (markdown section parser, not paragraph_pack). Still gets improved section parsing and ranking, just misses HTML DOM features. Keeps batch MCP efficiency.
- **D-31:** Full structured cache: cache section records + embeddings in page_cache to avoid re-parsing and re-embedding on repeat visits within a run.
- **D-32:** Separate modules alongside summarize.py: `srmf/tools/page_parser.py` (HTML and markdown parsing into SectionRecord/LinkRecord), `srmf/tools/evidence_ranker.py` (hybrid scoring and evidence selection). `summarize.py` stays as the tool orchestrator (scrape -> parse -> rank -> extract via LLM).
- **D-33:** Core pipeline params added to SrmfSettings: `evidence_max_sections` (10), `evidence_max_links` (15), `evidence_max_section_chars` (5000), `summarize_short_threshold` (10000). Remove unused `page_chunk_size` and `page_retrieval_top_k`.
- **D-34:** Ranking weights, boilerplate CSS selectors, vague anchor list: hardcoded constants. No runtime configurability for implementation details.
- **D-35:** Standard logging (`logger.info()` for key metrics: source format, section count, link count; `logger.debug()` for ranking scores and details). No new typed EventSink events.
- **D-36:** SectionRecord, LinkRecord, RankedEvidence, PageMetadata models in `srmf/tools/models.py` following existing convention. All Pydantic models in one file.
- **D-37:** Synthetic HTML/markdown fixtures for unit tests (heading parsing, link extraction, boilerplate removal, ranking). 2-3 trimmed real-page snippets (anonymized) for regression/integration tests.
- **D-38:** Update existing test_summarize.py in place: delete tests for removed functions (paragraph_pack), update for changed behavior, add new test functions. New test files: `test_page_parser.py`, `test_evidence_ranker.py`.

### Claude's Discretion
- Embedding task instruction prefixes (verify if qwen3-embedding-8b supports them via OpenRouter; add if supported, skip if not)
- Exact ranking weight values (embedding=0.4, lexical=0.2, heading=0.15, entity_match=0.15, boilerplate_penalty=0.1 as starting point)
- Exact boilerplate CSS selector patterns
- Exact vague anchor phrase list
- Section ID format (S-01, L-01 etc.)
- Link same-domain detection logic (compare against scraped page's domain)
- Table-to-text conversion format details
- LLM extraction system prompt exact wording
- Error message phrasing
- BeautifulSoup4 parser configuration details
- Cache serialization format for section records

### Deferred Ideas (OUT OF SCOPE)
None -- discussion stayed within phase scope

</user_constraints>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| beautifulsoup4 | 4.14.3 | HTML DOM parsing, boilerplate removal, section/link extraction | Industry standard Python HTML parser. CSS selector API. html.parser backend needs zero C extensions. |
| numpy | 2.4.3 (installed) | Cosine similarity, embedding array operations | Already used by existing summarize pipeline |
| pydantic | >=2.0 (installed) | SectionRecord, LinkRecord, RankedEvidence, PageMetadata models | Project convention: all tool models are Pydantic with ConfigDict(extra="forbid") |
| langchain-openai | >=0.2 (installed) | OpenAIEmbeddings for qwen3-embedding-8b via OpenRouter | Already used for embedding generation in current pipeline |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| re (stdlib) | -- | Markdown heading parsing, link extraction regex | Markdown fallback path parsing |
| html.parser (stdlib) | -- | BeautifulSoup4 backend | Default parser, no external dependency |
| urllib.parse (stdlib) | -- | URL normalization, same-domain detection, link filtering | Link extraction and deduplication |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| BeautifulSoup4 | lxml | Faster but requires C dependency; bs4 is simpler, already sufficient |
| BeautifulSoup4 | html5lib | More lenient parsing but significantly slower; html.parser is adequate |
| Custom lexical scoring | rapidfuzz | Overkill for token overlap; simple set intersection is sufficient |

**Installation:**
```bash
.venv/bin/pip install beautifulsoup4>=4.12
```

Add to `pyproject.toml` dependencies:
```toml
"beautifulsoup4>=4.12",
```

**Version verification:** beautifulsoup4 4.14.3 is latest on PyPI as of 2026-03-26. numpy 2.4.3 already installed. No version conflicts expected.

## Architecture Patterns

### Recommended Module Structure
```
srmf/tools/
    page_parser.py       # HTML + markdown -> SectionRecord[] + LinkRecord[]
    evidence_ranker.py   # Hybrid scoring + evidence selection
    summarize.py         # Orchestrator: scrape -> parse -> rank -> extract -> result
    models.py            # + SectionRecord, LinkRecord, RankedEvidence, PageMetadata, RelevantLink, EvidenceItem
    scrape.py            # + scrape_url_html() function
    brightdata_mcp.py    # + brightdata_scrape_html() wrapper
srmf/providers/
    brightdata.py        # + scrape_html() on DefaultBrightDataClient + NullBrightDataClient
srmf/interfaces.py      # + scrape_html() on BrightDataClient Protocol
srmf/settings.py         # + evidence_max_sections, evidence_max_links, evidence_max_section_chars, summarize_short_threshold
                         # - page_chunk_size, page_retrieval_top_k (removed)
```

### Pattern 1: HTML-first with Markdown Fallback
**What:** Attempt HTML scraping first. If HTML parsing produces 0 sections, fall back to markdown.
**When to use:** Every SummarizeTool.run() call (except PDFs which go straight to markdown).
**Example:**
```python
# In summarize.py orchestration
html_content = await scrape_url_html(url)  # returns str | None
if html_content:
    sections, links = parse_html(html_content, base_url=url)
    source_format = "html"
else:
    sections, links = [], []

if not sections:
    # Fall back to markdown
    md_content, failed = await scrape_url(url)
    if md_content:
        sections, links = parse_markdown(md_content, base_url=url)
        source_format = "markdown"
```

### Pattern 2: Two-Track Ranking with Merge
**What:** Score sections and links independently using hybrid signals, then select top-N sections + top-M links.
**When to use:** Only for long content (>10k chars total across all sections). Short content includes all sections.
**Example:**
```python
# In evidence_ranker.py
def rank_evidence(
    sections: list[SectionRecord],
    links: list[LinkRecord],
    query_embedding: np.ndarray,
    section_embeddings: np.ndarray,
    link_embeddings: np.ndarray,
    supplier_name: str,
    supplier_country: str,
    supplier_sector: str,
    extraction_goal: str,
    max_sections: int = 10,
    max_links: int = 15,
) -> RankedEvidence:
    section_scores = _score_sections(sections, query_embedding, section_embeddings, ...)
    link_scores = _score_links(links, query_embedding, link_embeddings, ...)
    top_sections = sorted(section_scores, reverse=True)[:max_sections]
    top_links = sorted(link_scores, reverse=True)[:max_links]
    return RankedEvidence(sections=top_sections, links=top_links)
```

### Pattern 3: Supplier Context via AssessmentStore
**What:** Read supplier_name, country, sector from `assessment_store.pipeline_input()` rather than adding to SummarizeInput.
**When to use:** Whenever the SummarizeTool needs supplier context for ranking.
**Example:**
```python
# In SummarizeTool.__init__ or run()
pipe_input = await self._store.pipeline_input()
supplier_name = pipe_input.supplier_name if pipe_input else ""
supplier_country = pipe_input.country if pipe_input else self._deps.supplier_country
supplier_sector = pipe_input.sector if pipe_input else ""
```

### Pattern 4: Lenient JSON Parsing with Defaults
**What:** Parse LLM output as JSON, fill missing fields with defaults instead of failing.
**When to use:** LLM extraction response parsing.
**Example:**
```python
try:
    parsed = json.loads(raw_text)
except json.JSONDecodeError:
    # Fallback: use raw text as summary
    return SummarizeData(summary=raw_text[:2000], ...)

summary = parsed.get("summary", "")
evidence_used = parsed.get("evidence_used", [])
relevant_links = parsed.get("relevant_links", [])
answers = parsed.get("answers", {})
gaps = parsed.get("gaps", [])
confidence = parsed.get("confidence", "low")
```

### Anti-Patterns to Avoid
- **Flattening HTML before parsing:** Never convert HTML to a single text blob before extracting sections. Parse DOM structure first, THEN extract text per section.
- **Double-scraping:** Do not call both scrape_as_html and scrape_as_markdown in the normal path. HTML-first, markdown only on fallback.
- **Modifying SummarizeInput:** Supplier context comes from ToolDeps/store, NOT from the agent-facing input model. Per D-21.
- **Re-embedding on cache hit:** The page_cache should store section records AND their embeddings. Never re-embed cached sections.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| HTML parsing | Custom regex HTML parser | BeautifulSoup4 with html.parser | Edge cases in malformed HTML are infinite; bs4 handles them |
| URL normalization | Custom URL normalizer | `urllib.parse.urlparse` + existing `normalize_url()` | Already in codebase, handles edge cases |
| Cosine similarity | New similarity function | Existing `cosine_similarity_top_k()` from srmf/llm.py | Already tested and used by current pipeline |
| Domain trust lookup | Hardcoded domain lists | Existing `SourceTrustCatalog.domain_tier()` | Already in config_snapshot |
| LLM invocation | Direct httpx to API | Existing `self._llm.ainvoke()` pattern | Handles retries, content blocks, reasoning model output |

**Key insight:** The existing codebase has well-tested infrastructure for scraping, embedding, caching, and LLM invocation. Phase 16 adds new parsing and ranking layers but should reuse all existing infrastructure for everything else.

## Common Pitfalls

### Pitfall 1: BeautifulSoup4 Memory on Large Pages
**What goes wrong:** Some pages return 1MB+ of HTML. Parsing the entire document into a DOM tree consumes significant memory.
**Why it happens:** BrightData returns the full page HTML including inline styles, scripts, SVGs.
**How to avoid:** Strip `<script>`, `<style>`, `<svg>` tags immediately after creating the soup object, before any section parsing. These tags contain zero risk-relevant text.
**Warning signs:** Test fixtures should include a large (>100k char) HTML document to verify performance.

### Pitfall 2: Heading Hierarchy Normalization
**What goes wrong:** Real pages have broken heading hierarchies (h1 -> h4 -> h2). Attempting to "fix" this creates incorrect nesting.
**Why it happens:** Web developers frequently skip heading levels.
**How to avoid:** Per D-07, track heading_path by actual level encountered. When an h4 follows an h1, the path is `[h1_text, h4_text]` -- no phantom h2/h3 levels inserted.
**Warning signs:** If heading_path contains empty strings or None values for "missing" levels.

### Pitfall 3: Table-to-Text Losing Structure
**What goes wrong:** Naive table extraction (just `.get_text()`) loses row/column relationships, making sanctions lists and board member tables unreadable.
**Why it happens:** Tables need structured conversion to preserve meaning.
**How to avoid:** Convert to pipe-delimited text: `| Col1 | Col2 | Col3 |` with header row separator. Keep it simple -- no attempt at full markdown table rendering for malformed HTML tables.
**Warning signs:** Test with a sanctions list table and board members table fixture.

### Pitfall 4: Empty Sections After Boilerplate Removal
**What goes wrong:** Aggressive boilerplate removal on single-page apps or minimal sites removes ALL content, producing 0 sections, triggering fallback even when HTML was fine.
**Why it happens:** Some pages have legitimate content inside `<nav>` or use non-standard layout.
**How to avoid:** The main-content extraction path (D-05) checks for `<main>`, `<article>`, `[role=main]` first. Only if these are absent does tag-based removal kick in. If tag-based removal produces 0 text-bearing elements, skip removal and parse full document.
**Warning signs:** 0-section result on a page that clearly has content.

### Pitfall 5: Embedding Dimension Mismatch
**What goes wrong:** Query embeddings and section embeddings have different dimensions, causing cosine similarity to fail.
**Why it happens:** If task instruction prefixes change the embedding model's behavior or if query vs document use different models.
**How to avoid:** Use the same embeddings model instance for both query and document embeddings. The qwen3-embedding-8b model uses task instruction prefixes on queries only (Instruct: {task}\nQuery: {text}), documents are embedded plain. Both produce the same dimensionality.
**Warning signs:** numpy shape mismatch errors in cosine_similarity_top_k.

### Pitfall 6: SummarizeData Backward Compatibility
**What goes wrong:** Adding new required fields to SummarizeData breaks existing callers and test assertions.
**Why it happens:** Pydantic v2 with ConfigDict(extra="forbid") rejects unknown fields but requires all non-optional fields.
**How to avoid:** Per D-22, ALL new fields must be optional with defaults: `evidence_used: list[dict] = []`, `relevant_links: list[dict] = []`, etc. The `summary` field stays required and always populated.
**Warning signs:** Validation errors in existing tests that construct SummarizeData.

### Pitfall 7: page_chunk_size / page_retrieval_top_k Removal Breaking Tests
**What goes wrong:** Removing settings fields that tests or SummarizeTool.__init__ references causes AttributeError.
**Why it happens:** D-33 removes `page_chunk_size` and `page_retrieval_top_k` from SrmfSettings.
**How to avoid:** Remove settings, update SummarizeTool.__init__ to use new settings, and update all test mocks that reference the old fields -- in a coordinated step.
**Warning signs:** grep for `page_chunk_size` and `page_retrieval_top_k` across all files before removal.

### Pitfall 8: BrightData scrape_as_html Returning Markdown
**What goes wrong:** If BrightData MCP's scrape_as_html tool is unavailable or returns an error, the code must gracefully fall back to markdown.
**Why it happens:** The MCP tool might not be in the tool map, or the page might not have HTML available.
**How to avoid:** scrape_url_html() should catch BrightDataError and return None, signaling the caller to use the markdown path. Also check that the returned content actually looks like HTML (contains `<` tags) before treating it as HTML.
**Warning signs:** HTML parser receiving markdown text and producing garbled sections.

## Code Examples

### BeautifulSoup4 HTML Section Parsing
```python
# Source: BeautifulSoup4 official docs + project convention
from bs4 import BeautifulSoup, Tag

HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
BOILERPLATE_TAGS = {"nav", "header", "footer", "aside"}
MAIN_CONTENT_SELECTORS = ["main", "article", "[role=main]"]
BOILERPLATE_CLASS_PATTERNS = [
    "cookie", "banner", "social", "share", "newsletter",
    "sidebar", "advertisement", "popup", "modal",
]

def _find_main_content(soup: BeautifulSoup) -> Tag | None:
    """Find the main content region of the page."""
    for selector in MAIN_CONTENT_SELECTORS:
        el = soup.select_one(selector)
        if el:
            return el
    return None

def _remove_boilerplate(soup: BeautifulSoup) -> None:
    """Remove boilerplate elements in-place."""
    # Remove script/style/svg first (never contain risk text)
    for tag_name in ("script", "style", "svg", "noscript"):
        for el in soup.find_all(tag_name):
            el.decompose()
    # Remove structural boilerplate
    for tag_name in BOILERPLATE_TAGS:
        for el in soup.find_all(tag_name):
            el.decompose()
    # Remove by class pattern
    for el in soup.find_all(class_=lambda c: c and any(
        p in " ".join(c).lower() for p in BOILERPLATE_CLASS_PATTERNS
    ) if isinstance(c, list) else c and any(
        p in c.lower() for p in BOILERPLATE_CLASS_PATTERNS
    )):
        el.decompose()
```

### Table-to-Text Conversion
```python
def _table_to_text(table: Tag) -> str:
    """Convert an HTML table to pipe-delimited text."""
    rows = []
    for tr in table.find_all("tr"):
        cells = []
        for td in tr.find_all(["td", "th"]):
            cells.append(td.get_text(strip=True))
        if cells:
            rows.append("| " + " | ".join(cells) + " |")
    if len(rows) >= 2:
        # Insert header separator after first row
        header_sep = "| " + " | ".join("---" for _ in rows[0].split("|")[1:-1]) + " |"
        rows.insert(1, header_sep)
    return "\n".join(rows)
```

### Hybrid Section Scoring
```python
import numpy as np

# Hardcoded weights (Claude's discretion)
W_EMBEDDING = 0.40
W_LEXICAL = 0.20
W_HEADING = 0.15
W_ENTITY = 0.15
W_BOILERPLATE_PENALTY = 0.10

def _score_section(
    section: SectionRecord,
    query_emb: np.ndarray,
    section_emb: np.ndarray,
    supplier_tokens: set[str],
    goal_tokens: set[str],
    risk_keywords: set[str],
) -> float:
    """Compute hybrid relevance score for a section."""
    # Cosine similarity
    norm = np.linalg.norm(section_emb) * np.linalg.norm(query_emb)
    cos_sim = float(section_emb @ query_emb / max(norm, 1e-10))

    # Lexical overlap (Jaccard-like)
    section_tokens = set(section.text.lower().split())
    combined_query = goal_tokens | supplier_tokens
    overlap = len(section_tokens & combined_query) / max(len(combined_query), 1)

    # Heading boost: heading text contains supplier name or risk keywords
    heading_text = " ".join(section.heading_path).lower()
    heading_boost = 1.0 if any(t in heading_text for t in supplier_tokens | risk_keywords) else 0.0

    # Entity match: exact supplier name in section text
    entity_score = 1.0 if any(t in section.text.lower() for t in supplier_tokens) else 0.0

    # Combine
    score = (
        W_EMBEDDING * cos_sim
        + W_LEXICAL * overlap
        + W_HEADING * heading_boost
        + W_ENTITY * entity_score
    )
    return max(score, 0.0)
```

### Embedding with Task Instruction (qwen3-embedding-8b)
```python
# Source: https://huggingface.co/Qwen/Qwen3-Embedding-8B
# qwen3-embedding-8b supports task instructions on queries only

def _build_query_text(extraction_goal: str, supplier_name: str, supplier_country: str) -> str:
    """Build embedding query with task instruction prefix."""
    task = "Given a risk assessment query, retrieve relevant page sections containing evidence"
    query = f"Supplier: {supplier_name}. Country: {supplier_country}. Goal: {extraction_goal}"
    return f"Instruct: {task}\nQuery: {query}"

# Documents (sections/links) are embedded WITHOUT task instruction prefix
```

### LLM Extraction Prompt Structure
```python
# Evidence bundle format sent to LLM
EXTRACTION_SYSTEM = (
    "/no_think\n"
    "You are a risk intelligence analyst. Extract evidence from the structured page below.\n"
    "Respond ONLY with a JSON object (no markdown fencing):\n"
    '{"summary": "...", "answers": {}, "relevant_links": [...], '
    '"evidence_used": [...], "gaps": [...], "confidence": "low|medium|high"}\n'
    "Rules:\n"
    "- Only cite evidence present in the provided sections and links\n"
    "- Reference section/link IDs (S-01, L-01) in evidence_used\n"
    "- relevant_links: only links from this page that lead to additional risk evidence\n"
    "- confidence: how well this page answered the extraction goal\n"
    "- If information is absent, say so in gaps\n"
)

def _build_evidence_bundle(
    sections: list[SectionRecord],
    links: list[LinkRecord],
    extraction_goal: str,
    supplier_name: str,
) -> str:
    """Format ranked evidence as structured markdown for LLM."""
    parts = [f"EXTRACTION GOAL: {extraction_goal}"]
    parts.append(f"SUPPLIER: {supplier_name}")
    parts.append("\n## Page Sections\n")
    for s in sections:
        heading = " > ".join(s.heading_path) if s.heading_path else "No heading"
        parts.append(f"### [{s.section_id}] {heading}")
        parts.append(s.text[:5000])  # per D-26
        parts.append("")
    parts.append("\n## Page Links\n")
    parts.append("| ID | URL | Anchor | Context |")
    parts.append("|---|---|---|---|")
    for l in links:
        parts.append(f"| {l.link_id} | {l.href} | {l.anchor_text} | {l.surrounding_text[:100]} |")
    return "\n".join(parts)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| paragraph_pack + flat cosine top-k | Structure-aware section parsing + hybrid ranking | Phase 16 | Better evidence quality, less noise from boilerplate |
| Markdown-only scraping | HTML-first with markdown fallback | Phase 16 | Preserves DOM structure for section/link extraction |
| {summary, links} output | {summary, evidence_used, relevant_links, answers, gaps, confidence} | Phase 16 | Richer provenance for downstream agents |
| extraction_goal-only query embedding | Supplier-aware composite query with task instruction | Phase 16 | Better relevance ranking with entity context |

**Deprecated/outdated:**
- `paragraph_pack()`: Deleted entirely per D-12. Replaced by markdown section parser.
- `SummarizeData.links`: Deprecated per D-23. New callers use `relevant_links`.
- `page_chunk_size` / `page_retrieval_top_k` settings: Removed per D-33. Replaced by evidence_max_* settings.

## Open Questions

1. **Embedding task instruction via OpenRouter API**
   - What we know: qwen3-embedding-8b natively supports `Instruct: {task}\nQuery: {text}` prefixes on the query side. Documents are embedded plain.
   - What's unclear: Whether OpenRouter's `/v1/embeddings` endpoint passes the full text through verbatim (including the prefix) or strips it. The project uses `langchain-openai`'s `OpenAIEmbeddings` which sends text as-is.
   - Recommendation: Try it in a spike. If the prefix is passed through correctly, use it (1-5% retrieval improvement per Qwen docs). If not, skip it -- the performance difference is marginal.

2. **scrape_as_html MCP tool output format**
   - What we know: BrightData MCP has `scrape_as_html` listed in CLAUDE.md's tool inventory. The provider pattern mirrors `scrape_as_markdown`.
   - What's unclear: Exact response format. It likely returns raw HTML as a string (analogous to markdown string from scrape_as_markdown).
   - Recommendation: Spike the MCP tool call first to verify the return format before implementing the full parser. If it returns content blocks, use the existing `_normalize_tool_output()` to extract the string.

3. **SummarizeData.links backward compatibility**
   - What we know: D-23 says deprecate `links`, new callers use `relevant_links`. Existing `links` field stays populated.
   - What's unclear: Whether to populate `links` from `relevant_links` for backward compat, or keep it always empty from the new pipeline.
   - Recommendation: Populate `links` as `[PageLink(url=rl["href"], anchor_text=rl["anchor_text"]) for rl in relevant_links]` for backward compatibility. This way old code reading `.links` still works.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | All code | Yes | 3.12 | -- |
| beautifulsoup4 | HTML parsing (D-06) | **No** | -- | Must install: `pip install beautifulsoup4>=4.12` |
| numpy | Embedding math | Yes | 2.4.3 | -- |
| html.parser (stdlib) | BS4 backend | Yes | -- | -- |
| BrightData MCP | scrape_as_html | Yes (configured) | -- | Markdown fallback path |
| OpenRouter | Embeddings + LLM | Yes (configured) | -- | -- |
| pytest | Testing | Yes | 9.0.2 | -- |

**Missing dependencies with no fallback:**
- beautifulsoup4 -- must be installed in `.venv` and added to pyproject.toml dependencies

**Missing dependencies with fallback:**
- None. All other dependencies are already installed.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.0.2 + pytest-asyncio |
| Config file | pyproject.toml `[tool.pytest.ini_options]` |
| Quick run command | `.venv/bin/python -m pytest tests/test_page_parser.py tests/test_evidence_ranker.py tests/test_summarize.py -q` |
| Full suite command | `.venv/bin/python -m pytest tests/ -q` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| D-04 | HTML fallback on 0 sections | unit | `.venv/bin/python -m pytest tests/test_page_parser.py::test_html_fallback_on_empty -x` | Wave 0 |
| D-05 | Main content extraction + boilerplate removal | unit | `.venv/bin/python -m pytest tests/test_page_parser.py::TestBoilerplateRemoval -x` | Wave 0 |
| D-07 | Heading boundary normalization | unit | `.venv/bin/python -m pytest tests/test_page_parser.py::TestHeadingParsing -x` | Wave 0 |
| D-09 | Table/list/blockquote text extraction | unit | `.venv/bin/python -m pytest tests/test_page_parser.py::TestTextExtraction -x` | Wave 0 |
| D-10 | Oversized section sub-splitting | unit | `.venv/bin/python -m pytest tests/test_page_parser.py::test_oversized_section_split -x` | Wave 0 |
| D-13 | HTML link extraction with context | unit | `.venv/bin/python -m pytest tests/test_page_parser.py::TestLinkExtraction -x` | Wave 0 |
| D-15 | Junk link filtering | unit | `.venv/bin/python -m pytest tests/test_page_parser.py::test_junk_link_filtering -x` | Wave 0 |
| D-16 | Vague anchor detection | unit | `.venv/bin/python -m pytest tests/test_page_parser.py::test_vague_anchor_detection -x` | Wave 0 |
| D-17 | Link deduplication | unit | `.venv/bin/python -m pytest tests/test_page_parser.py::test_link_dedup -x` | Wave 0 |
| D-18 | Hybrid section scoring | unit | `.venv/bin/python -m pytest tests/test_evidence_ranker.py::TestSectionScoring -x` | Wave 0 |
| D-19 | Separate section/link ranking + merge | unit | `.venv/bin/python -m pytest tests/test_evidence_ranker.py::test_rank_and_merge -x` | Wave 0 |
| D-20 | Short content skip ranking | unit | `.venv/bin/python -m pytest tests/test_evidence_ranker.py::test_short_content_skip -x` | Wave 0 |
| D-22 | SummarizeData new optional fields | unit | `.venv/bin/python -m pytest tests/test_summarize.py::test_new_output_fields -x` | Wave 0 |
| D-28 | Lenient JSON parsing | unit | `.venv/bin/python -m pytest tests/test_summarize.py::test_lenient_json_parsing -x` | Wave 0 |
| D-29 | Confidence heuristic floor | unit | `.venv/bin/python -m pytest tests/test_summarize.py::test_confidence_heuristic_floor -x` | Wave 0 |
| D-31 | Structured cache hit | unit | `.venv/bin/python -m pytest tests/test_summarize.py::test_structured_cache_reuse -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/test_page_parser.py tests/test_evidence_ranker.py tests/test_summarize.py -q`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_page_parser.py` -- covers D-04, D-05, D-07, D-08, D-09, D-10, D-13, D-14, D-15, D-16, D-17
- [ ] `tests/test_evidence_ranker.py` -- covers D-18, D-19, D-20, D-29
- [ ] `tests/fixtures/sample_html_page.html` -- synthetic HTML fixture with headings, tables, links, boilerplate
- [ ] `tests/fixtures/sample_html_minimal.html` -- minimal page with no headings
- [ ] beautifulsoup4 installed: `.venv/bin/pip install beautifulsoup4>=4.12`

## Sources

### Primary (HIGH confidence)
- Existing codebase: `srmf/tools/summarize.py`, `srmf/tools/scrape.py`, `srmf/tools/models.py`, `srmf/providers/brightdata.py`, `srmf/tools/brightdata_mcp.py`, `srmf/settings.py`, `srmf/tools/deps.py`, `srmf/interfaces.py` -- read in full
- `docs/SUMMARIZE_IMPROVEMENT.md` -- full spec document (13 implementation phases)
- `16-CONTEXT.md` -- 38 locked decisions from discussion phase
- BeautifulSoup4 documentation (PyPI version 4.14.3)
- [Qwen3-Embedding-8B HuggingFace model card](https://huggingface.co/Qwen/Qwen3-Embedding-8B) -- task instruction format verified

### Secondary (MEDIUM confidence)
- [OpenRouter Qwen3 Embedding page](https://openrouter.ai/qwen/qwen3-embedding-8b) -- model availability confirmed
- Existing test suite: `tests/test_summarize.py` (17 tests, 813 total tests in suite)

### Tertiary (LOW confidence)
- BrightData `scrape_as_html` MCP tool output format -- inferred from `scrape_as_markdown` pattern, needs spike verification

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- all libraries verified installed (except bs4 which needs one pip install), versions confirmed
- Architecture: HIGH -- module structure, data flow, and integration points thoroughly mapped from existing codebase
- Pitfalls: HIGH -- derived from real code patterns observed in the codebase (malformed HTML, heading hierarchies, backward compat)
- Embedding task instructions: MEDIUM -- Qwen docs confirm support, but OpenRouter pass-through needs spike

**Research date:** 2026-03-26
**Valid until:** 2026-04-25 (stable domain, all decisions locked)
