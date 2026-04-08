"""End-to-end smoke test for SRMF CLI.

Requires real API keys (OPENROUTER_API_KEY) and OpenSanctions server.
Runs the full pipeline: entity resolution -> research -> scoring -> narrative -> report.
Marked with ``integration`` marker -- skipped by default, run with ``-m integration``.

Usage:
    .venv/bin/python -m pytest tests/test_cli_e2e.py -x --show-output -m integration

Note: The full pipeline takes 3-5 minutes. Allow up to 10 minutes for slow networks.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from click.testing import CliRunner

from srmf.cli import assess, cli


pytestmark = pytest.mark.integration


@pytest.fixture
def output_dir(tmp_path):
    """Provide a temporary directory for report output."""
    return tmp_path


@pytest.mark.skipif(
    not os.environ.get("OPENROUTER_API_KEY"),
    reason="OPENROUTER_API_KEY not set -- skipping integration test",
)
def test_e2e_smoke(output_dir, show_output):
    """Run a full assessment through the CLI and verify outputs.

    Uses a well-known supplier (Foxconn / TW / Electronics) that exercises
    most pipeline paths: entity resolution, sanctions screening, country
    indices, web research, scoring, and narrative.
    """
    md_path = output_dir / "foxconn-report.md"

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "assess",
            "--supplier-name", "Foxconn Technology Group",
            "--country", "TW",
            "--sector", "Electronics",
            "--output", str(md_path),
        ],
        catch_exceptions=False,
    )

    if show_output:
        print("\n=== CLI stdout ===")
        print(result.output)

    # Verify exit code
    assert result.exit_code == 0, (
        f"CLI failed with exit code {result.exit_code}:\n{result.output}"
    )

    # Verify completion summary was printed
    assert "Assessment Complete" in result.output

    # Verify markdown report file exists and has content
    assert md_path.exists(), f"Markdown report not written to {md_path}"
    md_content = md_path.read_text()
    assert len(md_content) > 100, (
        f"Markdown report too short ({len(md_content)} chars)"
    )
    assert "SUPPLIER RISK REPORT" in md_content
    assert "foxconn" in md_content.lower()

    if show_output:
        print(f"\n=== Markdown report ({len(md_content)} chars) ===")
        print(md_content[:2000])

    # Verify JSON report file exists as sibling
    json_path = md_path.with_suffix(".json")
    assert json_path.exists(), f"JSON report not written to {json_path}"
    json_content = json.loads(json_path.read_text())
    assert "composite_score" in json_content
    assert "traffic_light" in json_content
    assert "confidence_grade" in json_content
    assert isinstance(json_content["composite_score"], (int, float))
    assert json_content["traffic_light"] in ("GREEN", "AMBER", "RED")
    assert json_content["confidence_grade"] in ("A", "B", "C")

    if show_output:
        print(
            f"\n=== JSON report (score={json_content['composite_score']}, "
            f"band={json_content['traffic_light']}, "
            f"confidence={json_content['confidence_grade']}) ==="
        )
        print(json.dumps(json_content, indent=2)[:3000])

    # Verify score is in valid range
    score = json_content["composite_score"]
    assert 0 <= score <= 100, f"Score {score} out of range"

    # Verify theme scores exist
    assert "theme_scores" in json_content
    assert len(json_content["theme_scores"]) > 0, "No theme scores produced"

    if show_output:
        print("\n=== Theme scores ===")
        for theme, s in json_content["theme_scores"].items():
            print(f"  {theme}: {s}/100")


@pytest.mark.skipif(
    not os.environ.get("OPENROUTER_API_KEY"),
    reason="OPENROUTER_API_KEY not set -- skipping integration test",
)
def test_e2e_country_validation_rejects_bad_code():
    """Verify the CLI rejects invalid country codes at parse time."""
    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "assess",
            "--supplier-name", "Test",
            "--country", "ZZ",
            "--sector", "Test",
        ],
    )

    assert result.exit_code != 0
    assert "Invalid country code" in result.output or "Error" in result.output
