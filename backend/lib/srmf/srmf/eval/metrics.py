"""Metric factories and LLMTestCase builders for each pipeline evaluation stage.

Maps each pipeline stage to its DeepEval metrics (per D-03 through D-06) and
provides helper functions to construct correctly-populated LLMTestCase objects
from golden fixture data.

Design: Summarize and scoring stages produce separate test cases for
LLM-judged metrics vs JSON schema validation, because the ``actual_output``
field needs different values -- summary text for Faithfulness vs full JSON
for JsonCorrectness.

Only this module and judge.py import deepeval (per D-26).
"""
from __future__ import annotations

import json
from typing import Any

from deepeval.metrics import (
    AnswerRelevancyMetric,
    BiasMetric,
    ContextualRecallMetric,
    FaithfulnessMetric,
    HallucinationMetric,
    JsonCorrectnessMetric,
    SummarizationMetric,
    ToolCorrectnessMetric,
)
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase, ToolCall

from srmf.models import ScoringOutcome
from srmf.tools.models import SummarizeData


# ---------------------------------------------------------------------------
# Metric factory functions
# ---------------------------------------------------------------------------


def build_summarize_metrics(
    judge: DeepEvalBaseLLM,
    thresholds: dict[str, float],
) -> list:
    """Build metrics for the summarize/extraction stage (D-03).

    Returns LLM-judged metrics first, then schema validation metric.
    Consumers should pair each metric with the correct test case key
    from ``build_summarize_test_cases``:
    - Faithfulness, AnswerRelevancy, ContextualRecall, Summarization
      use the ``"llm_judged"`` test case
    - JsonCorrectness uses the ``"json_schema"`` test case
    """
    metrics: list = [
        FaithfulnessMetric(
            threshold=thresholds["faithfulness"],
            model=judge,
            async_mode=False,
        ),
        AnswerRelevancyMetric(
            threshold=thresholds["answer_relevancy"],
            model=judge,
            async_mode=False,
        ),
        ContextualRecallMetric(
            threshold=thresholds["contextual_recall"],
            model=judge,
            async_mode=False,
        ),
        SummarizationMetric(
            threshold=thresholds["summarization"],
            model=judge,
            async_mode=False,
        ),
        JsonCorrectnessMetric(
            expected_schema=SummarizeData,
            model=judge,
            threshold=thresholds["json_correctness"],
        ),
    ]
    return metrics


def build_narrative_metrics(
    judge: DeepEvalBaseLLM,
    thresholds: dict[str, float],
) -> list:
    """Build metrics for the narrative generation stage (D-04).

    All three metrics use the single test case from
    ``build_narrative_test_case``.
    """
    return [
        FaithfulnessMetric(
            threshold=thresholds["faithfulness"],
            model=judge,
            async_mode=False,
        ),
        HallucinationMetric(
            threshold=thresholds["hallucination"],
            model=judge,
            async_mode=False,
        ),
        BiasMetric(
            threshold=thresholds["bias"],
            model=judge,
            async_mode=False,
        ),
    ]


def build_scoring_metrics(
    judge: DeepEvalBaseLLM,
    thresholds: dict[str, float],
) -> list:
    """Build metrics for the scoring rationale stage (D-05).

    Returns LLM-judged metric first, then schema validation metric.
    Consumers should pair each metric with the correct test case key
    from ``build_scoring_test_cases``:
    - Faithfulness uses the ``"llm_judged"`` test case
    - JsonCorrectness uses the ``"json_schema"`` test case
    """
    return [
        FaithfulnessMetric(
            threshold=thresholds["faithfulness"],
            model=judge,
            async_mode=False,
        ),
        JsonCorrectnessMetric(
            expected_schema=ScoringOutcome,
            model=judge,
            threshold=thresholds["json_correctness"],
        ),
    ]


def build_agent_metrics(
    thresholds: dict[str, float],
    judge: DeepEvalBaseLLM | None = None,
) -> list:
    """Build metrics for agent trajectory evaluation (D-06).

    ToolCorrectnessMetric comparison is deterministic (unordered set
    matching), but deepeval 3.9.x still requires a model at construction
    time for internal reason generation. The ``judge`` parameter is
    optional -- callers that already have a judge instance should pass it
    to avoid deepeval trying to initialize a default OpenAI client.
    """
    kwargs: dict[str, Any] = {
        "threshold": thresholds["tool_correctness"],
        "should_consider_ordering": False,
        "should_exact_match": False,
        "include_reason": True,
    }
    if judge is not None:
        kwargs["model"] = judge
    return [ToolCorrectnessMetric(**kwargs)]


# ---------------------------------------------------------------------------
# Test case builder functions
# ---------------------------------------------------------------------------


def build_summarize_test_cases(
    stage_data: dict[str, Any],
) -> dict[str, LLMTestCase]:
    """Build test cases for the summarize stage.

    Returns two test cases keyed by metric group:
    - ``"llm_judged"``: For Faithfulness, AnswerRelevancy, ContextualRecall,
      and SummarizationMetric. Uses ``summary_text`` as actual_output.
    - ``"json_schema"``: For JsonCorrectnessMetric.
      Uses ``actual_output_json`` as actual_output.

    Field mapping rationale:
    - ``input`` is the source page text (SummarizationMetric treats input
      as the document to be summarized).
    - ``retrieval_context`` holds the source text for FaithfulnessMetric.
    - ``expected_output`` is needed by ContextualRecallMetric.
    """
    source_text = stage_data["source_page_text"]

    llm_judged = LLMTestCase(
        input=source_text,
        actual_output=stage_data["summary_text"],
        retrieval_context=[source_text],
        expected_output=stage_data.get("expected_summary", ""),
    )
    json_schema = LLMTestCase(
        input=source_text,
        actual_output=stage_data["actual_output_json"],
    )
    return {"llm_judged": llm_judged, "json_schema": json_schema}


def build_narrative_test_case(
    stage_data: dict[str, Any],
) -> LLMTestCase:
    """Build a single test case for the narrative generation stage.

    Field mapping:
    - ``context`` holds scoring_input for HallucinationMetric (uses
      ``context``, NOT ``retrieval_context``).
    - ``retrieval_context`` holds scoring_input for FaithfulnessMetric
      (uses ``retrieval_context``, NOT ``context``).
    Both are set so the single test case works with all narrative metrics.
    """
    supplier = stage_data.get("supplier_name", "supplier")
    country = stage_data.get("country_code", "XX")
    scoring_json = json.dumps(stage_data["scoring_input"])

    return LLMTestCase(
        input=f"Generate risk narrative for {supplier} in {country}",
        actual_output=stage_data["actual_output"],
        context=[scoring_json],
        retrieval_context=[scoring_json],
    )


def build_scoring_test_cases(
    stage_data: dict[str, Any],
) -> dict[str, LLMTestCase]:
    """Build test cases for the scoring rationale stage.

    Returns two test cases keyed by metric group:
    - ``"llm_judged"``: For FaithfulnessMetric. Uses ``rationale_text``
      as actual_output (natural language rationale, NOT full JSON).
    - ``"json_schema"``: For JsonCorrectnessMetric. Uses
      ``actual_output_json`` as actual_output (full ScoringOutcome JSON).

    Field mapping: ``retrieval_context`` holds each finding as a separate
    JSON string for FaithfulnessMetric grounding.
    """
    input_text = "Score supplier risk based on findings"
    findings_context = [
        json.dumps(f) for f in stage_data["findings_input"]
    ]

    llm_judged = LLMTestCase(
        input=input_text,
        actual_output=stage_data["rationale_text"],
        retrieval_context=findings_context,
    )
    json_schema = LLMTestCase(
        input=input_text,
        actual_output=stage_data["actual_output_json"],
    )
    return {"llm_judged": llm_judged, "json_schema": json_schema}


def build_agent_test_case(
    stage_data: dict[str, Any],
) -> LLMTestCase:
    """Build a test case for agent trajectory evaluation.

    Converts captured tool call dicts to DeepEval ``ToolCall`` objects.
    Only ``name`` is used for ToolCorrectnessMetric comparison (unordered
    set matching with ``should_consider_ordering=False``).
    """
    tools_called = [
        ToolCall(name=tc["tool_name"])
        for tc in stage_data.get("tools_called", [])
    ]
    expected_tools = [
        ToolCall(name=tc["tool_name"])
        for tc in stage_data.get("expected_tools", [])
    ]

    return LLMTestCase(
        input=stage_data.get("input_description", "Run assessment"),
        actual_output=stage_data.get("actual_output", "Assessment complete"),
        tools_called=tools_called,
        expected_tools=expected_tools,
    )
