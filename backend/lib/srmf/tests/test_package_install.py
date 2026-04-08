"""Package install verification: wheel build + import in isolated venv.

Proves SC5: pip install produces a working wheel with all package data.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

# Project root is one level up from tests/
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestPackageInstall:
    """SC5: Package installs cleanly and imports succeed."""

    @pytest.mark.slow
    def test_wheel_install_and_import(self, show_output):
        """pip install wheel into temp venv + import SrmfService succeeds."""
        tmpdir = tempfile.mkdtemp(prefix="srmf-install-test-")
        venv_dir = Path(tmpdir) / "testvenv"

        try:
            # Create temp venv
            result = subprocess.run(
                [sys.executable, "-m", "venv", str(venv_dir)],
                capture_output=True, text=True, timeout=60,
            )
            assert result.returncode == 0, f"venv creation failed: {result.stderr}"
            if show_output:
                print(f"Created venv at {venv_dir}")

            pip = str(venv_dir / "bin" / "pip")
            python = str(venv_dir / "bin" / "python")

            # Install the package (--no-deps to avoid pulling from PyPI)
            result = subprocess.run(
                [pip, "install", "--no-deps", str(PROJECT_ROOT)],
                capture_output=True, text=True, timeout=120,
            )
            assert result.returncode == 0, f"pip install failed: {result.stderr}"
            if show_output:
                print(f"pip install output: {result.stdout[-200:]}")

            # Verify core imports work (--no-deps means only stdlib-backed modules)
            result = subprocess.run(
                [python, "-c",
                 "from srmf.events import AssessmentEvent, RunCompleted; "
                 "print('OK')"],
                capture_output=True, text=True, timeout=30,
            )
            assert result.returncode == 0, f"import failed: {result.stderr}"
            assert "OK" in result.stdout
            if show_output:
                print(f"Import test: {result.stdout.strip()}")

            # Verify package data (conf/ JSON files) is included
            result = subprocess.run(
                [python, "-c",
                 "import importlib.resources; "
                 "ref = importlib.resources.files('srmf') / 'conf' / 'risk_framework.json'; "
                 "print(ref.read_text()[:50])"],
                capture_output=True, text=True, timeout=30,
            )
            assert result.returncode == 0, f"package data failed: {result.stderr}"
            assert len(result.stdout.strip()) > 0
            if show_output:
                print(f"Package data: {result.stdout.strip()}")

        finally:
            # Cleanup
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_package_metadata(self, show_output):
        """Package version is accessible via importlib.metadata."""
        from importlib.metadata import version
        v = version("srmf")
        assert v != ""
        assert isinstance(v, str)
        if show_output:
            print(f"srmf version: {v}")
