# Phase 17: Integrate DeepEval Evaluation Framework - Research

**Researched:** 2026-03-26
**Domain:** LLM output evaluation, pytest integration, custom judge model, golden dataset design
**Confidence:** HIGH

## Summary

DeepEval 3.9.3 is the current stable release and provides all metrics required by Phase 17 decisions: FaithfulnessMetric, HallucinationMetric, AnswerRelevancyMetric, ContextualRecallMetric, SummarizationMetric, BiasMetric, JsonCorrectnessMetric, ToolCorrectnessMetric, and GEval. The framework supports custom LLM judge classes via `DeepEvalBaseLLM`, which maps cleanly to wrapping the existing `srmf/llm.py` `create_llm()` function for OpenRouter. Dependency compatibility with the existing SRMF stack is confirmed -- no version conflicts exist between deepeval 3.9.3 and current project dependencies.

DeepEval's pytest integration works via `assert_test()` which accepts an `LLMTestCase` and a list of metrics. While DeepEval recommends `deepeval test run` over plain `pytest`, the `assert_test()` function works within standard pytest and the `evaluate()` function provides an alternative non-pytest path for programmatic use. The key integration decision is to use `evaluate()` directly rather than `deepeval test run`, since the project already has a mature pytest infrastructure with custom conftest, and `evaluate()` avoids introducing a separate CLI runner.

Telemetry and cloud features (Confident AI) can be fully disabled via environment variables (`DEEPEVAL_TELEMETRY_OPT_OUT=YES`, omitting `CONFIDENT_API_KEY`). Local-only operation is well-supported.

**Primary recommendation:** Pin `deepeval>=3.9,<4.0` as `[eval]` optional extra. Use `evaluate()` for programmatic evaluation in pytest test functions. Implement `DeepEvalBaseLLM` subclass wrapping `create_llm()` with OpenRouter configuration.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Evaluate all four LLM-powered pipeline stages: summarize extraction, narrative generation, scoring rationale, and agent tool-calling trajectory.
- **D-02:** Agent trajectory evaluation is research-gated. Research DeepEval's `ToolCorrectnessMetric` support for dynamic multi-agent routing. If it handles variable tool sequences well -- implement full trajectory analysis. If not -- fall back to tool-selection-only (correct set of tools, ignoring order) or defer to a future phase.
- **D-03:** Summarize extraction: Faithfulness + Answer Relevancy + Contextual Recall + SummarizationMetric (alignment + coverage) + JsonCorrectnessMetric (schema validation, zero LLM cost).
- **D-04:** Narrative generation: Faithfulness + Hallucination + BiasMetric (critical for a tool that discusses countries, regions, and labor practices -- reports must be factual, not prejudiced).
- **D-05:** Scoring rationale: Faithfulness + JsonCorrectnessMetric (schema validation, zero LLM cost).
- **D-06:** Agent trajectory: ToolCorrectness (research-gated per D-02).
- **D-07:** Start with DeepEval built-in metrics. GEval available as a framework for defining custom criteria in natural language if domain-specific evaluation needs arise.
- **D-08:** Pytest-based test suite using DeepEval's native `assert_test` integration. Eval cases are test functions in `tests/eval/`.
- **D-09:** Two run modes -- saved outputs (default, deterministic, no API cost for assessment) and live mode (`--live` flag, runs real assessments then evaluates fresh output).
- **D-10:** Live mode evaluates fresh outputs independently (absolute quality metrics). No comparison against golden expected values.
- **D-11:** Live mode runs all golden cases. Optional `--max-cases N` flag to cap the number of cases per run.
- **D-12:** Local reporting only. No Confident AI cloud dashboard integration.
- **D-13:** All DeepEval metrics use LLM-as-judge via OpenRouter.
- **D-14:** Custom DeepEval model class wrapping the existing `srmf/llm.py` OpenRouter setup. Reuses `OPENROUTER_API_KEY`.
- **D-15:** Dedicated judge model, separate from the pipeline default. Configured via `EVAL_JUDGE_MODEL` env var. Eval baselines stay stable when pipeline models change.
- **D-16:** Hybrid approach: 2-3 real captured assessment runs (manually curated) + 8-12 synthetic scenarios.
- **D-17:** 10-15 total golden cases targeting four scenario types: happy path (full data), sanctions short-circuit, data-sparse (minimal public data), high-risk country (poor governance indices).
- **D-18:** Synthetic fixtures hand-crafted by Claude, working forward through the pipeline (scenario skeleton -> inputs -> stage outputs) with internal consistency checks.
- **D-19:** Golden data stored as JSON files in `tests/eval/fixtures/`, version-controlled. One JSON file per assessment containing all stage outputs + trajectory.
- **D-20:** One fixture file generates multiple DeepEval test cases -- one per stage. Parametrize tests by fixture file.
- **D-21:** `--capture-eval` flag on `srmf assess` CLI command. Dumps full assessment output to a JSON fixture file.
- **D-22:** Agent trajectory captured via EventSink tap. A `CaptureEventSink` implementation collects `ToolCalled`/`ToolCompleted`/`LlmCompleted` events into a structured trajectory object.
- **D-23:** `CompositeEventSink` wraps multiple sinks and fans out events to all of them. When `--capture-eval` is active: `CompositeEventSink([original_sink, capture_sink])`. No changes to existing sink implementations.
- **D-24:** `srmf/eval/` subpackage for evaluation support code. Test files in `tests/eval/`.
- **D-25:** `deepeval` added as optional `[eval]` extra in pyproject.toml. Pin minor range.
- **D-26:** Clean import split -- `srmf/eval/capture.py` and `srmf/eval/models.py` have zero deepeval imports. `srmf/eval/metrics.py` and `srmf/eval/judge.py` import deepeval normally.
- **D-27:** `tests/eval/` subdirectory with own conftest.py. Files: `test_eval_summarize.py`, `test_eval_narrative.py`, `test_eval_scoring.py`, `test_eval_agents.py`.
- **D-28:** Eval tests excluded from default `pytest tests/` run. Run explicitly with `pytest tests/eval/`.
- **D-29:** Sync eval tests. Saved-output mode is fully synchronous. Live mode uses `asyncio.run()` for the assessment, then evaluates the sync result.
- **D-30:** Eval-runner config in `tests/eval/eval_config.json`.
- **D-31:** Capture config in `srmf/eval/` reads from env vars and SrmfSettings.
- **D-32:** Markdown eval report with per-case metric scores, aggregate summary, failure details, historical comparison.
- **D-33:** Reports in gitignored `tests/eval/reports/` directory. Current report overwrites `eval_report.md`, previous kept as `eval_report.prev.md`.

### Claude's Discretion
- DeepEval version selection (research current stable version)
- Exact eval_config.json schema and default threshold values
- Attention threshold default for failure detail inclusion
- Judge model default (specific model choice)
- CompositeEventSink implementation details (error handling if one sink fails)
- Fixture JSON schema structure (fields, nesting)
- Test parametrization approach (pytest.mark.parametrize vs fixture-based)
- Report markdown formatting and layout
- How live mode handles external service unavailability (Yente, BrightData down)

### Deferred Ideas (OUT OF SCOPE)
- Custom domain-specific evaluation metrics (risk-theme coverage, source authority scoring, finding traceability)
- Confident AI cloud dashboard integration
- Contextual Precision metric for summarize extraction
- Eval result trending/dashboards
- CI integration for eval suite
- Hard pass/fail thresholds -- informational only initially
</user_constraints>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| deepeval | 3.9.3 (pin `>=3.9,<4.0`) | LLM evaluation framework | 50+ built-in metrics, pytest integration, custom model support, active development (3.x series) |

### Supporting (already in project)
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest | 9.0.2 | Test framework | Already installed, eval tests are pytest functions |
| pydantic | 2.12.5 | Data models / JSON schema validation | Golden fixture models, JsonCorrectnessMetric schemas |
| langchain-openai | (existing) | OpenRouter LLM access | Judge model wraps `create_llm()` from `srmf/llm.py` |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| deepeval | ragas | Ragas focuses on RAG evaluation only; less metric variety for agent/narrative/bias |
| deepeval | custom metrics | Hand-rolling judge prompts is fragile and unmaintainable at scale |
| `evaluate()` | `deepeval test run` CLI | `deepeval test run` adds extra runner with telemetry; `evaluate()` integrates cleanly into existing pytest |

**Installation:**
```bash
pip install "deepeval>=3.9,<4.0"
```

## Architecture Patterns

### Recommended Project Structure
```
srmf/eval/
    __init__.py         # Package marker
    capture.py          # CaptureEventSink, CompositeEventSink (zero deepeval imports)
    models.py           # EvalFixture, CapturedTrajectory Pydantic models (zero deepeval imports)
    judge.py            # OpenRouterJudge(DeepEvalBaseLLM) - wraps srmf/llm.py
    metrics.py          # Metric factory functions, stage-to-metric mapping
    report.py           # Markdown report generator
tests/eval/
    __init__.py
    conftest.py         # Fixture loading, judge model setup, --live/--max-cases flags
    eval_config.json    # Thresholds, metric mappings, judge model default
    fixtures/           # Golden JSON fixtures (one per assessment scenario)
        happy_path_full.json
        sanctions_short_circuit.json
        data_sparse_unknown.json
        high_risk_country.json
        ...
    reports/            # gitignored, eval output
        eval_report.md
        eval_report.prev.md
    test_eval_summarize.py
    test_eval_narrative.py
    test_eval_scoring.py
    test_eval_agents.py
```

### Pattern 1: Custom Judge Model (DeepEvalBaseLLM)
**What:** Subclass `DeepEvalBaseLLM` to route judge calls through OpenRouter
**When to use:** All metric evaluations (D-13, D-14)
**Example:**
```python
# Source: https://deepeval.com/guides/guides-using-custom-llms
from deepeval.models import DeepEvalBaseLLM
from pydantic import BaseModel as PydanticBaseModel
from srmf.llm import create_llm
from srmf.settings import LlmSettings

class OpenRouterJudge(DeepEvalBaseLLM):
    def __init__(self, model: str, api_key: str, base_url: str):
        self._settings = LlmSettings(
            model=model,
            openrouter_api_key=api_key,
            openrouter_base_url=base_url,
        )
        self._llm = create_llm(self._settings, temperature=0.0)

    def load_model(self):
        return self._llm

    def generate(self, prompt: str, schema: PydanticBaseModel | None = None) -> str | PydanticBaseModel:
        # Sync wrapper -- invoke the ChatOpenAI model
        from langchain_core.messages import HumanMessage
        response = self._llm.invoke([HumanMessage(content=prompt)])
        text = response.content
        if schema is not None:
            import json
            parsed = json.loads(text)
            return schema(**parsed)
        return text

    async def a_generate(self, prompt: str, schema: PydanticBaseModel | None = None) -> str | PydanticBaseModel:
        from langchain_core.messages import HumanMessage
        response = await self._llm.ainvoke([HumanMessage(content=prompt)])
        text = response.content
        if schema is not None:
            import json
            parsed = json.loads(text)
            return schema(**parsed)
        return text

    def get_model_name(self) -> str:
        return self._settings.model
```

### Pattern 2: Fixture-to-TestCase Mapping
**What:** Load one golden JSON fixture, generate multiple LLMTestCase objects per stage
**When to use:** All eval test modules (D-20)
**Example:**
```python
# tests/eval/conftest.py
import json
from pathlib import Path

FIXTURES_DIR = Path(__file__).parent / "fixtures"

def load_eval_fixtures() -> list[dict]:
    fixtures = []
    for path in sorted(FIXTURES_DIR.glob("*.json")):
        with open(path) as f:
            fixtures.append(json.load(f))
    return fixtures

# tests/eval/test_eval_summarize.py
import pytest
from deepeval.test_case import LLMTestCase
from deepeval import evaluate

@pytest.mark.parametrize("fixture", load_eval_fixtures(), ids=lambda f: f["scenario_id"])
def test_summarize_faithfulness(fixture, judge_model):
    stage = fixture["stages"]["summarize"]
    test_case = LLMTestCase(
        input=stage["input_text"],
        actual_output=stage["actual_output"],
        retrieval_context=stage["retrieval_context"],
    )
    metric = FaithfulnessMetric(threshold=0.7, model=judge_model)
    result = evaluate(test_cases=[test_case], metrics=[metric])
    # result used for reporting
```

### Pattern 3: CompositeEventSink
**What:** Fan out events to multiple sinks without modifying existing implementations
**When to use:** When `--capture-eval` is active (D-23)
**Example:**
```python
# srmf/eval/capture.py
from srmf.events import AssessmentEvent
import logging

logger = logging.getLogger(__name__)

class CompositeEventSink:
    """Fans out events to multiple EventSink implementations."""

    def __init__(self, sinks: list) -> None:
        self._sinks = sinks

    async def emit(self, event: AssessmentEvent) -> None:
        for sink in self._sinks:
            try:
                await sink.emit(event)
            except Exception:
                logger.warning(
                    "EventSink %s failed on %s",
                    type(sink).__name__, event.event_type,
                    exc_info=True,
                )
```

### Pattern 4: evaluate() vs assert_test()
**What:** Use `evaluate()` for programmatic eval with result objects; use `assert_test()` for pass/fail assertions
**When to use:** Use `evaluate()` for the reporting pipeline (captures scores programmatically). Use `assert_test()` in test functions for pytest integration.
**Recommendation:** Use `evaluate()` in test helpers that collect results for reporting, then assert on the results within the test function. This gives both programmatic access to scores AND pytest integration.

### Anti-Patterns to Avoid
- **Using `deepeval test run` CLI:** Introduces a separate test runner with telemetry, cloud integration attempts, and custom output formatting that conflicts with existing pytest infrastructure. Use plain pytest with `evaluate()` or `assert_test()`.
- **Importing deepeval at module scope in capture code:** `srmf/eval/capture.py` and `srmf/eval/models.py` must work without deepeval installed. Only `srmf/eval/judge.py` and `srmf/eval/metrics.py` import deepeval.
- **Sharing judge model with pipeline model:** Judge model must be independent (D-15) so eval baselines remain stable when pipeline models change.
- **Hard-coding thresholds in test functions:** Thresholds belong in `eval_config.json` so they can be tuned without code changes.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Faithfulness checking | Custom prompt + JSON parse + scoring | `FaithfulnessMetric` | 3-step claim extraction + truth comparison + scoring, extensively tested |
| Hallucination detection | Custom context contradiction checker | `HallucinationMetric` | Per-context contradiction scoring with proper aggregation |
| Bias detection | Custom bias rubric | `BiasMetric` | Covers gender, political, racial/ethnic, geographical bias categories |
| JSON schema validation | Manual json.loads + schema check | `JsonCorrectnessMetric` | Zero LLM cost, Pydantic schema-based validation |
| Summarization quality | Custom alignment/coverage scorer | `SummarizationMetric` | Two-part scoring (alignment + coverage) with min() aggregation |
| Tool usage evaluation | Custom tool set comparison | `ToolCorrectnessMetric` | Deterministic + optional LLM-based optimality check |
| Custom criteria evaluation | Hand-crafted judge prompts | `GEval` | Natural language criteria -> auto-generated evaluation steps -> scoring |
| LLM test case data model | Custom dataclass | `LLMTestCase` | Standard fields (input, actual_output, context, retrieval_context, tools_called, expected_tools) with metric compatibility |

**Key insight:** DeepEval's metrics handle the hard parts -- claim extraction, truth comparison, opinion analysis, schema validation -- that would each be a multi-hundred-line implementation if built from scratch, with extensive prompt engineering and edge case handling.

## DeepEval API Reference

### LLMTestCase Fields
| Field | Type | Required | Used By |
|-------|------|----------|---------|
| `input` | str | Yes | All metrics |
| `actual_output` | str | Yes | All metrics |
| `expected_output` | str | No | ContextualRecall, GEval |
| `context` | list[str] | No | Hallucination |
| `retrieval_context` | list[str] | No | Faithfulness, ContextualRecall |
| `tools_called` | list[ToolCall] | No | ToolCorrectness |
| `expected_tools` | list[ToolCall] | No | ToolCorrectness |

### ToolCall Fields
| Field | Type | Required |
|-------|------|----------|
| `name` | str | Yes |
| `description` | str | No |
| `reasoning` | str | No |
| `output` | Any | No |
| `input_parameters` | dict[str, Any] | No |

### Metric-to-Stage Mapping (from D-03 through D-06)

**Summarize Extraction (D-03):**
| Metric | LLMTestCase Fields Used | LLM Judge? |
|--------|------------------------|------------|
| FaithfulnessMetric | input, actual_output, retrieval_context | Yes |
| AnswerRelevancyMetric | input, actual_output | Yes |
| ContextualRecallMetric | input, actual_output, expected_output, retrieval_context | Yes |
| SummarizationMetric | input (source text), actual_output (summary) | Yes |
| JsonCorrectnessMetric | input, actual_output + expected_schema | No |

**Narrative Generation (D-04):**
| Metric | LLMTestCase Fields Used | LLM Judge? |
|--------|------------------------|------------|
| FaithfulnessMetric | input, actual_output, retrieval_context | Yes |
| HallucinationMetric | input, actual_output, context | Yes |
| BiasMetric | input, actual_output | Yes |

**Scoring Rationale (D-05):**
| Metric | LLMTestCase Fields Used | LLM Judge? |
|--------|------------------------|------------|
| FaithfulnessMetric | input, actual_output, retrieval_context | Yes |
| JsonCorrectnessMetric | input, actual_output + expected_schema | No |

**Agent Trajectory (D-06):**
| Metric | LLMTestCase Fields Used | LLM Judge? |
|--------|------------------------|------------|
| ToolCorrectnessMetric | input, actual_output, tools_called, expected_tools | Deterministic (+ optional LLM with available_tools) |

### Key Metric Constructor Parameters
All LLM-based metrics accept:
- `threshold` (float, default 0.5)
- `model` (str or DeepEvalBaseLLM, default "gpt-4.1")
- `include_reason` (bool, default True)
- `strict_mode` (bool, default False)
- `async_mode` (bool, default True)
- `verbose_mode` (bool, default False)

Additional per-metric:
- **SummarizationMetric:** `n` (int, default 5 -- number of assessment questions), `assessment_questions` (list[str])
- **ToolCorrectnessMetric:** `should_consider_ordering` (bool, default False), `should_exact_match` (bool, default False), `evaluation_params` (list of ToolCallParams), `available_tools` (list of ToolCall)
- **GEval:** `name` (str), `criteria` (str), `evaluation_params` (list of LLMTestCaseParams), `evaluation_steps` (list[str], optional)
- **JsonCorrectnessMetric:** `expected_schema` (Pydantic BaseModel class)

## Research Gate: ToolCorrectnessMetric for Agent Trajectory (D-02)

### Findings

ToolCorrectnessMetric supports evaluation of tool usage with these capabilities:

1. **Unordered set comparison (default):** Compares `tools_called` against `expected_tools` as sets. Score = correct tools / total tools called. This handles variable tool sequences well.

2. **Ordered comparison:** `should_consider_ordering=True` reorders before comparison. NOT suitable for SRMF's dynamic multi-agent routing where tool order varies by data availability.

3. **Exact match:** `should_exact_match=True` requires identical sequences. Too rigid for SRMF.

4. **LLM-based optimality:** When `available_tools` is provided, an LLM evaluates whether the tool selection was optimal for the task. Score becomes min(deterministic_score, llm_score).

### Recommendation for D-02

**Implement tool-selection-only evaluation (unordered set comparison).** This is the correct fit because:

- SRMF agents have dynamic routing -- the identity agent's tool sequence varies by data availability (GLEIF found vs not found, OpenCorporates results vs none)
- The set of tools that SHOULD be called is deterministic for a given scenario type (e.g., identity agent should always try GLEIF, OpenSanctions, OpenCorporates for a full assessment)
- Order doesn't matter -- what matters is whether the agent called the right tools
- ToolCorrectnessMetric with default `should_consider_ordering=False` handles this correctly

**Configuration:**
```python
from deepeval.metrics import ToolCorrectnessMetric
from deepeval.test_case import ToolCall

metric = ToolCorrectnessMetric(
    threshold=0.7,
    should_consider_ordering=False,  # default, explicit for clarity
    should_exact_match=False,        # default, explicit for clarity
    include_reason=True,
)
```

**Confidence:** HIGH -- unordered set comparison is well-suited for variable-sequence agents.

## Common Pitfalls

### Pitfall 1: DeepEval Auto-Loading .env Files
**What goes wrong:** DeepEval calls `autoload_dotenv()` at import time, potentially overriding environment variables or causing side effects.
**Why it happens:** DeepEval reads `.env` and `.env.local` files automatically.
**How to avoid:** Set `DEEPEVAL_DISABLE_DOTENV=1` in the eval test conftest or environment. The SRMF project already handles its own .env loading via `python-dotenv` in `SrmfSettings.from_env()`.
**Warning signs:** Unexpected API key usage, tests hitting wrong endpoints.

### Pitfall 2: Telemetry and Sentry SDK
**What goes wrong:** DeepEval ships with `sentry-sdk` and `posthog` as dependencies. If not disabled, it phones home with usage analytics.
**Why it happens:** Default behavior sends telemetry to Confident AI.
**How to avoid:** Set `DEEPEVAL_TELEMETRY_OPT_OUT=YES` in eval test conftest or CI environment. Do NOT set `CONFIDENT_API_KEY`.
**Warning signs:** Network calls during test runs, slow test startup.

### Pitfall 3: HallucinationMetric Uses `context`, Not `retrieval_context`
**What goes wrong:** Passing findings as `retrieval_context` when Hallucination expects `context` -- metric silently produces incorrect scores.
**Why it happens:** Faithfulness uses `retrieval_context` (RAG pipeline output). Hallucination uses `context` (golden truth). They sound interchangeable but are not.
**How to avoid:** For narrative evaluation (D-04), populate `context` with the golden-truth findings and scoring data. For summarize evaluation (D-03), populate `retrieval_context` with the source page content.
**Warning signs:** All hallucination scores are 1.0 (perfect) or 0.0 (total failure).

### Pitfall 4: SummarizationMetric Uses `input` as Source Text
**What goes wrong:** Passing the user query as `input` when SummarizationMetric expects the original full text.
**Why it happens:** Most metrics use `input` = user query. SummarizationMetric uses `input` = source document being summarized.
**How to avoid:** For summarize evaluation, set `input` to the scraped page content (source text) and `actual_output` to the extraction summary.
**Warning signs:** Very low coverage scores regardless of summary quality.

### Pitfall 5: Async Mode Default Conflicts with Sync Tests
**What goes wrong:** DeepEval metrics default to `async_mode=True`, but D-29 specifies sync eval tests.
**Why it happens:** DeepEval uses `nest_asyncio` internally to handle async in sync contexts, but this can conflict with pytest-asyncio.
**How to avoid:** Set `async_mode=False` on all metrics, or use `evaluate()` which handles async internally. Since tests are sync (D-29), disable async mode on individual metrics.
**Warning signs:** Event loop errors, "Cannot run nested event loops" exceptions.

### Pitfall 6: JsonCorrectnessMetric Score is Binary
**What goes wrong:** Expecting a continuous score from JsonCorrectnessMetric, but it returns 1.0 (valid) or 0.0 (invalid).
**Why it happens:** Schema validation is pass/fail -- the JSON either conforms to the Pydantic model or it doesn't.
**How to avoid:** Understand this metric is a gate check, not a quality score. Set threshold=1.0 for strict pass/fail.
**Warning signs:** All scores are 0.0 or 1.0 with no middle ground.

### Pitfall 7: deepeval test run vs pytest
**What goes wrong:** Using `deepeval test run` introduces its own test runner that conflicts with existing pytest configuration, custom conftest fixtures, and --show-output flags.
**Why it happens:** `deepeval test run` wraps pytest with additional Confident AI integration, output formatting, and flag handling.
**How to avoid:** Use plain `pytest tests/eval/` with `evaluate()` or `assert_test()` inside test functions. This preserves existing conftest patterns.
**Warning signs:** Missing fixtures, conftest not loaded, unexpected output formatting.

### Pitfall 8: ContextualRecallMetric Requires expected_output
**What goes wrong:** Omitting `expected_output` from LLMTestCase when using ContextualRecall -- metric fails or returns nonsensical scores.
**Why it happens:** ContextualRecall extracts statements from `expected_output` and checks if they appear in `retrieval_context`. Without expected_output, there's nothing to check.
**How to avoid:** Golden fixtures must include expected summaries/outputs for metrics that require them.
**Warning signs:** Metric raises validation error or returns 0.0.

## Code Examples

### Custom Judge Model Construction
```python
# srmf/eval/judge.py
# Source: https://deepeval.com/guides/guides-using-custom-llms
import json
import os

from deepeval.models import DeepEvalBaseLLM
from pydantic import BaseModel as PydanticBaseModel

from srmf.llm import create_llm
from srmf.settings import LlmSettings


class OpenRouterJudge(DeepEvalBaseLLM):
    """DeepEval judge model backed by OpenRouter via srmf/llm.py."""

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str = "https://openrouter.ai/api/v1",
    ) -> None:
        resolved_model = model or os.environ.get(
            "EVAL_JUDGE_MODEL", "openai/gpt-4.1"
        )
        resolved_key = api_key or os.environ.get("OPENROUTER_API_KEY", "")
        self._model_name = resolved_model
        self._llm_settings = LlmSettings(
            model=resolved_model,
            openrouter_api_key=resolved_key,
            openrouter_base_url=base_url,
        )
        self._llm = create_llm(self._llm_settings, temperature=0.0)

    def load_model(self):
        return self._llm

    def generate(
        self, prompt: str, schema: type[PydanticBaseModel] | None = None
    ) -> str | PydanticBaseModel:
        from langchain_core.messages import HumanMessage

        response = self._llm.invoke([HumanMessage(content=prompt)])
        text = response.content if isinstance(response.content, str) else str(response.content)
        if schema is not None:
            parsed = json.loads(text)
            return schema(**parsed)
        return text

    async def a_generate(
        self, prompt: str, schema: type[PydanticBaseModel] | None = None
    ) -> str | PydanticBaseModel:
        from langchain_core.messages import HumanMessage

        response = await self._llm.ainvoke([HumanMessage(content=prompt)])
        text = response.content if isinstance(response.content, str) else str(response.content)
        if schema is not None:
            parsed = json.loads(text)
            return schema(**parsed)
        return text

    def get_model_name(self) -> str:
        return self._model_name
```

### Golden Fixture JSON Schema
```python
# srmf/eval/models.py (zero deepeval imports)
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class CapturedToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: str
    node_name: str
    args: str = ""
    result_preview: str = ""


class CapturedTrajectory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_calls: list[CapturedToolCall] = []
    nodes_executed: list[str] = []


class SummarizeStageData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_url: str
    extraction_goal: str
    source_page_text: str  # full scraped content (retrieval_context for Faithfulness)
    actual_output: str  # JSON string of SummarizeData
    expected_summary: str = ""  # for ContextualRecall expected_output


class NarrativeStageData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scoring_input: dict[str, Any]  # scoring outcome + findings (context for Hallucination)
    actual_output: str  # generated markdown report
    supplier_name: str
    country_code: str


class ScoringStageData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings_input: list[dict[str, Any]]  # findings (retrieval_context for Faithfulness)
    actual_output: str  # JSON string of ScoringOutcome
    theme_scores: dict[str, float] = {}


class EvalFixture(BaseModel):
    """One golden assessment scenario containing all stage outputs."""
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    scenario_type: Literal["happy_path", "sanctions_short_circuit", "data_sparse", "high_risk_country"]
    supplier_name: str
    country_code: str
    sector: str
    description: str = ""
    stages: dict[str, Any]  # keys: "summarize", "narrative", "scoring", "trajectory"
    trajectory: CapturedTrajectory | None = None
```

### CaptureEventSink
```python
# srmf/eval/capture.py (zero deepeval imports)
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from srmf.events import AssessmentEvent

logger = logging.getLogger(__name__)


class CaptureEventSink:
    """Collects ToolCalled/ToolCompleted/LlmCompleted events for eval fixtures."""

    def __init__(self) -> None:
        self._tool_calls: list[dict] = []
        self._nodes: list[str] = []

    async def emit(self, event: AssessmentEvent) -> None:
        from srmf.events import ToolCalled, ToolCompleted, NodeCompleted

        if isinstance(event, ToolCalled):
            self._tool_calls.append({
                "tool_name": event.tool_name,
                "node_name": event.node_name,
                "args": event.args,
            })
        elif isinstance(event, ToolCompleted):
            # Pair with last matching tool call
            for tc in reversed(self._tool_calls):
                if tc["tool_name"] == event.tool_name and "result_preview" not in tc:
                    tc["result_preview"] = event.result_preview
                    break
        elif isinstance(event, NodeCompleted):
            if event.node_name not in self._nodes:
                self._nodes.append(event.node_name)

    def to_trajectory(self) -> dict:
        return {
            "tool_calls": self._tool_calls,
            "nodes_executed": self._nodes,
        }


class CompositeEventSink:
    """Fans out events to multiple EventSink implementations.

    Satisfies the EventSink protocol. If one sink fails, others still
    receive the event. Failures are logged, not propagated.
    """

    def __init__(self, sinks: list) -> None:
        self._sinks = sinks

    async def emit(self, event: AssessmentEvent) -> None:
        for sink in self._sinks:
            try:
                await sink.emit(event)
            except Exception:
                logger.warning(
                    "EventSink %s.emit() failed for %s",
                    type(sink).__name__,
                    event.event_type,
                    exc_info=True,
                )
```

### Eval Test Conftest Pattern
```python
# tests/eval/conftest.py
import json
import os
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"
REPORTS_DIR = Path(__file__).parent / "reports"


def pytest_addoption(parser):
    parser.addoption("--live", action="store_true", default=False,
                     help="Run live assessments instead of using saved fixtures")
    parser.addoption("--max-cases", type=int, default=None,
                     help="Maximum number of cases to evaluate per test")


@pytest.fixture(scope="session")
def eval_config():
    config_path = Path(__file__).parent / "eval_config.json"
    with open(config_path) as f:
        return json.load(f)


@pytest.fixture(scope="session")
def judge_model(eval_config):
    # Lazy import -- only available when [eval] extra installed
    from srmf.eval.judge import OpenRouterJudge
    return OpenRouterJudge(model=eval_config.get("judge_model"))


@pytest.fixture
def is_live(request):
    return request.config.getoption("--live")


@pytest.fixture
def max_cases(request):
    return request.config.getoption("--max-cases")


def load_eval_fixtures(max_cases: int | None = None) -> list[dict]:
    fixtures = []
    for path in sorted(FIXTURES_DIR.glob("*.json")):
        with open(path) as f:
            fixtures.append(json.load(f))
    if max_cases is not None:
        fixtures = fixtures[:max_cases]
    return fixtures


# Set env vars to disable deepeval telemetry/dotenv loading
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
os.environ.setdefault("DEEPEVAL_DISABLE_DOTENV", "1")
```

### Using evaluate() in Test Functions
```python
# tests/eval/test_eval_summarize.py
import pytest
from deepeval import evaluate
from deepeval.metrics import (
    FaithfulnessMetric,
    AnswerRelevancyMetric,
    SummarizationMetric,
    JsonCorrectnessMetric,
)
from deepeval.test_case import LLMTestCase

from tests.eval.conftest import load_eval_fixtures

FIXTURES = load_eval_fixtures()


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f["scenario_id"])
def test_summarize_faithfulness(fixture, judge_model, eval_config):
    stage = fixture["stages"]["summarize"]
    test_case = LLMTestCase(
        input=stage["extraction_goal"],
        actual_output=stage["actual_output"],
        retrieval_context=[stage["source_page_text"]],
    )
    threshold = eval_config["thresholds"]["summarize"]["faithfulness"]
    metric = FaithfulnessMetric(
        threshold=threshold,
        model=judge_model,
        async_mode=False,
    )
    results = evaluate(test_cases=[test_case], metrics=[metric])
    # Results available for reporting
    assert results.test_results[0].metrics_data[0].score >= threshold
```

## Discretion Recommendations

### DeepEval Version
**Recommendation:** Pin `deepeval>=3.9,<4.0`. Version 3.9.3 is current stable.
**Rationale:** 3.x is actively developed with frequent patch releases. Pinning to minor range prevents breaking changes from 4.0 while allowing patch updates.

### Default Judge Model
**Recommendation:** `openai/gpt-4.1` via OpenRouter.
**Rationale:** GPT-4.1 is the DeepEval default judge. Using the same model ensures metric behavior matches DeepEval's validation. Available via OpenRouter. Configurable via `EVAL_JUDGE_MODEL` env var per D-15.

### Default Threshold Values (eval_config.json)
```json
{
    "judge_model": "openai/gpt-4.1",
    "attention_threshold": 0.5,
    "thresholds": {
        "summarize": {
            "faithfulness": 0.7,
            "answer_relevancy": 0.5,
            "contextual_recall": 0.5,
            "summarization": 0.5,
            "json_correctness": 1.0
        },
        "narrative": {
            "faithfulness": 0.7,
            "hallucination": 0.5,
            "bias": 0.5
        },
        "scoring": {
            "faithfulness": 0.7,
            "json_correctness": 1.0
        },
        "agents": {
            "tool_correctness": 0.7
        }
    }
}
```
**Rationale:**
- `faithfulness` at 0.7: High bar for factual consistency -- risk reports must be grounded
- `json_correctness` at 1.0: Binary pass/fail, JSON either conforms or doesn't
- `hallucination` at 0.5: DeepEval default; inverted scale (lower = more hallucination)
- `bias` at 0.5: DeepEval default; inverted scale (lower = more bias)
- `attention_threshold` at 0.5: Show failure details for any metric below 0.5

### Attention Threshold
**Recommendation:** 0.5 (default). Metrics scoring below this value trigger detailed failure output in the report (input/output text + judge reasoning).

### CompositeEventSink Error Handling
**Recommendation:** Log-and-continue. If one sink fails, log the error with `exc_info=True` and continue emitting to remaining sinks. The primary sink (CliEventSink) must not be disrupted by capture sink failures.

### Test Parametrization
**Recommendation:** `pytest.mark.parametrize` with fixture-loading function at module scope.
**Rationale:** Clean, standard pytest pattern. Each fixture file generates one parametrized test case per metric. IDs come from `scenario_id` for readable test output. Simpler than custom fixture-based parametrization.

### Live Mode and Service Unavailability
**Recommendation:** Fail fast with clear error message. If Yente or BrightData is unavailable in live mode, the assessment will fail via existing `SrmfService` error handling (ExternalServiceError). The eval test should catch this, mark the case as SKIPPED (not FAILED), and log the reason. This prevents intermittent infrastructure issues from corrupting eval baselines.

### Report Markdown Layout
**Recommendation:**
```markdown
# SRMF Evaluation Report

**Date:** {timestamp}
**Judge Model:** {model_name}
**Mode:** {saved|live}
**Fixtures:** {count}

## Summary

| Stage | Metric | Mean | Min | Max | StdDev | Pass Rate |
|-------|--------|------|-----|-----|--------|-----------|
| ...   | ...    | ...  | ... | ... | ...    | ...       |

## Per-Case Results

### {scenario_id}: {description}
| Metric | Score | Threshold | Pass | Reason |
|--------|-------|-----------|------|--------|
| ...    | ...   | ...       | ...  | ...    |

## Failures (Below Attention Threshold)

### {scenario_id} - {metric_name} (score: {score})
**Input:** {truncated input}
**Output:** {truncated output}
**Judge Reasoning:** {reason from metric}

## Historical Comparison

| Metric | Previous | Current | Delta |
|--------|----------|---------|-------|
| ...    | ...      | ...     | ...   |
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Manual prompt-based eval | DeepEval framework with validated metrics | DeepEval 2.0+ (2024) | Standardized scoring, reproducibility, metric composition |
| Custom similarity scores | Research-backed metrics (G-Eval, RAGAS) | 2024-2025 | Higher correlation with human judgment |
| Text-only evaluation | Multimodal + agentic metrics | DeepEval 3.0+ (2025) | ToolCorrectness, TaskCompletion for agent evaluation |

**Deprecated/outdated:**
- DeepEval 2.x: Used `DeepEvalBaseLLM` with different method signatures. 3.x keeps backward compatibility but schema-based `generate()` is the recommended pattern.
- `deepeval set-local-model` CLI: Replaced by `DeepEvalBaseLLM` subclassing for custom models.

## Open Questions

1. **`evaluate()` Return Type**
   - What we know: `evaluate()` returns results with `.test_results[0].metrics_data[0].score` accessible
   - What's unclear: Full return type schema for programmatic access to all scores, reasons, and metadata
   - Recommendation: Spike with a minimal evaluation to inspect the return object structure before implementing the report generator. The `EvaluationResult` type should be inspectable at runtime.

2. **nest_asyncio Interaction with pytest-asyncio**
   - What we know: DeepEval depends on `nest_asyncio`. The project uses `pytest-asyncio` with `asyncio_mode = auto`.
   - What's unclear: Whether `nest_asyncio` patching at import time causes issues with pytest-asyncio's event loop management.
   - Recommendation: Set `async_mode=False` on all metrics (D-29 says sync tests anyway). If issues arise, isolate deepeval imports in test functions rather than module scope.

3. **Exact cost per evaluation run**
   - What we know: Each LLM-based metric makes 1-3 judge calls. With 5 metrics x 15 fixtures = 75 judge calls per full run (some metrics are zero-cost like JsonCorrectness).
   - What's unclear: Exact token counts per judge call depend on input/output sizes.
   - Recommendation: Document in eval README that a full saved-mode run costs approximately 50-60 judge LLM calls. Live mode adds 15 assessment runs on top.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.0.2 + deepeval 3.9.3 |
| Config file | `pytest.ini` (existing), `tests/eval/eval_config.json` (new) |
| Quick run command | `.venv/bin/python -m pytest tests/eval/test_eval_summarize.py -x -q` |
| Full suite command | `.venv/bin/python -m pytest tests/eval/ -q` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| D-03 | Summarize metrics evaluate correctly | eval | `.venv/bin/python -m pytest tests/eval/test_eval_summarize.py -x` | Wave 0 |
| D-04 | Narrative metrics evaluate correctly | eval | `.venv/bin/python -m pytest tests/eval/test_eval_narrative.py -x` | Wave 0 |
| D-05 | Scoring metrics evaluate correctly | eval | `.venv/bin/python -m pytest tests/eval/test_eval_scoring.py -x` | Wave 0 |
| D-06 | Agent trajectory evaluates correctly | eval | `.venv/bin/python -m pytest tests/eval/test_eval_agents.py -x` | Wave 0 |
| D-14 | Custom judge model works via OpenRouter | unit | `.venv/bin/python -m pytest tests/eval/test_eval_summarize.py::test_judge_model_smoke -x` | Wave 0 |
| D-21 | --capture-eval produces valid fixture | unit | `.venv/bin/python -m pytest tests/test_cli.py -x -k capture_eval` | Wave 0 |
| D-22 | CaptureEventSink collects trajectory | unit | `.venv/bin/python -m pytest tests/test_events.py -x -k capture` | Wave 0 |
| D-23 | CompositeEventSink fans out events | unit | `.venv/bin/python -m pytest tests/test_events.py -x -k composite` | Wave 0 |
| D-26 | capture.py/models.py import without deepeval | unit | `.venv/bin/python -c "from srmf.eval.capture import CompositeEventSink"` | Wave 0 |
| D-28 | Eval tests excluded from default run | config | `.venv/bin/python -m pytest tests/ -q --collect-only 2>&1 \| grep eval` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -q` (existing suite, must stay green)
- **Per wave merge:** Full existing test suite + manual eval test verification
- **Phase gate:** Full suite green + eval tests pass with saved fixtures

### Wave 0 Gaps
- [ ] `tests/eval/conftest.py` -- eval-specific conftest with fixture loading
- [ ] `tests/eval/eval_config.json` -- threshold configuration
- [ ] `tests/eval/fixtures/` -- at least 1 minimal golden fixture for smoke testing
- [ ] `srmf/eval/__init__.py` -- package marker
- [ ] `srmf/eval/models.py` -- fixture data models
- [ ] `srmf/eval/capture.py` -- CaptureEventSink + CompositeEventSink
- [ ] `pytest.ini` update -- add `--ignore=tests/eval`
- [ ] Framework install: `pip install "deepeval>=3.9,<4.0"` via `[eval]` extra

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.12 | All | Yes | 3.12.3 | -- |
| pytest | Eval tests | Yes | 9.0.2 | -- |
| pydantic | Fixture models, JsonCorrectness | Yes | 2.12.5 | -- |
| deepeval | All eval functionality | No (not installed) | -- | Install via `[eval]` extra |
| OpenRouter API | Judge model calls | Yes (OPENROUTER_API_KEY) | -- | -- |

**Missing dependencies with no fallback:**
- `deepeval` must be installed to run eval tests. This is expected -- install via `pip install -e ".[eval]"`

**Missing dependencies with fallback:**
- None

## Project Constraints (from CLAUDE.md)

- **Spike before implement:** When a task involves an unfamiliar library API, run a small throwaway test script first to verify. The custom DeepEval model class MUST be spiked before implementation.
- **Pydantic models with `ConfigDict(extra="forbid")`:** All golden fixture models and eval data models must follow this pattern.
- **SOLID principles:** CompositeEventSink implements EventSink protocol. CaptureEventSink implements EventSink protocol. Clean single-responsibility separation.
- **No `Co-Authored-By` in commits:** Git hook strips these.
- **Optional extras pattern:** `[eval]` extra follows the existing `[test]` extra pattern in pyproject.toml.
- **Test exclusion pattern:** `pytest.ini` `addopts` with `--ignore=tests/eval` follows the existing `--ignore=tests/test_pipeline_live.py` pattern.
- **Import verification:** New modules must be verified with `.venv/bin/python -c "from srmf.eval.<module> import <thing>"`.
- **External AI review:** Code will be reviewed by Codex/Gemini after phase completion.

## Sources

### Primary (HIGH confidence)
- [DeepEval Custom LLM Guide](https://deepeval.com/guides/guides-using-custom-llms) - DeepEvalBaseLLM API, method signatures, schema-based generation
- [DeepEval Metrics Introduction](https://deepeval.com/docs/metrics-introduction) - Full metric catalog, LLMTestCase usage, scoring patterns
- [DeepEval Getting Started](https://deepeval.com/docs/getting-started) - Installation, assert_test, basic test structure
- [DeepEval FaithfulnessMetric](https://deepeval.com/docs/metrics-faithfulness) - retrieval_context usage, scoring algorithm
- [DeepEval HallucinationMetric](https://deepeval.com/docs/metrics-hallucination) - context (not retrieval_context) usage, scoring
- [DeepEval BiasMetric](https://deepeval.com/docs/metrics-bias) - Referenceless metric, opinion classification
- [DeepEval SummarizationMetric](https://deepeval.com/docs/metrics-summarization) - input=source text, alignment+coverage scoring
- [DeepEval ContextualRecallMetric](https://deepeval.com/docs/metrics-contextual-recall) - Requires expected_output+retrieval_context
- [DeepEval JsonCorrectnessMetric](https://deepeval.com/docs/metrics-json-correctness) - Zero LLM cost, Pydantic schema validation
- [DeepEval ToolCorrectnessMetric](https://deepeval.com/docs/metrics-tool-correctness) - ToolCall class, ordering options
- [DeepEval GEval](https://deepeval.com/docs/metrics-llm-evals) - Custom criteria evaluation framework
- [DeepEval LLMTestCase](https://deepeval.com/docs/evaluation-test-cases) - All 9 parameters, ToolCall specification
- [DeepEval Environment Variables](https://deepeval.com/docs/environment-variables) - Telemetry, local storage, dotenv control
- [PyPI deepeval 3.9.3](https://pypi.org/project/deepeval/) - Current version, dependency list

### Secondary (MEDIUM confidence)
- [DeepEval Evaluation Introduction](https://deepeval.com/docs/evaluation-introduction) - evaluate() function, pytest vs CLI discussion
- [DeepEval GitHub](https://github.com/confident-ai/deepeval) - Example test files, project structure
- [DeepWiki DeepEval Environment](https://deepwiki.com/confident-ai/deepeval/8.3-environment-variables) - Additional env var documentation
- [GitHub Issue #757](https://github.com/confident-ai/deepeval/issues/757) - Telemetry disable discussion

### Tertiary (LOW confidence)
- None -- all findings verified against official documentation

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - deepeval 3.9.3 verified on PyPI, dependency compatibility confirmed via dry-run install, all APIs verified against official docs
- Architecture: HIGH - patterns derived from official DeepEval docs + SRMF existing patterns (EventSink protocol, conftest conventions, pyproject.toml extras)
- Pitfalls: HIGH - all pitfalls sourced from official metric documentation (context vs retrieval_context, SummarizationMetric input semantics, async_mode defaults)
- ToolCorrectness for agents: HIGH - D-02 research gate resolved: unordered set comparison is well-suited

**Research date:** 2026-03-26
**Valid until:** 2026-04-26 (DeepEval releases frequently but 3.x API is stable)
