Goal:
Replace the current naive long-page RAG path with a single-page, structure-aware evidence extraction pipeline that:
1. scrapes only the provided URL
2. prefers HTML/DOM as the source of truth
3. falls back to markdown parsing if clean HTML is unavailable
4. does not crawl or fetch extracted links
5. identifies relevant on-page sections and relevant on-page links
6. uses supplier context in retrieval
7. returns structured JSON with evidence references
8. remains a drop-in replacement for the current summarize tool

Current behavior to replace:
- scrape page to markdown
- if short, pass through raw content
- if long, chunk into ~1000-char paragraphs
- embed chunks with OpenAIEmbeddings
- embed query using extraction_goal only
- cosine top-k
- send selected chunks to a summarizer LLM
- return {summary, links}

New target behavior:
- scrape page once
- preserve HTML if available from the scraper
- parse the page into structured section records from HTML/DOM first
- extract all on-page links with local DOM context
- if HTML is unavailable or too degraded, fall back to markdown parsing
- rank sections and links against:
  - extraction_goal
  - supplier_name
  - supplier_country
  - optional supplier_sector
- send the top evidence bundle to the extraction LLM
- return structured JSON with summary, extracted answers, relevant links, evidence used, gaps, and confidence

Constraints:
- no crawling inside summarize()
- no fetching extracted links
- links are evidence only from the scraped page
- keep the outer agent loop unchanged
- preserve backward compatibility where practical
- prefer incremental refactor over rewrite
- add tests

Implementation plan:

Phase 1: Expand the summarize tool contract
- Update summarize tool input to accept:
  - url: str
  - extraction_goal: str
  - supplier_name: str
  - supplier_country: str
  - supplier_sector: str | None = None
- Preserve compatibility by allowing None defaults where needed.

Phase 2: Add typed intermediate records
Create dataclasses or pydantic models for:
- PageMetadata
  - url
  - final_url
  - title
  - content_type
  - fetched_at
- SectionRecord
  - section_id
  - heading_path: list[str]
  - heading_text: str | None
  - text
  - char_start
  - char_end
  - source_format: "html" | "markdown" | "pdf_text"
  - metadata: dict
- LinkRecord
  - link_id
  - href
  - anchor_text
  - surrounding_text
  - nearest_heading
  - heading_path: list[str]
  - rel
  - is_same_domain: bool | None
  - source_section_id: str | None
  - source_format: "html" | "markdown"
- RankedEvidence
  - id
  - kind: "section" | "link"
  - score
  - reason_tags: list[str]
- ExtractionResult
  - summary: str
  - answers: dict
  - relevant_links: list[dict]
  - evidence_used: list[dict]
  - gaps: list[str]
  - confidence: str

Phase 3: HTML-first page parsing
- Keep the existing scrape step.
- If the scraper returns HTML, treat HTML as the source of truth.
- Parse HTML into a DOM tree.
- Remove obvious boilerplate as early as possible:
  - nav
  - header menus
  - footer
  - cookie banners
  - social/share widgets
  - repeated legal chrome
  - newsletter/signup blocks
- Prefer extracting from the main content region when detectable:
  - article
  - main
  - role=main
  - largest text-bearing content container
- Build SectionRecord objects from heading hierarchy:
  - h1 -> h2 -> h3 boundaries
  - keep heading_path metadata
  - attach nearby paragraphs/lists to the correct section
- Preserve provenance:
  - section_id
  - heading path
  - source URL
  - source_format="html"

Important:
Do not flatten HTML into a single blob before section extraction.

Phase 4: Markdown fallback parsing
- If clean HTML is unavailable, empty, or too degraded, fall back to markdown parsing.
- Parse markdown by header boundaries.
- Build SectionRecord objects from markdown headers.
- For oversized sections, sub-split while preserving heading metadata.
- Preserve provenance:
  - section_id
  - heading path
  - source URL
  - source_format="markdown"

Phase 5: Link extraction from the scraped page only
Preferred path:
- extract links from HTML DOM
- for each link capture:
  - href
  - anchor text
  - nearest heading
  - heading path
  - local paragraph/list-item context
  - source section id
  - rel attributes if present
  - whether same-domain or external

Fallback path:
- if working from markdown, extract markdown links and infer nearby section/context

Normalize and deduplicate href values.
Filter obvious junk links:
- javascript:
- empty anchors
- mailto:
- tel:
- pure fragment links unless clearly useful
- repeated nav/footer links

Do not fetch any extracted links.

Phase 6: Improve retrieval inputs
Build a retrieval query object from:
- extraction_goal
- supplier_name
- supplier_country
- supplier_sector if present

Construct a composite query text such as:
"Supplier: {name}. Country: {country}. Sector: {sector}. Extraction goal: {goal}"

Also build keyword sets for lexical scoring:
- supplier name tokens
- country tokens
- sector tokens
- extraction goal keywords
- risk-domain keywords inferred from the extraction goal

Phase 7: Rank sections and links separately, then merge
Implement two retrieval tracks:

A. Section ranking
- Score sections using a hybrid of:
  - embedding similarity
  - lexical overlap
  - heading boost
  - exact supplier name hits
  - country/sector hits
  - risk-keyword hits
- Down-rank boilerplate and ultra-short fragments.

B. Link ranking
- Score links using:
  - embedding similarity on [anchor_text + surrounding_text + nearest_heading]
  - lexical overlap with extraction goal
  - boosts for descriptive anchors
  - boosts when surrounding context contains supplier/risk keywords
  - down-rank vague anchors such as "learn more", "click here", "read more"

Merge policy:
- keep top N sections and top M links
- avoid redundant evidence
- preserve source ids and scores

Phase 8: Use embeddings more effectively
- Keep OpenAIEmbeddings, but centralize embedding configuration.
- Ensure both document and query embedding calls use the same model and same dimensions.
- Add a small abstraction layer so embeddings or rerankers can be swapped later without rewriting summarize().

If the current embedding backend supports task instructions, make them configurable for:
- section documents
- link documents
- query embeddings

Phase 9: Replace the summarize prompt with an extraction prompt
The LLM should no longer receive one flattened blob of selected text.
Instead send a structured evidence bundle:
- page metadata
- top ranked sections with ids, headings, and text
- top ranked links with ids, href, anchor text, context, and nearest heading
- supplier metadata
- extraction_goal

Require strictly structured JSON output:
{
  "summary": "...",
  "answers": {},
  "relevant_links": [
    {
      "link_id": "...",
      "href": "...",
      "anchor_text": "...",
      "why_relevant": "...",
      "evidence": "..."
    }
  ],
  "evidence_used": [
    {
      "kind": "section|link",
      "id": "...",
      "quote": "...",
      "why_used": "..."
    }
  ],
  "gaps": [],
  "confidence": "low|medium|high"
}

Prompt rules:
- only use evidence present in the provided page evidence bundle
- do not claim the content of linked pages
- if information is absent, say it is not established on this page
- relevant_links should only contain links that appear on this page
- answers should reflect the extraction_goal and may be empty if unsupported

Phase 10: Preserve backward-compatible tool output
- If downstream code still expects {summary, links}, provide an adapter:
  - summary := result.summary
  - links := [hrefs from relevant_links]
- Expose the full structured result as soon as possible.

Phase 11: Add observability
Log or trace:
- source format selected: html or markdown fallback
- page size
- number of parsed sections
- number of extracted links
- top ranked section ids and scores
- top ranked link ids and scores
- LLM input evidence counts
- LLM output parse success/failure

Do not log full page text in production unless explicitly allowed.

Phase 12: Add tests
Add unit tests for:
- HTML heading-to-section parsing
- main-content extraction
- removal/down-ranking of boilerplate
- link extraction with local DOM context
- markdown fallback parsing
- deduplication of repeated links
- vague-anchor down-ranking
- supplier/country/sector affecting ranking
- extraction prompt producing empty answers when evidence is missing
- no crawling or secondary fetches occur

Add regression tests comparing old vs new behavior on:
- a text-heavy page
- a link-heavy page
- a page with ownership/governance info
- a page with sanctions/ESG/compliance language
- a noisy boilerplate-heavy page

Phase 13: Refactor for drop-in integration
Refactor current code so summarize() becomes:

summarize(url, extraction_goal, supplier_name, supplier_country, supplier_sector=None):
  scrape once
  if HTML available:
    parse structured page from HTML
    extract section records from DOM
    extract link records from DOM
  else:
    parse structured page from markdown fallback
    extract section records from markdown
    extract link records from markdown
  rank evidence
  call extraction LLM with structured bundle
  validate JSON
  return structured result

Keep old helpers only where still useful.
Delete or deprecate:
- the hard short/long switch
- paragraph_pack() as the primary retrieval unit
- query embedding based only on extraction_goal
- final output that only exposes raw summary plus unstructured links

Acceptance criteria:
1. summarize() still works as a single-page tool in the agent loop.
2. No link crawling happens inside summarize().
3. HTML is used as the primary parsing source when available.
4. Markdown is used only as fallback or secondary representation.
5. Returned JSON includes evidence_used with ids tied to sections or links.
6. relevant_links are selected from on-page evidence only.
7. supplier metadata measurably changes ranking.
8. Boilerplate-heavy pages produce less noisy evidence than the old paragraph chunking approach.
9. Existing callers can still read summary and links with minimal breakage.

Deliverables:
- code changes
- tests
- migration notes
- short README section explaining the new summarize flow and JSON schema