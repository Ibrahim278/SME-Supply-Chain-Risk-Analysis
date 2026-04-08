"""Shared PDF utilities — detection, response sniffing, and text extraction.

All extraction uses PyMuPDF (pymupdf) for quality text and table handling.

Public API:
    looks_like_pdf(url)                 -- heuristic URL check
    is_pdf_response(content_type, body) -- sniff HTTP response
    extract_pdf_text(pdf_bytes)         -- extract text from PDF bytes
    PDF_URL_RE                          -- compiled regex for PDF URLs in text
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

# Regex for extracting PDF URLs from scraped text / markdown.
# Case-insensitive, matches .pdf with optional query params (e.g., .pdf?download=1).
PDF_URL_RE = re.compile(r'https?://[^\s")\]]+\.pdf(?:\?[^\s")\]]*)?', re.IGNORECASE)


def looks_like_pdf(url: str) -> bool:
    """Check if a URL looks like a PDF link.

    Checks both the path extension and query string for PDF indicators.
    """
    parsed = urlparse(url)
    path_lower = (parsed.path or "").lower()
    query_lower = (parsed.query or "").lower()
    return path_lower.endswith(".pdf") or "pdf" in query_lower


def is_pdf_response(content_type: str, body: bytes) -> bool:
    """Sniff an HTTP response to determine if it contains a PDF.

    Checks the Content-Type header and the PDF magic bytes (%PDF-).
    """
    if "application/pdf" in content_type:
        return True
    return len(body) >= 5 and body[:5] == b"%PDF-"


def extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract text from PDF binary using PyMuPDF.

    Returns page texts joined by double newlines. Empty pages are skipped.
    """
    import pymupdf

    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pages = []
    for page in doc:
        text = page.get_text()
        if text.strip():
            pages.append(text)
    doc.close()
    return "\n\n".join(pages)
