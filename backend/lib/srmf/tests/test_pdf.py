"""Tests for shared PDF utilities."""
from __future__ import annotations

import pytest

from srmf.tools.pdf import PDF_URL_RE, is_pdf_response, looks_like_pdf


# ---------------------------------------------------------------------------
# TestLooksLikePdf
# ---------------------------------------------------------------------------


class TestLooksLikePdf:
    """Tests for URL-based PDF detection."""

    def test_path_ending_pdf(self, show_output):
        result = looks_like_pdf("https://example.com/report.pdf")
        if show_output:
            print(f"report.pdf -> {result}")
        assert result is True

    def test_path_ending_pdf_uppercase(self, show_output):
        result = looks_like_pdf("https://example.com/report.PDF")
        if show_output:
            print(f"report.PDF -> {result}")
        assert result is True

    def test_pdf_in_query_string(self, show_output):
        result = looks_like_pdf("https://example.com/download?format=pdf&id=123")
        if show_output:
            print(f"format=pdf in query -> {result}")
        assert result is True

    def test_html_page(self, show_output):
        result = looks_like_pdf("https://example.com/page.html")
        if show_output:
            print(f"page.html -> {result}")
        assert result is False

    def test_no_extension(self, show_output):
        result = looks_like_pdf("https://example.com/document")
        if show_output:
            print(f"no extension -> {result}")
        assert result is False

    def test_pdf_in_path_segment(self, show_output):
        """'pdf' in a path segment (not extension) should not match."""
        result = looks_like_pdf("https://example.com/pdf/report.html")
        if show_output:
            print(f"/pdf/ in path -> {result}")
        assert result is False

    def test_empty_url(self, show_output):
        result = looks_like_pdf("")
        if show_output:
            print(f"empty URL -> {result}")
        assert result is False


# ---------------------------------------------------------------------------
# TestIsPdfResponse
# ---------------------------------------------------------------------------


class TestIsPdfResponse:
    """Tests for HTTP response PDF sniffing."""

    def test_content_type_application_pdf(self, show_output):
        result = is_pdf_response("application/pdf", b"")
        if show_output:
            print(f"application/pdf -> {result}")
        assert result is True

    def test_content_type_with_charset(self, show_output):
        result = is_pdf_response("application/pdf; charset=utf-8", b"")
        if show_output:
            print(f"application/pdf; charset=utf-8 -> {result}")
        assert result is True

    def test_magic_bytes(self, show_output):
        result = is_pdf_response("application/octet-stream", b"%PDF-1.4 content")
        if show_output:
            print(f"%%PDF- magic bytes -> {result}")
        assert result is True

    def test_html_content_type(self, show_output):
        result = is_pdf_response("text/html", b"<html>")
        if show_output:
            print(f"text/html -> {result}")
        assert result is False

    def test_empty_body_no_pdf_type(self, show_output):
        result = is_pdf_response("application/octet-stream", b"")
        if show_output:
            print(f"empty body, octet-stream -> {result}")
        assert result is False

    def test_short_body_not_pdf(self, show_output):
        result = is_pdf_response("", b"abc")
        if show_output:
            print(f"short non-PDF body -> {result}")
        assert result is False


# ---------------------------------------------------------------------------
# TestPdfUrlRe
# ---------------------------------------------------------------------------


class TestPdfUrlRe:
    """Tests for PDF URL regex extraction."""

    def test_basic_pdf_url(self, show_output):
        text = "Download report at https://example.com/report.pdf here."
        matches = PDF_URL_RE.findall(text)
        if show_output:
            print(f"Matches: {matches}")
        assert matches == ["https://example.com/report.pdf"]

    def test_uppercase_pdf(self, show_output):
        text = "See https://example.com/REPORT.PDF for details."
        matches = PDF_URL_RE.findall(text)
        if show_output:
            print(f"Matches: {matches}")
        assert len(matches) == 1
        assert "REPORT.PDF" in matches[0]

    def test_pdf_with_query_params(self, show_output):
        text = "Link: https://example.com/doc.pdf?download=1&token=abc"
        matches = PDF_URL_RE.findall(text)
        if show_output:
            print(f"Matches: {matches}")
        assert len(matches) == 1
        assert "download=1" in matches[0]

    def test_multiple_pdfs(self, show_output):
        text = "See https://a.com/1.pdf and https://b.com/2.pdf for info."
        matches = PDF_URL_RE.findall(text)
        if show_output:
            print(f"Matches: {matches}")
        assert len(matches) == 2

    def test_no_pdf_urls(self, show_output):
        text = "Visit https://example.com/page.html for more."
        matches = PDF_URL_RE.findall(text)
        if show_output:
            print(f"Matches: {matches}")
        assert matches == []

    def test_pdf_in_markdown_link(self, show_output):
        text = "[Report](https://example.com/report.pdf)"
        matches = PDF_URL_RE.findall(text)
        if show_output:
            print(f"Matches: {matches}")
        assert len(matches) == 1
        # Should not include the closing paren
        assert ")" not in matches[0]

    def test_pdf_in_quoted_string(self, show_output):
        text = 'href="https://example.com/doc.pdf"'
        matches = PDF_URL_RE.findall(text)
        if show_output:
            print(f"Matches: {matches}")
        assert len(matches) == 1
        assert '"' not in matches[0]
