"""Unit tests for srmf.cli -- CLI argument parsing, country validation, file naming, preflight, pipeline flow."""
from __future__ import annotations

import asyncio
import json
import tempfile
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import click
import pytest
from click.testing import CliRunner

from srmf.cli import (
    CliEventSink,
    _format_tool_result,
    _preflight_checks,
    assess,
    cli,
    report_paths,
    slugify,
    validate_country,
)
from srmf.events import RunWarning, ToolCompleted
from srmf.settings import (
    BrightDataSettings,
    LlmSettings,
    PathSettings,
    ServiceUrls,
    SrmfSettings,
)


# ---------------------------------------------------------------------------
# test_cli_help
# ---------------------------------------------------------------------------


def test_cli_help(show_output):
    """``srmf --help`` shows assess subcommand, ``srmf assess --help`` shows all options."""
    runner = CliRunner()
    # Group-level help lists the assess subcommand
    group_result = runner.invoke(cli, ["--help"])
    if show_output:
        print(f"Group help exit code: {group_result.exit_code}")
        print(group_result.output)
    assert group_result.exit_code == 0
    assert "assess" in group_result.output

    # Subcommand help shows all options
    result = runner.invoke(cli, ["assess", "--help"])
    if show_output:
        print(f"Assess help exit code: {result.exit_code}")
        print(result.output)
    assert result.exit_code == 0
    assert "--supplier-name" in result.output
    assert "--country" in result.output
    assert "--sector" in result.output
    assert "--output" in result.output
    assert "--verbose" in result.output
    assert "--debug" in result.output


# ---------------------------------------------------------------------------
# Country validation
# ---------------------------------------------------------------------------


def test_country_validation_valid(show_output):
    """Valid ISO-2 codes are uppercased and returned."""
    result_us = validate_country(None, None, "us")
    result_gb = validate_country(None, None, "gb")
    if show_output:
        print(f"us -> {result_us}")
        print(f"gb -> {result_gb}")
    assert result_us == "US"
    assert result_gb == "GB"


def test_country_validation_invalid(show_output):
    """Invalid codes raise click.BadParameter."""
    with pytest.raises(click.BadParameter) as exc_info:
        validate_country(None, None, "ZZ")
    if show_output:
        print(f"ZZ error: {exc_info.value}")
    assert "Invalid country code" in str(exc_info.value)


def test_country_validation_suggestions(show_output):
    """Fuzzy-matchable values raise BadParameter with suggestions."""
    with pytest.raises(click.BadParameter) as exc_info:
        validate_country(None, None, "Franc")
    msg = str(exc_info.value)
    if show_output:
        print(f"Franc error: {msg}")
    assert "Did you mean" in msg


# ---------------------------------------------------------------------------
# slugify
# ---------------------------------------------------------------------------


def test_slugify(show_output):
    """Supplier names are slugified to filesystem-safe names."""
    cases = [
        ("Acme Corp.", "acme-corp"),
        ("  Hello World!! ", "hello-world"),
        ("abc", "abc"),
        ("A & B  Co.", "a-b-co"),
    ]
    for name, expected in cases:
        result = slugify(name)
        if show_output:
            print(f"slugify({name!r}) = {result!r}")
        assert result == expected, f"slugify({name!r}) = {result!r}, expected {expected!r}"


# ---------------------------------------------------------------------------
# report_paths
# ---------------------------------------------------------------------------


def test_report_paths_default(tmp_path, show_output):
    """Default paths use slug + date."""
    md, js = report_paths("Acme Corp", tmp_path)
    today = date.today().isoformat()
    if show_output:
        print(f"MD: {md}")
        print(f"JSON: {js}")
    assert md == tmp_path / f"acme-corp_{today}.md"
    assert js == tmp_path / f"acme-corp_{today}.json"


def test_report_paths_collision(tmp_path, show_output):
    """When first pair exists, returns _2 suffix."""
    today = date.today().isoformat()
    # Create the first pair
    (tmp_path / f"acme-corp_{today}.md").touch()
    (tmp_path / f"acme-corp_{today}.json").touch()

    md, js = report_paths("Acme Corp", tmp_path)
    if show_output:
        print(f"Collision MD: {md}")
        print(f"Collision JSON: {js}")
    assert md == tmp_path / f"acme-corp_{today}_2.md"
    assert js == tmp_path / f"acme-corp_{today}_2.json"


def test_report_paths_output_override(tmp_path, show_output):
    """--output overrides md path; json is sibling."""
    md, js = report_paths("Acme", tmp_path, output_override="/tmp/custom.md")
    if show_output:
        print(f"Override MD: {md}")
        print(f"Override JSON: {js}")
    assert md == Path("/tmp/custom.md")
    assert js == Path("/tmp/custom.json")


# ---------------------------------------------------------------------------
# Preflight checks
# ---------------------------------------------------------------------------


def _make_test_settings(
    *,
    api_key: str = "test-key",
    opensanctions_url: str = "http://localhost:9999",
    brightdata_url: str = "",
    data_dir: Path | None = None,
) -> SrmfSettings:
    """Build a SrmfSettings for testing without env reads."""
    return SrmfSettings(
        llm=LlmSettings(openrouter_api_key=api_key),
        services=ServiceUrls(opensanctions_base_url=opensanctions_url),
        brightdata=BrightDataSettings(mcp_url=brightdata_url),
        paths=PathSettings(data_dir=data_dir) if data_dir else PathSettings(),
    )


@pytest.mark.asyncio
async def test_preflight_missing_api_key(show_output):
    """Preflight returns error when OPENROUTER_API_KEY is empty."""
    settings = _make_test_settings(api_key="")

    with patch("srmf.cli.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value = mock_client

        errors = await _preflight_checks(settings)

    if show_output:
        print(f"Errors: {errors}")
    assert any("OPENROUTER_API_KEY" in e for e in errors)


@pytest.mark.asyncio
async def test_preflight_opensanctions_unreachable(show_output):
    """Preflight returns error when OpenSanctions ping fails."""
    import httpx as _httpx

    settings = _make_test_settings()

    with patch("srmf.cli.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(
            side_effect=_httpx.ConnectError("Connection refused")
        )
        mock_client_cls.return_value = mock_client

        errors = await _preflight_checks(settings)

    if show_output:
        print(f"Errors: {errors}")
    assert any("OpenSanctions" in e for e in errors)


# ---------------------------------------------------------------------------
# CLI imports SrmfService (not build_graph/ToolDeps/etc.)
# ---------------------------------------------------------------------------


def test_cli_imports_service_not_internals(show_output):
    """CLI imports SrmfService and AssessmentRequest, not graph/ToolDeps internals."""
    import srmf.cli as cli_mod

    # Should have SrmfService and AssessmentRequest
    assert hasattr(cli_mod, "SrmfService")
    assert hasattr(cli_mod, "AssessmentRequest")

    # Should NOT have internal orchestration imports
    module_attrs = dir(cli_mod)
    if show_output:
        print(f"CLI module has SrmfService: {hasattr(cli_mod, 'SrmfService')}")
        print(f"CLI module has AssessmentRequest: {hasattr(cli_mod, 'AssessmentRequest')}")
        print(f"CLI module has build_graph: {'build_graph' in module_attrs}")
        print(f"CLI module has ToolDeps: {'ToolDeps' in module_attrs}")
        print(f"CLI module has build_toolsets: {'build_toolsets' in module_attrs}")

    assert "build_graph" not in module_attrs
    assert "ToolDeps" not in module_attrs
    assert "build_toolsets" not in module_attrs
    assert "initial_state" not in module_attrs
    assert "set_brightdata_client" not in module_attrs


# ---------------------------------------------------------------------------
# Full pipeline invocation (mocked via SrmfService)
# ---------------------------------------------------------------------------


def test_assess_command_invokes_pipeline(tmp_path, show_output):
    """Mocked pipeline: assess command calls SrmfService.run_assessment and writes reports."""
    from srmf.models import ScoringOutcome
    from srmf.service import AssessmentResult

    mock_outcome = ScoringOutcome(
        theme_scores={"T1": 5.0, "T2": 10.0},
        composite_score=42.0,
        traffic_light="GREEN",
        confidence_grade="A",
        red_flags=[],
        research_gaps=[],
    )

    mock_result = AssessmentResult(
        run_id="test-run-id",
        report_markdown="# Test Report\n\nScore: 42.0",
        report_json={"composite_score": 42.0},
        scoring_outcome=mock_outcome,
    )

    test_settings = _make_test_settings(data_dir=tmp_path)

    async def fake_preflight(settings):
        return []

    # Mock SrmfService and its run_assessment
    mock_svc = MagicMock()
    mock_svc.run_assessment = AsyncMock(return_value=mock_result)
    mock_svc.tracker = None

    runner = CliRunner()
    with (
        patch("srmf.cli.SrmfSettings.from_env", return_value=test_settings),
        patch("srmf.cli._preflight_checks", side_effect=fake_preflight),
        patch("srmf.cli.build_default_services", return_value=MagicMock()),
        patch("srmf.cli.FileAssessmentStore", return_value=MagicMock()),
        patch("srmf.cli.generate_run_id", return_value="test-run-id"),
        patch("srmf.cli.SrmfService.from_services", return_value=mock_svc),
    ):
        result = runner.invoke(
            assess,
            ["-n", "Test Corp", "-c", "US", "-s", "Technology"],
            catch_exceptions=False,
        )

    if show_output:
        print(f"Exit code: {result.exit_code}")
        print(result.output)

    assert result.exit_code == 0
    assert "Assessment Complete" in result.output

    # Verify SrmfService.run_assessment was called
    mock_svc.run_assessment.assert_called_once()
    call_args = mock_svc.run_assessment.call_args
    req = call_args[0][0] if call_args[0] else call_args[1].get("request")
    if show_output:
        print(f"AssessmentRequest: supplier={req.supplier_name}, country={req.country_code}, sector={req.sector}")
    assert req.supplier_name == "Test Corp"
    assert req.country_code == "US"
    assert req.sector == "Technology"

    # Verify markdown report was written (inside run_id subdirectory).
    # JSON report (report.json) is written by the store, not the CLI.
    assessments_dir = tmp_path / "assessments"
    md_files = list(assessments_dir.glob("**/*.md"))
    if show_output:
        print(f"MD files: {md_files}")
    assert len(md_files) >= 1, f"Expected at least 1 .md file, found {md_files}"


# ---------------------------------------------------------------------------
# --capture-eval flag tests
# ---------------------------------------------------------------------------


def test_capture_eval_flag_in_help(show_output):
    """--capture-eval flag appears in assess --help output."""
    runner = CliRunner()
    result = runner.invoke(cli, ["assess", "--help"])
    if show_output:
        print(f"Assess help exit code: {result.exit_code}")
        print(result.output)
    assert result.exit_code == 0
    assert "--capture-eval" in result.output


def test_capture_eval_enables_findings(tmp_path, show_output):
    """When --capture-eval is active, AssessmentRequest has include_findings=True and fixture is written."""
    from srmf.models import ScoringOutcome
    from srmf.service import AssessmentResult

    mock_outcome = ScoringOutcome(
        theme_scores={"T1": 5.0, "T2": 10.0},
        composite_score=42.0,
        traffic_light="GREEN",
        confidence_grade="A",
        confidence_reasoning="Test rationale",
        red_flags=[],
        research_gaps=[],
    )

    mock_result = AssessmentResult(
        run_id="test-run-id",
        report_markdown="# Test Report\n\nScore: 42.0",
        report_json={"composite_score": 42.0},
        scoring_outcome=mock_outcome,
        findings=[{"theme": "T1", "source_id": "test"}],
    )

    test_settings = _make_test_settings(data_dir=tmp_path)

    async def fake_preflight(settings):
        return []

    mock_svc = MagicMock()
    mock_svc.run_assessment = AsyncMock(return_value=mock_result)
    mock_svc.tracker = None

    runner = CliRunner()
    with (
        patch("srmf.cli.SrmfSettings.from_env", return_value=test_settings),
        patch("srmf.cli._preflight_checks", side_effect=fake_preflight),
        patch("srmf.cli.build_default_services", return_value=MagicMock()),
        patch("srmf.cli.FileAssessmentStore", return_value=MagicMock()),
        patch("srmf.cli.generate_run_id", return_value="test-run-id"),
        patch("srmf.cli.SrmfService.from_services", return_value=mock_svc),
    ):
        result = runner.invoke(
            assess,
            ["-n", "Test Corp", "-c", "US", "-s", "Technology", "--capture-eval"],
            catch_exceptions=False,
        )

    if show_output:
        print(f"Exit code: {result.exit_code}")
        print(result.output)

    assert result.exit_code == 0
    assert "Assessment Complete" in result.output

    # Verify AssessmentRequest had include_findings=True
    call_args = mock_svc.run_assessment.call_args
    req = call_args[0][0] if call_args[0] else call_args[1].get("request")
    if show_output:
        print(f"Request options: {req.options}")
    assert req.options is not None, "options must be set when --capture-eval is active"
    assert req.options.include_findings is True, "include_findings must be True for capture mode"

    # Verify eval fixture was written (inside run_id subdirectory)
    assessments_dir = tmp_path / "assessments"
    eval_files = list(assessments_dir.glob("**/*_eval.json"))
    if show_output:
        print(f"Eval fixture files: {eval_files}")
    assert len(eval_files) >= 1, f"Expected eval fixture file, found {eval_files}"

    # Verify fixture content
    fixture_data = json.loads(eval_files[0].read_text())
    if show_output:
        print(f"Fixture keys: {list(fixture_data.keys())}")
        print(f"Stages: {list(fixture_data.get('stages', {}).keys())}")
    assert "stages" in fixture_data
    assert "narrative" in fixture_data["stages"]
    assert "scoring" in fixture_data["stages"]
    assert "trajectory" in fixture_data
    # Verify findings are passed through
    assert fixture_data["stages"]["scoring"]["findings_input"] == [{"theme": "T1", "source_id": "test"}]
    # Verify fixture console message
    assert "Eval fixture saved" in result.output


def test_assess_command_handles_service_error(tmp_path, show_output):
    """CLI renders error block when SrmfService.run_assessment raises."""
    from srmf.errors import AssessmentExecutionError

    test_settings = _make_test_settings(data_dir=tmp_path)

    async def fake_preflight(settings):
        return []

    mock_svc = MagicMock()
    mock_svc.run_assessment = AsyncMock(
        side_effect=AssessmentExecutionError("Pipeline failed: test error")
    )
    mock_svc.tracker = None

    runner = CliRunner()
    with (
        patch("srmf.cli.SrmfSettings.from_env", return_value=test_settings),
        patch("srmf.cli._preflight_checks", side_effect=fake_preflight),
        patch("srmf.cli.build_default_services", return_value=MagicMock()),
        patch("srmf.cli.FileAssessmentStore", return_value=MagicMock()),
        patch("srmf.cli.generate_run_id", return_value="test-run-id"),
        patch("srmf.cli.SrmfService.from_services", return_value=mock_svc),
    ):
        result = runner.invoke(
            assess,
            ["-n", "Test Corp", "-c", "US", "-s", "Technology"],
        )

    if show_output:
        print(f"Exit code: {result.exit_code}")
        print(result.output)

    assert result.exit_code != 0
    assert "Assessment Failed" in result.output or "Pipeline failed" in result.output


# ---------------------------------------------------------------------------
# _format_tool_result
# ---------------------------------------------------------------------------


class TestFormatToolResult:
    """Tests for JSON pretty-printing in tool result log formatting."""

    def test_malformed_json_returns_raw(self, show_output):
        """Non-JSON text passes through unchanged."""
        raw = "This is not JSON at all"
        result = _format_tool_result(raw)
        if show_output:
            print(f"Input:  {raw!r}")
            print(f"Output: {result!r}")
        assert result == raw

    def test_short_json_stays_single_line(self, show_output):
        """JSON under 200 chars stays in original ToolMessage format."""
        raw = "content='{\"ok\": true, \"data\": 1}' name='test' tool_call_id='abc'"
        result = _format_tool_result(raw)
        if show_output:
            print(f"Input:  {raw!r}")
            print(f"Output: {result!r}")
        assert "\n" not in result
        assert result == raw

    def test_long_json_pretty_printed(self, show_output):
        """JSON over 200 chars gets indented multi-line formatting."""
        payload = {"ok": True, "data": {"themes": {f"T{i}": i * 10.0 for i in range(1, 8)}, "extra": "x" * 200}}
        raw = f"content='{json.dumps(payload)}' name='score' tool_call_id='id1'"
        result = _format_tool_result(raw)
        if show_output:
            print(f"Input length:  {len(raw)}")
            print(f"Output:\n{result}")
        assert "\n" in result
        assert '"ok": true' in result

    def test_no_truncation_by_default(self, show_output):
        """Without max_lines, full output is returned (for log file)."""
        payload = {"ok": True, "data": {f"key_{i}": f"value_{i}" for i in range(200)}}
        raw = f"content='{json.dumps(payload)}' name='big' tool_call_id='id2'"
        result = _format_tool_result(raw)
        lines = result.splitlines()
        if show_output:
            print(f"Output lines (no limit): {len(lines)}")
        assert len(lines) > 100  # full output, no truncation

    def test_truncation_with_max_lines(self, show_output):
        """With max_lines, output is truncated for console display."""
        payload = {"ok": True, "data": {f"key_{i}": f"value_{i}" for i in range(200)}}
        raw = f"content='{json.dumps(payload)}' name='big' tool_call_id='id2'"
        result = _format_tool_result(raw, max_lines=60)
        lines = result.splitlines()
        if show_output:
            print(f"Output lines (max_lines=60): {len(lines)}")
            print(f"Last line: {lines[-1]}")
        assert len(lines) <= 61  # max_lines + 1 for "... (N more lines)"
        assert "more lines" in lines[-1]

    def test_empty_string(self, show_output):
        """Empty string returns empty string."""
        result = _format_tool_result("")
        if show_output:
            print(f"Result: {result!r}")
        assert result == ""

    def test_bare_json_without_content_prefix(self, show_output):
        """Raw JSON string (no content='...' wrapper) still formats."""
        payload = {"ok": True, "source_id": "test", "data": {"items": list(range(50))}}
        raw = json.dumps(payload)
        result = _format_tool_result(raw)
        if show_output:
            print(f"Input length: {len(raw)}")
            print(f"Output:\n{result}")
        assert "\n" in result
        assert '"ok": true' in result


# ---------------------------------------------------------------------------
# CliEventSink log formatting
# ---------------------------------------------------------------------------


class TestCliEventSinkLogFormatting:
    """Tests for CliEventSink event rendering and markup stripping."""

    def _make_sink(self, log_lines, verbose=True):
        """Create a CliEventSink with minimal dependencies."""
        return CliEventSink(
            node_status={"scoring": "active"},
            node_start_times={},
            node_elapsed={},
            node_hints={},
            progress_state={},
            log_lines=log_lines,
            append_log=lambda line: log_lines.append(line),
            verbose=verbose,
        )

    @pytest.mark.asyncio
    async def test_tool_completed_pretty_prints_json(self, show_output):
        """ToolCompleted with large JSON result is multi-line in log."""
        log_lines: list[str] = []
        sink = self._make_sink(log_lines)
        payload = {"ok": True, "data": {"scores": {f"T{i}": i * 10.0 for i in range(1, 8)}, "pad": "x" * 200}}
        preview = f"content='{json.dumps(payload)}' name='score' tool_call_id='id1'"
        await sink.emit(ToolCompleted(run_id="r1", tool_name="score", node_name="scoring", result_preview=preview))
        if show_output:
            print(f"Log lines ({len(log_lines)}):")
            for line in log_lines:
                print(f"  {line}")
        # First line is the header, rest are indented JSON
        assert any("result:" in line for line in log_lines)
        assert len(log_lines) > 2  # header + at least some JSON lines

    @pytest.mark.asyncio
    async def test_tool_completed_short_json_single_line(self, show_output):
        """ToolCompleted with short result stays single-line."""
        log_lines: list[str] = []
        sink = self._make_sink(log_lines)
        preview = "content='{\"ok\": true}' name='test' tool_call_id='abc'"
        await sink.emit(ToolCompleted(run_id="r1", tool_name="test", node_name="scoring", result_preview=preview))
        if show_output:
            print(f"Log lines: {log_lines}")
        assert len(log_lines) == 1
        assert "result:" in log_lines[0]

    @pytest.mark.asyncio
    async def test_agent_summary_rendered(self, show_output):
        """RunWarning with agent_summary context produces a COMPLETED line."""
        log_lines: list[str] = []
        sink = self._make_sink(log_lines)
        await sink.emit(RunWarning(
            run_id="r1",
            message="scoring completed: 3 tool calls [assess_confidence, check_red_flags, score_all_themes]",
            context={"agent_summary": True, "agent": "scoring", "tools": ["assess_confidence", "check_red_flags", "score_all_themes"]},
        ))
        if show_output:
            print(f"Log lines: {log_lines}")
        assert len(log_lines) == 1
        assert "COMPLETED" in log_lines[0]
        assert "scoring" in log_lines[0]

    @pytest.mark.asyncio
    async def test_log_marker_rendered_with_banner(self, show_output):
        """RunWarning with log_marker context produces a 3-line banner."""
        log_lines: list[str] = []
        sink = self._make_sink(log_lines)
        await sink.emit(RunWarning(
            run_id="r1",
            message="TERMINATION CHECK: save_scoring_outcome NOT called",
            context={"log_marker": True, "node": "scoring", "style": "bright_red"},
        ))
        if show_output:
            print(f"Log lines ({len(log_lines)}):")
            for line in log_lines:
                print(f"  {line}")
        assert len(log_lines) == 3  # separator, message, separator
        assert "TERMINATION CHECK" in log_lines[1]
        # Separators use ═ character
        from rich.text import Text
        plain_sep = Text.from_markup(log_lines[0]).plain
        assert "═" in plain_sep

    @pytest.mark.asyncio
    async def test_non_verbose_skips_agent_summary(self, show_output):
        """When verbose=False, agent_summary events are not logged."""
        log_lines: list[str] = []
        sink = self._make_sink(log_lines, verbose=False)
        await sink.emit(RunWarning(
            run_id="r1",
            message="scoring completed: 0 tool calls []",
            context={"agent_summary": True, "agent": "scoring", "tools": []},
        ))
        if show_output:
            print(f"Log lines (verbose=False): {log_lines}")
        assert len(log_lines) == 0

    @pytest.mark.asyncio
    async def test_non_verbose_skips_log_marker(self, show_output):
        """When verbose=False, log_marker events are not logged."""
        log_lines: list[str] = []
        sink = self._make_sink(log_lines, verbose=False)
        await sink.emit(RunWarning(
            run_id="r1",
            message="NUDGE REPLAY started",
            context={"log_marker": True, "node": "scoring", "style": "bright_yellow"},
        ))
        if show_output:
            print(f"Log lines (verbose=False): {log_lines}")
        assert len(log_lines) == 0


# ---------------------------------------------------------------------------
# Markup stripping for log file output
# ---------------------------------------------------------------------------


class TestMarkupStripping:
    """Tests for Rich markup stripping in log file writes."""

    def test_markup_stripped_for_file(self, show_output):
        """Text.from_markup().plain removes Rich tags for file output."""
        from rich.text import Text

        markup_line = "[bold bright_yellow]08:00:01 \\[scoring] CALLS:[/bold bright_yellow] [bright_yellow]score_all_themes({})[/bright_yellow]"
        plain = Text.from_markup(markup_line).plain
        if show_output:
            print(f"Markup: {markup_line}")
            print(f"Plain:  {plain}")
        assert "[bold" not in plain
        assert "[bright_yellow]" not in plain
        assert "score_all_themes" in plain
        assert "scoring" in plain

    def test_file_write_strips_markup(self, show_output):
        """_append_log writes plain text to the file, keeps markup in log_lines."""
        from rich.text import Text

        log_lines: list[str] = []
        with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False) as f:
            fpath = f.name

            def _append_log(line: str) -> None:
                log_lines.append(line)
                f.write(Text.from_markup(line).plain + "\n")
                f.flush()

            _append_log("[dim]08:00:01 \\[scoring] tool: score_all_themes({})[/dim]")
            _append_log("[bold bright_red]ERROR: something broke[/bold bright_red]")

        with open(fpath) as f:
            file_content = f.read()

        if show_output:
            print(f"log_lines (has markup): {log_lines}")
            print(f"file_content (plain):\n{file_content}")

        # log_lines retain markup
        assert "[dim]" in log_lines[0]
        assert "[bold bright_red]" in log_lines[1]
        # File has no markup
        assert "[dim]" not in file_content
        assert "[bold" not in file_content
        assert "score_all_themes" in file_content
        assert "ERROR: something broke" in file_content

        Path(fpath).unlink()
