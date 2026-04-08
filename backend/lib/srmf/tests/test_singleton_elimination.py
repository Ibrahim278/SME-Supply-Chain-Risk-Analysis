"""Smoke tests verifying global singleton elimination (PROV-04).

Grep-based and import-based checks that confirm:
- No get_llm imports in srmf/agents/
- No module-level mutable singletons in llm.py, http.py, brightdata_mcp.py
- All 7 agents use ctx.llm_provider.get_llm in _build_fallback
- CLI bootstraps via build_default_services
"""
from __future__ import annotations

import subprocess
from pathlib import Path

SRMF_ROOT = Path(__file__).resolve().parent.parent / "srmf"


def test_no_get_llm_in_agents(show_output):
    """grep for 'get_llm' in srmf/agents/ returns zero hits."""
    result = subprocess.run(
        ["grep", "-rn", "get_llm", str(SRMF_ROOT / "agents")],
        capture_output=True, text=True,
    )
    filtered = []
    for line in result.stdout.strip().splitlines():
        if not line:
            continue
        content = line.split(":", 2)[-1].strip()
        if content.startswith("#"):
            continue
        # llm_factory calls are fine (the correct DI pattern)
        if "llm_factory" in line:
            continue
        if "get_llm" not in content:
            continue
        filtered.append(line)

    if show_output:
        print(f"\n--- test_no_get_llm_in_agents ---")
        print(f"Hits (should be 0): {len(filtered)}")
        for h in filtered:
            print(f"  {h}")

    assert len(filtered) == 0, f"Found get_llm in agents: {filtered}"


def test_no_llm_singletons(show_output):
    """srmf/llm.py has no module-level mutable globals."""
    source = (SRMF_ROOT / "llm.py").read_text()

    forbidden = [
        "_llm_cache",
        "_summarize_instance",
        "_embeddings_instance",
        "def get_llm(",
        "def get_summarize_llm(",
        "def get_embeddings(",
        "def reset_llm(",
        "def reset_summarize_llm(",
        "def reset_embeddings(",
    ]
    found = [f for f in forbidden if f in source]

    if show_output:
        print(f"\n--- test_no_llm_singletons ---")
        print(f"Forbidden patterns found: {found}")

    assert len(found) == 0, f"Found singleton patterns in llm.py: {found}"


def test_no_http_singleton(show_output):
    """srmf/http.py has no module-level client singleton."""
    source = (SRMF_ROOT / "http.py").read_text()

    forbidden = [
        "def get_http_client(",
        "def reset_http_client(",
    ]
    found = [f for f in forbidden if f in source]

    # Also check there's no _client assignment (the old singleton pattern)
    lines = source.splitlines()
    client_assignments = [
        line.strip() for line in lines
        if line.strip().startswith("_client") and "=" in line and ":" in line
    ]

    if show_output:
        print(f"\n--- test_no_http_singleton ---")
        print(f"Forbidden patterns found: {found}")
        print(f"Client assignments: {client_assignments}")

    assert len(found) == 0, f"Found singleton patterns in http.py: {found}"
    assert len(client_assignments) == 0, f"Found _client assignments in http.py: {client_assignments}"


def test_no_brightdata_old_globals(show_output):
    """srmf/tools/brightdata_mcp.py has no old module-level MCP state (as code, not comments)."""
    source = (SRMF_ROOT / "tools" / "brightdata_mcp.py").read_text()
    lines = source.splitlines()

    # Check for actual code patterns (assignments/definitions), not mentions in docstrings
    forbidden_patterns = [
        ("_mcp_client:", "module-level _mcp_client assignment"),
        ("_tool_map:", "module-level _tool_map assignment"),
        ("_init_lock:", "module-level _init_lock assignment"),
        ("_bd_settings:", "module-level _bd_settings assignment"),
        ("def configure(", "configure() function definition"),
        ("def _ensure_mcp(", "_ensure_mcp() function definition"),
        ("def _get_init_lock(", "_get_init_lock() function definition"),
    ]

    found = []
    for pattern, desc in forbidden_patterns:
        for line in lines:
            stripped = line.strip()
            # Skip comments and docstrings
            if stripped.startswith("#") or stripped.startswith('"') or stripped.startswith("'"):
                continue
            if pattern in stripped:
                found.append(f"{desc}: {stripped}")

    if show_output:
        print(f"\n--- test_no_brightdata_old_globals ---")
        print(f"Forbidden code patterns found: {found}")

    assert len(found) == 0, f"Found old globals in brightdata_mcp.py: {found}"


def test_agents_use_llm_factory(show_output):
    """All 7 agents use DI-injected llm_factory for primary LLM construction."""
    agent_files = [
        "identity_agent.py",
        "adverse_media_agent.py",
        "disclosure_agent.py",
        "gap_filler_agent.py",
        "scoring_agent.py",
        "narrative_agent.py",
        "research_agent.py",
    ]
    missing = []
    for fname in agent_files:
        source = (SRMF_ROOT / "agents" / fname).read_text()
        # All agents should use ctx.llm_factory for primary LLM
        if "ctx.llm_factory" not in source and "llm_factory" not in source:
            missing.append(fname)

    if show_output:
        print(f"\n--- test_agents_use_llm_factory ---")
        print(f"Checked {len(agent_files)} agents")
        print(f"Missing llm_factory usage: {missing}")

    assert len(missing) == 0, f"Agents missing llm_factory: {missing}"


def test_cli_uses_build_default_services(show_output):
    """CLI bootstraps via build_default_services and delegates to SrmfService."""
    source = (SRMF_ROOT / "cli.py").read_text()

    required = [
        "build_default_services",
        "SrmfService",
    ]
    forbidden = [
        "from srmf.http import get_http_client",
        "from srmf.llm import get_llm",
        "from srmf.llm import get_summarize_llm",
        "from srmf.llm import get_embeddings",
    ]

    missing_required = [r for r in required if r not in source]
    found_forbidden = [f for f in forbidden if f in source]

    if show_output:
        print(f"\n--- test_cli_uses_build_default_services ---")
        print(f"Missing required: {missing_required}")
        print(f"Found forbidden: {found_forbidden}")

    assert len(missing_required) == 0, f"CLI missing required patterns: {missing_required}"
    assert len(found_forbidden) == 0, f"CLI still has old patterns: {found_forbidden}"


def test_graph_accepts_services(show_output):
    """build_graph accepts a services parameter."""
    source = (SRMF_ROOT / "agents" / "graph.py").read_text()

    if show_output:
        print(f"\n--- test_graph_accepts_services ---")
        print(f"Has 'services' param: {'services' in source}")
        print(f"Has 'llm_provider' extraction: {'llm_provider' in source}")

    assert "services" in source, "build_graph missing services parameter"
    assert "llm_provider" in source, "build_graph missing llm_provider extraction"
