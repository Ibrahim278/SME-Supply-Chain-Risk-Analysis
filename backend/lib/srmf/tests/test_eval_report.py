"""Tests for srmf.eval.report -- EvalReportGenerator."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from srmf.eval.report import EvalReportGenerator, _escape_markdown


@pytest.fixture
def reports_dir(tmp_path: Path) -> Path:
    """Temporary reports directory."""
    d = tmp_path / "reports"
    d.mkdir()
    return d


@pytest.fixture
def generator(reports_dir: Path) -> EvalReportGenerator:
    """Generator with two sample results (one passing, one failing)."""
    rg = EvalReportGenerator(
        reports_dir=reports_dir,
        judge_model_name="test/model-v1",
        mode="saved",
        attention_threshold=0.5,
    )
    rg.add_result(
        scenario_id="sanctions_hit",
        stage="summarize",
        metric_name="Faithfulness",
        score=0.85,
        threshold=0.7,
        passed=True,
        reason="Good faithfulness score",
        input_preview="Supplier is Acme Corp in US",
        output_preview="Assessment shows low risk",
    )
    rg.add_result(
        scenario_id="sanctions_hit",
        stage="summarize",
        metric_name="Bias",
        score=0.3,
        threshold=0.5,
        passed=False,
        reason="Some bias detected in output",
        input_preview="Input with pipe|char",
        output_preview="Output with `backtick`",
    )
    return rg


class TestAddResult:
    """Test 1: add_result() stores results in _results list."""

    def test_add_result_stores_entry(self, reports_dir: Path, show_output: bool) -> None:
        rg = EvalReportGenerator(reports_dir)
        assert len(rg._results) == 0

        rg.add_result(
            scenario_id="s1",
            stage="scoring",
            metric_name="Accuracy",
            score=0.9,
            threshold=0.7,
            passed=True,
        )
        assert len(rg._results) == 1
        assert rg._results[0]["scenario_id"] == "s1"
        assert rg._results[0]["stage"] == "scoring"
        assert rg._results[0]["metric_name"] == "Accuracy"
        assert rg._results[0]["score"] == 0.9
        assert rg._results[0]["passed"] is True

        if show_output:
            print(f"Stored result: {rg._results[0]}")

    def test_add_result_truncates_previews(self, reports_dir: Path, show_output: bool) -> None:
        rg = EvalReportGenerator(reports_dir)
        long_text = "x" * 1000
        rg.add_result(
            scenario_id="s1",
            stage="scoring",
            metric_name="Accuracy",
            score=0.9,
            threshold=0.7,
            passed=True,
            input_preview=long_text,
            output_preview=long_text,
        )
        assert len(rg._results[0]["input_preview"]) == 500
        assert len(rg._results[0]["output_preview"]) == 500

        if show_output:
            print(f"Input preview length: {len(rg._results[0]['input_preview'])}")


class TestGenerateMarkdown:
    """Test 2: generate() produces markdown with Summary table, Per-Case Results, Failures."""

    def test_generate_contains_header(self, generator: EvalReportGenerator, show_output: bool) -> None:
        report = generator.generate()
        assert "# SRMF Evaluation Report" in report
        assert "test/model-v1" in report
        assert "**Mode:** saved" in report
        assert "**Scenarios:** 1" in report
        assert "**Total Metrics Evaluated:** 2" in report

        if show_output:
            print(report[:500])

    def test_generate_contains_summary_table(self, generator: EvalReportGenerator, show_output: bool) -> None:
        report = generator.generate()
        assert "## Summary" in report
        assert "| Stage | Metric | Mean | Min | Max | StdDev | Pass Rate |" in report
        assert "summarize" in report
        assert "Faithfulness" in report
        assert "0.850" in report

        if show_output:
            # Extract summary section
            lines = report.split("\n")
            in_summary = False
            for line in lines:
                if line.startswith("## Summary"):
                    in_summary = True
                elif line.startswith("## ") and in_summary:
                    break
                if in_summary:
                    print(line)

    def test_generate_contains_per_case_results(self, generator: EvalReportGenerator, show_output: bool) -> None:
        report = generator.generate()
        assert "## Per-Case Results" in report
        assert "### sanctions_hit" in report
        assert "| Stage | Metric | Score | Threshold | Pass |" in report
        assert "**NO**" in report  # Failed metric

        if show_output:
            lines = report.split("\n")
            in_section = False
            for line in lines:
                if line.startswith("## Per-Case"):
                    in_section = True
                elif line.startswith("## ") and in_section:
                    break
                if in_section:
                    print(line)

    def test_generate_pass_rate_percentage(self, generator: EvalReportGenerator, show_output: bool) -> None:
        report = generator.generate()
        # 1 of 2 passed = 50%
        assert "**Pass Rate:** 1/2 (50%)" in report

        if show_output:
            for line in report.split("\n"):
                if "Pass Rate" in line:
                    print(line)


class TestWriteReport:
    """Test 3 & 4: write_report() creates files and rotates previous."""

    def test_write_report_creates_files(self, generator: EvalReportGenerator, reports_dir: Path, show_output: bool) -> None:
        path = generator.write_report()

        assert path.exists()
        assert path.name == "eval_report.md"
        assert (reports_dir / "eval_data.json").exists()

        # Verify sidecar content
        data = json.loads((reports_dir / "eval_data.json").read_text())
        assert "summary" in data
        assert "results" in data
        assert "timestamp" in data
        assert "summarize/Faithfulness" in data["summary"]

        if show_output:
            print(f"Report: {path}")
            print(f"Sidecar keys: {list(data.keys())}")
            print(f"Summary keys: {list(data['summary'].keys())}")

    def test_write_report_rotates_previous(self, generator: EvalReportGenerator, reports_dir: Path, show_output: bool) -> None:
        # First write
        generator.write_report()
        first_data = json.loads((reports_dir / "eval_data.json").read_text())

        # Second write (different generator to get different content)
        rg2 = EvalReportGenerator(
            reports_dir=reports_dir,
            judge_model_name="test/model-v2",
            mode="saved",
        )
        rg2.add_result(
            scenario_id="clean_supplier",
            stage="scoring",
            metric_name="Accuracy",
            score=0.95,
            threshold=0.7,
            passed=True,
        )
        rg2.write_report()

        # Previous files should exist
        assert (reports_dir / "eval_report.prev.md").exists()
        assert (reports_dir / "eval_data.prev.json").exists()

        # Previous data should match first write
        prev_data = json.loads((reports_dir / "eval_data.prev.json").read_text())
        assert prev_data["judge_model"] == "test/model-v1"
        assert first_data["judge_model"] == "test/model-v1"

        # Current should be the new write
        curr_data = json.loads((reports_dir / "eval_data.json").read_text())
        assert curr_data["judge_model"] == "test/model-v2"

        if show_output:
            print(f"Prev model: {prev_data['judge_model']}")
            print(f"Curr model: {curr_data['judge_model']}")


class TestHistoricalComparison:
    """Test 5: Historical comparison reads from eval_data.prev.json."""

    def test_historical_comparison_from_json(self, reports_dir: Path, show_output: bool) -> None:
        # Create a previous sidecar file
        prev_data = {
            "timestamp": "2026-03-25T10:00:00",
            "judge_model": "test/old-model",
            "mode": "saved",
            "summary": {
                "summarize/Faithfulness": 0.75,
                "summarize/Bias": 0.4,
            },
            "results": [],
        }
        (reports_dir / "eval_data.prev.json").write_text(json.dumps(prev_data))

        # Generate current report
        rg = EvalReportGenerator(
            reports_dir=reports_dir,
            judge_model_name="test/model",
            mode="saved",
        )
        rg.add_result("s1", "summarize", "Faithfulness", 0.85, 0.7, True)
        rg.add_result("s1", "summarize", "Bias", 0.5, 0.5, True)

        report = rg.generate()
        assert "## Historical Comparison" in report
        assert "Previous" in report
        assert "Current" in report
        assert "Delta" in report

        # Faithfulness: 0.85 - 0.75 = +0.100
        assert "+0.100" in report
        # Bias: 0.5 - 0.4 = +0.100
        assert "summarize/Bias" in report

        if show_output:
            lines = report.split("\n")
            in_hist = False
            for line in lines:
                if "Historical" in line:
                    in_hist = True
                if in_hist:
                    print(line)

    def test_no_historical_without_prev_file(self, reports_dir: Path, show_output: bool) -> None:
        rg = EvalReportGenerator(reports_dir=reports_dir)
        rg.add_result("s1", "summarize", "Faithfulness", 0.85, 0.7, True)
        report = rg.generate()
        assert "## Historical Comparison" not in report

        if show_output:
            print("No historical section (expected)")


class TestFailuresSection:
    """Test 6: Report includes failures for metrics below attention threshold."""

    def test_failures_section_below_threshold(self, generator: EvalReportGenerator, show_output: bool) -> None:
        report = generator.generate()
        # Bias score is 0.3, attention_threshold is 0.5 -> should appear in failures
        assert "## Failures (Below Attention Threshold)" in report
        assert "sanctions_hit -- summarize/Bias" in report
        assert "score: 0.300" in report

        if show_output:
            lines = report.split("\n")
            in_fail = False
            for line in lines:
                if "Failures" in line:
                    in_fail = True
                if in_fail:
                    print(line)

    def test_no_failures_when_all_above_threshold(self, reports_dir: Path, show_output: bool) -> None:
        rg = EvalReportGenerator(reports_dir=reports_dir, attention_threshold=0.1)
        rg.add_result("s1", "summarize", "Faithfulness", 0.85, 0.7, True)
        report = rg.generate()
        assert "## Failures" not in report

        if show_output:
            print("No failures section (all above threshold)")


class TestMarkdownEscaping:
    """Test 7: Markdown-sensitive content in previews/reasons is escaped."""

    def test_escape_pipes_and_backticks(self, show_output: bool) -> None:
        assert _escape_markdown("has|pipe") == "has\\|pipe"
        assert _escape_markdown("has`backtick`") == "has\\`backtick\\`"
        assert _escape_markdown("has\nnewline") == "has newline"

        if show_output:
            print(f"Pipe: {_escape_markdown('a|b')}")
            print(f"Backtick: {_escape_markdown('a`b`c')}")
            print(f"Newline: {_escape_markdown('a\\nb')}")

    def test_escaped_content_in_failures(self, generator: EvalReportGenerator, show_output: bool) -> None:
        report = generator.generate()
        # The Bias result has pipe in input_preview and backtick in output_preview
        assert "pipe\\|char" in report
        assert "\\`backtick\\`" in report

        if show_output:
            for line in report.split("\n"):
                if "\\|" in line or "\\`" in line:
                    print(line)
