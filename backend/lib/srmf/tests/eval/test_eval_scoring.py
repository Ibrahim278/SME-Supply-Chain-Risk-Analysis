"""Eval tests for scoring rationale quality (D-05).

Metrics: Faithfulness, JsonCorrectnessMetric.

Run:  .venv/bin/python -m pytest tests/eval/test_eval_scoring.py -x
Live: .venv/bin/python -m pytest tests/eval/test_eval_scoring.py -x --live
"""
from __future__ import annotations

import pytest
from deepeval import evaluate

from srmf.eval.metrics import build_scoring_metrics, build_scoring_test_cases


def test_scoring_all_metrics(fixture, judge_model, eval_config, is_live, report_generator):
    """Evaluate scoring stage with faithfulness and JSON schema correctness."""
    if is_live:
        from tests.eval.conftest import run_live_assessment

        live_stages = run_live_assessment(fixture)
        stage = live_stages.get("scoring")
        if not stage or not stage.get("rationale_text"):
            pytest.skip("Live assessment produced no scoring output")
    else:
        stage = fixture.get("stages", {}).get("scoring")
        if not stage or not stage.get("rationale_text"):
            pytest.skip("No scoring stage data in fixture")

    test_cases = build_scoring_test_cases(stage)
    thresholds = eval_config["thresholds"]["scoring"]
    all_metrics = build_scoring_metrics(judge_model, thresholds)

    # Split: Faithfulness (LLM-judged) vs JsonCorrectness (schema validation)
    llm_metrics = [m for m in all_metrics if not hasattr(m, "expected_schema")]
    json_metrics = [m for m in all_metrics if hasattr(m, "expected_schema")]

    from tests.eval.conftest import populate_report

    # Evaluate LLM-judged metrics against rationale text test case
    if llm_metrics:
        llm_tc = test_cases["llm_judged"]
        llm_results = evaluate(test_cases=[llm_tc], metrics=llm_metrics)
        populate_report(
            report_generator, fixture["scenario_id"], "scoring",
            llm_results, thresholds, llm_tc,
        )
        for mr in llm_results.test_results[0].metrics_data:
            print(f"  {mr.name}: {mr.score:.3f} (threshold={thresholds.get(mr.name.lower().replace(' ', '_'), '?')})")
            assert mr.success, (
                f"{mr.name} failed: score={mr.score:.3f}, reason={mr.reason}"
            )

    # Evaluate JSON schema metrics against full ScoringOutcome JSON
    if json_metrics and "json_schema" in test_cases:
        json_tc = test_cases["json_schema"]
        json_results = evaluate(test_cases=[json_tc], metrics=json_metrics)
        populate_report(
            report_generator, fixture["scenario_id"], "scoring",
            json_results, thresholds, json_tc,
        )
        for mr in json_results.test_results[0].metrics_data:
            print(f"  {mr.name}: {mr.score:.3f} (threshold={thresholds.get(mr.name.lower().replace(' ', '_'), '?')})")
            assert mr.success, (
                f"{mr.name} failed: score={mr.score:.3f}, reason={mr.reason}"
            )
