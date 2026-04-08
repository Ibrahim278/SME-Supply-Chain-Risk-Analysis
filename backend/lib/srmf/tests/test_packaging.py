"""Tests for package installation and zero side effects (PKG-01, PKG-02)."""
from __future__ import annotations

import subprocess
import sys


def test_error_hierarchy(show_output):
    """SrmfError base and ConfigurationError subclass are importable."""
    from srmf.errors import ConfigurationError, SrmfError

    assert issubclass(ConfigurationError, SrmfError)
    assert issubclass(SrmfError, Exception)

    err = ConfigurationError("test message")
    assert str(err) == "test message"
    assert isinstance(err, SrmfError)

    if show_output:
        print(f"SrmfError bases: {SrmfError.__bases__}")
        print(f"ConfigurationError bases: {ConfigurationError.__bases__}")
        print(f"ConfigurationError('test'): {err!r}")


def test_version_available(show_output):
    """__version__ is a string read from package metadata."""
    from srmf import __version__

    assert isinstance(__version__, str)
    assert len(__version__) > 0

    if show_output:
        print(f"srmf.__version__ = {__version__!r}")


def test_import_zero_side_effects():
    """Importing srmf must not read or modify os.environ."""
    import importlib
    import os
    import sys

    # Remove srmf from cache to test fresh import
    srmf_modules = [k for k in sys.modules if k == "srmf" or k.startswith("srmf.")]
    saved = {}
    for mod_name in srmf_modules:
        saved[mod_name] = sys.modules.pop(mod_name)

    try:
        pre = dict(os.environ)
        importlib.import_module("srmf")
        post = dict(os.environ)
        assert pre == post, "Importing srmf modified os.environ"
    finally:
        # Restore modules
        for mod_name, mod in saved.items():
            sys.modules[mod_name] = mod


def test_conf_init_exists():
    """srmf/conf/__init__.py exists, making conf/ a sub-package."""
    from pathlib import Path

    conf_init = Path(__file__).parent.parent / "srmf" / "conf" / "__init__.py"
    assert conf_init.exists(), f"Missing {conf_init}"


def test_main_module_has_main_function(show_output):
    """srmf/__main__.py exposes a main() function."""
    from srmf.__main__ import main

    assert callable(main)

    if show_output:
        print(f"main function: {main}")


# ---------------------------------------------------------------------------
# PKG-01: Package data files included in installed distribution
# ---------------------------------------------------------------------------


def test_package_data_conf_json_accessible(show_output):
    """PKG-01: conf/*.json files are accessible via importlib.resources."""
    import importlib.resources

    conf_dir = importlib.resources.files("srmf.conf")
    required_files = [
        "risk_framework.json",
        "source_catalog.json",
        "prompts.json",
    ]
    for fname in required_files:
        resource = conf_dir / fname
        assert resource.is_file(), f"Missing package data: srmf/conf/{fname}"

    if show_output:
        print(f"\n--- PKG-01: conf/*.json accessible via importlib.resources ---")
        for fname in required_files:
            resource = conf_dir / fname
            print(f"  {fname}: {resource} (exists={resource.is_file()})")


def test_pip_install_lists_srmf(show_output):
    """PKG-01: pip show srmf succeeds and reports version 2.0.0."""
    result = subprocess.run(
        [sys.executable, "-m", "pip", "show", "srmf"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"pip show failed: {result.stderr}"
    assert "Version: 2.0.0" in result.stdout

    if show_output:
        print(f"\n--- pip show srmf ---")
        for line in result.stdout.splitlines():
            if any(k in line for k in ("Name:", "Version:", "Location:", "Entry")):
                print(f"  {line.strip()}")


# ---------------------------------------------------------------------------
# PKG-02: Subprocess-isolated import side-effect tests
# ---------------------------------------------------------------------------


def test_import_srmf_zero_side_effects_subprocess(show_output):
    """PKG-02: importing srmf in a clean subprocess does not modify os.environ."""
    code = (
        "import os; pre=dict(os.environ); import srmf; "
        "post=dict(os.environ); assert pre==post, "
        "'Importing srmf modified os.environ'; "
        "print('PKG-02 srmf: zero side effects')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"Side effect detected: {result.stderr}"

    if show_output:
        print(f"\n--- import srmf subprocess ---")
        print(f"  stdout: {result.stdout.strip()}")


def test_import_srmf_cli_zero_side_effects_subprocess(show_output):
    """PKG-02: importing srmf.cli in a clean subprocess does not modify os.environ."""
    code = (
        "import os; pre=dict(os.environ); import srmf.cli; "
        "post=dict(os.environ); assert pre==post, "
        "'Importing srmf.cli modified os.environ'; "
        "print('PKG-02 srmf.cli: zero side effects')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"Side effect detected: {result.stderr}"

    if show_output:
        print(f"\n--- import srmf.cli subprocess ---")
        print(f"  stdout: {result.stdout.strip()}")
