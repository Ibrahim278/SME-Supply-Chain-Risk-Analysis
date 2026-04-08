"""Eval tests for narrative generation quality (D-04).

Metrics: Faithfulness, HallucinationMetric, BiasMetric.

Run:  .venv/bin/python -m pytest tests/eval/test_eval_narrative.py -x
Live: .venv/bin/python -m pytest tests/eval/test_eval_narrative.py -x --live
"""
from __future__ import annotations

import pytest
from deepeval import evaluate

from srmf.eval.metrics import build_narrative_metrics, build_narrative_test_case


def test_narrative_all_metrics(fixture, judge_model, eval_config, is_live, report_generator):
    """Evaluate narrative stage with faithfulness, hallucination, and bias."""
    if is_live:
        from tests.eval.conftest import run_live_assessment

        live_stages = run_live_assessment(fixture)
        stage = live_stages.get("narrative")
        if not stage or not stage.get("actual_output"):
            pytest.skip("Live assessment produced no narrative output")
    else:
        stage = fixture.get("stages", {}).get("narrative")
        if not stage or not stage.get("actual_output"):
            pytest.skip("No narrative stage data in fixture")

    test_case = build_narrative_test_case(stage)
    thresholds = eval_config["thresholds"]["narrative"]
    metrics = build_narrative_metrics(judge_model, thresholds)

    results = evaluate(test_cases=[test_case], metrics=metrics)

    from tests.eval.conftest import populate_report

    populate_report(
        report_generator, fixture["scenario_id"], "narrative",
        results, thresholds, test_case,
    )

    for mr in results.test_results[0].metrics_data:
        print(f"  {mr.name}: {mr.score:.3f} (threshold={thresholds.get(mr.name.lower().replace(' ', '_'), '?')})")
        assert mr.success, (
            f"{mr.name} failed: score={mr.score:.3f}, reason={mr.reason}"
        )
