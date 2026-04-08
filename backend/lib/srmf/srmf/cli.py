"""CLI entry point for SRMF supplier risk assessment.

Thin adapter over SrmfService: parses args, constructs default
providers, calls ``SrmfService.run_assessment()``, renders Rich
progress, and writes both markdown and JSON reports to disk.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

import click
import httpx
import pycountry
from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.markup import escape as rich_escape
from rich.text import Text

from srmf.events import (
    AssessmentEvent,
    AssessmentStarted,
    NodeStarted,
    NodeCompleted,
    ToolCalled,
    ToolCompleted,
    ToolFailed,
    LlmCompleted,
    RunWarning,
    RunCompleted,
    RunFailed,
    RunCancelled,
)
from srmf.models import ScoringOutcome
from srmf.observability import UsageTracker
from srmf.providers import build_default_services
from srmf.providers.store import FileAssessmentStore
from srmf.service import AssessmentOptions, AssessmentRequest, SrmfService
from srmf.settings import SrmfSettings
from srmf.snapshots import generate_run_id

# Pipeline node order (known from graph topology)
PIPELINE_NODES = ["pre_compute", "identity", "adverse_media", "disclosure", "scoring", "narrative"]
# gap_filler added dynamically when triggered

_NODE_DISPLAY_NAMES = {
    "pre_compute": "Pre-compute",
    "identity": "Identity",
    "adverse_media": "Adverse Media",
    "disclosure": "Disclosure",
    "scoring": "Scoring",
    "narrative": "Narrative",
    "gap_filler": "Gap Filler",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def validate_country(ctx: Any, param: Any, value: str) -> str:
    """Click callback that validates an ISO-2 country code via pycountry."""
    code = value.strip().upper()
    country = pycountry.countries.get(alpha_2=code)
    if country is not None:
        return code
    # Try fuzzy suggestions
    try:
        fuzzy = pycountry.countries.search_fuzzy(value)
        suggestions = [c.alpha_2 for c in fuzzy[:3]]
        raise click.BadParameter(
            f"Invalid country code: {value}. Did you mean: {', '.join(suggestions)}?"
        )
    except LookupError:
        raise click.BadParameter(f"Invalid country code: {value}")


def slugify(name: str) -> str:
    """Convert a supplier name into a filesystem-safe slug."""
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    return slug.strip("-")


def report_paths(
    supplier_name: str,
    output_dir: Path,
    output_override: str | None = None,
) -> tuple[Path, Path]:
    """Return (md_path, json_path) with collision-safe naming."""
    today = date.today().isoformat()
    slug = slugify(supplier_name)

    if output_override:
        md_path = Path(output_override)
        json_path = md_path.with_suffix(".json")
        return md_path, json_path

    base = output_dir / f"{slug}_{today}"
    md_path = base.with_suffix(".md")
    json_path = base.with_suffix(".json")

    counter = 1
    while md_path.exists() or json_path.exists():
        counter += 1
        md_path = output_dir / f"{slug}_{today}_{counter}.md"
        json_path = output_dir / f"{slug}_{today}_{counter}.json"

    return md_path, json_path


# ---------------------------------------------------------------------------
# Preflight checks
# ---------------------------------------------------------------------------


async def _preflight_checks(settings: SrmfSettings) -> list[str]:
    """Run preflight checks. Return list of error messages (empty = all OK)."""
    errors: list[str] = []

    if not settings.llm.openrouter_api_key:
        errors.append("OPENROUTER_API_KEY is not set in environment")

    # Ping OpenSanctions
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.services.opensanctions_base_url}/healthz")
            if resp.status_code != 200:
                errors.append(
                    f"OpenSanctions server returned {resp.status_code} at {settings.services.opensanctions_base_url}"
                )
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        errors.append(f"OpenSanctions server unreachable at {settings.services.opensanctions_base_url}: {exc}")

    # BrightData (optional) -- just verify URL is set; MCP connection is heavyweight
    if settings.brightdata.mcp_url:
        pass

    return errors


# ---------------------------------------------------------------------------
# Progress display
# ---------------------------------------------------------------------------


def _build_log_panel(log_lines: list[str], available_height: int) -> Panel:
    """Render the most recent log entries that fit in the available height."""
    # Panel border + title take 2 lines
    usable = max(available_height - 2, 1)
    visible = log_lines[-usable:]
    body = Text()
    for i, line in enumerate(visible):
        if i > 0:
            body.append("\n")
        body.append_text(Text.from_markup(line))
    return Panel(body, title="Agent Log", border_style="dim")


# ---------------------------------------------------------------------------
# Completion / error output
# ---------------------------------------------------------------------------


def _print_completion_summary(
    console: Console,
    supplier_name: str,
    outcome: ScoringOutcome,
    md_path: Path,
    json_path: Path,
) -> None:
    """Print a structured completion summary after a successful run."""
    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("Label", style="bold")
    table.add_column("Value")
    table.add_row("Supplier", supplier_name)
    table.add_row("Score", f"{outcome.composite_score}/100")
    band_color = {"GREEN": "green", "AMBER": "yellow", "RED": "red"}.get(
        outcome.traffic_light.upper(), "white"
    )
    table.add_row(
        "Risk Band",
        f"[{band_color}]{outcome.traffic_light.upper()}[/{band_color}]",
    )
    table.add_row("Confidence", outcome.confidence_grade)
    rf_list = outcome.red_flags
    table.add_row("Red Flags", f"{len(rf_list)} flagged" if rf_list else "None")
    if rf_list:
        for rf in rf_list:
            table.add_row("", f"  #{rf.get('id')}: {rf.get('trigger', '')}")
    table.add_row("Report (MD)", str(md_path))
    table.add_row("Report (JSON)", str(json_path))
    console.print(Panel(table, title="Assessment Complete", border_style="green"))


def _print_error_block(
    console: Console,
    exc: BaseException,
    node_elapsed: dict[str, float],
    supplier_name: str,
    country: str,
    sector: str,
    debug: bool = False,
) -> None:
    """Print a structured error summary on pipeline failure."""
    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("Label", style="bold red")
    table.add_column("Value")
    table.add_row("Error", type(exc).__name__)
    table.add_row("Message", str(exc)[:200])
    for node, elapsed in node_elapsed.items():
        table.add_row(f"  {node.capitalize()}", f"{elapsed:.1f}s")
    table.add_row("Partial Data", "Preserved in store (data/assessments/)")
    table.add_row(
        "Re-run",
        f"srmf assess -n '{supplier_name}' -c {country} -s '{sector}'",
    )
    console.print(Panel(table, title="Assessment Failed", border_style="red"))
    if debug:
        console.print_exception()


# ---------------------------------------------------------------------------
# CliEventSink -- typed event consumer for Rich progress
# ---------------------------------------------------------------------------


_CONSOLE_MAX_TOOL_RESULT_LINES = 60


def _format_tool_result(text: str, *, max_lines: int = 0) -> str:
    """Pretty-print JSON tool results for readability.

    Parses the ToolMessage content format (content='...' name='...' tool_call_id='...'),
    extracts the JSON payload, and returns indented JSON.  Falls back to raw text
    if parsing fails or the result is short enough to stay on one line.

    When *max_lines* > 0, truncates the output to that many lines.
    """
    # ToolMessage string format: content='{"ok": ...}' name='tool' tool_call_id='...'
    payload = text
    if text.startswith("content='"):
        end = text.rfind("' name='")
        if end > 9:
            payload = text[9:end]

    try:
        parsed = json.loads(payload)
    except (json.JSONDecodeError, ValueError):
        return text

    # Short results stay single-line
    if len(payload) < 200:
        return text

    formatted = json.dumps(parsed, indent=2, ensure_ascii=False)
    if max_lines > 0:
        lines = formatted.splitlines()
        if len(lines) > max_lines:
            total = len(lines)
            lines = lines[:max_lines]
            lines.append(f"... ({total - max_lines} more lines)")
            formatted = "\n".join(lines)
    return formatted


_WEB_CONTENT_MARKERS = ("<!doctype html", "<html", "<!doctype html>")


def _is_raw_web_content(text: str) -> bool:
    """Detect raw HTML/markdown web page content in tool results.

    Checks the first 500 characters for HTML indicators. Uses substring
    search so it handles MCP wrappers, escaped newlines, and other
    prefixes without a fragile lstrip character set.
    """
    if len(text) < 500:
        return False
    head = text[:500].lower()
    return any(marker in head for marker in _WEB_CONTENT_MARKERS)


class CliEventSink:
    """EventSink that drives Rich console progress rendering.

    Receives typed events and updates node_status/node_hints/log_lines
    that the Rich Live display reads on each render cycle.
    """

    def __init__(
        self,
        *,
        node_status: dict[str, str],
        node_start_times: dict[str, float],
        node_elapsed: dict[str, float],
        node_hints: dict[str, str],
        progress_state: dict[str, Any],
        log_lines: list[str],
        append_log: Callable[[str], None],
        write_log_file: Callable[[str], None] | None = None,
        verbose: bool = False,
    ) -> None:
        self._node_status = node_status
        self._node_start_times = node_start_times
        self._node_elapsed = node_elapsed
        self._node_hints = node_hints
        self._progress_state = progress_state
        self._log_lines = log_lines
        self._append_log = append_log
        self._write_log_file = write_log_file
        self._verbose = verbose

    async def emit(self, event: AssessmentEvent) -> None:
        if isinstance(event, NodeStarted):
            # Dynamically add gap_filler when it starts
            if event.node_name == "gap_filler" and "gap_filler" not in self._node_status:
                self._node_status["gap_filler"] = "pending"
                self._progress_state["gap_filler_triggered"] = True
            self._node_status[event.node_name] = "active"
            self._node_start_times[event.node_name] = time.monotonic()

        elif isinstance(event, NodeCompleted):
            self._node_status[event.node_name] = "completed"
            self._node_elapsed[event.node_name] = event.duration_seconds

        elif isinstance(event, ToolCalled):
            self._node_hints[event.node_name] = f"{event.tool_name}..."
            if self._verbose:
                ts = datetime.now().strftime("%H:%M:%S")
                safe_args = rich_escape(str(event.args))
                self._append_log(
                    f"[dim]{ts} \\[{event.node_name}] tool: {rich_escape(event.tool_name)}({safe_args})[/dim]"
                )

        elif isinstance(event, ToolCompleted):
            if self._verbose:
                ts = datetime.now().strftime("%H:%M:%S")
                preview = event.result_preview
                if _is_raw_web_content(preview):
                    preview = f"[web content, {len(event.result_preview)} chars]"
                full_fmt = _format_tool_result(preview)
                console_fmt = _format_tool_result(
                    preview, max_lines=_CONSOLE_MAX_TOOL_RESULT_LINES,
                )
                # Console: truncated for readability
                if "\n" in console_fmt:
                    self._log_lines.append(
                        f"[dim]{ts} \\[{event.node_name}] result:[/dim]"
                    )
                    for result_line in console_fmt.splitlines():
                        self._log_lines.append(f"[dim]  {rich_escape(result_line)}[/dim]")
                else:
                    self._log_lines.append(
                        f"[dim]{ts} \\[{event.node_name}] result: {rich_escape(console_fmt)}[/dim]"
                    )
                # Log file: full untruncated output
                if self._write_log_file:
                    if "\n" in full_fmt:
                        self._write_log_file(f"{ts} [{event.node_name}] result:")
                        for result_line in full_fmt.splitlines():
                            self._write_log_file(f"  {result_line}")
                    else:
                        self._write_log_file(f"{ts} [{event.node_name}] result: {full_fmt}")

        elif isinstance(event, ToolFailed):
            if self._verbose:
                ts = datetime.now().strftime("%H:%M:%S")
                self._append_log(
                    f"[dim]{ts} \\[{event.node_name}][/dim] [red]tool_error: {rich_escape(event.error)}[/red]"
                )

        elif isinstance(event, LlmCompleted):
            if self._verbose:
                ts = datetime.now().strftime("%H:%M:%S")
                model_str = f" \\[{rich_escape(event.model)}]" if event.model else ""
                self._append_log(
                    f"[dim]{ts} \\[{event.node_name}] llm: "
                    f"{event.input_tokens} in / {event.output_tokens} out "
                    f"({event.elapsed_seconds:.1f}s){model_str}[/dim]"
                )
                # Render LLM content (reasoning/response) if available
                if event.content:
                    think_match = re.search(r"<think>(.*?)</think>(.*)", event.content, re.DOTALL)
                    if think_match:
                        thinking = think_match.group(1).strip()
                        reply = think_match.group(2).strip()
                        if thinking:
                            self._append_log("[dim]" + "\u2500" * 60 + "[/dim]")
                            self._append_log(f"[bold bright_cyan]{ts} \\[{event.node_name}] REASONING:[/bold bright_cyan]")
                            for line in thinking.splitlines():
                                self._append_log(f"  [bright_cyan]{rich_escape(line)}[/bright_cyan]")
                            self._append_log("[dim]" + "\u2500" * 60 + "[/dim]")
                        if reply:
                            self._append_log(f"[bold bright_green]{ts} \\[{event.node_name}] RESPONSE:[/bold bright_green]")
                            for line in reply.splitlines():
                                self._append_log(f"  [bright_green]{rich_escape(line)}[/bright_green]")
                    else:
                        self._append_log("[dim]" + "\u2500" * 60 + "[/dim]")
                        self._append_log(f"[bold bright_cyan]{ts} \\[{event.node_name}] REASONING:[/bold bright_cyan]")
                        for line in event.content.splitlines():
                            self._append_log(f"  [bright_cyan]{rich_escape(line)}[/bright_cyan]")
                        self._append_log("[dim]" + "\u2500" * 60 + "[/dim]")
                # Render tool calls if present
                if event.tool_calls:
                    for tc in event.tool_calls:
                        tc_name = tc.get("name", "?")
                        tc_args = tc.get("args", {})
                        safe_args = rich_escape(str(tc_args))
                        self._append_log(
                            f"[bold bright_yellow]{ts} \\[{event.node_name}] CALLS:[/bold bright_yellow] "
                            f"[bright_yellow]{rich_escape(tc_name)}({safe_args})[/bright_yellow]"
                        )

        elif isinstance(event, RunWarning):
            ctx = event.context or {}
            if "country_indicators" in ctx:
                # Pre-compute done event
                summary_parts = [f"{ctx.get('country_indicators', 0)} country indicators"]
                if ctx.get("sanctions_hits"):
                    summary_parts.append(f"{ctx['sanctions_hits']} sanctions hits")
                if ctx.get("pep_hits"):
                    summary_parts.append(f"{ctx['pep_hits']} PEP matches")
                self._node_hints["pre_compute"] = ", ".join(summary_parts)
                if ctx.get("short_circuit"):
                    self._node_hints["pre_compute"] += " [red]SHORT-CIRCUIT[/red]"
            elif ctx.get("agent_summary"):
                # Agent completion summary from AgentRunner
                if self._verbose:
                    ts = datetime.now().strftime("%H:%M:%S")
                    self._append_log(
                        f"[bold bright_magenta]{ts} \\[{ctx.get('agent', '?')}] "
                        f"COMPLETED: {rich_escape(event.message)}[/bold bright_magenta]"
                    )
            elif ctx.get("log_marker"):
                # Structured state-transition marker from agent wrappers
                if self._verbose:
                    ts = datetime.now().strftime("%H:%M:%S")
                    node = ctx.get("node", "?")
                    style = ctx.get("style", "bright_white")
                    self._append_log(f"[{style}]{'═' * 60}[/{style}]")
                    self._append_log(
                        f"[bold {style}]{ts} \\[{node}] {rich_escape(event.message)}[/bold {style}]"
                    )
                    self._append_log(f"[{style}]{'═' * 60}[/{style}]")
            elif "grade" in ctx:
                # Store read done (scoring complete)
                grade = ctx.get("grade", "?")
                score = ctx.get("score", 0)
                for node, status in self._node_status.items():
                    if status == "active":
                        self._node_hints[node] = f"Score: {score}, Grade: {grade}"
                        if grade == "C":
                            self._node_hints[node] += " -> retrying"
                        break


# ---------------------------------------------------------------------------
# Core async runner
# ---------------------------------------------------------------------------


async def _run_assessment(
    supplier_name: str,
    country: str,
    sector: str,
    output: str | None,
    verbose: bool,
    debug: bool,
    capture_eval: bool = False,
) -> None:
    """Run the full assessment pipeline with Rich progress display.

    Thin adapter: constructs SrmfService, delegates orchestration to
    run_assessment(), handles Rich progress rendering and file I/O.
    When capture_eval is True, wraps the event sink with CaptureEventSink
    and dumps a JSON eval fixture after completion.
    """
    console = Console()

    # --- Settings ---
    settings = SrmfSettings.from_env()

    # --- Preflight (D-08: stays in CLI) ---
    errors = await _preflight_checks(settings)
    if errors:
        for e in errors:
            console.print(f"[red]ERROR:[/red] {e}")
        raise SystemExit(1)

    # --- DI wiring ---
    services = build_default_services(settings)
    run_id = generate_run_id()
    assessment_store = FileAssessmentStore(settings.paths.data_dir, run_id)

    svc = SrmfService.from_services(services, assessment_store=assessment_store)

    options = AssessmentOptions(include_findings=True) if capture_eval else None
    request = AssessmentRequest(
        supplier_name=supplier_name,
        country_code=country,
        run_id=run_id,
        sector=sector,
        options=options,
    )

    # --- Progress tracking (stays in CLI per D-12) ---
    node_status: dict[str, str] = {n: "pending" for n in PIPELINE_NODES}
    node_start_times: dict[str, float] = {}
    node_elapsed: dict[str, float] = {}
    node_hints: dict[str, str] = {}
    progress_state: dict[str, Any] = {"loop_count": 0}
    log_lines: list[str] = []

    # --- Real-time log file ---
    logs_dir = settings.paths.data_dir.parent / "logs"
    logs_dir.mkdir(exist_ok=True)
    log_file = logs_dir / f"{slugify(supplier_name)}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    _log_fh = open(log_file, "w")  # noqa: SIM115 -- closed in finally block below

    def _append_log(line: str) -> None:
        log_lines.append(line)
        _log_fh.write(Text.from_markup(line).plain + "\n")
        _log_fh.flush()

    def _write_log_file(line: str) -> None:
        """Write a plain-text line to the log file only (not the Rich display)."""
        _log_fh.write(line + "\n")
        _log_fh.flush()

    def _render_node_row(table: Table, node: str) -> None:
        """Render a single node row into the progress table."""
        status = node_status.get(node, "pending")
        display_name = _NODE_DISPLAY_NAMES.get(node, node.capitalize())
        if status == "completed":
            elapsed = f"{node_elapsed.get(node, 0):.1f}s"
            table.add_row(
                "[green]OK[/green]",
                display_name,
                elapsed,
            )
        elif status == "active":
            elapsed_live = time.monotonic() - node_start_times.get(
                node, time.monotonic()
            )
            table.add_row(
                "[yellow]>>[/yellow]",
                f"[bold]{display_name}[/bold]",
                f"{elapsed_live:.0f}s",
            )
        else:
            table.add_row(
                "[dim]--[/dim]",
                f"[dim]{display_name}[/dim]",
                "[dim]--[/dim]",
            )

    def build_progress_table() -> Table:
        table = Table(show_header=False, expand=True, box=None, padding=(0, 1))
        table.add_column("Status", width=3)
        table.add_column("Stage", width=20)
        table.add_column("Time", width=10, justify="right")
        for node in PIPELINE_NODES:
            _render_node_row(table, node)
            # Insert gap_filler row after disclosure if triggered
            if node == "disclosure" and progress_state.get("gap_filler_triggered"):
                _render_node_row(table, "gap_filler")
        return table

    def build_usage_table() -> Table:
        table = Table(show_header=True, box=None, padding=(0, 1), expand=True)
        table.add_column("Agent", style="bold")
        table.add_column("In", justify="right")
        table.add_column("Out", justify="right")
        table.add_column("LLM", justify="right")
        table.add_column("Tools", justify="right")
        table.add_column("Time", justify="right")
        tracker = svc.tracker
        if tracker is None:
            return table
        for name, stats in tracker._per_agent.items():
            table.add_row(
                name.capitalize(),
                f"{stats['input_tokens']:,}",
                f"{stats['output_tokens']:,}",
                str(stats["llm_calls"]),
                str(stats["tool_calls"]),
                f"{stats['wall_seconds']:.1f}s",
            )
        if tracker.llm_calls > 0:
            table.add_row(
                "[bold]Total[/bold]",
                f"[bold]{tracker.input_tokens:,}[/bold]",
                f"[bold]{tracker.output_tokens:,}[/bold]",
                f"[bold]{tracker.llm_calls}[/bold]",
                f"[bold]{tracker.tool_calls}[/bold]",
                f"[bold]{tracker.wall_seconds:.1f}s[/bold]",
            )
        return table

    def _make_renderable():
        progress_panel = Panel(
            build_progress_table(),
            title="SRMF Assessment",
            border_style="blue",
        )
        usage_panel = Panel(
            build_usage_table(),
            title="Token Usage",
            border_style="cyan",
        )
        top = Layout()
        top.split_row(
            Layout(progress_panel, name="progress"),
            Layout(usage_panel, name="usage"),
        )
        if verbose:
            node_count = len(PIPELINE_NODES) + (1 if progress_state.get("gap_filler_triggered") else 0)
            top_height = node_count + 4
            log_height = max(console.height - top_height, 5)
            layout = Layout()
            layout.split_column(
                Layout(top, name="top", minimum_size=top_height),
                Layout(
                    _build_log_panel(log_lines, log_height),
                    name="log",
                    ratio=3,
                ),
            )
            return layout
        return top

    # --- CliEventSink for typed event consumption ---
    cli_sink = CliEventSink(
        node_status=node_status,
        node_start_times=node_start_times,
        node_elapsed=node_elapsed,
        node_hints=node_hints,
        progress_state=progress_state,
        log_lines=log_lines,
        append_log=_append_log,
        write_log_file=_write_log_file,
        verbose=verbose,
    )

    # --- Capture sink wiring ---
    capture_sink = None
    if capture_eval:
        from srmf.eval.capture import CaptureEventSink, CompositeEventSink
        capture_sink = CaptureEventSink()
        event_sink = CompositeEventSink([cli_sink, capture_sink])
    else:
        event_sink = cli_sink

    # --- Stream consumption ---
    # Wrap _make_renderable so Live calls it on every refresh tick,
    # keeping the display fresh even during long LLM calls.
    class _LiveRenderable:
        """Rich-compatible renderable that rebuilds on every render cycle."""

        def __rich_console__(self, console, options):
            yield from console.render(_make_renderable(), options)

    try:
        with Live(
            _LiveRenderable(),
            console=console,
            refresh_per_second=4,
        ) as live:
            result = await svc.run_assessment(request, event_sink=event_sink)
    except KeyboardInterrupt:
        console.print(f"Agent log: {log_file}")
        console.print("[yellow]Interrupted[/yellow]")
        raise SystemExit(130)
    except Exception as exc:
        console.print(f"Agent log: {log_file}")
        _print_error_block(
            console, exc, node_elapsed, supplier_name, country, sector, debug
        )
        raise SystemExit(1)
    finally:
        _log_fh.close()

    # --- Use result from service (no more store reads in CLI) ---
    outcome = result.scoring_outcome
    if outcome is None or not result.report_markdown:
        console.print(
            "[red]ERROR:[/red] Pipeline completed but no report or scoring "
            "outcome found in store."
        )
        raise SystemExit(1)

    # --- File output ---
    # The store already writes report.json into the run directory.
    # CLI writes the markdown report (store doesn't produce .md) and
    # only writes a separate JSON when the user provides -o override.
    run_dir = settings.paths.data_dir / "assessments" / run_id
    md_path, json_override = report_paths(supplier_name, run_dir, output)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(result.report_markdown)

    if output:
        # User explicitly chose an output path — write JSON alongside it.
        json_override.parent.mkdir(parents=True, exist_ok=True)
        json_override.write_text(json.dumps(result.report_json, indent=2))
        json_path = json_override
    else:
        json_path = run_dir / "report.json"

    if log_lines:
        console.print(f"Agent log: {log_file}")

    _print_completion_summary(console, supplier_name, outcome, md_path, json_path)

    # --- Eval fixture dump ---
    if capture_eval and capture_sink is not None:
        import json as json_mod
        fixture_data = {
            "scenario_id": f"{slugify(supplier_name)}_{country}",
            "scenario_type": "happy_path",
            "supplier_name": supplier_name,
            "country_code": country,
            "sector": sector,
            "description": f"Captured from live assessment on {datetime.now().isoformat()}",
            "stages": {
                "summarize": {},
                "narrative": {
                    "scoring_input": outcome.model_dump(),
                    "actual_output": result.report_markdown,
                    "supplier_name": supplier_name,
                    "country_code": country,
                },
                "scoring": {
                    "findings_input": result.findings,
                    "rationale_text": outcome.confidence_reasoning,
                    "actual_output_json": json_mod.dumps(outcome.model_dump()),
                    "theme_scores": outcome.theme_scores,
                },
                "agents": {
                    "input_description": f"Assess {supplier_name} in {country} for {sector}",
                    "actual_output": "Assessment complete",
                    "tools_called": capture_sink.to_trajectory()["tool_calls"],
                    "expected_tools": [],
                },
            },
            "trajectory": capture_sink.to_trajectory(),
        }
        fixture_path = run_dir / f"{slugify(supplier_name)}_{country}_eval.json"
        fixture_path.parent.mkdir(parents=True, exist_ok=True)
        fixture_path.write_text(json_mod.dumps(fixture_data, indent=2, default=str))
        console.print(f"[green]Eval fixture saved:[/green] {fixture_path}")


# ---------------------------------------------------------------------------
# Click command
# ---------------------------------------------------------------------------


@click.group()
def cli() -> None:
    """SRMF -- Supplier Risk Management Framework."""


@cli.command("assess")
@click.option("--supplier-name", "-n", required=True, help="Supplier name")
@click.option(
    "--country",
    "-c",
    required=True,
    callback=validate_country,
    help="ISO-2 country code",
)
@click.option("--sector", "-s", required=True, help="Industry sector")
@click.option(
    "--output",
    "-o",
    default=None,
    type=click.Path(),
    help="Override report file path (markdown)",
)
@click.option(
    "--verbose", "-v", is_flag=True, help="Show agent reasoning and tool calls"
)
@click.option("--debug", is_flag=True, help="Enable tracebacks and DEBUG logging")
@click.option("--capture-eval", is_flag=True, help="Capture assessment output as eval fixture JSON")
def assess(
    supplier_name: str,
    country: str,
    sector: str,
    output: str | None,
    verbose: bool,
    debug: bool,
    capture_eval: bool,
) -> None:
    """Run a supplier risk assessment."""
    if debug:
        logging.basicConfig(level=logging.DEBUG)
        verbose = True

    try:
        asyncio.run(
            _run_assessment(supplier_name, country, sector, output, verbose, debug, capture_eval)
        )
    except SystemExit:
        raise
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as exc:
        console = Console()
        _print_error_block(console, exc, {}, supplier_name, country, sector, debug)
        raise SystemExit(1)


@cli.command("fetch-data")
@click.option(
    "--output-dir",
    "-o",
    default=None,
    type=click.Path(),
    help="Target data directory (default: SRMF_DATA_DIR or ./data)",
)
@click.option(
    "--sanctions-only",
    is_flag=True,
    help="Only download sanctions XML files",
)
@click.option(
    "--msa-only",
    is_flag=True,
    help="Only download UK Modern Slavery CSVs",
)
@click.option(
    "--curated-only",
    is_flag=True,
    help="Only refresh curated index data (CPI, EPI, ILAB, GSI, WGI)",
)
@click.option(
    "--source",
    multiple=True,
    type=click.Choice(["ofac", "un", "eu", "uk"]),
    help="Download specific sanctions source(s) only",
)
def fetch_data(
    output_dir: str | None,
    sanctions_only: bool,
    msa_only: bool,
    curated_only: bool,
    source: tuple[str, ...],
) -> None:
    """Download external reference data (sanctions, UK Modern Slavery, curated indices)."""
    from srmf.fetch_data import (
        fetch_all,
        fetch_curated,
        fetch_sanctions,
        fetch_uk_modern_slavery,
    )
    from srmf.settings import SrmfSettings

    console = Console()

    if output_dir:
        data_dir = Path(output_dir)
    else:
        settings = SrmfSettings.from_env()
        data_dir = settings.paths.data_dir

    console.print(f"\n[bold]Target directory:[/] {data_dir}\n")

    if source:
        results = fetch_sanctions(data_dir, console, sources=list(source))
    elif sanctions_only:
        results = fetch_sanctions(data_dir, console)
    elif msa_only:
        results = fetch_uk_modern_slavery(data_dir, console)
    elif curated_only:
        results = fetch_curated(data_dir, console)
    else:
        results = fetch_all(data_dir, console)

    # Print summary
    console.print("\n[bold]Summary:[/]")
    ok_count = sum(1 for r in results if r.ok)
    fail_count = sum(1 for r in results if not r.ok)
    total_bytes = sum(r.size_bytes for r in results if r.ok)

    for r in results:
        if r.ok:
            mb = r.size_bytes / (1024 * 1024)
            console.print(f"  [green]OK[/]  {r.source}: {r.filename} ({mb:.1f} MB)")
        else:
            console.print(f"  [red]FAIL[/] {r.source}: {r.error}")

    total_mb = total_bytes / (1024 * 1024)
    console.print(f"\n  {ok_count} succeeded ({total_mb:.1f} MB), {fail_count} failed\n")

    if fail_count:
        raise SystemExit(1)


if __name__ == "__main__":
    cli()
