"""Tests for SummarizeBatchTool and registry Phase 5 wiring."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from srmf.models import RiskFramework, SourceTrustCatalog
from srmf.tools.base import ToolResult
from srmf.tools.models import SummarizeBatchInput, SummarizeBatchItem, SummarizeData
from srmf.tools.summarize import SummarizeBatchTool


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_catalog() -> SourceTrustCatalog:
    """Load real SourceTrustCatalog from source_catalog.json."""
    import srmf.config as cfg
    with open(cfg.SOURCE_CATALOG_PATH) as f:
        return SourceTrustCatalog(json.load(f))


def _mock_deps(assessment_store: MagicMock | None = None) -> object:
    """Build a deps object for SummarizeBatchTool."""
    from srmf.snapshots import AssessmentConfigSnapshot
    catalog = _load_catalog()
    rf = RiskFramework({"themes": {}, "scoring": {}})
    config_snapshot = AssessmentConfigSnapshot(
        risk_framework=rf, source_catalog=catalog,
        entity_resolution_config={}, snapshot_id="test",
    )
    run_context = MagicMock()
    run_context.config_snapshot = config_snapshot

    if assessment_store is None:
        assessment_store = AsyncMock()
        assessment_store.fetch = AsyncMock(return_value=None)
        assessment_store.persist = AsyncMock()

    llm = AsyncMock()
    llm.ainvoke = AsyncMock(return_value=MagicMock(
        content='{"summary": "Risk found in batch", "links": []}'
    ))
    return type('Deps', (), {
        'run_context': run_context,
        'assessment_store': assessment_store,
        'llm': llm, 'summarize_llm': llm,
        'embeddings': None,
        'settings': None,
    })()


def _ok_summarize_data(url: str, summary: str = "Risk found", tier: int = 4) -> ToolResult[SummarizeData]:
    """Create a successful ToolResult[SummarizeData]."""
    from urllib.parse import urlparse
    hostname = urlparse(url).hostname or ""
    return ToolResult[SummarizeData](
        ok=True, source_id="web",
        data=SummarizeData(
            url=url, summary=summary, links=[],
            source_domain=hostname, source_tier=tier,
            source_tier_label="Structured Web" if tier == 3 else "Unstructured Web",
            failed_sources=[],
        ),
    )


def _failed_summarize_data(url: str, error: str = "Scrape failed") -> ToolResult[SummarizeData]:
    """Create a failed ToolResult[SummarizeData]."""
    from urllib.parse import urlparse
    hostname = urlparse(url).hostname or ""
    return ToolResult[SummarizeData](
        ok=True, source_id="web",
        data=SummarizeData(
            url=url, summary="Failed to scrape content", links=[],
            source_domain=hostname, source_tier=4,
            source_tier_label="Unstructured Web",
            failed_sources=["web_evidence"],
        ),
    )


def _batch_input(urls: list[str], goal: str = "test") -> SummarizeBatchInput:
    """Build SummarizeBatchInput from a list of URLs with a shared goal."""
    return SummarizeBatchInput(
        items=[SummarizeBatchItem(url=u, extraction_goal=goal) for u in urls],
    )


# ---------------------------------------------------------------------------
# SummarizeBatchTool tests
# ---------------------------------------------------------------------------


class TestSummarizeBatchTool:

    @pytest.mark.asyncio
    async def test_batch_summarize_multiple_urls(self, show_output):
        """Batch summarize processes multiple URLs by delegating to SummarizeTool.run in parallel."""
        deps = _mock_deps()
        tool = SummarizeBatchTool(deps)
        urls = [
            "https://example.com/page1",
            "https://example.com/page2",
            "https://example.com/page3",
        ]

        async def mock_run(inp):
            return _ok_summarize_data(inp.url, summary=f"Risk found on {inp.url}")

        with patch("srmf.tools.summarize.SummarizeTool.run", side_effect=mock_run):
            result = await tool.run(_batch_input(urls, "labor violations"))

        if show_output:
            print(f"\n--- batch_summarize_multiple_urls ---")
            print(f"ok={result.ok}, results={len(result.data.results)}, failed={len(result.data.failed_urls)}")
            for item in result.data.results:
                print(f"  {item.url}: {item.summary[:80]}")

        assert result.ok is True
        assert result.data is not None
        assert len(result.data.results) == 3
        assert len(result.data.failed_urls) == 0
        for item in result.data.results:
            assert item.url.startswith("https://example.com/")
            assert item.summary != ""

    @pytest.mark.asyncio
    async def test_batch_summarize_partial_failure(self, show_output):
        """Batch with one failing URL reports it as failed."""
        deps = _mock_deps()
        tool = SummarizeBatchTool(deps)
        urls = [
            "https://example.com/page1",
            "https://example.com/page2",
            "https://example.com/page3",
        ]

        async def mock_run(inp):
            if "page2" in inp.url:
                return ToolResult[SummarizeData](
                    ok=False, source_id="web", error="Scrape failed",
                )
            return _ok_summarize_data(inp.url)

        with patch("srmf.tools.summarize.SummarizeTool.run", side_effect=mock_run):
            result = await tool.run(_batch_input(urls))

        if show_output:
            print(f"\n--- batch_summarize_partial_failure ---")
            print(f"ok={result.ok}, results={len(result.data.results)}, failed_urls={result.data.failed_urls}")

        assert result.ok is True
        assert len(result.data.results) == 3
        assert len(result.data.failed_urls) == 1
        assert "https://example.com/page2" in result.data.failed_urls

    @pytest.mark.asyncio
    async def test_batch_summarize_empty_urls(self, show_output):
        """Batch with empty URL list returns ok=True with empty results."""
        deps = _mock_deps()
        tool = SummarizeBatchTool(deps)

        result = await tool.run(_batch_input([]))

        if show_output:
            print(f"\n--- batch_summarize_empty_urls ---")
            print(f"ok={result.ok}, results={len(result.data.results)}, failed={len(result.data.failed_urls)}")

        assert result.ok is True
        assert len(result.data.results) == 0
        assert len(result.data.failed_urls) == 0

    @pytest.mark.asyncio
    async def test_batch_handles_exception_in_single_run(self, show_output):
        """When SummarizeTool.run raises an exception, batch catches it gracefully."""
        deps = _mock_deps()
        tool = SummarizeBatchTool(deps)
        urls = ["https://example.com/ok", "https://example.com/explode"]

        async def mock_run(inp):
            if "explode" in inp.url:
                raise RuntimeError("Unexpected error")
            return _ok_summarize_data(inp.url)

        with patch("srmf.tools.summarize.SummarizeTool.run", side_effect=mock_run):
            result = await tool.run(_batch_input(urls))

        if show_output:
            print(f"\n--- batch_handles_exception ---")
            print(f"ok={result.ok}, results={len(result.data.results)}, failed_urls={result.data.failed_urls}")

        assert result.ok is True
        assert len(result.data.results) == 2
        assert len(result.data.failed_urls) == 1
        assert "https://example.com/explode" in result.data.failed_urls

    @pytest.mark.asyncio
    async def test_batch_tier_tagging(self, show_output):
        """Batch results preserve tier tags from the single summarize runs."""
        deps = _mock_deps()
        tool = SummarizeBatchTool(deps)
        urls = [
            "https://reuters.com/article/test",
            "https://randomsite.xyz/page",
        ]

        async def mock_run(inp):
            if "reuters.com" in inp.url:
                return _ok_summarize_data(inp.url, tier=3)
            return _ok_summarize_data(inp.url, tier=4)

        with patch("srmf.tools.summarize.SummarizeTool.run", side_effect=mock_run):
            result = await tool.run(_batch_input(urls))

        if show_output:
            print(f"\n--- batch_tier_tagging ---")
            for item in result.data.results:
                print(f"  {item.source_domain}: tier={item.source_tier} ({item.source_tier_label})")

        assert result.ok is True
        assert result.data.results[0].source_tier == 3
        assert result.data.results[1].source_tier == 4

    @pytest.mark.asyncio
    async def test_batch_runs_urls_sequentially(self, show_output):
        """Verify batch processes URLs one at a time (sequential, not parallel)."""
        deps = _mock_deps()
        tool = SummarizeBatchTool(deps)
        urls = [f"https://example.com/page{i}" for i in range(3)]
        call_order: list[str] = []

        async def mock_run(inp):
            call_order.append(f"start:{inp.url}")
            call_order.append(f"end:{inp.url}")
            return _ok_summarize_data(inp.url)

        with patch("srmf.tools.summarize.SummarizeTool.run", side_effect=mock_run):
            result = await tool.run(_batch_input(urls))

        if show_output:
            print(f"\n--- batch_runs_urls_sequentially ---")
            print(f"  call_order: {call_order}")

        assert result.ok is True
        assert len(result.data.results) == 3
        # Each URL should complete before the next starts (sequential)
        assert call_order == [
            "start:https://example.com/page0", "end:https://example.com/page0",
            "start:https://example.com/page1", "end:https://example.com/page1",
            "start:https://example.com/page2", "end:https://example.com/page2",
        ]

    @pytest.mark.asyncio
    async def test_batch_all_urls_fail(self, show_output):
        """When every URL fails, batch still returns ok=True with all failures recorded."""
        deps = _mock_deps()
        tool = SummarizeBatchTool(deps)
        urls = ["https://example.com/fail1", "https://example.com/fail2"]

        async def mock_run(inp):
            return ToolResult[SummarizeData](
                ok=False, source_id="web", error="Scrape failed",
            )

        with patch("srmf.tools.summarize.SummarizeTool.run", side_effect=mock_run):
            result = await tool.run(_batch_input(urls))

        if show_output:
            print(f"\n--- batch_all_urls_fail ---")
            print(f"ok={result.ok}, failed_urls={result.data.failed_urls}")

        assert result.ok is True
        assert len(result.data.failed_urls) == 2
        assert len(result.data.results) == 2

    @pytest.mark.asyncio
    async def test_batch_failure_stub_preserves_tier(self, show_output):
        """Failure stubs use correct source tier from catalog, not hardcoded tier-4."""
        deps = _mock_deps()
        tool = SummarizeBatchTool(deps)

        async def mock_run(inp):
            raise RuntimeError("boom")

        with patch("srmf.tools.summarize.SummarizeTool.run", side_effect=mock_run):
            result = await tool.run(_batch_input(["https://reuters.com/article/test"]))

        if show_output:
            print(f"\n--- batch_failure_stub_preserves_tier ---")
            stub = result.data.results[0]
            print(f"  {stub.source_domain}: tier={stub.source_tier} ({stub.source_tier_label})")

        assert result.ok is True
        assert len(result.data.failed_urls) == 1
        stub = result.data.results[0]
        assert stub.source_tier == 3, f"Expected tier 3 for reuters.com, got {stub.source_tier}"
        assert stub.source_tier_label == "Structured Web"

    @pytest.mark.asyncio
    async def test_batch_per_url_extraction_goals(self, show_output):
        """Each item can have a different extraction_goal, passed through to SummarizeTool."""
        deps = _mock_deps()
        tool = SummarizeBatchTool(deps)
        received_goals: dict[str, str] = {}

        async def mock_run(inp):
            received_goals[inp.url] = inp.extraction_goal
            return _ok_summarize_data(inp.url)

        items = [
            SummarizeBatchItem(url="https://a.com/labor", extraction_goal="forced labor"),
            SummarizeBatchItem(url="https://b.com/env", extraction_goal="environmental incidents"),
            SummarizeBatchItem(url="https://c.com/gov", extraction_goal="governance failures"),
        ]

        with patch("srmf.tools.summarize.SummarizeTool.run", side_effect=mock_run):
            result = await tool.run(SummarizeBatchInput(items=items))

        if show_output:
            print(f"\n--- batch_per_url_extraction_goals ---")
            for url, goal in received_goals.items():
                print(f"  {url}: {goal}")

        assert result.ok is True
        assert len(result.data.results) == 3
        assert received_goals["https://a.com/labor"] == "forced labor"
        assert received_goals["https://b.com/env"] == "environmental incidents"
        assert received_goals["https://c.com/gov"] == "governance failures"

    @pytest.mark.asyncio
    async def test_batch_rejects_more_than_5_items(self, show_output):
        """Pydantic validation rejects >5 items."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="at most 5"):
            SummarizeBatchInput(items=[
                SummarizeBatchItem(url=f"https://example.com/{i}", extraction_goal="test")
                for i in range(6)
            ])

        if show_output:
            print("\n--- batch_rejects_more_than_5_items ---")
            print("  6 items correctly rejected")


# ---------------------------------------------------------------------------
# Registry tests
# ---------------------------------------------------------------------------


class TestRegistry:

    def test_registry_imports_all_phase5_tools(self, show_output):
        """Registry exports all Phase 5 tool classes."""
        from srmf.tools.registry import __all__

        if show_output:
            print(f"\n--- registry __all__ ---")
            print(f"  {__all__}")

        assert "SummarizeTool" in __all__
        assert "SummarizeBatchTool" in __all__
        assert "BrightdataBatchSearchTool" in __all__
        assert "BrightdataSearchTool" in __all__
        assert "SourceCatalogTool" in __all__
        assert "SummarizePageTool" not in __all__

    def test_build_toolsets_has_correct_structure(self, show_output):
        """build_toolsets returns Toolsets with correct tools at runtime."""
        from srmf.tools.deps import ToolDeps
        from srmf.tools.registry import Toolsets, build_toolsets
        from srmf.snapshots import (
            AssessmentConfigSnapshot, RunContext, PromptSnapshot,
            ReferenceDataSnapshot,
        )
        from srmf.models import RiskFramework
        from pathlib import Path

        catalog = _load_catalog()
        rf = RiskFramework({"themes": [], "scoring": {}, "traffic_light": {}, "confidence": {}})
        config = AssessmentConfigSnapshot(
            risk_framework=rf, source_catalog=catalog,
            entity_resolution_config={"chain": "gleif"}, snapshot_id="test",
        )
        run_context = RunContext(
            run_id="test-run", config_snapshot=config,
            prompt_snapshot=PromptSnapshot(prompts={}, prompt_hashes={}, snapshot_id="p"),
            reference_snapshot=ReferenceDataSnapshot(
                curated_version="dev", sanctions_version="dev",
                modern_slavery_version="dev", curated_dir=Path("/tmp"),
                sanctions_dir=Path("/tmp"), modern_slavery_dir=Path("/tmp"),
                snapshot_id="r",
            ),
        )
        assessment_store = AsyncMock()
        assessment_store.fetch = AsyncMock(return_value=None)
        assessment_store.persist = AsyncMock()
        assessment_store.fetch_all = AsyncMock(return_value={})
        deps = ToolDeps(
            run_context=run_context,
            assessment_store=assessment_store,
            http_client=MagicMock(),
            llm=None,
            embeddings=None,
        )
        ts = build_toolsets(deps)

        assert isinstance(ts, Toolsets)

        identity_names = [t.name for t in ts.identity]
        adverse_media_names = [t.name for t in ts.adverse_media]
        disclosure_names = [t.name for t in ts.disclosure]
        gap_filler_names = [t.name for t in ts.gap_filler]
        scoring_names = [t.name for t in ts.scoring]
        narrative_names = [t.name for t in ts.narrative]
        research_names = [t.name for t in ts.research]

        if show_output:
            print(f"\n--- build_toolsets runtime ---")
            print(f"  identity ({len(identity_names)}): {identity_names}")
            print(f"  adverse_media ({len(adverse_media_names)}): {adverse_media_names}")
            print(f"  disclosure ({len(disclosure_names)}): {disclosure_names}")
            print(f"  gap_filler ({len(gap_filler_names)}): {gap_filler_names}")
            print(f"  scoring  ({len(scoring_names)}): {scoring_names}")
            print(f"  narrative ({len(narrative_names)}): {narrative_names}")
            print(f"  research (alias) ({len(research_names)}): {research_names}")

        # Identity: 12 tools (OC, brightdata, summarize, opensanctions+batch, save/get findings, list_themes, save profile/person, resolve_screening_match)
        assert len(ts.identity) == 12
        for expected in [
            "opencorporates_lookup", "brightdata_search", "brightdata_batch_search",
            "summarize", "opensanctions_match", "opensanctions_batch_match",
            "save_finding", "get_findings", "list_themes",
            "save_entity_profile", "save_identified_person",
            "resolve_screening_match",
        ]:
            assert expected in identity_names, f"Missing identity tool: {expected}"

        # Adverse media: 9 tools
        assert len(ts.adverse_media) == 9
        for expected in [
            "brightdata_search", "brightdata_batch_search",
            "summarize", "summarize_batch", "source_catalog",
            "save_finding", "get_findings", "list_themes", "get_entity_profile",
        ]:
            assert expected in adverse_media_names, f"Missing adverse_media tool: {expected}"

        # Disclosure: 7 base tools (check_modern_slavery only for GB/AU/CA)
        assert len(ts.disclosure) == 7
        for expected in [
            "brightdata_search", "brightdata_batch_search",
            "summarize",
            "save_finding", "get_findings", "list_themes", "get_entity_profile",
        ]:
            assert expected in disclosure_names, f"Missing disclosure tool: {expected}"
        assert "check_modern_slavery" not in disclosure_names, \
            "check_modern_slavery should not be present for non-GB/AU/CA country"

        # Gap filler: 7 base tools (check_modern_slavery only for GB/AU/CA)
        assert len(ts.gap_filler) == 7
        for expected in [
            "brightdata_search", "brightdata_batch_search",
            "summarize",
            "save_finding", "get_findings", "list_themes", "get_entity_profile",
        ]:
            assert expected in gap_filler_names, f"Missing gap_filler tool: {expected}"
        assert "check_modern_slavery" not in gap_filler_names, \
            "check_modern_slavery should not be present for non-GB/AU/CA country"

        # Scoring: 6 tools (batch scoring replaces per-theme tools)
        assert len(ts.scoring) == 6
        for expected in [
            "get_findings", "score_all_themes", "apply_judgment_overrides",
            "assess_confidence", "check_red_flags", "save_scoring_outcome",
        ]:
            assert expected in scoring_names, f"Missing scoring tool: {expected}"

        # Narrative: 4 tools (get_findings, get_scores, save_report, render_sanctions_alert)
        assert len(ts.narrative) == 4
        for expected in ["get_findings", "get_scores", "save_report", "render_sanctions_alert"]:
            assert expected in narrative_names, f"Missing narrative tool: {expected}"

        # Research is backward-compat alias for identity
        assert research_names == identity_names

        # Removed tool must not appear in any toolset
        all_names = identity_names + adverse_media_names + disclosure_names + gap_filler_names
        assert "summarize_page" not in all_names

    @pytest.mark.parametrize("country", ["GB", "AU", "CA"])
    def test_build_toolsets_includes_modern_slavery_for_matching_country(self, country, show_output):
        """check_modern_slavery tool is included when supplier country is GB, AU, or CA."""
        from srmf.tools.deps import ToolDeps
        from srmf.tools.registry import build_toolsets
        from srmf.snapshots import (
            AssessmentConfigSnapshot, PromptSnapshot, ReferenceDataSnapshot, RunContext,
        )
        from unittest.mock import AsyncMock, MagicMock, PropertyMock

        config_snapshot = MagicMock(spec=AssessmentConfigSnapshot)
        config_snapshot.entity_resolution_config = {}
        prompt_snapshot = MagicMock(spec=PromptSnapshot)
        ref_snapshot = MagicMock(spec=ReferenceDataSnapshot)
        assessment_store = MagicMock()
        assessment_store.persist = AsyncMock()
        assessment_store.fetch_all = AsyncMock(return_value={})
        # Reuse the same RunContext construction as the existing test
        run_context = MagicMock(spec=RunContext)
        run_context.config_snapshot = config_snapshot
        run_context.prompt_snapshot = prompt_snapshot
        run_context.reference_snapshot = ref_snapshot
        deps = ToolDeps(
            run_context=run_context,
            assessment_store=assessment_store,
            http_client=MagicMock(),
            llm=None,
            embeddings=None,
            supplier_country=country,
        )
        ts = build_toolsets(deps)
        disclosure_names = [t.name for t in ts.disclosure]
        gap_filler_names = [t.name for t in ts.gap_filler]
        assert "check_modern_slavery" in disclosure_names, \
            f"check_modern_slavery missing for country={country}"
        assert "check_modern_slavery" in gap_filler_names, \
            f"check_modern_slavery missing from gap_filler for country={country}"
        assert len(ts.disclosure) == 8
        assert len(ts.gap_filler) == 8
        if show_output:
            print(f"Country {country}: disclosure has {len(ts.disclosure)} tools, "
                  f"check_modern_slavery included")

    def test_registry_does_not_contain_summarize_page_tool(self):
        """Registry no longer imports SummarizePageTool."""
        import srmf.tools.registry as reg
        assert not hasattr(reg, "SummarizePageTool")
