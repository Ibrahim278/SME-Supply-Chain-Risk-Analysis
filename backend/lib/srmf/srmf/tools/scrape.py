"""Content acquisition: BrightData scraping with PDF fallback."""
from __future__ import annotations

import json
import logging
import re
from urllib.parse import urljoin, urlparse

import httpx

from srmf.settings import SrmfSettings
from srmf.tools.brightdata_mcp import (
    BrightDataError,
    brightdata_scrape,
    brightdata_scrape_batch,
    brightdata_scrape_html,
)
from srmf.utils import timed

# Module-level scrape settings — configured via configure(), uses defaults if not called
_scrape_fallback_timeout: float = 180.0

logger = logging.getLogger(__name__)

_MIN_CONTENT_CHARS = 100

# Per-run set of domains that returned no usable content.
# Prevents repeated scrape attempts against domains that block scrapers.
# Reset each run since tools are constructed fresh per run.
_failed_domains: set[str] = set()


def configure(settings: SrmfSettings) -> None:
    """Set scrape settings from SrmfSettings. Call once from registry setup."""
    global _scrape_fallback_timeout
    _scrape_fallback_timeout = settings.scrape_timeout


def _domain(url: str) -> str:
    return (urlparse(url).hostname or "").removeprefix("www.")


def reset_failed_domains() -> None:
    """Clear the failed domains set. Called at the start of each run."""
    _failed_domains.clear()


# ---------------------------------------------------------------------------
# Markdown cleaning — strip images, data URIs, resolve relative URLs
# ---------------------------------------------------------------------------

# Markdown image: ![alt](url) or ![alt](data:image/...)
_IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
# Inline data URIs (SVG, base64 images) that may appear outside markdown syntax
_DATA_URI_RE = re.compile(r"data:image/[^\s)\"']+")
# Relative markdown links: [text](/path) or [text](path)
_LINK_RE = re.compile(r"(\[[^\]]*\]\()(/[^)]+|(?!https?://|mailto:|#)[^)\s]+)(\))")


def clean_markdown(content: str, base_url: str) -> str:
    """Clean scraped markdown: remove images, resolve relative URLs.

    - Strips markdown image tags ``![...](...)`` (zero information value)
    - Strips inline ``data:image/`` URIs
    - Resolves relative URLs in markdown links to absolute using base_url
    - Collapses runs of blank lines left by removals
    """
    # Strip images
    content = _IMG_RE.sub("", content)
    # Strip stray data URIs
    content = _DATA_URI_RE.sub("", content)

    # Resolve relative URLs in links
    if base_url:
        def _resolve(m: re.Match) -> str:
            prefix, href, suffix = m.group(1), m.group(2), m.group(3)
            return prefix + urljoin(base_url, href) + suffix
        content = _LINK_RE.sub(_resolve, content)

    # Collapse blank lines (including whitespace-only lines) to max 2 newlines
    content = re.sub(r"(\n\s*){3,}", "\n\n", content)

    return content.strip()


def looks_like_pdf(url: str) -> bool:
    """Check if URL looks like a PDF link.

    Re-exported from ``srmf.tools.pdf`` for backward compatibility.
    """
    from srmf.tools.pdf import looks_like_pdf as _looks_like_pdf
    return _looks_like_pdf(url)


async def pdf_fallback(url: str) -> str | None:
    """Download URL via httpx and extract text with PyMuPDF."""
    from srmf.tools.pdf import extract_pdf_text, is_pdf_response

    try:
        async with httpx.AsyncClient(timeout=_scrape_fallback_timeout) as client:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            if not is_pdf_response(content_type, response.content) and not url.lower().endswith(".pdf"):
                return None
            text = extract_pdf_text(response.content)
            return text if text.strip() else None
    except Exception as exc:
        logger.warning("PDF fallback failed for %s: %s", url, exc)
        return None


@timed
async def scrape_url(url: str) -> tuple[str | None, list[str]]:
    """Scrape a URL via BrightData with PDF fallback.

    Returns (content, failed_sources). content is None on total failure.
    Tracks domains that fail or return thin content so future attempts
    are short-circuited without a network call.
    """
    domain = _domain(url)
    if domain and domain in _failed_domains:
        return None, [
            f"Domain '{domain}' returned no usable content on a previous "
            "attempt this run. Try a different source."
        ]

    failed_sources: list[str] = []

    # PDFs: download directly — BrightData's scraper can't parse them
    if looks_like_pdf(url):
        content = await pdf_fallback(url)
        if content is None:
            return None, ["PDF download/extraction failed"]
        if len(content) < _MIN_CONTENT_CHARS and domain:
            _failed_domains.add(domain)
        return content, failed_sources

    try:
        content = await brightdata_scrape(url)
    except BrightDataError as exc:
        # Don't mark domain as failed on BrightDataError — the error may be
        # page-specific (anti-bot, captcha) while other pages on the domain work.
        failed_sources.append("web_evidence")
        return None, [f"Scrape failed: {exc}"]

    content = clean_markdown(content, url)

    if len(content) < _MIN_CONTENT_CHARS and domain:
        _failed_domains.add(domain)

    return content, failed_sources


@timed
async def scrape_url_html(url: str) -> str | None:
    """Attempt HTML scrape via BrightData. Returns raw HTML or None on failure.

    Uses the ``scrape_as_html`` MCP tool to get structured HTML content
    instead of markdown. Checks ``_failed_domains`` for the URL's domain.
    Does NOT add to ``_failed_domains`` on failure (HTML failure is not
    a domain-level block; the markdown path still works).
    """
    hostname = urlparse(url).hostname or ""
    if hostname and hostname.removeprefix("www.") in _failed_domains:
        return None

    try:
        html = await brightdata_scrape_html(url)
    except BrightDataError:
        logger.debug("HTML scrape failed for %s, will fall back to markdown", url)
        return None
    except Exception:
        logger.debug("Unexpected error in HTML scrape for %s", url, exc_info=True)
        return None

    if not html or "<" not in html:
        logger.debug("scrape_as_html returned non-HTML content for %s", url)
        return None

    if len(html) < _MIN_CONTENT_CHARS:
        return None

    return html


async def scrape_batch(urls: list[str]) -> dict[str, str | None]:
    """Batch scrape via BrightData with individual fallback.

    Returns {url: content} mapping. content is None for failed URLs.
    Skips URLs whose domain already failed this run.
    """
    # Filter out already-failed domains
    live_urls = [u for u in urls if _domain(u) not in _failed_domains]
    contents: dict[str, str | None] = {
        u: None for u in urls if _domain(u) in _failed_domains
    }

    if live_urls:
        try:
            raw_batch = await brightdata_scrape_batch(live_urls)
            batch_result = _parse_batch_response(raw_batch, live_urls)
            # Clean and track domains that returned thin content
            for u, content in batch_result.items():
                if content is not None:
                    content = clean_markdown(content, u)
                domain = _domain(u)
                if content is not None and len(content) < _MIN_CONTENT_CHARS and domain:
                    _failed_domains.add(domain)
                contents[u] = content
            return contents
        except BrightDataError:
            pass

        for url in live_urls:
            try:
                content = await brightdata_scrape(url)
                content = clean_markdown(content, url)
                domain = _domain(url)
                if len(content) < _MIN_CONTENT_CHARS and domain:
                    _failed_domains.add(domain)
                contents[url] = content
            except BrightDataError:
                contents[url] = None

    return contents


def _extract_content(item: object) -> str | None:
    """Extract string content from a batch response item (str or dict)."""
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        return item.get("content") or item.get("markdown") or item.get("text")
    return None


def _parse_batch_response(raw: str, urls: list[str]) -> dict[str, str | None]:
    """Parse scrape_batch response into {url: content} mapping."""
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return {url: _extract_content(item) for url, item in zip(urls, parsed)}
        if isinstance(parsed, dict):
            return {url: _extract_content(parsed.get(url)) for url in urls}
    except (json.JSONDecodeError, TypeError):
        pass
    if len(urls) == 1:
        return {urls[0]: raw}
    return {url: None for url in urls}
