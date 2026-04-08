"""Tests for ExternalCallBudget and apply_budget wrapping."""
from __future__ import annotations

import pytest

from srmf.tools.budget import (
    BUDGET_EXHAUSTED_MSG,
    BUDGET_WARNING_THRESHOLD,
    EXTERNAL_TOOL_NAMES,
    ExternalCallBudget,
    apply_budget,
)


# ---------------------------------------------------------------------------
# ExternalCallBudget unit tests
# ---------------------------------------------------------------------------


class TestExternalCallBudget:

    def test_check_allows_up_to_limit(self, show_output):
        """Budget allows exactly `limit` calls before exhaustion."""
        budget = ExternalCallBudget(limit=3)
        results = [budget.check() for _ in range(5)]

        if show_output:
            print(f"\n--- check_allows_up_to_limit ---")
            for i, r in enumerate(results):
                print(f"  call {i}: {r}")

        # First 3 calls succeed (return None)
        assert results[0] is None
        assert results[1] is None
        assert results[2] is None
        # Calls 4 and 5 are exhausted
        assert results[3] is not None
        assert "exhausted" in results[3].lower()
        assert results[4] is not None

    def test_remaining_decrements(self, show_output):
        budget = ExternalCallBudget(limit=5)

        if show_output:
            print(f"\n--- remaining_decrements ---")

        assert budget.remaining == 5
        budget.check()
        assert budget.remaining == 4
        budget.check()
        budget.check()
        assert budget.remaining == 2

        if show_output:
            print(f"  After 3 checks: remaining={budget.remaining}")

    def test_remaining_never_negative(self, show_output):
        budget = ExternalCallBudget(limit=1)
        for _ in range(10):
            budget.check()

        if show_output:
            print(f"\n--- remaining_never_negative ---")
            print(f"  After 10 checks on limit=1: remaining={budget.remaining}")

        assert budget.remaining == 0

    def test_warning_when_low(self, show_output):
        budget = ExternalCallBudget(limit=5)
        # Use 2 calls, leaving 3 remaining (at threshold)
        budget.check()
        budget.check()

        warning = budget.warning_if_low()

        if show_output:
            print(f"\n--- warning_when_low ---")
            print(f"  remaining={budget.remaining}, warning={warning}")

        assert warning is not None
        assert "BUDGET WARNING" in warning
        assert "3" in warning  # 3 remaining

    def test_no_warning_when_plenty(self, show_output):
        budget = ExternalCallBudget(limit=10)
        budget.check()

        warning = budget.warning_if_low()

        if show_output:
            print(f"\n--- no_warning_when_plenty ---")
            print(f"  remaining={budget.remaining}, warning={warning}")

        assert warning is None

    def test_no_warning_when_exhausted(self, show_output):
        """Warning is None when budget is fully exhausted (remaining=0)."""
        budget = ExternalCallBudget(limit=1)
        budget.check()

        warning = budget.warning_if_low()

        if show_output:
            print(f"\n--- no_warning_when_exhausted ---")
            print(f"  remaining={budget.remaining}, warning={warning}")

        assert warning is None


# ---------------------------------------------------------------------------
# apply_budget wrapping tests
# ---------------------------------------------------------------------------


class _FakeTool:
    """Minimal fake LangChain tool for testing apply_budget name matching."""
    def __init__(self, name: str):
        self.name = name
        self.description = f"Fake {name} tool"
        self.args_schema = None

        async def _noop(**kwargs):
            return {"ok": True}
        self.coroutine = _noop


class TestApplyBudgetWrapping:

    def test_external_tool_names_match_registry(self, show_output):
        """EXTERNAL_TOOL_NAMES contains only valid LangChain tool names from the registry."""
        from srmf.tools.registry import build_toolsets
        from srmf.tools.deps import ToolDeps
        from unittest.mock import MagicMock, AsyncMock
        import json
        import srmf.config as cfg
        from srmf.models import SourceTrustCatalog, RiskFramework
        from srmf.snapshots import (
            AssessmentConfigSnapshot, RunContext, PromptSnapshot,
            ReferenceDataSnapshot,
        )
        from pathlib import Path

        # Build real toolsets to get actual tool names
        with open(cfg.SOURCE_CATALOG_PATH) as f:
            catalog = SourceTrustCatalog(json.load(f))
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

        # Collect all tool names across all agent toolsets
        all_agent_tools: set[str] = set()
        for toolset in [ts.identity, ts.adverse_media, ts.disclosure, ts.gap_filler]:
            for t in toolset:
                all_agent_tools.add(t.name)

        if show_output:
            print(f"\n--- external_tool_names_match_registry ---")
            print(f"  EXTERNAL_TOOL_NAMES: {sorted(EXTERNAL_TOOL_NAMES)}")
            print(f"  All agent tools: {sorted(all_agent_tools)}")
            missing = EXTERNAL_TOOL_NAMES - all_agent_tools
            if missing:
                print(f"  NOT in any toolset: {sorted(missing)}")

        # Every name in EXTERNAL_TOOL_NAMES must exist in at least one agent toolset
        for ext_name in EXTERNAL_TOOL_NAMES:
            assert ext_name in all_agent_tools, (
                f"EXTERNAL_TOOL_NAMES contains '{ext_name}' which is not a real "
                f"agent-facing tool name. Available: {sorted(all_agent_tools)}"
            )

    def test_apply_budget_wraps_external_skips_internal(self, show_output):
        """apply_budget wraps external tools and passes through internal ones."""
        budget = ExternalCallBudget(limit=5)
        tools = [
            _FakeTool("brightdata_search"),
            _FakeTool("save_finding"),
            _FakeTool("summarize"),
            _FakeTool("get_findings"),
            _FakeTool("opensanctions_match"),
        ]

        wrapped = apply_budget(tools, budget)

        if show_output:
            print(f"\n--- apply_budget_wraps_external_skips_internal ---")
            for orig, result in zip(tools, wrapped):
                same = orig is result
                print(f"  {orig.name}: {'passthrough' if same else 'WRAPPED'}")

        # External tools should be replaced (different object)
        assert wrapped[0] is not tools[0]  # brightdata_search wrapped
        assert wrapped[1] is tools[1]       # save_finding passthrough
        assert wrapped[2] is not tools[2]  # summarize wrapped
        assert wrapped[3] is tools[3]       # get_findings passthrough
        assert wrapped[4] is not tools[4]  # opensanctions_match wrapped

    def test_no_mcp_names_in_external_tool_names(self, show_output):
        """EXTERNAL_TOOL_NAMES must not contain MCP-level tool names."""
        mcp_names = {
            "search_engine", "search_engine_batch",
            "scrape_as_markdown", "scrape_as_html", "scrape_batch",
        }
        overlap = EXTERNAL_TOOL_NAMES & mcp_names

        if show_output:
            print(f"\n--- no_mcp_names_in_external_tool_names ---")
            print(f"  MCP names found: {sorted(overlap) if overlap else 'none'}")

        assert not overlap, (
            f"EXTERNAL_TOOL_NAMES contains MCP-level names that agents never see: "
            f"{sorted(overlap)}. Use LangChain tool names instead."
        )
