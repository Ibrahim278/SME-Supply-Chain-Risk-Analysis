"""Tests for store accessor classes: WgiIndex, ChildLaborIndex, UflpaData."""
from __future__ import annotations

import pytest

from srmf.interfaces import ReferenceDataProvider
from srmf.models import WgiIndex, ChildLaborIndex, UflpaData


# --- WgiIndex fixtures ---

WGI_FIXTURE = {
    "BD": {
        "latest_year": 2023,
        "wgi_avg": -0.816259,
        "indicators": {
            "control_of_corruption": {"2022": -1.1, "2023": -1.05},
            "government_effectiveness": {"2022": -0.8, "2023": -0.75},
            "political_stability": {"2022": -1.0, "2023": -0.95},
            "rule_of_law": {"2022": -0.7, "2023": -0.65},
            "regulatory_quality": {"2022": -0.9, "2023": -0.85},
            "voice_and_accountability": {"2022": -0.6, "2023": -0.55},
        },
    },
    "DK": {
        "latest_year": 2023,
        "wgi_avg": 1.8,
        "indicators": {
            "control_of_corruption": {"2023": 2.2},
            "government_effectiveness": {"2023": 1.9},
            "political_stability": {"2023": 1.0},
            "rule_of_law": {"2023": 2.0},
            "regulatory_quality": {"2023": 1.7},
            "voice_and_accountability": {"2023": 1.5},
        },
    },
}


# --- ChildLaborIndex fixtures ---

CL_FIXTURE = {
    "BD": {"latest_year": 2013, "rate": 5.002084, "all_years": {"2003": 17.5, "2013": 5.002084}},
    "AF": {"latest_year": 2011, "rate": 9.3, "all_years": {"2011": 9.3}},
}


# --- UflpaData fixtures ---

UFLPA_FIXTURE = [
    {"name": "Hoshine Silicon Industry Co., Ltd.", "aliases": ["Hoshine Silicon", "Hesheng"], "added": "2022-06-21", "basis": "UFLPA Strategy"},
    {"name": "Xinjiang Junggar Cotton", "aliases": [], "added": "2022-06-21", "basis": "UFLPA Strategy"},
]


# ---- WgiIndex tests ----

class TestWgiIndex:
    def test_country_found(self, show_output):
        idx = WgiIndex(WGI_FIXTURE)
        result = idx.country("BD")

        if show_output:
            print(f"\n--- test_country_found ---")
            print(f"result: {result}")

        assert result is not None
        assert result["wgi_avg"] == -0.816259

    def test_country_not_found(self, show_output):
        idx = WgiIndex(WGI_FIXTURE)
        result = idx.country("XX")

        if show_output:
            print(f"\n--- test_country_not_found ---")
            print(f"result: {result}")

        assert result is None

    def test_wgi_avg(self, show_output):
        idx = WgiIndex(WGI_FIXTURE)
        avg = idx.wgi_avg("BD")

        if show_output:
            print(f"\n--- test_wgi_avg ---")
            print(f"wgi_avg('BD'): {avg}")

        assert avg == pytest.approx(-0.816259)

    def test_wgi_avg_missing(self, show_output):
        idx = WgiIndex(WGI_FIXTURE)
        avg = idx.wgi_avg("XX")

        if show_output:
            print(f"\n--- test_wgi_avg_missing ---")
            print(f"wgi_avg('XX'): {avg}")

        assert avg is None

    def test_latest_values(self, show_output):
        idx = WgiIndex(WGI_FIXTURE)
        vals = idx.latest_values("BD")

        if show_output:
            print(f"\n--- test_latest_values ---")
            print(f"latest_values('BD'): {vals}")

        assert vals is not None
        assert len(vals) == 6
        assert vals["control_of_corruption"] == pytest.approx(-1.05)
        assert vals["voice_and_accountability"] == pytest.approx(-0.55)

    def test_latest_values_missing(self, show_output):
        idx = WgiIndex(WGI_FIXTURE)
        vals = idx.latest_values("XX")

        if show_output:
            print(f"\n--- test_latest_values_missing ---")
            print(f"latest_values('XX'): {vals}")

        assert vals is None


# ---- ChildLaborIndex tests ----

class TestChildLaborIndex:
    def test_rate_found(self, show_output):
        idx = ChildLaborIndex(CL_FIXTURE)
        rate = idx.rate("BD")

        if show_output:
            print(f"\n--- test_rate_found ---")
            print(f"rate('BD'): {rate}")

        assert rate == pytest.approx(5.002084)

    def test_rate_missing(self, show_output):
        idx = ChildLaborIndex(CL_FIXTURE)
        rate = idx.rate("XX")

        if show_output:
            print(f"\n--- test_rate_missing ---")
            print(f"rate('XX'): {rate}")

        assert rate is None

    def test_latest_year(self, show_output):
        idx = ChildLaborIndex(CL_FIXTURE)
        year = idx.latest_year("BD")

        if show_output:
            print(f"\n--- test_latest_year ---")
            print(f"latest_year('BD'): {year}")

        assert year == 2013

    def test_latest_year_missing(self, show_output):
        idx = ChildLaborIndex(CL_FIXTURE)
        year = idx.latest_year("XX")

        if show_output:
            print(f"\n--- test_latest_year_missing ---")
            print(f"latest_year('XX'): {year}")

        assert year is None

    def test_country(self, show_output):
        idx = ChildLaborIndex(CL_FIXTURE)
        c = idx.country("AF")

        if show_output:
            print(f"\n--- test_country ---")
            print(f"country('AF'): {c}")

        assert c is not None
        assert c["rate"] == 9.3


# ---- UflpaData tests ----

class TestUflpaData:
    def test_entities(self, show_output):
        ud = UflpaData(UFLPA_FIXTURE)
        entities = ud.entities()

        if show_output:
            print(f"\n--- test_entities ---")
            print(f"entity count: {len(entities)}")
            for e in entities:
                print(f"  {e['name']}")

        assert len(entities) == 2

    def test_names_includes_aliases(self, show_output):
        ud = UflpaData(UFLPA_FIXTURE)
        names = ud.names()

        if show_output:
            print(f"\n--- test_names_includes_aliases ---")
            print(f"names count: {len(names)}")
            for name_str, _ in names:
                print(f"  {name_str}")

        # 2 primary names + 2 aliases from first entity + 0 from second = 4 tuples
        assert len(names) == 4
        name_strings = [n for n, _ in names]
        assert "Hoshine Silicon Industry Co., Ltd." in name_strings
        assert "Hoshine Silicon" in name_strings
        assert "Hesheng" in name_strings
        assert "Xinjiang Junggar Cotton" in name_strings

    def test_names_tuple_has_entity_dict(self, show_output):
        ud = UflpaData(UFLPA_FIXTURE)
        names = ud.names()

        if show_output:
            print(f"\n--- test_names_tuple_has_entity_dict ---")
            for name_str, entity_dict in names:
                print(f"  {name_str!r}: keys={list(entity_dict.keys())}")

        for name_str, entity_dict in names:
            assert "name" in entity_dict
            assert "basis" in entity_dict


# ---- ReferenceDataProvider Protocol has accessor methods ----

class TestReferenceDataProviderProtocol:
    def test_has_wgi_method(self):
        assert hasattr(ReferenceDataProvider, "wgi")

    def test_has_child_labor_method(self):
        assert hasattr(ReferenceDataProvider, "child_labor")

    def test_has_uflpa_method(self):
        assert hasattr(ReferenceDataProvider, "uflpa")
