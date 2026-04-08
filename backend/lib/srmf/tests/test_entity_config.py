"""Tests for entity_config.py FrameworkIndicators loader and validation.

Covers happy path and all fail-fast validation error cases for
load_framework_indicators(), including indicator existence checks,
routing validation, and xml_list_routing key validation.
"""
from __future__ import annotations

import copy
import json
from unittest.mock import mock_open, patch

import pytest

from srmf.tools.entity_config import (
    FrameworkIndicators,
    ScreeningConfig,
    load_framework_indicators,
    reset_framework_indicators,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


# Minimal valid risk_framework.json with themes that define the indicators
# referenced by screening_roles.
_VALID_FRAMEWORK = {
    "themes": {
        "T1": {
            "indicators": [
                {"id": "T1_PEP_HIT"},
                {"id": "T1_INTERPOL"},
                {"id": "T1_CLEAR"},
            ],
        },
        "T2": {
            "indicators": [
                {"id": "T2_EXACT_MATCH"},
                {"id": "T2_FUZZY_HIGH"},
                {"id": "T2_FUZZY_PARTIAL"},
                {"id": "T2_BIS"},
                {"id": "T2_MDB"},
                {"id": "T2_CLEAR"},
            ],
        },
        "T3": {
            "indicators": [
                {"id": "T3_UFLPA"},
            ],
        },
    },
    "screening_roles": {
        "pep_indicators": ["T1_PEP_HIT"],
        "interpol_indicators": ["T1_INTERPOL"],
        "sanctions": {
            "base_indicator": "T2_SANCTIONS",
            "family_indicators": [
                "T2_SANCTIONS",
                "T2_EXACT_MATCH",
                "T2_FUZZY_HIGH",
                "T2_FUZZY_PARTIAL",
                "T2_BIS",
                "T2_MDB",
            ],
            "refinement": {
                "exact": "T2_EXACT_MATCH",
                "fuzzy_high": "T2_FUZZY_HIGH",
                "fuzzy_partial": "T2_FUZZY_PARTIAL",
            },
        },
    },
}


_VALID_SCREENING_CONFIG = ScreeningConfig(
    dataset_routing={
        "us_ofac_sdn": "T2_SANCTIONS",
        "us_bis_denied": "T2_BIS",
        "worldbank_debarred": "T2_MDB",
        "interpol_red_notices": "T1_INTERPOL",
        "us_dhs_uflpa": "T3_UFLPA",
        "*_peps": "T1_PEP_HIT",
    },
    xml_list_routing={
        "ofac": "T2_SANCTIONS",
        "un": "T2_SANCTIONS",
        "eu": "T2_SANCTIONS",
        "uk": "T2_SANCTIONS",
    },
)


@pytest.fixture(autouse=True)
def _clear_cache():
    """Clear lru_cache before and after each test."""
    reset_framework_indicators()
    yield
    reset_framework_indicators()


def _patch_loader(framework_json, screening_config=None):
    """Return a context manager that patches file read and screening config.

    Patches:
    - builtins.open to return framework_json as JSON
    - load_screening_config to return the given screening config
    """
    sc = screening_config or _VALID_SCREENING_CONFIG
    json_str = json.dumps(framework_json)
    return (
        patch("builtins.open", mock_open(read_data=json_str)),
        patch(
            "srmf.tools.entity_config.load_screening_config",
            return_value=sc,
        ),
    )


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


class TestLoadFrameworkIndicatorsHappyPath:

    def test_load_framework_indicators_happy_path(self, show_output):
        """Valid config returns correct FrameworkIndicators with all fields."""
        open_patch, sc_patch = _patch_loader(_VALID_FRAMEWORK)
        with open_patch, sc_patch:
            fi = load_framework_indicators()

        if show_output:
            print(f"\n--- test_load_framework_indicators_happy_path ---")
            print(f"pep_indicators={fi.pep_indicators}")
            print(f"interpol_indicators={fi.interpol_indicators}")
            print(f"sanctions_base_indicator={fi.sanctions_base_indicator}")
            print(f"sanctions_family_indicators={fi.sanctions_family_indicators}")
            print(f"sanctions_refinement_map={fi.sanctions_refinement_map}")

        assert isinstance(fi, FrameworkIndicators)
        assert fi.pep_indicators == {"T1_PEP_HIT"}
        assert fi.interpol_indicators == {"T1_INTERPOL"}
        assert fi.sanctions_base_indicator == "T2_SANCTIONS"
        assert len(fi.sanctions_family_indicators) == 6
        assert "T2_SANCTIONS" in fi.sanctions_family_indicators
        assert "T2_EXACT_MATCH" in fi.sanctions_family_indicators
        assert fi.sanctions_refinement_map == {
            "exact": "T2_EXACT_MATCH",
            "fuzzy_high": "T2_FUZZY_HIGH",
            "fuzzy_partial": "T2_FUZZY_PARTIAL",
        }

    def test_virtual_base_not_required_in_framework(self, show_output):
        """base_indicator (T2_SANCTIONS) need not exist in theme indicator lists."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        # Confirm T2_SANCTIONS is NOT in any theme indicator list
        all_ids = set()
        for theme in fw["themes"].values():
            for ind in theme["indicators"]:
                all_ids.add(ind["id"])

        if show_output:
            print(f"\n--- test_virtual_base_not_required_in_framework ---")
            print(f"all_ids={sorted(all_ids)}")
            print(f"T2_SANCTIONS in all_ids: {'T2_SANCTIONS' in all_ids}")

        assert "T2_SANCTIONS" not in all_ids
        # Should still load successfully
        open_patch, sc_patch = _patch_loader(fw)
        with open_patch, sc_patch:
            fi = load_framework_indicators()
        assert fi.sanctions_base_indicator == "T2_SANCTIONS"

    def test_routing_to_virtual_base_allowed(self, show_output):
        """Routing values may target the virtual base_indicator."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        sc = ScreeningConfig(
            dataset_routing={"us_ofac_sdn": "T2_SANCTIONS"},
            xml_list_routing={"ofac": "T2_SANCTIONS"},
        )

        if show_output:
            print(f"\n--- test_routing_to_virtual_base_allowed ---")
            print(f"dataset_routing={sc.dataset_routing}")
            print(f"xml_list_routing={sc.xml_list_routing}")

        open_patch, sc_patch = _patch_loader(fw, screening_config=sc)
        with open_patch, sc_patch:
            fi = load_framework_indicators()
        assert fi.sanctions_base_indicator == "T2_SANCTIONS"

    def test_routing_to_real_indicator_allowed(self, show_output):
        """Routing values may target a real framework indicator directly."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        sc = ScreeningConfig(
            dataset_routing={"us_bis_denied": "T2_BIS"},
            xml_list_routing={"ofac": "T2_EXACT_MATCH"},
        )

        if show_output:
            print(f"\n--- test_routing_to_real_indicator_allowed ---")
            print(f"dataset_routing={sc.dataset_routing}")
            print(f"xml_list_routing={sc.xml_list_routing}")

        open_patch, sc_patch = _patch_loader(fw, screening_config=sc)
        with open_patch, sc_patch:
            fi = load_framework_indicators()
        assert fi is not None


# ---------------------------------------------------------------------------
# Validation error cases
# ---------------------------------------------------------------------------


class TestLoadFrameworkIndicatorsValidation:

    def test_missing_screening_roles(self, show_output):
        """Missing screening_roles raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        del fw["screening_roles"]

        if show_output:
            print(f"\n--- test_missing_screening_roles ---")
            print(f"screening_roles present: {'screening_roles' in fw}")

        open_patch, sc_patch = _patch_loader(fw)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="missing 'screening_roles'"):
                load_framework_indicators()

    def test_base_indicator_not_in_family(self, show_output):
        """base_indicator absent from family_indicators raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        fw["screening_roles"]["sanctions"]["family_indicators"] = [
            "T2_EXACT_MATCH", "T2_FUZZY_HIGH", "T2_FUZZY_PARTIAL",
            "T2_BIS", "T2_MDB",
        ]  # Removed T2_SANCTIONS

        if show_output:
            print(f"\n--- test_base_indicator_not_in_family ---")
            print(f"family={fw['screening_roles']['sanctions']['family_indicators']}")

        open_patch, sc_patch = _patch_loader(fw)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="base_indicator.*must be listed"):
                load_framework_indicators()

    def test_unknown_pep_indicator(self, show_output):
        """pep_indicators with non-existent indicator raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        fw["screening_roles"]["pep_indicators"] = ["T1_FAKE_PEP"]

        if show_output:
            print(f"\n--- test_unknown_pep_indicator ---")
            print(f"pep_indicators={fw['screening_roles']['pep_indicators']}")

        open_patch, sc_patch = _patch_loader(fw)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="pep_indicators references unknown"):
                load_framework_indicators()

    def test_unknown_interpol_indicator(self, show_output):
        """interpol_indicators with non-existent indicator raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        fw["screening_roles"]["interpol_indicators"] = ["T1_FAKE_INTERPOL"]

        if show_output:
            print(f"\n--- test_unknown_interpol_indicator ---")
            print(f"interpol_indicators={fw['screening_roles']['interpol_indicators']}")

        open_patch, sc_patch = _patch_loader(fw)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="interpol_indicators references unknown"):
                load_framework_indicators()

    def test_unknown_family_indicator(self, show_output):
        """family_indicators with non-existent indicator (not virtual base) raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        fw["screening_roles"]["sanctions"]["family_indicators"].append("T2_FAKE")

        if show_output:
            print(f"\n--- test_unknown_family_indicator ---")
            print(f"family={fw['screening_roles']['sanctions']['family_indicators']}")

        open_patch, sc_patch = _patch_loader(fw)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="family_indicators contains unknown"):
                load_framework_indicators()

    def test_refinement_target_undefined(self, show_output):
        """Refinement target not in framework indicators raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        fw["screening_roles"]["sanctions"]["refinement"]["exact"] = "T2_NONEXISTENT"

        if show_output:
            print(f"\n--- test_refinement_target_undefined ---")
            print(f"refinement.exact={fw['screening_roles']['sanctions']['refinement']['exact']}")

        open_patch, sc_patch = _patch_loader(fw)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="refinement.exact references unknown"):
                load_framework_indicators()

    def test_refinement_target_not_in_family(self, show_output):
        """Refinement target not in family_indicators raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        # Add T2_EXTRA to themes so it passes "exists in real indicators" check
        fw["themes"]["T2"]["indicators"].append({"id": "T2_EXTRA"})
        # Set refinement target to T2_EXTRA (real but not in family)
        fw["screening_roles"]["sanctions"]["refinement"]["exact"] = "T2_EXTRA"

        if show_output:
            print(f"\n--- test_refinement_target_not_in_family ---")
            print(f"refinement.exact='T2_EXTRA'")
            print(f"family={fw['screening_roles']['sanctions']['family_indicators']}")

        open_patch, sc_patch = _patch_loader(fw)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="refinement.exact target.*must also be"):
                load_framework_indicators()

    def test_dataset_routing_unknown_indicator(self, show_output):
        """dataset_routing value not real or virtual raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        sc = ScreeningConfig(
            dataset_routing={"some_list": "T2_UNKNOWN"},
            xml_list_routing={"ofac": "T2_SANCTIONS"},
        )

        if show_output:
            print(f"\n--- test_dataset_routing_unknown_indicator ---")
            print(f"dataset_routing={sc.dataset_routing}")

        open_patch, sc_patch = _patch_loader(fw, screening_config=sc)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="dataset_routing.*references unknown"):
                load_framework_indicators()

    def test_xml_routing_unknown_indicator(self, show_output):
        """xml_list_routing value not real or virtual raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        sc = ScreeningConfig(
            dataset_routing={},
            xml_list_routing={"ofac": "T2_UNKNOWN"},
        )

        if show_output:
            print(f"\n--- test_xml_routing_unknown_indicator ---")
            print(f"xml_list_routing={sc.xml_list_routing}")

        open_patch, sc_patch = _patch_loader(fw, screening_config=sc)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="xml_list_routing.*references unknown"):
                load_framework_indicators()

    def test_xml_routing_invalid_key(self, show_output):
        """xml_list_routing key not in {ofac, un, eu, uk} raises ValueError."""
        fw = copy.deepcopy(_VALID_FRAMEWORK)
        sc = ScreeningConfig(
            dataset_routing={},
            xml_list_routing={"ofac": "T2_SANCTIONS", "invalid_list": "T2_SANCTIONS"},
        )

        if show_output:
            print(f"\n--- test_xml_routing_invalid_key ---")
            print(f"xml_list_routing keys={list(sc.xml_list_routing.keys())}")

        open_patch, sc_patch = _patch_loader(fw, screening_config=sc)
        with open_patch, sc_patch:
            with pytest.raises(ValueError, match="xml_list_routing contains invalid key"):
                load_framework_indicators()
