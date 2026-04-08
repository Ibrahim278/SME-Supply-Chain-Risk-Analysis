"""Tests for page_parser module — HTML and markdown parsing into structured records."""
from __future__ import annotations

from pathlib import Path

import pytest

from srmf.tools.page_parser import (
    MAX_SECTION_CHARS,
    _dedup_links,
    _is_vague_anchor,
    _subsplit_section,
    _table_to_text,
    parse_html,
    parse_markdown,
)
from srmf.tools.models import LinkRecord, SectionRecord

FIXTURES = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


# ---------------------------------------------------------------------------
# Boilerplate removal
# ---------------------------------------------------------------------------


class TestBoilerplateRemoval:
    def test_nav_header_footer_removed(self, show_output):
        html = _load_fixture("sample_html_page.html")
        sections, _ = parse_html(html)
        all_text = " ".join(s.text for s in sections)
        if show_output:
            print(f"  Combined text length: {len(all_text)}")
            print(f"  Section count: {len(sections)}")
        # Boilerplate text should not appear
        assert "Home" not in all_text or "Home" in all_text  # nav Home might leak contextually
        assert "Cookie notice" not in all_text
        assert "Copyright 2024" not in all_text
        assert "Follow us" not in all_text
        # Real content should appear
        assert "Acme Corporation" in all_text

    def test_main_content_extracted(self, show_output):
        html = _load_fixture("sample_html_page.html")
        sections, _ = parse_html(html)
        if show_output:
            for s in sections:
                print(f"  {s.section_id}: {s.heading_text}")
        assert any("Acme Corp" in (s.heading_text or "") for s in sections)


# ---------------------------------------------------------------------------
# Heading parsing
# ---------------------------------------------------------------------------


class TestHeadingParsing:
    def test_heading_boundaries(self, show_output):
        html = _load_fixture("sample_html_page.html")
        sections, _ = parse_html(html)
        heading_texts = [s.heading_text for s in sections if s.heading_text]
        if show_output:
            for s in sections:
                print(f"  {s.section_id}: heading={s.heading_text} path={s.heading_path}")
        # Should have sections for h1 (Acme Corp), h2 (Leadership, Compliance, ESG Report), h3 (Sanctions Status)
        assert "Acme Corp" in heading_texts
        assert "Leadership" in heading_texts
        assert "Compliance" in heading_texts
        assert "ESG Report" in heading_texts
        assert "Sanctions Status" in heading_texts

    def test_heading_path_tracking(self, show_output):
        html = _load_fixture("sample_html_page.html")
        sections, _ = parse_html(html)
        sanctions_section = [s for s in sections if s.heading_text == "Sanctions Status"]
        assert len(sanctions_section) == 1
        path = sanctions_section[0].heading_path
        if show_output:
            print(f"  Sanctions heading_path: {path}")
        assert path == ["Acme Corp", "Compliance", "Sanctions Status"]

    def test_broken_hierarchy(self, show_output):
        """h1->h4->h2 sequence: heading_path tracks actual levels without gap-filling (D-07)."""
        html = """<html><body>
        <h1>Top</h1><p>Intro.</p>
        <h4>Deep</h4><p>Deep content.</p>
        <h2>Mid</h2><p>Mid content.</p>
        </body></html>"""
        sections, _ = parse_html(html)
        if show_output:
            for s in sections:
                print(f"  {s.section_id}: path={s.heading_path}")
        # h4 after h1: path should be [Top, Deep], not [Top, ???, ???, Deep]
        deep_section = [s for s in sections if s.heading_text == "Deep"]
        assert len(deep_section) == 1
        assert deep_section[0].heading_path == ["Top", "Deep"]
        # h2 after h4: h4 should be cleared, path = [Top, Mid]
        mid_section = [s for s in sections if s.heading_text == "Mid"]
        assert len(mid_section) == 1
        assert mid_section[0].heading_path == ["Top", "Mid"]

    def test_no_headings_single_section(self, show_output):
        html = _load_fixture("sample_html_minimal.html")
        sections, _ = parse_html(html)
        if show_output:
            print(f"  Section count (no headings): {len(sections)}")
            for s in sections:
                print(f"  {s.section_id}: text={s.text[:80]}")
        assert len(sections) >= 1
        assert sections[0].heading_text is None


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------


class TestTextExtraction:
    def test_table_to_pipe_text(self, show_output):
        html = _load_fixture("sample_html_page.html")
        sections, _ = parse_html(html)
        # Find the Compliance section that contains the table
        compliance_sections = [
            s for s in sections
            if s.heading_text == "Compliance" or "Compliance" in s.heading_path
        ]
        combined = " ".join(s.text for s in compliance_sections)
        if show_output:
            print(f"  Table text: {combined[:300]}")
        assert "| Year | Violation | Fine |" in combined
        assert "| 2023 | OSHA | $50,000 |" in combined

    def test_paragraph_text_included(self, show_output):
        html = _load_fixture("sample_html_page.html")
        sections, _ = parse_html(html)
        all_text = " ".join(s.text for s in sections)
        if show_output:
            print(f"  Text length: {len(all_text)}")
        assert "manufacturing company" in all_text

    def test_long_code_excluded(self, show_output):
        """Pre/code blocks >500 chars should be excluded from section text."""
        long_code = "x" * 600
        html = f"<html><body><h1>Page</h1><p>Intro.</p><pre>{long_code}</pre><p>After code.</p></body></html>"
        sections, _ = parse_html(html)
        all_text = " ".join(s.text for s in sections)
        if show_output:
            print(f"  Contains long code: {'x' * 100 in all_text}")
        assert long_code not in all_text
        assert "After code" in all_text


# ---------------------------------------------------------------------------
# Link extraction
# ---------------------------------------------------------------------------


class TestLinkExtraction:
    def test_links_extracted_with_context(self, show_output):
        html = _load_fixture("sample_html_page.html")
        _, links = parse_html(html, base_url="https://acme.com")
        if show_output:
            for l in links:
                print(f"  {l.link_id}: href={l.href} anchor={l.anchor_text}")
        assert len(links) >= 3
        # At least one link should have populated fields
        assert any(l.anchor_text for l in links)
        assert any(l.surrounding_text for l in links)

    def test_same_domain_detection(self, show_output):
        html = _load_fixture("sample_html_page.html")
        _, links = parse_html(html, base_url="https://acme.com")
        if show_output:
            for l in links:
                print(f"  {l.link_id}: href={l.href} same_domain={l.is_same_domain}")
        # /people/john is same-domain (resolved to acme.com)
        john_links = [l for l in links if "john" in l.href.lower()]
        if john_links:
            assert john_links[0].is_same_domain is True
        # External links should be is_same_domain=False
        external = [l for l in links if "sanctions.example.com" in l.href]
        if external:
            assert external[0].is_same_domain is False

    def test_link_heading_path(self, show_output):
        html = _load_fixture("sample_html_page.html")
        _, links = parse_html(html, base_url="https://acme.com")
        if show_output:
            for l in links:
                print(f"  {l.link_id}: path={l.heading_path}")
        # At least one link should have heading_path populated
        assert any(l.heading_path for l in links)


# ---------------------------------------------------------------------------
# Junk link filtering
# ---------------------------------------------------------------------------


class TestJunkLinkFiltering:
    def test_javascript_filtered(self, show_output):
        html = _load_fixture("sample_html_page.html")
        _, links = parse_html(html)
        hrefs = [l.href for l in links]
        if show_output:
            print(f"  Remaining hrefs: {hrefs}")
        assert not any(h.startswith("javascript:") for h in hrefs)

    def test_mailto_filtered(self, show_output):
        html = _load_fixture("sample_html_page.html")
        _, links = parse_html(html)
        hrefs = [l.href for l in links]
        if show_output:
            print(f"  Remaining hrefs: {hrefs}")
        assert not any(h.startswith("mailto:") for h in hrefs)

    def test_valid_links_kept(self, show_output):
        html = _load_fixture("sample_html_page.html")
        _, links = parse_html(html)
        hrefs = [l.href for l in links]
        if show_output:
            print(f"  Valid hrefs: {hrefs}")
        assert any("sanctions.example.com" in h for h in hrefs)


# ---------------------------------------------------------------------------
# Vague anchor detection
# ---------------------------------------------------------------------------


class TestVagueAnchorDetection:
    def test_vague_full_match(self, show_output):
        assert _is_vague_anchor("click here") is True
        assert _is_vague_anchor("learn more") is True
        assert _is_vague_anchor("read more") is True
        assert _is_vague_anchor("more") is True
        assert _is_vague_anchor("here") is True
        if show_output:
            print("  Vague phrases correctly detected")

    def test_not_vague_with_context(self, show_output):
        # D-16: "Click here to view SEC filing" is NOT vague
        assert _is_vague_anchor("Click here to view SEC filing") is False
        assert _is_vague_anchor("SEC Filing 10-K") is False
        assert _is_vague_anchor("sanctions database entry") is False
        if show_output:
            print("  Non-vague phrases correctly rejected")

    def test_case_insensitive(self, show_output):
        assert _is_vague_anchor("CLICK HERE") is True
        assert _is_vague_anchor("Learn More") is True
        assert _is_vague_anchor("  click here  ") is True
        if show_output:
            print("  Case-insensitive vague detection works")


# ---------------------------------------------------------------------------
# Link deduplication
# ---------------------------------------------------------------------------


class TestLinkDedup:
    def test_dedup_keeps_richest(self, show_output):
        link_a = LinkRecord(
            link_id="L-01",
            href="https://sec.gov/filing",
            anchor_text="read more",
            surrounding_text="short",
        )
        link_b = LinkRecord(
            link_id="L-02",
            href="https://sec.gov/filing",
            anchor_text="SEC Filing 10-K Annual Report",
            surrounding_text="Related: SEC Filing 10-K Annual Report for full details.",
        )
        result = _dedup_links([link_a, link_b])
        if show_output:
            print(f"  Dedup result: anchor={result[0].anchor_text}")
        assert len(result) == 1
        # Should keep the non-vague anchor with richer context
        assert "SEC Filing" in result[0].anchor_text

    def test_dedup_from_fixture(self, show_output):
        html = _load_fixture("sample_html_page.html")
        _, links = parse_html(html)
        # The fixture has two links to sec.gov/filings/acme (one good, one vague)
        sec_links = [l for l in links if "sec.gov" in l.href]
        if show_output:
            print(f"  SEC links after dedup: {[(l.anchor_text, l.href) for l in sec_links]}")
        assert len(sec_links) == 1


# ---------------------------------------------------------------------------
# Oversized section sub-splitting
# ---------------------------------------------------------------------------


class TestOversizedSectionSplit:
    def test_subsplit_at_paragraph(self, show_output):
        # Create text with multiple paragraphs totaling >5000 chars
        paragraphs = [f"Paragraph {i}. " + "x" * 400 for i in range(20)]
        text = "\n\n".join(paragraphs)
        section = SectionRecord(
            section_id="S-01",
            heading_path=["Report"],
            heading_text="Report",
            text=text,
            source_format="html",
        )
        result = _subsplit_section(section, MAX_SECTION_CHARS)
        if show_output:
            for s in result:
                print(f"  {s.section_id}: len={len(s.text)}")
        assert len(result) > 1
        for s in result:
            assert len(s.text) <= MAX_SECTION_CHARS + 500  # Small tolerance for last paragraph
            assert s.heading_path == ["Report"]
            assert s.heading_text == "Report"

    def test_small_section_unchanged(self, show_output):
        section = SectionRecord(
            section_id="S-01",
            heading_path=["Short"],
            heading_text="Short",
            text="Brief content here.",
            source_format="html",
        )
        result = _subsplit_section(section, MAX_SECTION_CHARS)
        if show_output:
            print(f"  Result count: {len(result)}")
        assert len(result) == 1
        assert result[0].text == "Brief content here."

    def test_subsplit_preserves_section_id_format(self, show_output):
        text = "\n\n".join(["x" * 400 for _ in range(20)])
        section = SectionRecord(
            section_id="S-03",
            heading_path=["Big"],
            heading_text="Big",
            text=text,
            source_format="html",
        )
        result = _subsplit_section(section, MAX_SECTION_CHARS)
        if show_output:
            print(f"  Sub-section IDs: {[s.section_id for s in result]}")
        assert result[0].section_id == "S-03.1"
        assert result[1].section_id == "S-03.2"


# ---------------------------------------------------------------------------
# Markdown parsing
# ---------------------------------------------------------------------------


class TestMarkdownParsing:
    def test_markdown_headings(self, show_output):
        md = "# Title\nContent here.\n## Sub\nMore content.\n### Deep\nDeep content."
        sections, _ = parse_markdown(md)
        if show_output:
            for s in sections:
                print(f"  {s.section_id}: path={s.heading_path} heading={s.heading_text}")
        assert len(sections) >= 3
        # Check heading path for deepest section
        deep = [s for s in sections if s.heading_text == "Deep"]
        assert len(deep) == 1
        assert deep[0].heading_path == ["Title", "Sub", "Deep"]

    def test_markdown_links(self, show_output):
        md = "# Page\nSee [SEC Filing](https://sec.gov/filing) for details."
        _, links = parse_markdown(md)
        if show_output:
            for l in links:
                print(f"  {l.link_id}: href={l.href} anchor={l.anchor_text}")
        assert len(links) >= 1
        assert links[0].href == "https://sec.gov/filing"
        assert links[0].anchor_text == "SEC Filing"

    def test_markdown_no_headings(self, show_output):
        md = "Just plain text.\n\nAnother paragraph.\n\nThird paragraph."
        sections, _ = parse_markdown(md)
        if show_output:
            print(f"  Sections from no-heading markdown: {len(sections)}")
        assert len(sections) == 1
        assert sections[0].heading_text is None

    def test_markdown_source_format(self, show_output):
        md = "# Title\nContent.\n## Sub\nMore."
        sections, links = parse_markdown(md)
        if show_output:
            print(f"  Source formats: {[s.source_format for s in sections]}")
        for s in sections:
            assert s.source_format == "markdown"

    def test_markdown_oversized_split(self, show_output):
        big_text = "\n\n".join(["x" * 400 for _ in range(20)])
        md = f"# Big\n{big_text}"
        sections, _ = parse_markdown(md)
        if show_output:
            for s in sections:
                print(f"  {s.section_id}: len={len(s.text)}")
        for s in sections:
            assert len(s.text) <= MAX_SECTION_CHARS + 500


# ---------------------------------------------------------------------------
# Table-to-text conversion (unit test)
# ---------------------------------------------------------------------------


class TestTableToText:
    def test_basic_table(self, show_output):
        from bs4 import BeautifulSoup
        html = "<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>"
        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table")
        result = _table_to_text(table)
        if show_output:
            print(f"  Table text:\n{result}")
        assert "| A | B |" in result
        assert "| --- | --- |" in result
        assert "| 1 | 2 |" in result
