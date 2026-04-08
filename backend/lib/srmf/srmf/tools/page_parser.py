"""HTML and markdown parsing into structured SectionRecord and LinkRecord objects.

Converts raw HTML or markdown pages into structured section and link records
for downstream evidence ranking and extraction. Handles boilerplate removal,
heading-based section boundaries, table-to-text conversion, link context
extraction, junk link filtering, vague anchor detection, link deduplication,
and oversized section sub-splitting.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from srmf.tools.models import LinkRecord, SectionRecord

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants (per D-34: hardcoded, no runtime configurability)
# ---------------------------------------------------------------------------

HEADING_TAGS: set[str] = {"h1", "h2", "h3", "h4", "h5", "h6"}

BOILERPLATE_TAGS: set[str] = {"nav", "header", "footer", "aside"}

MAIN_CONTENT_SELECTORS: list[str] = ["main", "article", "[role=main]"]

BOILERPLATE_CLASS_PATTERNS: list[str] = [
    "cookie",
    "banner",
    "social",
    "share",
    "newsletter",
    "sidebar",
    "advertisement",
    "popup",
    "modal",
    "gdpr",
    "consent",
    "subscribe",
]

JUNK_HREF_PREFIXES: tuple[str, ...] = ("javascript:", "mailto:", "tel:", "#")

VAGUE_ANCHOR_PHRASES: set[str] = {
    "click here",
    "read more",
    "learn more",
    "more",
    "here",
    "view more",
    "see more",
    "details",
    "link",
    "continue reading",
    "more info",
    "more information",
    "go",
    "next",
    "previous",
}

MAX_SECTION_CHARS: int = 5000
MAX_CODE_BLOCK_CHARS: int = 500

# Block-level tags whose presence inside a div/section means the div's text
# will be captured from its children instead (prevents double-counting).
_BLOCK_TAGS: set[str] = HEADING_TAGS | {
    "p", "li", "blockquote", "table", "pre", "ul", "ol", "dl",
}

# Heading tag name -> zero-based level (h1=0, h2=1, etc.)
_HEADING_LEVEL: dict[str, int] = {f"h{i}": i - 1 for i in range(1, 7)}

# Regex for markdown headings
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)

# Regex for markdown links
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_html(
    html: str, base_url: str = ""
) -> tuple[list[SectionRecord], list[LinkRecord]]:
    """Parse HTML into structured SectionRecord and LinkRecord lists.

    Steps:
    1. Strip script/style/svg/noscript tags
    2. Try main-content extraction; fall back to boilerplate removal
    3. Extract heading-based sections
    4. Extract links with context
    5. Filter junk links, detect vague anchors, deduplicate
    6. Sub-split oversized sections
    """
    soup = BeautifulSoup(html, "html.parser")

    # Strip non-text tags immediately (Research pitfall 1)
    for tag_name in ("script", "style", "svg", "noscript"):
        for el in soup.find_all(tag_name):
            el.decompose()

    # Determine content root
    root = _find_main_content(soup)
    if root is None:
        # Try boilerplate removal on full body
        body = soup.find("body")
        if body is None:
            body = soup
        _remove_boilerplate(body)
        # Check if any text-bearing elements remain
        if not body.get_text(strip=True):
            # Re-parse without removal (Pitfall 4)
            soup = BeautifulSoup(html, "html.parser")
            for tag_name in ("script", "style", "svg", "noscript"):
                for el in soup.find_all(tag_name):
                    el.decompose()
            body = soup.find("body") or soup
        root = body

    # Extract sections and links
    sections = _extract_sections_html(root, base_url)
    links = _extract_links_html(root, base_url, sections)

    # Filter, detect vague, deduplicate links
    links = _filter_junk_links(links)
    links = _dedup_links(links)

    # Sub-split oversized sections
    final_sections: list[SectionRecord] = []
    for section in sections:
        final_sections.extend(_subsplit_section(section, MAX_SECTION_CHARS))

    logger.info(
        "Parsed %d sections, %d links from html source",
        len(final_sections),
        len(links),
    )
    return final_sections, links


def parse_markdown(
    markdown: str, base_url: str = ""
) -> tuple[list[SectionRecord], list[LinkRecord]]:
    """Parse markdown into structured SectionRecord and LinkRecord lists.

    Steps:
    1. Split by heading regex
    2. Build SectionRecords with heading_path
    3. Extract markdown links as LinkRecords
    4. Apply junk link filtering and deduplication
    5. Sub-split oversized sections
    """
    sections = _extract_sections_markdown(markdown)
    links = _extract_links_markdown(markdown, base_url, sections)

    # Filter and dedup links
    links = _filter_junk_links(links)
    links = _dedup_links(links)

    # Sub-split oversized sections
    final_sections: list[SectionRecord] = []
    for section in sections:
        final_sections.extend(_subsplit_section(section, MAX_SECTION_CHARS))

    logger.info(
        "Parsed %d sections, %d links from markdown source",
        len(final_sections),
        len(links),
    )
    return final_sections, links


# ---------------------------------------------------------------------------
# Private helpers — main content detection
# ---------------------------------------------------------------------------


def _find_main_content(soup: BeautifulSoup) -> Tag | None:
    """Try MAIN_CONTENT_SELECTORS, return first match or None."""
    for selector in MAIN_CONTENT_SELECTORS:
        result = soup.select_one(selector)
        if result is not None:
            return result
    return None


def _remove_boilerplate(root: Tag) -> None:
    """Remove boilerplate tags and class-pattern elements in-place."""
    # Remove boilerplate tags
    for tag_name in BOILERPLATE_TAGS:
        for el in root.find_all(tag_name):
            el.decompose()

    # Remove elements with boilerplate class patterns
    for el in root.find_all(True):
        classes = el.get("class", [])
        if isinstance(classes, str):
            classes = classes.split()
        class_str = " ".join(classes).lower()
        if any(pattern in class_str for pattern in BOILERPLATE_CLASS_PATTERNS):
            el.decompose()


# ---------------------------------------------------------------------------
# Private helpers — HTML section extraction
# ---------------------------------------------------------------------------


def _extract_sections_html(
    root: Tag, base_url: str
) -> list[SectionRecord]:
    """Walk root to extract heading-based sections."""
    sections: list[SectionRecord] = []
    counter = 0

    # heading_path tracks the current heading hierarchy by level index
    # e.g., {0: "Company", 1: "Compliance", 2: "Sanctions"}
    heading_stack: dict[int, str] = {}
    current_heading_text: str | None = None
    current_text_parts: list[str] = []
    char_offset = 0

    def _flush_section() -> None:
        nonlocal counter, char_offset
        text = "\n\n".join(part for part in current_text_parts if part.strip())
        if not text.strip():
            return
        counter += 1
        # Build heading_path from stack in order
        path = [heading_stack[k] for k in sorted(heading_stack)]
        sections.append(
            SectionRecord(
                section_id=f"S-{counter:02d}",
                heading_path=list(path),
                heading_text=current_heading_text,
                text=text,
                char_start=char_offset,
                char_end=char_offset + len(text),
                source_format="html",
            )
        )
        char_offset += len(text)

    # Walk all descendants looking for headings and text-bearing elements
    for element in root.descendants:
        if not isinstance(element, Tag):
            continue

        tag_name = element.name

        if tag_name in HEADING_TAGS:
            # Flush current section
            _flush_section()
            current_text_parts = []

            # Update heading stack
            level = _HEADING_LEVEL[tag_name]
            heading_text = element.get_text(strip=True)
            # Truncate stack: remove all levels >= current
            keys_to_remove = [k for k in heading_stack if k >= level]
            for k in keys_to_remove:
                del heading_stack[k]
            heading_stack[level] = heading_text
            current_heading_text = heading_text

        elif tag_name == "table":
            table_text = _table_to_text(element)
            if table_text.strip():
                current_text_parts.append(table_text)

        elif tag_name in ("pre", "code"):
            # Skip if nested (pre > code)
            if tag_name == "code" and element.parent and element.parent.name == "pre":
                continue
            code_text = element.get_text()
            if len(code_text) < MAX_CODE_BLOCK_CHARS:
                current_text_parts.append(code_text.strip())

        elif tag_name in ("p", "li", "blockquote", "dd", "dt", "figcaption"):
            # Only collect text from leaf-level text elements
            # Skip if this element is inside a table (already handled)
            if element.find_parent("table"):
                continue
            text = element.get_text(strip=True)
            if text:
                current_text_parts.append(text)

        elif tag_name in ("div", "section", "span"):
            # Collect text from containers that hold direct text without
            # block-level children (avoids double-counting when text is
            # in proper <p> tags inside the container)
            if element.find_parent("table"):
                continue
            if element.find(_BLOCK_TAGS):
                continue  # has block children — text will be captured from them
            text = element.get_text(strip=True)
            if text:
                current_text_parts.append(text)

    # Flush final section
    _flush_section()

    return sections


def _table_to_text(table: Tag) -> str:
    """Convert an HTML table to pipe-delimited text."""
    rows: list[str] = []
    for i, tr in enumerate(table.find_all("tr")):
        cells = tr.find_all(["th", "td"])
        cell_texts = [c.get_text(strip=True) for c in cells]
        row_str = "| " + " | ".join(cell_texts) + " |"
        rows.append(row_str)
        if i == 0 and cells:
            # Add separator after header row
            sep = "| " + " | ".join("---" for _ in cells) + " |"
            rows.append(sep)
    return "\n".join(rows)


# ---------------------------------------------------------------------------
# Private helpers — HTML link extraction
# ---------------------------------------------------------------------------


def _extract_links_html(
    root: Tag, base_url: str, sections: list[SectionRecord]
) -> list[LinkRecord]:
    """Extract links from HTML DOM with context."""
    links: list[LinkRecord] = []
    counter = 0
    base_domain = urlparse(base_url).netloc.lower() if base_url else ""

    for a_tag in root.find_all("a", href=True):
        href = a_tag["href"]
        if not href or not href.strip():
            continue

        # Resolve relative URLs
        if base_url and not urlparse(href).scheme:
            href = urljoin(base_url, href)

        anchor_text = a_tag.get_text(strip=True)

        # Surrounding text: parent element's text, truncated
        parent = a_tag.parent
        surrounding = parent.get_text(strip=True)[:200] if parent else ""

        # Find nearest heading by walking up ancestors
        nearest_heading = ""
        heading_path: list[str] = []
        for ancestor in a_tag.parents:
            if isinstance(ancestor, Tag) and ancestor.name in HEADING_TAGS:
                nearest_heading = ancestor.get_text(strip=True)
                break

        # If no heading ancestor, look for preceding heading sibling
        if not nearest_heading:
            for sibling in a_tag.previous_elements:
                if isinstance(sibling, Tag) and sibling.name in HEADING_TAGS:
                    nearest_heading = sibling.get_text(strip=True)
                    break

        # Determine source_section_id and heading_path from sections
        source_section_id = _find_containing_section(a_tag, sections)
        if source_section_id:
            for s in sections:
                if s.section_id == source_section_id:
                    heading_path = list(s.heading_path)
                    if not nearest_heading and s.heading_text:
                        nearest_heading = s.heading_text
                    break

        # Determine same-domain
        is_same_domain: bool | None = None
        if base_domain:
            link_domain = urlparse(href).netloc.lower()
            is_same_domain = link_domain == base_domain or not link_domain

        # Get rel attribute
        rel = a_tag.get("rel", [])
        rel_str = " ".join(rel) if isinstance(rel, list) else str(rel)

        counter += 1
        links.append(
            LinkRecord(
                link_id=f"L-{counter:02d}",
                href=href,
                anchor_text=anchor_text,
                surrounding_text=surrounding,
                nearest_heading=nearest_heading,
                heading_path=heading_path,
                rel=rel_str,
                is_same_domain=is_same_domain,
                source_section_id=source_section_id,
                source_format="html",
            )
        )

    return links


def _find_containing_section(
    element: Tag, sections: list[SectionRecord]
) -> str | None:
    """Find which section contains a given element by text matching."""
    # Get surrounding context text
    parent = element.parent
    if parent is None:
        return None
    parent_text = parent.get_text(strip=True)[:100]
    if not parent_text:
        return None

    # Match against section text
    for section in sections:
        if parent_text[:50] in section.text:
            return section.section_id
    return None


# ---------------------------------------------------------------------------
# Private helpers — link filtering, vague detection, dedup
# ---------------------------------------------------------------------------


def _filter_junk_links(links: list[LinkRecord]) -> list[LinkRecord]:
    """Remove links with junk hrefs."""
    result: list[LinkRecord] = []
    for link in links:
        href = link.href.strip()
        if any(href.startswith(prefix) for prefix in JUNK_HREF_PREFIXES):
            continue
        if not href:
            continue
        result.append(link)
    return result


def _is_vague_anchor(anchor_text: str) -> bool:
    """Return True if anchor_text is a known vague phrase (full-match only).

    Per D-16: "Click here to view SEC filing" is NOT vague because it
    contains substantive text beyond the phrase.
    """
    return anchor_text.strip().lower() in VAGUE_ANCHOR_PHRASES


def _dedup_links(links: list[LinkRecord]) -> list[LinkRecord]:
    """Deduplicate links by normalized href, keeping richest context.

    Per D-17: for each group with the same href, keep the link with the
    longest surrounding_text and most specific (longest non-vague) anchor.
    """
    groups: dict[str, list[LinkRecord]] = {}
    for link in links:
        parsed = urlparse(link.href)
        normalized = f"{parsed.scheme}://{parsed.netloc.lower()}{parsed.path}"
        if normalized not in groups:
            groups[normalized] = []
        groups[normalized].append(link)

    result: list[LinkRecord] = []
    for group in groups.values():
        if len(group) == 1:
            result.append(group[0])
            continue

        # Score each link: prefer non-vague anchor + longer surrounding text
        def _richness_score(link: LinkRecord) -> tuple[int, int, int]:
            vague_penalty = 0 if _is_vague_anchor(link.anchor_text) else 1
            return (vague_penalty, len(link.anchor_text), len(link.surrounding_text))

        best = max(group, key=_richness_score)
        result.append(best)

    return result


# ---------------------------------------------------------------------------
# Private helpers — section sub-splitting
# ---------------------------------------------------------------------------


def _subsplit_section(
    section: SectionRecord, max_chars: int
) -> list[SectionRecord]:
    """Split oversized sections with cascading boundary detection.

    If section.text <= max_chars, return [section] unchanged.
    Otherwise try progressively finer split boundaries:
      1. '\\n\\n' (paragraph breaks)
      2. '\\n'   (line breaks — covers tables, PDF line wraps)
      3. '. '   (sentence boundaries — covers continuous prose)
      4. Hard character split at word boundaries (last resort)

    Guarantees no output section exceeds max_chars.
    """
    if len(section.text) <= max_chars:
        return [section]

    for separator in ("\n\n", "\n", ". "):
        result = _split_at_boundary(section, separator, max_chars)
        if result is not None:
            logger.debug(
                "Sub-split section %s into %d parts at %r",
                section.section_id, len(result), separator,
            )
            return result

    result = _hard_split_section(section, max_chars)
    logger.debug(
        "Hard-split section %s into %d parts",
        section.section_id, len(result),
    )
    return result


def _split_at_boundary(
    section: SectionRecord, separator: str, max_chars: int
) -> list[SectionRecord] | None:
    """Try splitting section text at the given separator.

    Returns None if the separator doesn't appear or if any resulting
    chunk still exceeds max_chars (meaning this separator isn't
    fine-grained enough).
    """
    chunks = section.text.split(separator)
    if len(chunks) <= 1:
        return None

    sub_sections: list[SectionRecord] = []
    current_parts: list[str] = []
    current_len = 0
    sub_counter = 0
    sep_len = len(separator)

    def _flush_sub() -> None:
        nonlocal sub_counter
        if not current_parts:
            return
        sub_counter += 1
        text = separator.join(current_parts)
        sub_sections.append(
            SectionRecord(
                section_id=f"{section.section_id}.{sub_counter}",
                heading_path=list(section.heading_path),
                heading_text=section.heading_text,
                text=text,
                char_start=section.char_start,
                char_end=section.char_start + len(text),
                source_format=section.source_format,
                metadata=dict(section.metadata),
            )
        )

    for chunk in chunks:
        chunk_len = len(chunk) + sep_len
        if current_len + chunk_len > max_chars and current_parts:
            _flush_sub()
            current_parts = []
            current_len = 0
        current_parts.append(chunk)
        current_len += chunk_len

    _flush_sub()

    if not sub_sections:
        return None

    # If any sub-section still exceeds max_chars, this separator
    # isn't fine-grained enough — fall through to next one
    if any(len(s.text) > max_chars for s in sub_sections):
        return None

    return sub_sections


def _hard_split_section(
    section: SectionRecord, max_chars: int
) -> list[SectionRecord]:
    """Hard character split at word boundaries as last resort."""
    text = section.text
    sub_sections: list[SectionRecord] = []
    sub_counter = 0
    start = 0

    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            # Try to break at a space near the boundary
            space_pos = text.rfind(" ", start + max_chars - 200, end)
            if space_pos > start:
                end = space_pos + 1
        sub_counter += 1
        chunk = text[start:end].strip()
        if chunk:
            sub_sections.append(
                SectionRecord(
                    section_id=f"{section.section_id}.{sub_counter}",
                    heading_path=list(section.heading_path),
                    heading_text=section.heading_text,
                    text=chunk,
                    char_start=section.char_start + start,
                    char_end=section.char_start + end,
                    source_format=section.source_format,
                    metadata=dict(section.metadata),
                )
            )
        start = end

    return sub_sections or [section]


# ---------------------------------------------------------------------------
# Private helpers — markdown parsing
# ---------------------------------------------------------------------------


def _extract_sections_markdown(markdown: str) -> list[SectionRecord]:
    """Split markdown by heading boundaries into sections."""
    # Find all headings with positions
    headings = list(_MD_HEADING_RE.finditer(markdown))

    if not headings:
        # No headings: single section or paragraph splits
        return [
            SectionRecord(
                section_id="S-01",
                heading_path=[],
                heading_text=None,
                text=markdown.strip(),
                char_start=0,
                char_end=len(markdown),
                source_format="markdown",
            )
        ]

    sections: list[SectionRecord] = []
    counter = 0
    heading_stack: dict[int, str] = {}

    # Content before first heading (if any)
    pre_content = markdown[: headings[0].start()].strip()
    if pre_content:
        counter += 1
        sections.append(
            SectionRecord(
                section_id=f"S-{counter:02d}",
                heading_path=[],
                heading_text=None,
                text=pre_content,
                char_start=0,
                char_end=headings[0].start(),
                source_format="markdown",
            )
        )

    for i, match in enumerate(headings):
        level = len(match.group(1)) - 1  # h1=0, h2=1, etc.
        heading_text = match.group(2).strip()

        # Update heading stack (D-07: track actual levels, no gap-filling)
        keys_to_remove = [k for k in heading_stack if k >= level]
        for k in keys_to_remove:
            del heading_stack[k]
        heading_stack[level] = heading_text

        # Section content: from end of heading line to start of next heading
        content_start = match.end()
        content_end = headings[i + 1].start() if i + 1 < len(headings) else len(markdown)
        content = markdown[content_start:content_end].strip()

        counter += 1
        path = [heading_stack[k] for k in sorted(heading_stack)]
        sections.append(
            SectionRecord(
                section_id=f"S-{counter:02d}",
                heading_path=list(path),
                heading_text=heading_text,
                text=content,
                char_start=content_start,
                char_end=content_end,
                source_format="markdown",
            )
        )

    return sections


def _extract_links_markdown(
    markdown: str, base_url: str, sections: list[SectionRecord]
) -> list[LinkRecord]:
    """Extract [text](url) links from markdown with inferred context."""
    links: list[LinkRecord] = []
    counter = 0
    base_domain = urlparse(base_url).netloc.lower() if base_url else ""

    for match in _MD_LINK_RE.finditer(markdown):
        anchor_text = match.group(1)
        href = match.group(2).strip()

        if not href:
            continue

        # Resolve relative URLs
        if base_url and not urlparse(href).scheme:
            href = urljoin(base_url, href)

        # Infer surrounding context (50 chars before/after)
        start = max(0, match.start() - 50)
        end = min(len(markdown), match.end() + 50)
        surrounding = markdown[start:end].strip()

        # Find which section this link belongs to
        source_section_id: str | None = None
        nearest_heading = ""
        heading_path: list[str] = []
        link_pos = match.start()
        for section in sections:
            if section.char_start <= link_pos < section.char_end:
                source_section_id = section.section_id
                heading_path = list(section.heading_path)
                nearest_heading = section.heading_text or ""
                break

        # Same-domain detection
        is_same_domain: bool | None = None
        if base_domain:
            link_domain = urlparse(href).netloc.lower()
            is_same_domain = link_domain == base_domain or not link_domain

        counter += 1
        links.append(
            LinkRecord(
                link_id=f"L-{counter:02d}",
                href=href,
                anchor_text=anchor_text,
                surrounding_text=surrounding,
                nearest_heading=nearest_heading,
                heading_path=heading_path,
                is_same_domain=is_same_domain,
                source_section_id=source_section_id,
                source_format="markdown",
            )
        )

    return links


# ---------------------------------------------------------------------------
# PDF text parsing
# ---------------------------------------------------------------------------

# Heuristics for detecting headings in PDF-extracted text:
# - ALL CAPS lines (>3 words or roman-numeral prefixed)
# - Numbered section lines: "1.", "1.1", "A."
# - "Principle N" / "Article N" / "Section N" patterns
_MAX_HEADING_CHARS = 120
_MIN_CAPS_WORDS = 3


def parse_pdf_text(
    text: str, base_url: str = ""
) -> tuple[list[SectionRecord], list[LinkRecord]]:
    """Parse PDF-extracted text into structured sections using heading heuristics.

    PDF-extracted text lacks markdown headings. This parser detects structural
    boundaries using ALL-CAPS lines, numbered sections, and short-line heuristics
    to recover the document's heading hierarchy.

    Links are extracted via the markdown link regex (URLs sometimes survive
    PDF text extraction).
    """
    lines = text.split("\n")
    headings: list[tuple[int, str, int]] = []  # (line_index, heading_text, level)

    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or len(stripped) > _MAX_HEADING_CHARS:
            continue

        level = _classify_pdf_heading(stripped, lines, i)
        if level is not None:
            headings.append((i, stripped, level))

    if not headings:
        # No structure detected — fall back to markdown parser
        return parse_markdown(text, base_url)

    # Build sections from detected headings
    sections: list[SectionRecord] = []
    counter = 0
    heading_stack: dict[int, str] = {}

    # Content before first heading
    pre_lines = lines[:headings[0][0]]
    pre_content = "\n".join(pre_lines).strip()
    if pre_content and len(pre_content) > 50:
        counter += 1
        sections.append(SectionRecord(
            section_id=f"S-{counter:02d}",
            heading_path=[],
            heading_text=None,
            text=pre_content,
            char_start=0,
            char_end=len(pre_content),
            source_format="pdf_text",
        ))

    for idx, (line_i, heading_text, level) in enumerate(headings):
        # Update heading stack
        keys_to_remove = [k for k in heading_stack if k >= level]
        for k in keys_to_remove:
            del heading_stack[k]
        heading_stack[level] = heading_text

        # Section content: from line after heading to next heading
        content_start = line_i + 1
        content_end = headings[idx + 1][0] if idx + 1 < len(headings) else len(lines)
        content = "\n".join(lines[content_start:content_end]).strip()

        if not content:
            continue

        counter += 1
        path = [heading_stack[k] for k in sorted(heading_stack)]
        sections.append(SectionRecord(
            section_id=f"S-{counter:02d}",
            heading_path=list(path),
            heading_text=heading_text,
            text=content,
            char_start=content_start,
            char_end=content_end,
            source_format="pdf_text",
        ))

    # Extract links (URLs sometimes survive in PDF text)
    links = _extract_links_markdown(text, base_url, sections)
    links = _filter_junk_links(links)
    links = _dedup_links(links)

    # Sub-split oversized sections
    final_sections: list[SectionRecord] = []
    for section in sections:
        final_sections.extend(_subsplit_section(section, MAX_SECTION_CHARS))

    logger.info(
        "Parsed %d sections, %d links from pdf_text source",
        len(final_sections),
        len(links),
    )
    return final_sections, links


def _classify_pdf_heading(
    line: str, all_lines: list[str], line_idx: int
) -> int | None:
    """Classify a line as a PDF heading and return its level, or None.

    Level 0 = top-level (ALL CAPS, roman numeral prefix)
    Level 1 = sub-section (numbered like 1., A., Principle N)
    Level 2 = sub-sub-section (numbered like 1.1)
    """
    stripped = line.strip()

    # Skip page numbers and short artifacts
    if stripped.isdigit() or len(stripped) < 3:
        return None

    # ALL CAPS lines with enough words → top-level heading
    words = stripped.split()
    alpha_words = [w for w in words if w.strip(".,;:()—-").isalpha()]
    if (
        len(alpha_words) >= _MIN_CAPS_WORDS
        and all(w.strip(".,;:()—-").isupper() for w in alpha_words)
    ):
        return 0

    # Roman numeral prefix: "I.", "II.", "III."
    if re.match(r"^[IVXLC]+\.\s+.+$", stripped):
        return 0

    # "Principle N" / "Article N" / "Section N"
    if re.match(r"^(?:Principle|Article|Section)\s+\d+[.:]?\s*", stripped, re.IGNORECASE):
        return 1

    # Dotted number prefix: "1.", "1.1", "1.1.2"
    numbered = re.match(r"^(\d{1,3}(?:\.\d{1,3})*)\.\s+(.+)$", stripped)
    if numbered and _is_followed_by_content(all_lines, line_idx):
        depth = numbered.group(1).count(".")
        return 1 + depth

    # Letter prefix: "A.", "B."
    if re.match(r"^[A-Z]\.\s+.+$", stripped) and _is_followed_by_content(all_lines, line_idx):
        return 1

    return None


def _is_followed_by_content(lines: list[str], heading_idx: int) -> bool:
    """Check that the lines after this heading have substantial content."""
    for i in range(heading_idx + 1, min(heading_idx + 4, len(lines))):
        stripped = lines[i].strip()
        if stripped and len(stripped) > 30:
            return True
    return False
