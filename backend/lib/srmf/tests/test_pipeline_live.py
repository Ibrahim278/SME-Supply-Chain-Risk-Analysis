"""Live integration test for Phase 7 agent pipeline.

Runs the full build_graph() -> astream() pipeline with real LLM calls,
real tools, and a real supplier. Streams node-by-node progress with timing.

Run with:
    .venv/bin/python -m pytest tests/test_pipeline_live.py -m integration -x -s --show-output

Requires: OPENROUTER_API_KEY in environment.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path

import httpx
import pytest

from srmf.agents.graph import build_graph
from srmf.agents.state import initial_state
from srmf.providers.llm import DefaultLlmProvider
from srmf.settings import SrmfSettings
from srmf.providers.store import FileAssessmentStore
from srmf.tools.deps import ToolDeps
from srmf.tools.registry import build_toolsets

pytestmark = pytest.mark.integration

_SKIP_REASON = None
if not os.environ.get("OPENROUTER_API_KEY"):
    _SKIP_REASON = "OPENROUTER_API_KEY not set"

if _SKIP_REASON:
    pytest.skip(_SKIP_REASON, allow_module_level=True)


def _settings() -> SrmfSettings:
    """Load settings from env for live tests."""
    return SrmfSettings.from_env()


_llm_provider = DefaultLlmProvider(_settings().llm)


def _llm_factory(agent_name: str):
    """Return the per-agent LLM model based on settings."""
    s = _settings()
    model_map = {
        "research": s.agents.research_llm_model,
        "identity": s.agents.identity_llm_model,
        "adverse_media": s.agents.adverse_media_llm_model,
        "disclosure": s.agents.disclosure_llm_model,
        "gap_filler": s.agents.gap_filler_llm_model,
        "scoring": s.agents.scoring_llm_model,
        "narrative": s.agents.narrative_llm_model,
    }
    return _llm_provider.get_llm(model_map.get(agent_name, s.llm.model))


@pytest.fixture
def tmp_data_dir():
    """Create a temp data dir that mirrors the real one for assessments output."""
    s = _settings()
    tmp = tempfile.mkdtemp(prefix="srmf_live_")
    tmp_path = Path(tmp)
    src_curated = s.paths.data_dir / "curated"
    dst_curated = tmp_path / "curated"
    if src_curated.exists():
        shutil.copytree(src_curated, dst_curated)
    src_cache = s.paths.data_dir / "cache"
    dst_cache = tmp_path / "cache"
    if src_cache.exists():
        shutil.copytree(src_cache, dst_cache)
    yield tmp_path
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.mark.asyncio
async def test_pipeline_full_traversal(tmp_data_dir, show_output):
    """Run the full pipeline with real LLM and real tools via astream().

    Uses Siemens AG (DE) — a large public company with GLEIF LEI, OpenSanctions
    screening data, and plenty of public information.

    Streams node-by-node with timing so you can see exactly where
    the pipeline is and how long each agent takes.
    """
    s = _settings()
    store = FileAssessmentStore(data_dir=tmp_data_dir)
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(
            connect=s.http.connect_timeout,
            read=60.0,  # longer read timeout for live agents
            write=s.http.write_timeout,
            pool=s.http.pool_timeout,
        ),
        limits=httpx.Limits(
            max_connections=s.http.max_connections,
            max_keepalive_connections=s.http.max_keepalive_connections,
        ),
    ) as http_client:
        deps = ToolDeps(
            store=store,
            http_client=http_client,
            llm=_llm_provider.get_llm(),
            settings=s,
        )
        toolsets = build_toolsets(deps)
        graph = build_graph(
            toolsets=toolsets,
            store=store,
            llm_factory=_llm_factory,
            http_client=http_client,
        )

        state = initial_state("Siemens AG", "DE", "Manufacturing")

        # --- Stream node-by-node with sub-step progress ---
        node_timings: list[dict] = []
        pipeline_start = time.monotonic()
        node_start = pipeline_start

        print("\n" + "=" * 70)
        print("PIPELINE: Siemens AG (DE) — Manufacturing")
        print("=" * 70)

        async for chunk in graph.astream(
            state,
            config={"recursion_limit": 80},
            stream_mode=["updates", "custom"],
            version="v2",
        ):
            now = time.monotonic()
            elapsed = now - pipeline_start

            if chunk["type"] == "custom":
                # Sub-step progress from inside wrappers
                evt = chunk["data"]
                agent = evt.get("agent", "?")
                step = evt.get("step", "?")
                extra_parts = []
                for k, v in evt.items():
                    if k not in ("agent", "step", "ts"):
                        extra_parts.append(f"{k}={v}")
                extra = f" ({', '.join(extra_parts)})" if extra_parts else ""
                print(f"  [{elapsed:6.1f}s]   {agent}.{step}{extra}")

            elif chunk["type"] == "updates":
                for node_name, node_output in chunk["data"].items():
                    node_elapsed = now - node_start
                    node_timings.append({
                        "node": node_name,
                        "duration_s": round(node_elapsed, 1),
                    })

                    # Summarise what this node produced
                    loop = node_output.get("loop_count", "")
                    grade = node_output.get("confidence_grade", "")
                    findings_n = len(node_output.get("findings", {}))
                    score = node_output.get("composite_score", "")
                    gaps = node_output.get("research_gaps", None)
                    report = bool(node_output.get("report_markdown"))

                    parts = []
                    if loop:
                        parts.append(f"loop={loop}")
                    if findings_n:
                        parts.append(f"findings={findings_n}")
                    if grade:
                        parts.append(f"grade={grade}")
                    if score:
                        parts.append(f"score={score}")
                    if gaps is not None:
                        parts.append(f"gaps={len(gaps)}")
                    if report:
                        parts.append("report=yes")
                    status = ", ".join(parts) if parts else "done"

                    print(f"  [{elapsed:6.1f}s] {node_name:12s} DONE ({node_elapsed:.1f}s) -> {status}")
                    node_start = now

        pipeline_elapsed = time.monotonic() - pipeline_start

        print("-" * 70)
        print(f"  TOTAL: {pipeline_elapsed:.1f}s across {len(node_timings)} node executions")
        print()

        # Print timing table
        print("  Node Timings:")
        for t in node_timings:
            bar = "#" * max(1, int(t["duration_s"] / 2))
            print(f"    {t['node']:12s} {t['duration_s']:6.1f}s  {bar}")
        print("=" * 70)

    # --- Reconstruct full state from store since astream gives deltas ---
    # Read the final state values from the store directly
    findings = await store.all("findings")
    entity_profile = await store.entity_profile() or {}
    scoring_outcome = await store.scoring_outcome()
    report = await store.report()

    # --- Assertions ---

    assert len(findings) > 0, "No findings produced — research agent didn't save anything"
    assert entity_profile, "entity_profile is empty — pre-resolution or agent didn't work"

    if show_output:
        print(f"  Findings: {len(findings)} items")
        finding_themes: dict[str, int] = {}
        for f in findings.values():
            for tag in f.get("theme_tags", ["?"]):
                finding_themes[tag] = finding_themes.get(tag, 0) + 1
        print(f"  Findings by theme: {finding_themes}")
        print(f"  Entity: {entity_profile.get('legal_name', '?')} "
              f"(LEI: {entity_profile.get('lei', 'none')}, "
              f"depth: {entity_profile.get('resolution_depth', '?')})")

    assert scoring_outcome is not None, "scoring_outcome not persisted to store"
    assert scoring_outcome.confidence_grade in ("A", "B", "C"), (
        f"confidence_grade should be A/B/C, got '{scoring_outcome.confidence_grade}'"
    )
    assert scoring_outcome.composite_score > 0, (
        f"composite_score should be > 0, got {scoring_outcome.composite_score}"
    )

    if show_output:
        print(f"  Composite score: {scoring_outcome.composite_score:.1f}")
        print(f"  Confidence grade: {scoring_outcome.confidence_grade}")
        print(f"  Theme scores: {scoring_outcome.theme_scores}")
        print(f"  Red flags: {len(scoring_outcome.red_flags)}")
        print(f"  Research gaps: {scoring_outcome.research_gaps}")

    assert report is not None, "report not persisted to store"
    report_md = report.get("markdown", "")
    assert report_md, "report markdown is empty — narrative agent didn't produce output"

    if show_output:
        print(f"  Report preview:\n{report_md[:500]}")
        print("=" * 70)
