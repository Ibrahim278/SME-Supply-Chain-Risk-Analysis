"""Eval report generator -- markdown reports with historical comparison (D-32, D-33).

Uses a JSON sidecar file (eval_data.json) for historical comparison instead
of parsing previous markdown (more robust, addresses review feedback).

This module has ZERO deepeval imports -- it only processes result dicts
passed via add_result().
"""
from __future__ import annotations

import json
import re
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any


def _escape_markdown(text: str) -> str:
    """Escape markdown-sensitive characters in text previews."""
    # Escape pipe characters (break tables) and backticks
    return text.replace("|", "\\|").replace("`", "\\`").replace("\n", " ")


class EvalReportGenerator:
    """Generates markdown evaluation reports from collected metric results.

    Historical comparison uses a JSON sidecar file (eval_data.json)
    rather than parsing previous markdown, for robustness.
    """

    def __init__(
        self,
        reports_dir: Path,
        judge_model_name: str = "",
        mode: str = "saved",
        attention_threshold: float = 0.5,
    ) -> None:
        self._reports_dir = reports_dir
        self._judge_model_name = judge_model_name
        self._mode = mode
        self._attention_threshold = attention_threshold
        self._results: list[dict[str, Any]] = []

    def add_result(
        self,
        scenario_id: str,
        stage: str,
        metric_name: str,
        score: float,
        threshold: float,
        passed: bool,
        reason: str = "",
        input_preview: str = "",
        output_preview: str = "",
    ) -> None:
        """Record a single metric evaluation result."""
        self._results.append({
            "scenario_id": scenario_id,
            "stage": stage,
            "metric_name": metric_name,
            "score": score,
            "threshold": threshold,
            "passed": passed,
            "reason": reason,
            "input_preview": input_preview[:500],
            "output_preview": output_preview[:500],
        })

    def generate(self) -> str:
        """Generate the full markdown report string."""
        lines: list[str] = []

        # Header
        lines.append("# SRMF Evaluation Report")
        lines.append("")
        lines.append(f"**Date:** {datetime.now().isoformat(timespec='seconds')}")
        lines.append(f"**Judge Model:** {self._judge_model_name}")
        lines.append(f"**Mode:** {self._mode}")
        scenario_count = len(set(r["scenario_id"] for r in self._results))
        lines.append(f"**Scenarios:** {scenario_count}")
        lines.append(f"**Total Metrics Evaluated:** {len(self._results)}")
        passed_count = sum(1 for r in self._results if r["passed"])
        total = max(len(self._results), 1)
        pct = 100 * passed_count / total
        lines.append(f"**Pass Rate:** {passed_count}/{len(self._results)} ({pct:.0f}%)")
        lines.append("")

        # Summary table
        groups = self._group_by_stage_metric()
        lines.append("## Summary")
        lines.append("")
        lines.append("| Stage | Metric | Mean | Min | Max | StdDev | Pass Rate |")
        lines.append("|-------|--------|------|-----|-----|--------|-----------|")
        for (stage, metric), entries in sorted(groups.items()):
            scores = [e["score"] for e in entries]
            passed = sum(1 for e in entries if e["passed"])
            mean_val = statistics.mean(scores)
            min_val = min(scores)
            max_val = max(scores)
            std_val = statistics.stdev(scores) if len(scores) > 1 else 0.0
            rate = f"{passed}/{len(scores)}"
            lines.append(
                f"| {stage} | {metric} | {mean_val:.3f} | {min_val:.3f} "
                f"| {max_val:.3f} | {std_val:.3f} | {rate} |"
            )
        lines.append("")

        # Per-case results
        lines.append("## Per-Case Results")
        lines.append("")
        by_scenario = self._group_by_scenario()
        for scenario_id, results in sorted(by_scenario.items()):
            lines.append(f"### {scenario_id}")
            lines.append("")
            lines.append("| Stage | Metric | Score | Threshold | Pass |")
            lines.append("|-------|--------|-------|-----------|------|")
            for r in results:
                pass_mark = "yes" if r["passed"] else "**NO**"
                lines.append(
                    f"| {r['stage']} | {r['metric_name']} | {r['score']:.3f} "
                    f"| {r['threshold']:.2f} | {pass_mark} |"
                )
            lines.append("")

        # Failures below attention threshold
        failures = [r for r in self._results if r["score"] < self._attention_threshold]
        if failures:
            lines.append("## Failures (Below Attention Threshold)")
            lines.append("")
            for f in failures:
                lines.append(
                    f"### {f['scenario_id']} -- {f['stage']}/{f['metric_name']} "
                    f"(score: {f['score']:.3f})"
                )
                lines.append("")
                if f["input_preview"]:
                    lines.append(f"**Input:** {_escape_markdown(f['input_preview'][:200])}")
                if f["output_preview"]:
                    lines.append(f"**Output:** {_escape_markdown(f['output_preview'][:200])}")
                if f["reason"]:
                    lines.append(f"**Judge Reasoning:** {_escape_markdown(f['reason'])}")
                lines.append("")

        # Historical comparison (from JSON sidecar, not markdown parsing)
        prev_data_path = self._reports_dir / "eval_data.prev.json"
        if prev_data_path.exists():
            try:
                prev_data = json.loads(prev_data_path.read_text())
                prev_scores = prev_data.get("summary", {})
                if prev_scores:
                    lines.append("## Historical Comparison")
                    lines.append("")
                    lines.append("| Stage/Metric | Previous | Current | Delta |")
                    lines.append("|--------------|----------|---------|-------|")
                    for (stage, metric), entries in sorted(groups.items()):
                        key = f"{stage}/{metric}"
                        curr_mean = statistics.mean([e["score"] for e in entries])
                        prev_mean = prev_scores.get(key)
                        if prev_mean is not None:
                            delta = curr_mean - prev_mean
                            sign = "+" if delta >= 0 else ""
                            lines.append(
                                f"| {key} | {prev_mean:.3f} | {curr_mean:.3f} "
                                f"| {sign}{delta:.3f} |"
                            )
                        else:
                            lines.append(f"| {key} | -- | {curr_mean:.3f} | new |")
                    lines.append("")
            except (json.JSONDecodeError, KeyError):
                lines.append("## Historical Comparison")
                lines.append("")
                lines.append("*Previous data file found but could not parse.*")
                lines.append("")

        return "\n".join(lines)

    def _build_sidecar_data(self) -> dict:
        """Build JSON sidecar data for historical comparison."""
        groups = self._group_by_stage_metric()
        summary = {}
        for (stage, metric), entries in groups.items():
            key = f"{stage}/{metric}"
            summary[key] = statistics.mean([e["score"] for e in entries])
        return {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "judge_model": self._judge_model_name,
            "mode": self._mode,
            "summary": summary,
            "results": self._results,
        }

    def write_report(self) -> Path:
        """Write report and sidecar to disk. Preserves previous as .prev (D-33)."""
        self._reports_dir.mkdir(parents=True, exist_ok=True)
        report_path = self._reports_dir / "eval_report.md"
        prev_report_path = self._reports_dir / "eval_report.prev.md"
        data_path = self._reports_dir / "eval_data.json"
        prev_data_path = self._reports_dir / "eval_data.prev.json"

        # Rotate: current -> prev
        if report_path.exists():
            prev_report_path.write_text(report_path.read_text())
        if data_path.exists():
            prev_data_path.write_text(data_path.read_text())

        # Write new
        report_path.write_text(self.generate())
        data_path.write_text(
            json.dumps(self._build_sidecar_data(), indent=2, default=str)
        )
        return report_path

    def _group_by_stage_metric(self) -> dict[tuple[str, str], list[dict]]:
        """Group results by (stage, metric_name) key."""
        groups: dict[tuple[str, str], list[dict]] = {}
        for r in self._results:
            key = (r["stage"], r["metric_name"])
            groups.setdefault(key, []).append(r)
        return groups

    def _group_by_scenario(self) -> dict[str, list[dict]]:
        """Group results by scenario_id."""
        groups: dict[str, list[dict]] = {}
        for r in self._results:
            groups.setdefault(r["scenario_id"], []).append(r)
        return groups
