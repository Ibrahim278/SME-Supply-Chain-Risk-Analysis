"""Eval tests for summarize extraction quality (D-03).

Metrics: Faithfulness, AnswerRelevancy, ContextualRecall,
SummarizationMetric, JsonCorrectnessMetric.

Run:  .venv/bin/python -m pytest tests/eval/test_eval_summarize.py -x
Live: .venv/bin/python -m pytest tests/eval/test_eval_summarize.py -x --live
"""
from __future__ import annotations

import pytest
from deepeval import evaluate

from srmf.eval.metrics import build_summarize_metrics, build_summarize_test_cases


def test_summarize_all_metrics(fixture, judge_model, eval_config, is_live, report_generator):
    """Evaluate summarize stage with faithfulness, relevancy, recall, summarization, and JSON."""
    if is_live:
        from tests.eval.conftest import run_live_assessment

        live_stages = run_live_assessment(fixture)
        stage = live_stages.get("summarize")
        if not stage or not stage.get("summary_text"):
            pytest.skip("Live assessment produced no summarize output")
    else:
        stage = fixture.get("stages", {}).get("summarize")
        if not stage or not stage.get("summary_text"):
            pytest.skip("No summarize stage data in fixture")

    test_cases = build_summarize_test_cases(stage)
    thresholds = eval_config["thresholds"]["summarize"]
    all_metrics = build_summarize_metrics(judge_model, thresholds)

    # Split: LLM-judged metrics (Faithfulness, AnswerRelevancy, ContextualRecall,
    # Summarization) vs JSON schema metric (JsonCorrectness has expected_schema attr)
    llm_metrics = [m for m in all_metrics if not hasattr(m, "expected_schema")]
    json_metrics = [m for m in all_metrics if hasattr(m, "expected_schema")]

    from tests.eval.conftest import populate_report

    # Evaluate LLM-judged metrics against summary text test case
    if llm_metrics:
        llm_tc = test_cases["llm_judged"]
        llm_results = evaluate(test_cases=[llm_tc], metrics=llm_metrics)
        populate_report(
            report_generator, fixture["scenario_id"], "summarize",
            llm_results, thresholds, llm_tc,
        )
        for mr in llm_results.test_results[0].metrics_data:
            print(f"  {mr.name}: {mr.score:.3f} (threshold={thresholds.get(mr.name.lower().replace(' ', '_'), '?')})")
            assert mr.success, (
                f"{mr.name} failed: score={mr.score:.3f}, reason={mr.reason}"
            )

    # Evaluate JSON schema metrics against full JSON test case
    if json_metrics and "json_schema" in test_cases:
        json_tc = test_cases["json_schema"]
        json_results = evaluate(test_cases=[json_tc], metrics=json_metrics)
        populate_report(
            report_generator, fixture["scenario_id"], "summarize",
            json_results, thresholds, json_tc,
        )
        for mr in json_results.test_results[0].metrics_data:
            print(f"  {mr.name}: {mr.score:.3f} (threshold={thresholds.get(mr.name.lower().replace(' ', '_'), '?')})")
            assert mr.success, (
                f"{mr.name} failed: score={mr.score:.3f}, reason={mr.reason}"
            )
