"""Evaluation data models -- zero deepeval imports.

Defines Pydantic v2 models for evaluation fixtures, captured trajectories,
and per-stage data containers used by the eval test suite.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class CapturedToolCall(BaseModel):
    """A single tool invocation captured during pipeline execution."""

    model_config = ConfigDict(extra="forbid")

    tool_name: str
    node_name: str
    args: str = ""
    result_preview: str = ""


class CapturedTrajectory(BaseModel):
    """Full trajectory of tool calls and node executions from a pipeline run."""

    model_config = ConfigDict(extra="forbid")

    tool_calls: list[CapturedToolCall] = []
    nodes_executed: list[str] = []


class SummarizeStageData(BaseModel):
    """Captured data for evaluating the summarize/extraction stage.

    Two output fields serve different metrics:
    - summary_text: natural-language summary for SummarizationMetric
    - actual_output_json: full SummarizeData JSON for JsonCorrectnessMetric
    """

    model_config = ConfigDict(extra="forbid")

    input_url: str
    extraction_goal: str
    source_page_text: str
    summary_text: str
    actual_output_json: str
    expected_summary: str = ""


class NarrativeStageData(BaseModel):
    """Captured data for evaluating the narrative generation stage."""

    model_config = ConfigDict(extra="forbid")

    scoring_input: dict[str, Any]
    actual_output: str
    supplier_name: str
    country_code: str


class ScoringStageData(BaseModel):
    """Captured data for evaluating the scoring rationale stage.

    Two output fields serve different metrics:
    - rationale_text: scoring rationale for FaithfulnessMetric
    - actual_output_json: full ScoringOutcome JSON for JsonCorrectnessMetric
    """

    model_config = ConfigDict(extra="forbid")

    findings_input: list[dict[str, Any]]
    rationale_text: str
    actual_output_json: str
    theme_scores: dict[str, float] = {}


class AgentStageData(BaseModel):
    """Captured data for evaluating agent tool-calling trajectory."""

    model_config = ConfigDict(extra="forbid")

    input_description: str
    actual_output: str = "Assessment complete"
    tools_called: list[CapturedToolCall] = []
    expected_tools: list[CapturedToolCall] = []


class EvalFixture(BaseModel):
    """A complete evaluation fixture for one assessment scenario.

    Contains all stage data and optional trajectory for a single supplier
    assessment. One fixture generates multiple DeepEval test cases.
    """

    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    scenario_type: Literal[
        "happy_path",
        "sanctions_short_circuit",
        "data_sparse",
        "high_risk_country",
        "multi_sector",
        "pep_flagged",
        "esg_disclosure",
        "clean_low_risk",
    ]
    supplier_name: str
    country_code: str
    sector: str
    description: str = ""
    stages: dict[str, Any]
    trajectory: CapturedTrajectory | None = None
