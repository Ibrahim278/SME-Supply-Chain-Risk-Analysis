"""Eval test configuration -- fixture loading, judge model, live mode, report wiring.

CLI flags:
    --live        Run live assessments instead of saved fixtures
    --max-cases N Limit fixtures evaluated per run

Run:  .venv/bin/python -m pytest tests/eval/ -x
Live: .venv/bin/python -m pytest tests/eval/ -x --live
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"
REPORTS_DIR = Path(__file__).parent / "reports"

# Disable deepeval telemetry and .env auto-loading (Pitfall 1, 2)
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
os.environ.setdefault("DEEPEVAL_DISABLE_DOTENV", "1")


# ---------------------------------------------------------------------------
# CLI option registration
# ---------------------------------------------------------------------------


def pytest_addoption(parser):
    parser.addoption(
        "--live",
        action="store_true",
        default=False,
        help="Run live assessments instead of saved fixtures",
    )
    parser.addoption(
        "--max-cases",
        type=int,
        default=None,
        help="Maximum number of cases to evaluate per run",
    )


# ---------------------------------------------------------------------------
# Fixture loading
# ---------------------------------------------------------------------------


def load_eval_fixtures(max_cases: int | None = None) -> list[dict]:
    """Load all golden fixture files from the fixtures directory."""
    fixtures = []
    for path in sorted(FIXTURES_DIR.glob("*.json")):
        with open(path) as f:
            fixtures.append(json.load(f))
    if max_cases is not None:
        fixtures = fixtures[:max_cases]
    return fixtures


def pytest_generate_tests(metafunc):
    """Parametrize fixture-based tests respecting --max-cases.

    Any test function requesting a ``fixture`` parameter gets parametrized
    over golden fixture files loaded at collection time (not import time).
    """
    if "fixture" in metafunc.fixturenames:
        max_cases = metafunc.config.getoption("--max-cases", default=None)
        fixtures = load_eval_fixtures(max_cases)
        metafunc.parametrize(
            "fixture",
            fixtures,
            ids=[f["scenario_id"] for f in fixtures],
        )


# ---------------------------------------------------------------------------
# Session-scoped fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def eval_config():
    """Load eval configuration from eval_config.json."""
    config_path = Path(__file__).parent / "eval_config.json"
    with open(config_path) as f:
        return json.load(f)


@pytest.fixture(scope="session")
def judge_model(eval_config):
    """Create the OpenRouterJudge for metric evaluation.

    Requires deepeval installed and OPENROUTER_API_KEY set.
    """
    pytest.importorskip("deepeval")
    from srmf.eval.judge import OpenRouterJudge

    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        pytest.skip("OPENROUTER_API_KEY not set")
    return OpenRouterJudge(model=eval_config.get("judge_model"))


@pytest.fixture(scope="session")
def report_generator(eval_config):
    """Create session-scoped report generator for eval result collection.

    EvalReportGenerator is imported inside the function body because
    plan 17-08 (parallel) may not have created srmf/eval/report.py yet.
    If unavailable, returns a no-op stub so tests still run.
    """
    try:
        from srmf.eval.report import EvalReportGenerator
    except ImportError:
        # report.py not yet created by plan 17-08 -- return no-op stub
        class _NoOpReportGenerator:
            _results: list = []

            def add_result(self, **kwargs):
                pass

            def write_report(self):
                return None

        return _NoOpReportGenerator()

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    return EvalReportGenerator(
        reports_dir=REPORTS_DIR,
        judge_model_name=eval_config.get("judge_model", "unknown"),
        mode="saved",
        attention_threshold=eval_config.get("attention_threshold", 0.5),
    )


@pytest.fixture(scope="session", autouse=True)
def _register_report_generator(request, report_generator):
    """Attach report_generator to session for access in sessionfinish hook."""
    request.session._eval_report_generator = report_generator


# ---------------------------------------------------------------------------
# Function-scoped fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def is_live(request):
    """Whether --live flag was passed."""
    return request.config.getoption("--live")


@pytest.fixture
def max_cases(request):
    """Maximum number of cases to evaluate, or None for all."""
    return request.config.getoption("--max-cases")


# ---------------------------------------------------------------------------
# Session hooks
# ---------------------------------------------------------------------------


def pytest_sessionfinish(session, exitstatus):
    """Write eval report at end of session if results were collected."""
    report_gen = getattr(session, "_eval_report_generator", None)
    if report_gen and getattr(report_gen, "_results", None):
        path = report_gen.write_report()
        if path:
            print(f"\nEval report written to: {path}")


# ---------------------------------------------------------------------------
# Live mode helper
# ---------------------------------------------------------------------------


def run_live_assessment(fixture: dict) -> dict:
    """Run a live assessment using fixture scenario inputs, return fresh stage data.

    Per D-10: Live mode evaluates fresh outputs independently (absolute quality).
    Per D-29: Uses asyncio.run() for the async assessment, then returns sync result.

    Returns a dict keyed by stage name ("narrative", "scoring") with stage data
    shaped for the test case builders in srmf.eval.metrics.
    """
    import asyncio
    import json as json_mod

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

    request = AssessmentRequest(
        supplier_name=fixture["supplier_name"],
        country_code=fixture["country_code"],
        run_id=run_id,
        sector=fixture.get("sector", ""),
        options=AssessmentOptions(include_findings=True),
    )

    result = asyncio.run(svc.run_assessment(request))

    # Build stage data from live result (absolute quality, no golden comparison)
    live_stages: dict[str, dict] = {}

    # Narrative stage from live result
    if result.report_markdown:
        scoring_input: dict = {}
        if result.scoring_outcome:
            scoring_input = result.scoring_outcome.model_dump()
        live_stages["narrative"] = {
            "scoring_input": scoring_input,
            "actual_output": result.report_markdown,
            "supplier_name": fixture["supplier_name"],
            "country_code": fixture["country_code"],
        }

    # Scoring stage from live result
    if result.scoring_outcome:
        live_stages["scoring"] = {
            "findings_input": result.findings,
            "rationale_text": result.scoring_outcome.confidence_reasoning or "",
            "actual_output_json": json_mod.dumps(
                result.scoring_outcome.model_dump()
            ),
            "theme_scores": result.scoring_outcome.theme_scores,
        }

    return live_stages


# ---------------------------------------------------------------------------
# Report population helper
# ---------------------------------------------------------------------------


def populate_report(
    report_generator,
    scenario_id: str,
    stage: str,
    eval_results,
    thresholds: dict[str, float],
    test_case=None,
) -> None:
    """Feed evaluate() results into the report generator.

    Iterates over metric results from the first test result and calls
    report_generator.add_result() for each metric.
    """
    if not eval_results.test_results:
        return
    for metric_data in eval_results.test_results[0].metrics_data:
        metric_key = metric_data.name.lower().replace(" ", "_")
        report_generator.add_result(
            scenario_id=scenario_id,
            stage=stage,
            metric_name=metric_data.name,
            score=metric_data.score,
            threshold=thresholds.get(metric_key, 0.5),
            passed=metric_data.success,
            reason=metric_data.reason or "",
            input_preview=test_case.input[:500] if test_case else "",
            output_preview=(
                test_case.actual_output[:500] if test_case else ""
            ),
        )
