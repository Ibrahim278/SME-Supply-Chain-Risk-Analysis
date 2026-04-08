"""Live integration test for the structure-aware summarize pipeline.

Fetches a real Wikipedia article via httpx, parses it, ranks evidence,
and runs LLM extraction via OpenRouter. Validates the full pipeline
end-to-end with real content and a real model.

Run with:
    .venv/bin/python -m pytest tests/test_summarize_live.py -x -s --show-output

Requires: OPENROUTER_API_KEY in environment.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import numpy as np
import pytest

from srmf.llm import create_embeddings, create_llm
from srmf.models import RiskFramework, SourceTrustCatalog
from srmf.settings import LlmSettings, SrmfSettings
from srmf.snapshots import (
    AssessmentConfigSnapshot,
    PromptSnapshot,
    ReferenceDataSnapshot,
    RunContext,
)
from srmf.tools.deps import ToolDeps
from srmf.tools.ranking import apply_confidence_floor, cosine_similarity, rank_sections_and_links
from srmf.tools.models import SummarizeInput
from srmf.tools.page_parser import parse_html
from srmf.tools.summarize import SummarizeTool
import srmf.config as cfg

pytestmark = pytest.mark.integration

_SKIP_REASON = None
if not os.environ.get("OPENROUTER_API_KEY"):
    from dotenv import load_dotenv
    load_dotenv()
    if not os.environ.get("OPENROUTER_API_KEY"):
        _SKIP_REASON = "OPENROUTER_API_KEY not set"

if _SKIP_REASON:
    pytest.skip(_SKIP_REASON, allow_module_level=True)

# Wikipedia article — long, stable, well-structured HTML
_TEST_URL = "https://en.wikipedia.org/wiki/Nestl%C3%A9"
_SUPPLIER_NAME = "Nestlé"
_SUPPLIER_COUNTRY = "CH"
_SUPPLIER_SECTOR = "Food & Beverage"


def _build_deps() -> ToolDeps:
    """Build minimal ToolDeps with real LLM and embeddings."""
    settings = SrmfSettings.from_env()
    llm_settings = settings.llm

    summarize_llm = create_llm(LlmSettings(
        openrouter_api_key=llm_settings.openrouter_api_key,
        openrouter_base_url=llm_settings.summarize_base_url or llm_settings.openrouter_base_url,
        model=llm_settings.summarize_model or llm_settings.model,
        reasoning_effort=llm_settings.summarize_reasoning_effort,
    ))
    embeddings = create_embeddings(llm_settings)

    with open(cfg.SOURCE_CATALOG_PATH) as f:
        catalog = SourceTrustCatalog(json.load(f))
    rf = RiskFramework({"themes": [], "scoring": {}, "traffic_light": {}, "confidence": {}})
    config_snapshot = AssessmentConfigSnapshot(
        risk_framework=rf, source_catalog=catalog,
        entity_resolution_config={"chain": "gleif"}, snapshot_id="live-test",
    )
    run_context = RunContext(
        run_id="live-summarize-test",
        config_snapshot=config_snapshot,
        prompt_snapshot=PromptSnapshot(prompts={}, prompt_hashes={}, snapshot_id="p"),
        reference_snapshot=ReferenceDataSnapshot(
            curated_version="dev", sanctions_version="dev",
            modern_slavery_version="dev", curated_dir=Path("/tmp"),
            sanctions_dir=Path("/tmp"), modern_slavery_dir=Path("/tmp"),
            snapshot_id="r",
        ),
    )

    store = AsyncMock()
    store.pipeline_input.return_value = None
    store.fetch.return_value = None
    store.persist.return_value = None

    return ToolDeps(
        run_context=run_context,
        assessment_store=store,
        http_client=httpx.AsyncClient(),
        llm=summarize_llm,
        summarize_llm=summarize_llm,
        embeddings=embeddings,
        supplier_country=_SUPPLIER_COUNTRY,
        settings=settings,
    )


class TestSummarizeLive:
    """End-to-end tests with real Wikipedia HTML, real embeddings, real LLM."""

    @pytest.mark.asyncio
    async def test_parse_rank_extract_wikipedia(self, show_output):
        """Fetch Nestlé Wikipedia article, parse, rank, extract via LLM."""
        # Step 1: Fetch real HTML
        headers = {"User-Agent": "SRMF-Test/1.0 (integration test; contact: dev@example.com)"}
        async with httpx.AsyncClient(follow_redirects=True, timeout=30, headers=headers) as client:
            resp = await client.get(_TEST_URL)
            resp.raise_for_status()
            html = resp.text

        assert len(html) > 50_000, f"Expected long article, got {len(html)} chars"
        if show_output:
            print(f"\nFetched {len(html):,} chars of HTML from {_TEST_URL}")

        # Step 2: Parse HTML
        sections, links = parse_html(html, base_url=_TEST_URL)

        assert len(sections) > 10, f"Expected >10 sections, got {len(sections)}"
        assert len(links) > 20, f"Expected >20 links, got {len(links)}"
        if show_output:
            print(f"Parsed: {len(sections)} sections, {len(links)} links")
            for s in sections[:5]:
                print(f"  {s.section_id}: {' > '.join(s.heading_path) or '(no heading)'} ({len(s.text)} chars)")

        # Step 3: Embed and rank
        deps = _build_deps()
        extraction_goal = "forced labor allegations, child labor, supply chain violations"

        section_texts = [s.text[:5000] for s in sections]
        link_texts = [f"{l.anchor_text} {l.surrounding_text}" for l in links]
        all_texts = section_texts + link_texts

        raw_embs = await deps.embeddings.aembed_documents(all_texts)
        all_embs = np.array(raw_embs)
        section_embs = all_embs[:len(section_texts)]
        link_embs = all_embs[len(section_texts):]

        query_text = f"Supplier: {_SUPPLIER_NAME}. Country: {_SUPPLIER_COUNTRY}. Goal: {extraction_goal}"
        raw_query = await deps.embeddings.aembed_query(query_text)
        query_emb = np.array(raw_query)

        section_sims = [cosine_similarity(query_emb, se) for se in section_embs]
        link_sims = [cosine_similarity(query_emb, le) for le in link_embs]

        top_sections, top_links, sec_scores, link_scores = rank_sections_and_links(
            sections=sections, links=links,
            extraction_goal=extraction_goal,
            supplier_name=_SUPPLIER_NAME,
            supplier_country=_SUPPLIER_COUNTRY,
            supplier_sector=_SUPPLIER_SECTOR,
            max_sections=10, max_links=15,
            section_sims=section_sims,
            link_sims=link_sims,
        )

        assert len(top_sections) <= 10
        assert len(top_sections) > 0
        assert len(sec_scores) == len(top_sections)
        if show_output:
            print(f"\nRanked: {len(top_sections)} sections, {len(top_links)} links")
            print(f"Top section scores: {[f'{s:.3f}' for s in sec_scores[:5]]}")
            for s, score in zip(top_sections[:3], sec_scores[:3]):
                heading = " > ".join(s.heading_path) or "(no heading)"
                print(f"  [{score:.3f}] {s.section_id}: {heading}")
                print(f"    {s.text[:120]}...")

        # Step 4: LLM extraction
        tool = SummarizeTool(deps)
        bundle = tool._build_evidence_bundle(
            top_sections, top_links, extraction_goal, _SUPPLIER_NAME,
        )
        assert "EXTRACTION GOAL:" in bundle
        assert "SUPPLIER:" in bundle
        assert "## Page Sections" in bundle

        from srmf.tools.models import RankedEvidence
        from srmf.tools.summarize import _SourceCtx
        ranked = RankedEvidence(
            sections=top_sections, links=top_links,
            section_scores=sec_scores, link_scores=link_scores,
            total_sections_parsed=len(sections), total_links_parsed=len(links),
        )
        ctx = _SourceCtx(_TEST_URL, "en.wikipedia.org", 3, "Structured Web")
        result = await tool._extract_evidence(ranked, extraction_goal, ctx, [])

        assert result.ok, f"Extraction failed: {result.error}"
        data = result.data
        assert data.summary, "Summary should not be empty"
        assert len(data.summary) > 50, f"Summary too short: {data.summary!r}"
        assert data.extraction_confidence in ("low", "medium", "high")

        if show_output:
            print(f"\n--- LLM Extraction Result ---")
            print(f"Summary ({len(data.summary)} chars): {data.summary[:300]}...")
            print(f"Confidence: {data.extraction_confidence}")
            print(f"Evidence used: {len(data.evidence_used)} items")
            for ev in data.evidence_used[:3]:
                print(f"  [{ev.kind}] {ev.id}: {ev.why_used[:80]}")
            print(f"Relevant links: {len(data.relevant_links)}")
            for rl in data.relevant_links[:3]:
                print(f"  {rl.link_id}: {rl.href[:60]} — {rl.why_relevant[:60]}")
            print(f"Gaps: {data.gaps}")
            print(f"Answers: {json.dumps(data.answers, indent=2)[:300]}")
            print(f"Backward-compat links: {len(data.links)}")
            print(f"Source tier: {data.source_tier} ({data.source_tier_label})")

    @pytest.mark.asyncio
    async def test_full_tool_run_with_pre_fetched_html(self, show_output):
        """Run SummarizeTool with pre-fetched HTML injected via mock scrape.

        Tests the full ranking + extraction pipeline without depending on
        BrightData. Fetches HTML ourselves, then patches scrape_url_html to
        return it so the tool's HTML-first path is exercised.
        """
        from unittest.mock import patch, AsyncMock

        # Fetch HTML ourselves with proper User-Agent
        headers = {"User-Agent": "SRMF-Test/1.0 (integration test; contact: dev@example.com)"}
        async with httpx.AsyncClient(follow_redirects=True, timeout=30, headers=headers) as client:
            resp = await client.get(_TEST_URL)
            resp.raise_for_status()
            html = resp.text

        deps = _build_deps()
        tool = SummarizeTool(deps)

        with patch("srmf.tools.summarize.scrape_url_html", new_callable=AsyncMock) as mock_html:
            mock_html.return_value = html
            result = await tool.run(SummarizeInput(
                url=_TEST_URL,
                extraction_goal="child labor and forced labor allegations against Nestlé",
            ))

        assert result.ok, f"Tool run failed: {result.error}"
        data = result.data
        assert data.summary
        assert len(data.summary) > 50, f"Summary too short: {data.summary!r}"
        assert data.extraction_confidence in ("low", "medium", "high")

        if show_output:
            print(f"\n--- Full run with pre-fetched HTML ---")
            print(f"Summary: {data.summary[:300]}...")
            print(f"Confidence: {data.extraction_confidence}")
            print(f"Evidence: {len(data.evidence_used)} items")
            print(f"Links: {len(data.relevant_links)} relevant, {len(data.links)} compat")
            print(f"Gaps: {data.gaps}")
