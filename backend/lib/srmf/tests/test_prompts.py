"""Tests for srmf.agents.prompts and srmf/conf/prompts.json."""
from __future__ import annotations

import json

import pytest

from srmf.agents.prompts import load_prompt, reset_prompts_cache
from srmf.settings import PathSettings


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _reset_cache():
    """Reset the prompts cache before each test."""
    reset_prompts_cache()
    yield
    reset_prompts_cache()


# ---------------------------------------------------------------------------
# prompts.json structure tests
# ---------------------------------------------------------------------------

class TestPromptsJson:
    _PROMPTS_PATH = PathSettings().config_dir / "prompts.json"

    def test_is_valid_json(self):
        data = json.loads(self._PROMPTS_PATH.read_text())
        assert isinstance(data, dict)

    def test_has_research_system_key(self):
        data = json.loads(self._PROMPTS_PATH.read_text())
        assert "research" in data
        assert "system" in data["research"]
        assert isinstance(data["research"]["system"], str)

    def test_has_scoring_system_key(self):
        data = json.loads(self._PROMPTS_PATH.read_text())
        assert "scoring" in data
        assert "system" in data["scoring"]
        assert isinstance(data["scoring"]["system"], str)

    def test_has_narrative_system_key(self):
        data = json.loads(self._PROMPTS_PATH.read_text())
        assert "narrative" in data
        assert "system" in data["narrative"]
        assert isinstance(data["narrative"]["system"], str)

    def test_has_all_seven_template_keys(self, show_output):
        """prompts.json has all 7 keys: research, scoring, narrative + 4 new sub-agent keys."""
        data = json.loads(self._PROMPTS_PATH.read_text())
        expected = ["research", "scoring", "narrative", "identity", "adverse_media", "disclosure", "gap_filler"]
        if show_output:
            print(f"\n--- test_has_all_seven_template_keys ---")
            print(f"Keys present: {list(data.keys())}")
        for key in expected:
            assert key in data, f"Missing key '{key}' in prompts.json"
            assert "system" in data[key], f"Missing 'system' key in prompts.json['{key}']"


# ---------------------------------------------------------------------------
# load_prompt tests
# ---------------------------------------------------------------------------

class TestLoadPrompt:
    def test_research_substitution(self, show_output):
        result = load_prompt("research", {
            "supplier_name": "Acme",
            "supplier_country": "BD",
            "supplier_sector": "textiles",
        })

        if show_output:
            print(f"\n--- test_research_substitution ---")
            print(f"prompt length={len(result)} chars")
            print(f"first 300 chars:\n{result[:300]}")

        assert "Acme" in result
        assert "BD" in result
        assert "textiles" in result
        # No raw placeholders remaining for the variables we supplied
        assert "{supplier_name}" not in result
        assert "{supplier_country}" not in result
        assert "{supplier_sector}" not in result

    def test_scoring_contains_themes_and_heuristics(self, show_output):
        result = load_prompt("scoring", {"supplier_name": "Acme"})

        if show_output:
            print(f"\n--- test_scoring_contains_themes_and_heuristics ---")
            print(f"prompt length={len(result)} chars")
            print(f"first 300 chars:\n{result[:300]}")

        assert "T1-T7" in result or ("T1" in result and "T7" in result)
        # Locked decision: scoring prompt must include judgemental heuristics
        lower = result.lower()
        assert "severity" in lower
        assert "recency" in lower
        assert "corroboration" in lower or "independent sources" in lower

    def test_narrative_contains_report(self, show_output):
        result = load_prompt("narrative", {})

        if show_output:
            print(f"\n--- test_narrative_contains_report ---")
            print(f"prompt length={len(result)} chars")
            print(f"first 300 chars:\n{result[:300]}")

        assert "risk assessment report" in result.lower() or "report" in result.lower()

    def test_missing_variables_no_keyerror(self):
        """Missing variables should resolve to empty string, not raise KeyError."""
        result = load_prompt("research", {})
        assert isinstance(result, str)
        assert len(result) > 0
        # The {supplier_name} placeholder should be gone (replaced with "")
        assert "{supplier_name}" not in result

    def test_research_prompt_nonempty(self, show_output):
        result = load_prompt("research", {
            "supplier_name": "Acme",
            "supplier_country": "BD",
            "supplier_sector": "textiles",
        })

        if show_output:
            print(f"\n--- test_research_prompt_nonempty ---")
            print(f"prompt length={len(result)} chars")

        assert len(result) > 100  # Prompt should be substantial


# ---------------------------------------------------------------------------
# Sub-agent prompt template tests
# ---------------------------------------------------------------------------

class TestIdentityPrompt:
    def test_load_identity_prompt(self, show_output):
        """Identity template loads and substitutes variables."""
        result = load_prompt("identity", {
            "supplier_name": "TestCorp",
            "supplier_country": "US",
            "supplier_sector": "Tech",
            "existing_findings_summary": "LEI found. OpenSanctions screened.",
            "disambiguation_mode": "top_match_wins",
            "disambiguation_score_margin": "5",
        })
        if show_output:
            print(f"\n--- test_load_identity_prompt ---")
            print(f"prompt length={len(result)} chars")
            print(f"first 400 chars:\n{result[:400]}")
        assert "TestCorp" in result
        assert "US" in result
        assert "Tech" in result
        assert "LEI found" in result
        assert "top_match_wins" in result
        assert "{supplier_name}" not in result
        assert "{disambiguation_mode}" not in result


class TestAdverseMediaPrompt:
    def test_load_adverse_media_prompt(self, show_output):
        """Adverse media template loads and substitutes variables."""
        result = load_prompt("adverse_media", {
            "supplier_name": "TestCorp",
            "supplier_country": "BD",
            "supplier_sector": "Textiles",
            "existing_findings_summary": "Country indices done.",
        })
        if show_output:
            print(f"\n--- test_load_adverse_media_prompt ---")
            print(f"prompt length={len(result)} chars")
            print(f"first 400 chars:\n{result[:400]}")
        assert "TestCorp" in result
        assert "BD" in result
        assert "Country indices done." in result
        assert "T3_ALLEGATION" in result
        assert "T4_INCIDENT" in result
        assert "T5_CORRUPTION" in result


class TestDisclosurePrompt:
    def test_load_disclosure_prompt(self, show_output):
        """Disclosure template loads and substitutes variables."""
        result = load_prompt("disclosure", {
            "supplier_name": "TestCorp",
            "supplier_country": "GB",
            "supplier_sector": "Mining",
            "existing_findings_summary": "Identity verified.",
        })
        if show_output:
            print(f"\n--- test_load_disclosure_prompt ---")
            print(f"prompt length={len(result)} chars")
            print(f"first 400 chars:\n{result[:400]}")
        assert "TestCorp" in result
        assert "GB" in result
        assert "Identity verified." in result
        assert "T7_NO_POLICY" in result
        assert "T7_NO_STATEMENT" in result
        assert "T3_MITIGATING" in result


class TestGapFillerPrompt:
    def test_load_gap_filler_prompt(self, show_output):
        """Gap filler template loads with research_gaps substitution."""
        result = load_prompt("gap_filler", {
            "supplier_name": "TestCorp",
            "supplier_country": "CN",
            "supplier_sector": "Manufacturing",
            "existing_findings_summary": "Partial findings available.",
            "research_gaps": "- T7 (Disclosure & Transparency): T7_NO_AUDIT\n- T4 (Environment): T4_PERMITS",
        })
        if show_output:
            print(f"\n--- test_load_gap_filler_prompt ---")
            print(f"prompt length={len(result)} chars")
            print(f"first 500 chars:\n{result[:500]}")
        assert "TestCorp" in result
        assert "CN" in result
        assert "Partial findings available." in result
        assert "T7_NO_AUDIT" in result
        assert "T4_PERMITS" in result


class TestPromptConstraints:
    """All new prompts must have scope constraints, stop conditions, and pre-compute awareness."""

    _NEW_AGENT_KEYS = ["identity", "adverse_media", "disclosure", "gap_filler"]
    _PROMPTS_PATH = PathSettings().config_dir / "prompts.json"

    def test_all_prompts_have_scope_constraints(self, show_output):
        """Each new prompt contains 'YOUR SCOPE' or 'SCOPE'."""
        data = json.loads(self._PROMPTS_PATH.read_text())
        for key in self._NEW_AGENT_KEYS:
            text = data[key]["system"]
            has_scope = "YOUR SCOPE" in text or "SCOPE" in text
            if show_output:
                print(f"\n  {key}: has scope constraint = {has_scope}")
            assert has_scope, f"Prompt '{key}' missing scope constraints"

    def test_all_prompts_have_stop_condition(self, show_output):
        """Each new prompt contains 'STOP CONDITION'."""
        data = json.loads(self._PROMPTS_PATH.read_text())
        for key in self._NEW_AGENT_KEYS:
            text = data[key]["system"]
            has_stop = "STOP CONDITION" in text
            if show_output:
                print(f"\n  {key}: has stop condition = {has_stop}")
            assert has_stop, f"Prompt '{key}' missing STOP CONDITION"

    def test_all_prompts_have_precompute_awareness(self, show_output):
        """Each new prompt contains 'already done' indicating pre-compute awareness."""
        data = json.loads(self._PROMPTS_PATH.read_text())
        for key in self._NEW_AGENT_KEYS:
            text = data[key]["system"]
            has_precompute = "already done" in text.lower()
            if show_output:
                print(f"\n  {key}: has pre-compute awareness = {has_precompute}")
            assert has_precompute, f"Prompt '{key}' missing pre-compute awareness ('already done')"


# ---------------------------------------------------------------------------
# Role definition tests
# ---------------------------------------------------------------------------


class TestAgentRoles:
    _PROMPTS_PATH = PathSettings().config_dir / "prompts.json"
    _ALL_AGENTS = ["research", "scoring", "narrative", "identity",
                   "adverse_media", "disclosure", "gap_filler"]

    def test_all_agents_have_role(self, show_output):
        """Every agent prompt starts with a ROLE: statement."""
        data = json.loads(self._PROMPTS_PATH.read_text())
        for key in self._ALL_AGENTS:
            text = data[key]["system"]
            starts_with_role = text.startswith("ROLE:")
            if show_output:
                # Show first 120 chars of each prompt
                print(f"\n  {key}: {text[:120]!r}")
            assert starts_with_role, f"Prompt '{key}' does not start with ROLE:"

    def test_role_precedes_goal(self, show_output):
        """ROLE: appears before GOAL: in every prompt."""
        data = json.loads(self._PROMPTS_PATH.read_text())
        for key in self._ALL_AGENTS:
            text = data[key]["system"]
            role_pos = text.find("ROLE:")
            goal_pos = text.find("GOAL:")
            if show_output:
                print(f"\n  {key}: ROLE at {role_pos}, GOAL at {goal_pos}")
            assert role_pos >= 0, f"Prompt '{key}' missing ROLE:"
            assert goal_pos > role_pos, f"Prompt '{key}' has GOAL before ROLE"

    def test_roles_are_distinct(self, show_output):
        """Each agent has a unique role description (no copy-paste)."""
        data = json.loads(self._PROMPTS_PATH.read_text())
        roles = {}
        for key in self._ALL_AGENTS:
            text = data[key]["system"]
            # Extract role text between "ROLE: " and "\n\n"
            role_line = text.split("\n\n")[0].removeprefix("ROLE: ")
            roles[key] = role_line

        if show_output:
            for key, role in roles.items():
                print(f"\n  {key}: {role[:80]}")

        unique_roles = set(roles.values())
        assert len(unique_roles) == len(self._ALL_AGENTS), (
            "Duplicate role definitions found"
        )
