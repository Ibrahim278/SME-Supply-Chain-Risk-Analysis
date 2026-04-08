"""Tests for EntityProfile model and country resolution helpers."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from srmf.models import EntityProfile, SubsidiaryRecord
from srmf.entity import country_iso3, country_name_to_iso2
from srmf.tools.models import PersonRecord


class TestEntityProfileDefaults:
    """EntityProfile constructs with sensible defaults."""

    def test_constructs_with_all_none_defaults(self):
        ep = EntityProfile()
        assert ep.legal_name is None
        assert ep.registered_country is None
        assert ep.registered_country_iso3 is None
        assert ep.lei is None
        assert ep.registry_id is None
        assert ep.registry_found is None
        assert ep.resolution_depth is None
        assert ep.parent_lei is None
        assert ep.parent_name is None
        assert ep.bo_disclosure_expected is None
        assert ep.shell_risk is None
        # New enrichment fields
        assert ep.entity_type is None
        assert ep.sector is None
        assert ep.ticker is None
        assert ep.cik is None
        assert ep.hq_country is None
        assert ep.hq_address is None
        assert ep.incorporation_jurisdiction is None
        assert ep.board_size is None
        assert ep.executive_officers_count is None
        assert ep.source is None
        assert ep.last_updated is None

    def test_constructs_with_empty_list_defaults(self):
        ep = EntityProfile()
        assert ep.directors == []
        assert ep.beneficial_owners == []
        assert ep.sanctions_hits == []
        assert ep.pep_hits == []
        assert ep.subsidiaries == []

    def test_sets_fields_correctly(self):
        ep = EntityProfile(
            legal_name="Acme",
            registered_country="BD",
            lei="1234",
        )
        assert ep.legal_name == "Acme"
        assert ep.registered_country == "BD"
        assert ep.lei == "1234"


class TestEntityProfileEnrichment:
    """EntityProfile accepts enrichment fields set by the identity agent."""

    def test_entity_type_and_ticker(self):
        ep = EntityProfile(
            legal_name="Nike Inc",
            entity_type="Public Company",
            ticker="NKE",
            cik="0000320187",
        )
        assert ep.entity_type == "Public Company"
        assert ep.ticker == "NKE"
        assert ep.cik == "0000320187"

    def test_hq_fields(self):
        ep = EntityProfile(
            legal_name="Nike Inc",
            hq_country="US",
            hq_address="One Bowerman Drive, Beaverton, Oregon 97005",
            incorporation_jurisdiction="Oregon, USA",
        )
        assert ep.hq_country == "US"
        assert ep.hq_address == "One Bowerman Drive, Beaverton, Oregon 97005"
        assert ep.incorporation_jurisdiction == "Oregon, USA"

    def test_governance_counts(self):
        ep = EntityProfile(board_size=13, executive_officers_count=7)
        assert ep.board_size == 13
        assert ep.executive_officers_count == 7

    def test_source_and_last_updated(self):
        ep = EntityProfile(
            source="SEC 10-K, MarketScreener",
            last_updated="2026-03-31",
        )
        assert ep.source == "SEC 10-K, MarketScreener"
        assert ep.last_updated == "2026-03-31"


class TestSubsidiaryRecord:
    """SubsidiaryRecord models in-country subsidiary entities."""

    def test_minimal_subsidiary(self):
        sub = SubsidiaryRecord(name="Nike Vietnam LLC")
        assert sub.name == "Nike Vietnam LLC"
        assert sub.entity_type is None
        assert sub.officers == []

    def test_full_subsidiary(self):
        sub = SubsidiaryRecord(
            name="Nike Vietnam Limited Liability Company",
            entity_type="100% Foreign-Owned Subsidiary",
            country="VN",
            address="235 Dong Khoi Street, District 1, HCMC",
            phone="+84 28 3829 8172",
            officers=["Ms. Ernie Rustam (General Manager)", "Giang Vu (Director)"],
            source="AmCham Vietnam",
        )
        assert sub.country == "VN"
        assert len(sub.officers) == 2
        assert sub.source == "AmCham Vietnam"

    def test_rejects_extra_fields(self):
        with pytest.raises(ValidationError):
            SubsidiaryRecord(name="Test", unknown_field="bad")


class TestEntityProfileSubsidiaries:
    """EntityProfile accepts SubsidiaryRecord list."""

    def test_single_subsidiary(self):
        sub = SubsidiaryRecord(
            name="Nike Vietnam LLC",
            entity_type="Foreign Subsidiary",
            country="VN",
        )
        ep = EntityProfile(
            legal_name="Nike Inc",
            registered_country="VN",
            subsidiaries=[sub],
        )
        assert len(ep.subsidiaries) == 1
        assert ep.subsidiaries[0].name == "Nike Vietnam LLC"
        assert ep.subsidiaries[0].country == "VN"

    def test_multiple_subsidiaries(self):
        subs = [
            SubsidiaryRecord(name="Sub A", country="VN"),
            SubsidiaryRecord(name="Sub B", country="CN"),
        ]
        ep = EntityProfile(subsidiaries=subs)
        assert len(ep.subsidiaries) == 2

    def test_subsidiaries_from_dict(self):
        ep = EntityProfile.model_validate({
            "subsidiaries": [
                {"name": "Nike VN", "country": "VN", "officers": ["Jane Doe"]},
            ],
        })
        assert ep.subsidiaries[0].name == "Nike VN"
        assert ep.subsidiaries[0].officers == ["Jane Doe"]

    def test_bare_string_subsidiaries_coerced(self):
        """LLM emits bare strings instead of dicts — coerced to SubsidiaryRecord."""
        ep = EntityProfile.model_validate({
            "subsidiaries": [
                "Hoshine Silicon (Shanshan) Co., Ltd.",
                "Another Sub Corp",
            ],
        })
        assert ep.subsidiaries[0].name == "Hoshine Silicon (Shanshan) Co., Ltd."
        assert ep.subsidiaries[1].name == "Another Sub Corp"

    def test_mixed_string_and_dict_subsidiaries(self):
        """Mixed bare strings and dicts in subsidiaries list."""
        ep = EntityProfile.model_validate({
            "subsidiaries": [
                "Bare String Sub",
                {"name": "Dict Sub", "country": "US"},
            ],
        })
        assert ep.subsidiaries[0].name == "Bare String Sub"
        assert ep.subsidiaries[1].name == "Dict Sub"
        assert ep.subsidiaries[1].country == "US"


class TestEntityProfilePersonRecords:
    """EntityProfile accepts PersonRecord for directors and beneficial_owners."""

    def test_directors_accept_person_records(self):
        person = PersonRecord(name="Jane Doe", role="Director")
        ep = EntityProfile(directors=[person])
        assert len(ep.directors) == 1
        assert ep.directors[0].name == "Jane Doe"
        assert ep.directors[0].role == "Director"

    def test_beneficial_owners_accept_person_records(self):
        person = PersonRecord(name="John Doe", role="UBO")
        ep = EntityProfile(beneficial_owners=[person])
        assert len(ep.beneficial_owners) == 1
        assert ep.beneficial_owners[0].name == "John Doe"


class TestPersonRecordSourceRefsCoercion:
    """PersonRecord.source_refs coerces bare strings from LLM output."""

    def test_bare_string_coerced_to_list(self):
        p = PersonRecord(name="A", role="Director", source_refs="MarketScreener")
        assert p.source_refs == ["MarketScreener"]

    def test_list_of_strings_unchanged(self):
        p = PersonRecord(name="A", role="Director", source_refs=["Bloomberg", "Reuters"])
        assert p.source_refs == ["Bloomberg", "Reuters"]

    def test_empty_list_default(self):
        p = PersonRecord(name="A", role="Director")
        assert p.source_refs == []

    def test_entity_profile_with_bare_string_source_refs(self):
        """Full round-trip: EntityProfile with directors whose source_refs are bare strings."""
        ep = EntityProfile.model_validate({
            "directors": [
                {"name": "John", "role": "CEO", "source_refs": "MarketScreener"},
                {"name": "Jane", "role": "CFO", "source_refs": "Bloomberg"},
            ],
            "beneficial_owners": [
                {"name": "Bob", "role": "UBO", "source_refs": "SEC Filing"},
            ],
        })
        assert ep.directors[0].source_refs == ["MarketScreener"]
        assert ep.directors[1].source_refs == ["Bloomberg"]
        assert ep.beneficial_owners[0].source_refs == ["SEC Filing"]


class TestEntityProfileValidation:
    """EntityProfile rejects extra fields."""

    def test_rejects_extra_fields(self):
        with pytest.raises(ValidationError):
            EntityProfile(nonexistent_field="bad")

    def test_rejects_adhoc_country_prefixed_keys(self):
        with pytest.raises(ValidationError):
            EntityProfile(vietnam_entity_name="Nike VN")

    def test_rejects_entity_name_key(self):
        with pytest.raises(ValidationError):
            EntityProfile(entity_name="Nike Inc")

    def test_rejects_country_key(self):
        with pytest.raises(ValidationError):
            EntityProfile(country="US")

    def test_model_validate_rejects_unknown_keys(self):
        with pytest.raises(ValidationError):
            EntityProfile.model_validate({
                "legal_name": "Nike",
                "vietnam_phone": "+84 123",
            })


class TestCountryIso3:
    """country_iso3() converts ISO-2 to ISO-3."""

    def test_bd_returns_bgd(self):
        assert country_iso3("BD") == "BGD"

    def test_us_returns_usa(self):
        assert country_iso3("US") == "USA"

    def test_gb_returns_gbr(self):
        assert country_iso3("GB") == "GBR"

    def test_invalid_code_returns_none(self):
        assert country_iso3("ZZ") is None

    def test_case_insensitive(self):
        assert country_iso3("bd") == "BGD"


class TestCountryNameToIso2:
    """country_name_to_iso2() resolves country names to ISO-2."""

    def test_exact_match_bangladesh(self):
        assert country_name_to_iso2("Bangladesh") == "BD"

    def test_fuzzy_match_south_korea(self):
        assert country_name_to_iso2("South Korea") == "KR"

    def test_nonexistent_returns_none(self):
        assert country_name_to_iso2("Nonexistent Land") is None
