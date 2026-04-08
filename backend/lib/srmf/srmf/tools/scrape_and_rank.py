"""Scrape a URL via BrightData and return relevance-ranked sections as compact JSON.

Standalone tool — no pipeline DI required. PDFs fetched via httpx +
PyMuPDF text extraction. All other URLs fetched via BrightData direct
API (Web Unlocker — handles JS rendering and bot bypass). Falls back to
a shared Playwright browser server (with JS rendering) when BrightData
is unavailable. Parses into structured sections and ranks by relevance.
Supports two ranking modes:

  Hybrid (default): 50% instruction-aware Qwen3-Embedding + 50% lexical.
    --instruct controls the semantic direction via "Instruct: {task}\\nQuery:
    {supplier} {country} {sector}" (Qwen3-Embedding format). --goal feeds
    lexical ranking only (token matching, heading overlap).
  Lexical-only (--no-embeddings): entity, country, sector, heading, and
    goal-token matching without semantic similarity.

The calling agent does its own evidence extraction.

Usage:
    # Hybrid ranking (default) — --goal for lexical, --instruct/--query for semantic:
    .venv/bin/python -m srmf.tools.scrape_and_rank \
        --url "https://example.com/page" \
        --goal "sanctions debarment OFAC UFLPA" \
        --instruct "Find sanctions designations, debarment records, and watchlist entries" \
        --query "Vedanta Limited sanctions and debarment status in India" \
        --supplier "Vedanta Limited" --country IN --sector Mining

    # Lexical-only ranking (no embeddings):
    .venv/bin/python -m srmf.tools.scrape_and_rank \
        --url "https://example.com/page" \
        --goal "sanctions debarment OFAC UFLPA" \
        --supplier "Vedanta Limited" --country IN --sector Mining \
        --no-embeddings

    # --query auto-built from supplier+country+sector when omitted:
    .venv/bin/python -m srmf.tools.scrape_and_rank \
        --file /tmp/scraped.md --format markdown \
        --goal "environmental violations pollution contamination" \
        --instruct "Find environmental incidents, regulatory penalties, and pollution records" \
        --supplier "Xinjiang Zhongtai Chemical" --country CN --sector Chemicals

    Options:
        --max-sections 5    (default: 10)
        --max-chars 3000    (default: 5000 per section)
        --no-links          (omit links from output)
        --no-embeddings     (lexical-only ranking, skip semantic similarity)
        --instruct "..."    (Instruct: side — retrieval task description)
        --query "..."       (Query: side — overrides auto-built supplier+country+sector)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from srmf.tools.embeddings import DEFAULT_INSTRUCTION, build_default_query, embed_and_score_evidence
from srmf.tools.models import LinkRecord, SectionRecord
from srmf.tools.page_parser import parse_html, parse_markdown, parse_pdf_text
from srmf.tools.pdf import extract_pdf_text, is_pdf_response, looks_like_pdf
from srmf.tools.ranking import rank_sections_and_links as rank

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Content acquisition — PDFs via httpx, everything else via BrightData API
# ---------------------------------------------------------------------------

_BRIGHTDATA_API_URL = "https://api.brightdata.com/request"
_BRIGHTDATA_ZONE = "web_unlocker1"


async def _fetch_pdf_httpx(url: str) -> tuple[str, str]:
    """Download PDF via httpx and extract text with PyMuPDF."""
    import httpx

    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (compatible; SRMF/1.0)"},
        verify=False,
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")
        if not is_pdf_response(content_type, resp.content):
            raise RuntimeError(f"Expected PDF but got {content_type}")
        text = extract_pdf_text(resp.content)
        return text, "pdf_text"


async def _fetch_brightdata_api(url: str) -> tuple[str, str]:
    """Fetch URL via BrightData direct API (Web Unlocker).

    Handles JS-rendered pages, bot-protected sites, and PDFs.
    """
    import httpx

    from srmf.settings import SrmfSettings

    settings = SrmfSettings.from_env()
    mcp_url = settings.brightdata.mcp_url
    token = ""
    if "token=" in mcp_url:
        token = mcp_url.split("token=")[1].split("&")[0]
    if not token:
        raise RuntimeError("No BrightData API token available")

    async with httpx.AsyncClient(timeout=60.0, verify=False) as client:
        resp = await client.post(
            _BRIGHTDATA_API_URL,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
            json={"zone": _BRIGHTDATA_ZONE, "url": url, "format": "raw"},
        )
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")

        bd_error = resp.headers.get("x-brd-error", "")
        if bd_error:
            raise RuntimeError(f"BrightData error: {bd_error}")

        if is_pdf_response(content_type, resp.content):
            logger.info("BrightData returned PDF, extracting text with PyMuPDF")
            text = extract_pdf_text(resp.content)
            return text, "pdf_text"
        if "text/html" in content_type or "application/xhtml" in content_type:
            return resp.text, "html"
        return resp.text, "markdown"


_PLAYWRIGHT_PORT = 3100
_PLAYWRIGHT_HOST = "127.0.0.1"
_PLAYWRIGHT_MAX_CLIENTS = 5
_PLAYWRIGHT_PID_FILE = Path("/tmp/playwright-server.pid")


def _playwright_port_open() -> bool:
    """Check if the Playwright server is listening."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((_PLAYWRIGHT_HOST, _PLAYWRIGHT_PORT)) == 0


def _ensure_playwright_server() -> None:
    """Start the shared Playwright browser server if not already running."""
    if _playwright_port_open():
        return

    # Check stale PID file
    if _PLAYWRIGHT_PID_FILE.exists():
        try:
            old_pid = int(_PLAYWRIGHT_PID_FILE.read_text().strip())
            os.kill(old_pid, 0)
            # Process exists but port not open — give it a moment
            for _ in range(10):
                if _playwright_port_open():
                    return
                time.sleep(0.25)
        except (ValueError, OSError):
            pass  # Stale PID, proceed to start new server

    logger.info("Starting Playwright browser server on port %d (max-clients=%d)",
                _PLAYWRIGHT_PORT, _PLAYWRIGHT_MAX_CLIENTS)

    proc = subprocess.Popen(
        [
            sys.executable, "-m", "playwright", "run-server",
            "--port", str(_PLAYWRIGHT_PORT),
            "--host", _PLAYWRIGHT_HOST,
            "--max-clients", str(_PLAYWRIGHT_MAX_CLIENTS),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _PLAYWRIGHT_PID_FILE.write_text(str(proc.pid))

    for _ in range(30):
        if _playwright_port_open():
            logger.info("Playwright server ready (PID=%d)", proc.pid)
            return
        time.sleep(0.25)

    proc.kill()
    _PLAYWRIGHT_PID_FILE.unlink(missing_ok=True)
    raise RuntimeError("Playwright server failed to start within 7.5s")


async def _fetch_playwright(url: str) -> tuple[str, str]:
    """Fetch URL via shared Playwright browser server (JS rendering)."""
    from playwright.async_api import async_playwright

    _ensure_playwright_server()

    async with async_playwright() as pw:
        browser = await pw.chromium.connect(
            f"ws://{_PLAYWRIGHT_HOST}:{_PLAYWRIGHT_PORT}"
        )
        try:
            context = await browser.new_context()
            page = await context.new_page()
            await page.goto(url, timeout=20000, wait_until="domcontentloaded")
            html = await page.content()
            await context.close()
        finally:
            await browser.close()

    return html, "html"


async def _fetch_url(url: str) -> tuple[str, str]:
    """Fetch URL content.

    PDFs: httpx direct download + PyMuPDF extraction (fast, no API cost).
    Everything else: BrightData API (JS rendering, bot bypass).
    On BrightData failure: fall back to Playwright browser server.
    """
    if looks_like_pdf(url):
        try:
            return await _fetch_pdf_httpx(url)
        except Exception as exc:
            logger.info("httpx PDF fetch failed, trying BrightData: %s", exc)

    try:
        return await _fetch_brightdata_api(url)
    except RuntimeError as exc:
        if "Forbidden" in str(exc):
            logger.info("BrightData blocked (%s), falling back to Playwright", exc)
            return await _fetch_playwright(url)
        raise
    except Exception as exc:
        logger.warning("BrightData API failed for %s, falling back to Playwright: %s", url, exc)
        return await _fetch_playwright(url)


def _read_file(path: str, fmt: str) -> tuple[str, str]:
    """Read content from a local file."""
    return Path(path).read_text(encoding="utf-8"), fmt


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def scrape_and_rank(
    url: str | None = None,
    file_path: str | None = None,
    file_format: str = "markdown",
    extraction_goal: str = "",
    supplier_name: str = "",
    supplier_country: str = "",
    supplier_sector: str = "",
    use_embeddings: bool = False,
    instruction: str = "",
    query_override: str = "",
    max_sections: int = 10,
    max_chars: int = 5000,
    include_links: bool = True,
) -> dict:
    """Scrape via BrightData, parse into sections, rank by relevance.

    When use_embeddings=True, computes instruction-aware embeddings via
    Qwen3-Embedding. The instruction arg controls what the embedding model
    optimizes for — the researcher provides this per-page based on what
    they expect to find. Documents are embedded raw (no prefix).

    Returns a JSON-serializable dict with ranked sections. The calling
    agent does its own evidence extraction from the compact output.
    """
    # Acquire content
    if file_path:
        content, fmt = _read_file(file_path, file_format)
    elif url:
        content, fmt = await _fetch_url(url)
    else:
        return {"error": "Provide --url or --file"}

    # Parse
    base_url = url or ""
    if fmt == "html":
        sections, links = parse_html(content, base_url=base_url)
    elif fmt == "pdf_text":
        sections, links = parse_pdf_text(content, base_url=base_url)
    else:
        sections, links = parse_markdown(content, base_url=base_url)

    if not sections:
        return {"error": "No usable content found", "raw_length": len(content)}

    # Optionally compute instruction-aware embeddings
    section_sims = None
    link_sims = None
    if use_embeddings:
        try:
            from srmf.llm import create_embeddings
            from srmf.settings import SrmfSettings

            settings = SrmfSettings.from_env()
            emb_model = create_embeddings(settings.llm)

            # Build instruction and query for embedding
            instruct = instruction or DEFAULT_INSTRUCTION
            query_content = query_override or build_default_query(
                supplier_name, supplier_country, supplier_sector,
            )

            _, scores = await embed_and_score_evidence(
                emb_model,
                instruction=instruct,
                query=query_content,
                sections=sections,
                links=links,
                max_section_chars=max_chars,
            )
            section_sims = scores.section_sims
            link_sims = scores.link_sims
        except Exception as exc:
            logger.warning("Embedding computation failed, falling back to lexical: %s", exc)

    # Rank
    top_sections, top_links, sec_scores, link_scores = rank(
        sections, links, extraction_goal,
        supplier_name, supplier_country, supplier_sector,
        max_sections=max_sections,
        section_sims=section_sims,
        link_sims=link_sims,
    )

    # Build output
    hostname = urlparse(url).hostname or "" if url else ""

    result: dict = {
        "url": url or file_path or "",
        "source_domain": hostname,
        "total_sections": len(sections),
        "total_links": len(links),
        "ranked_sections": len(top_sections),
        "sections": [
            {
                "id": s.section_id,
                "heading": " > ".join(s.heading_path) if s.heading_path else "",
                "text": s.text[:max_chars],
                "score": round(score, 3),
            }
            for s, score in zip(top_sections, sec_scores)
        ],
    }

    if include_links:
        result["links"] = [
            {
                "id": lnk.link_id,
                "href": lnk.href,
                "anchor": lnk.anchor_text,
                "score": round(score, 3),
            }
            for lnk, score in zip(top_links, link_scores)
        ]

    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scrape URL via BrightData, parse into sections, rank by relevance",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--url", help="URL to scrape via BrightData")
    source.add_argument("--file", help="Path to pre-scraped content file")

    parser.add_argument("--format", choices=["html", "markdown", "pdf_text"], default="markdown",
                        help="Content format when using --file (default: markdown)")
    parser.add_argument("--goal", required=True, help="What to look for (drives ranking)")
    parser.add_argument("--supplier", default="", help="Supplier name (boosts matching sections)")
    parser.add_argument("--country", default="",
                        help="Supplier country (ISO-2 resolved to full name for matching)")
    parser.add_argument("--sector", default="", help="Supplier sector (boosts matching sections)")
    parser.add_argument("--no-embeddings", action="store_true",
                        help="Disable instruction-aware embeddings and use lexical-only ranking")
    parser.add_argument("--instruct", default="",
                        help="Instruct: side of embedding query (retrieval task description)")
    parser.add_argument("--query", default="",
                        help="Query: side of embedding query (overrides auto-built supplier+country+sector)")
    parser.add_argument("--max-sections", type=int, default=10, help="Max sections to return")
    parser.add_argument("--max-chars", type=int, default=5000, help="Max chars per section")
    parser.add_argument("--no-links", action="store_true", help="Omit links from output")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable debug logging")

    args = parser.parse_args()

    if args.verbose:
        logging.basicConfig(level=logging.DEBUG)
    else:
        logging.basicConfig(level=logging.WARNING)

    result = asyncio.run(scrape_and_rank(
        url=args.url,
        file_path=args.file,
        file_format=args.format,
        extraction_goal=args.goal,
        supplier_name=args.supplier,
        supplier_country=args.country,
        supplier_sector=args.sector,
        use_embeddings=not args.no_embeddings,
        instruction=args.instruct,
        query_override=args.query,
        max_sections=args.max_sections,
        max_chars=args.max_chars,
        include_links=not args.no_links,
    ))

    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
