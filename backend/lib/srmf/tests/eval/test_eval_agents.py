"""Eval tests for agent tool selection correctness (D-06).

Metrics: ToolCorrectness (unordered set comparison per D-02 research gate).

This metric is DETERMINISTIC (no LLM judge needed) -- it compares
tools_called against expected_tools as sets. Score = correct / total.

Run: .venv/bin/python -m pytest tests/eval/test_eval_agents.py -x
Live: .venv/bin/python -m pytest tests/eval/test_eval_agents.py -x --live
"""
from __future__ import annotations

import pytest
from deepeval import evaluate

from srmf.eval.metrics import build_agent_metrics, build_agent_test_case


def _run_live_agent_assessment(fixture: dict) -> dict:
    """Run a live assessment capturing trajectory via CaptureEventSink.

    Uses CaptureEventSink to capture actual tool call trajectory from
    a real assessment, then returns stage data compatible with
    build_agent_test_case().

    Per D-29: Uses asyncio.run() for the async assessment.
    """
    import asyncio

    from srmf.eval.capture import CaptureEventSink
    from srmf.providers import build_default_services
    from srmf.providers.store import FileAssessmentStore
    from srmf.service import AssessmentOptions, AssessmentRequest, SrmfService
    from srmf.settings import SrmfSettings
    from srmf.snapshots import generate_run_id

    settings = SrmfSettings.from_env()
    services = build_default_services(settings)
    run_id = generate_run_id()
    assessment_store = FileAssessmentStore(settings.paths.data_dir, run_id)
    svc = SrmfService.from_services(services, assessment_store=assessment_store)

    capture_sink = CaptureEventSink()
    request = AssessmentRequest(
        supplier_name=fixture["supplier_name"],
        country_code=fixture["country_code"],
        run_id=run_id,
        sector=fixture.get("sector", ""),
        options=AssessmentOptions(include_findings=True),
    )

    asyncio.run(svc.run_assessment(request, event_sink=capture_sink))
    trajectory = capture_sink.to_trajectory()

    return {
        "input_description": (
            f"Assess {fixture['supplier_name']} in "
            f"{fixture['country_code']} for {fixture.get('sector', '')}"
        ),
        "actual_output": "Assessment complete",
        "tools_called": [
            {"tool_name": tc["tool_name"]} for tc in trajectory["tool_calls"]
        ],
        "expected_tools": (
            fixture.get("stages", {})
            .get("agents", {})
            .get("expected_tools", [])
        ),
    }


def test_agent_tool_correctness(fixture, eval_config, is_live, report_generator):
    """Evaluate agent tool selection with ToolCorrectnessMetric.

    Verifies that agents called the correct SET of tools for this
    scenario type. Order is ignored (should_consider_ordering=False).
    ToolCorrectnessMetric is deterministic -- no judge_model needed.
    """
    if is_live:
        agents_stage = _run_live_agent_assessment(fixture)
    else:
        agents_stage = fixture.get("stages", {}).get("agents")
        if not agents_stage:
            pytest.skip("No agents stage data in fixture")

    tools_called = agents_stage.get("tools_called", [])
    expected_tools = agents_stage.get("expected_tools", [])
    if not tools_called and not expected_tools:
        pytest.skip("No tool data in agents stage")

    test_case = build_agent_test_case(agents_stage)
    thresholds = eval_config["thresholds"]["agents"]
    metrics = build_agent_metrics(thresholds)

    results = evaluate(test_cases=[test_case], metrics=metrics)

    # Feed results to report generator if available (plan 17-08 may not exist yet)
    if report_generator is not None:
        try:
            from tests.eval.conftest import populate_report

            populate_report(
                report_generator,
                fixture["scenario_id"],
                "agents",
                results,
                thresholds,
                test_case,
            )
        except (ImportError, AttributeError):
            pass

    for metric_result in results.test_results[0].metrics_data:
        score = metric_result.score
        name = metric_result.name
        threshold = thresholds.get("tool_correctness", "N/A")
        print(f"  {name}: {score:.3f} (threshold: {threshold})")
        print(
            f"  Tools called: "
            f"{[tc.get('tool_name', tc) for tc in tools_called]}"
        )
        print(
            f"  Expected:     "
            f"{[tc.get('tool_name', tc) for tc in expected_tools]}"
        )

    for metric_result in results.test_results[0].metrics_data:
        assert metric_result.success, (
            f"Metric {metric_result.name} failed: "
            f"score={metric_result.score:.3f}, "
            f"reason={metric_result.reason}"
        )
