"""Pipeline state definition and routing helpers.

PipelineState is a TypedDict with plain overwrite semantics — no operator.add
or Annotated reducers. This avoids the 4x duplication bug at subgraph
boundaries documented in CLAUDE.md.
"""
from __future__ import annotations

from typing import Any, TypedDict


class PipelineState(TypedDict):
    """LangGraph pipeline state — all fields use overwrite semantics."""

    # Supplier inputs
    supplier_name: str
    supplier_country: str  # ISO-2
    supplier_sector: str

    # Research outputs
    findings: dict[str, Any]
    entity_profile: dict[str, Any]
    identified_persons: dict[str, Any]

    # Scoring outputs
    theme_scores: dict[str, float]
    composite_score: float
    confidence_grade: str

    # Analysis outputs
    red_flags: list[dict]
    research_gaps: list[str]

    # Report outputs
    report_markdown: str
    report_json: dict

    # Control flow
    loop_count: int
    max_iterations: int
    short_circuit: bool
    metadata: dict

    # Parallel agent completion flags (unique per agent, no overlap)
    adverse_media_done: bool
    adverse_media_timing: float
    disclosure_done: bool
    disclosure_timing: float


def initial_state(
    name: str, country: str, sector: str, *, max_iterations: int = 2,
) -> PipelineState:
    """Create a fresh PipelineState with supplier inputs and empty defaults.

    Args:
        name: Supplier name.
        country: ISO-2 country code.
        sector: Industry sector.
        max_iterations: Maximum gap-filler loop iterations (default 2).
    """
    return PipelineState(
        supplier_name=name,
        supplier_country=country,
        supplier_sector=sector,
        findings={},
        entity_profile={},
        identified_persons={},
        theme_scores={},
        composite_score=0.0,
        confidence_grade="",
        red_flags=[],
        research_gaps=[],
        report_markdown="",
        report_json={},
        loop_count=0,
        max_iterations=max_iterations,
        short_circuit=False,
        metadata={"failed_sources": [], "timing": {}},
        adverse_media_done=False,
        adverse_media_timing=0.0,
        disclosure_done=False,
        disclosure_timing=0.0,
    )


def route_after_precompute(state: PipelineState) -> str:
    """Route to scoring (short-circuit) or identity (normal path)."""
    if state.get("short_circuit"):
        return "scoring"
    return "identity"


# Themes that the gap-filler can actually address (not T1 identity or T2 sanctions)
_FILLABLE_THEMES = {"T3", "T4", "T5", "T6", "T7"}


def route_after_scoring(state: PipelineState) -> str:
    """Route to narrative, or gap_filler if confidence C and fillable gaps exist.

    Returns "gap_filler" when all conditions met:
    - confidence_grade == "C"
    - loop_count < max_iterations (from state, set in initial_state)
    - research_gaps contain at least one gap in T3-T7 themes

    Returns "narrative" otherwise (confidence A/B, budget exhausted, or T1-only gaps).
    """
    if state["confidence_grade"] != "C":
        return "narrative"
    if state["loop_count"] >= state.get("max_iterations", 2):
        return "narrative"
    # Check if gaps are fillable (not just T1 identity or T2 sanctions gaps)
    gaps = state.get("research_gaps", [])
    has_fillable = any(
        any(t in gap for t in _FILLABLE_THEMES) for gap in gaps
    )
    if not has_fillable:
        return "narrative"  # Only T1/T2 gaps, gap-filler can't help
    return "gap_filler"
