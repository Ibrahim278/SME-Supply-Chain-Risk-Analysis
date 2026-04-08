"""Parent pipeline graph -- wires sub-agent wrappers into a StateGraph with fan-out/fan-in and conditional routing.

New pipeline shape (Plan 09-03):
    START -> pre_compute -> conditional(scoring|identity)
    identity -> [adverse_media, disclosure] (fan-out)
    [adverse_media, disclosure] -> scoring (fan-in, blocks until both complete)
    scoring -> conditional(gap_filler|narrative)
    gap_filler -> scoring (feedback loop)
    narrative -> END

Short-circuit path (exact sanctions match):
    START -> pre_compute -> scoring -> narrative -> END
"""
from __future__ import annotations

from functools import partial
from typing import Any

from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph

from srmf.agents.pre_compute import run_pre_compute
from srmf.agents.state import PipelineState, route_after_precompute, route_after_scoring
from srmf.agents.identity_agent import run_identity
from srmf.agents.adverse_media_agent import run_adverse_media
from srmf.agents.disclosure_agent import run_disclosure
from srmf.agents.gap_filler_agent import run_gap_filler
from srmf.agents.scoring_agent import run_scoring
from srmf.agents.narrative_agent import run_narrative
from srmf.tools.registry import Toolsets


def build_graph(
    *,
    toolsets: Toolsets,
    llm_factory,
    http_client=None,
    settings: Any = None,
    services: Any = None,
    run_context: Any = None,
    assessment_store: Any = None,
    reference_data_provider: Any = None,
    event_sink: Any = None,
) -> CompiledStateGraph:
    """Build and compile the parent pipeline StateGraph.

    Graph shape:
        START -> pre_compute -> conditional(scoring|identity)
        identity -> [adverse_media, disclosure] (parallel fan-out)
        [adverse_media, disclosure] -> scoring (fan-in, blocks until both done)
        scoring -> conditional(gap_filler|narrative)
        gap_filler -> scoring (feedback loop)
        narrative -> END

    Short-circuit path (exact sanctions match):
        START -> pre_compute -> scoring -> narrative -> END

    Args:
        toolsets: DI-wired tool lists for each agent.
        llm_factory: Callable(agent_name: str) -> ChatOpenAI.
        http_client: Optional httpx.AsyncClient for entity resolution.
        settings: Optional SrmfSettings for agent configuration.
        services: Optional RuntimeServices container (provides llm_provider).
        run_context: Optional RunContext for config snapshots.
        assessment_store: Optional AssessmentStore. When provided, takes
            precedence over services.assessment_store so the caller can
            ensure tools and agent wrappers share the same store instance.

    Returns:
        Compiled StateGraph ready for ainvoke().
    """
    # Explicit assessment_store takes precedence over services.assessment_store
    # to avoid split-store bugs where tools and wrappers write to different instances.
    if assessment_store is None:
        assessment_store = services.assessment_store if services else None
    ref_data_provider = reference_data_provider or (services.reference_data_provider if services else None)

    pipeline = StateGraph(PipelineState)

    # Nodes
    pipeline.add_node("pre_compute", partial(
        run_pre_compute,
        assessment_store=assessment_store,
        reference_data=ref_data_provider,
        http_client=http_client,
        run_context=run_context,
        event_sink=event_sink,
    ))
    pipeline.add_node("identity", partial(
        run_identity,
        toolsets=toolsets,
        assessment_store=assessment_store,
        llm_factory=llm_factory,
        http_client=http_client,
        run_context=run_context,
        event_sink=event_sink,
    ))
    pipeline.add_node("adverse_media", partial(
        run_adverse_media,
        toolsets=toolsets,
        assessment_store=assessment_store,
        llm_factory=llm_factory,
        run_context=run_context,
        event_sink=event_sink,
    ))
    pipeline.add_node("disclosure", partial(
        run_disclosure,
        toolsets=toolsets,
        assessment_store=assessment_store,
        llm_factory=llm_factory,
        run_context=run_context,
        event_sink=event_sink,
    ))
    pipeline.add_node("scoring", partial(
        run_scoring,
        toolsets=toolsets,
        assessment_store=assessment_store,
        llm_factory=llm_factory,
        run_context=run_context,
        event_sink=event_sink,
    ))
    pipeline.add_node("gap_filler", partial(
        run_gap_filler,
        toolsets=toolsets,
        assessment_store=assessment_store,
        llm_factory=llm_factory,
        run_context=run_context,
        event_sink=event_sink,
    ))
    pipeline.add_node("narrative", partial(
        run_narrative,
        toolsets=toolsets,
        assessment_store=assessment_store,
        llm_factory=llm_factory,
        run_context=run_context,
        event_sink=event_sink,
    ))

    # Edges
    pipeline.add_edge(START, "pre_compute")
    pipeline.add_conditional_edges("pre_compute", route_after_precompute, {
        "scoring": "scoring",
        "identity": "identity",
    })

    # Fan-out: identity -> [adverse_media, disclosure] (parallel)
    pipeline.add_edge("identity", "adverse_media")
    pipeline.add_edge("identity", "disclosure")

    # Fan-in: both -> scoring (scoring waits for both to complete)
    pipeline.add_edge("adverse_media", "scoring")
    pipeline.add_edge("disclosure", "scoring")

    # After scoring: gap_filler or narrative
    pipeline.add_conditional_edges("scoring", route_after_scoring, {
        "gap_filler": "gap_filler",
        "narrative": "narrative",
    })

    # Gap-filler feeds back to scoring
    pipeline.add_edge("gap_filler", "scoring")

    pipeline.add_edge("narrative", END)

    return pipeline.compile()
