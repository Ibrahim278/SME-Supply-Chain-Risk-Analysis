"""Tests for auto_map_indicators in srmf/tools/findings.py."""
from __future__ import annotations

import pytest

from srmf.tools.findings import auto_map_indicators
from srmf.tools.models import FindingRecord


def _make_finding(**overrides) -> FindingRecord:
    """Create a minimal FindingRecord with overrides."""
    defaults = {
        "finding_id": "test_1",
        "source_id": "test",
        "source_tier": 1,
        "source_type": "api",
        "theme_tags": ["T1"],
        "category": "identity",
        "summary": "test finding",
        "raw_data": {},
        "confidence": 1.0,
        "timestamp": "2026-01-01T00:00:00Z",
        "status": "confirmed",
    }
    defaults.update(overrides)
    return FindingRecord(**defaults)


class TestLLMProvidedPreserved:
    """LLM-provided indicator_ids are never overwritten."""

    def test_preserves_existing_ids(self, show_output):
        finding = _make_finding(
            source_id="cpi",
            indicator_ids=["CUSTOM_ID"],
            raw_data={"cpi_score": 77},
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["CUSTOM_ID"]
        if show_output:
            print(f"Preserved: {result.indicator_ids}")

    def test_preserves_empty_list_only_when_truly_empty(self, show_output):
        """Empty list triggers auto-mapping."""
        finding = _make_finding(
            source_id="cpi",
            indicator_ids=[],
            raw_data={"cpi_score": 77},
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T5_CPI_INVERT", "T6_CPI"]
        if show_output:
            print(f"Auto-mapped: {result.indicator_ids}")


class TestSimpleMappings:
    """Sources with straightforward 1:N indicator mappings."""

    def test_cpi(self, show_output):
        finding = _make_finding(source_id="cpi", raw_data={"cpi_score": 77})
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T5_CPI_INVERT", "T6_CPI"]
        if show_output:
            print(f"CPI: {result.indicator_ids}")

    def test_epi(self, show_output):
        finding = _make_finding(source_id="epi", raw_data={"epi_score": 74.5})
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T4_LOW_EPI"]
        if show_output:
            print(f"EPI: {result.indicator_ids}")

    def test_ilab(self, show_output):
        finding = _make_finding(source_id="ilab", category="forced_labor")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T3_ILAB_HIT", "T6_ILAB_PAIR"]
        if show_output:
            print(f"ILAB: {result.indicator_ids}")

    def test_uflpa(self, show_output):
        finding = _make_finding(source_id="uflpa", category="forced_labor")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T3_UFLPA"]
        if show_output:
            print(f"UFLPA: {result.indicator_ids}")

    def test_tip(self, show_output):
        finding = _make_finding(source_id="tip", raw_data={"tip_tier": "Tier 1"})
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T3_TIP"]
        if show_output:
            print(f"TIP: {result.indicator_ids}")

    def test_ituc(self, show_output):
        finding = _make_finding(source_id="ituc", raw_data={"ituc_rating": "1"})
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T6_ITUC"]
        if show_output:
            print(f"ITUC: {result.indicator_ids}")

    def test_gsi(self, show_output):
        finding = _make_finding(source_id="gsi", raw_data={"gsi_prevalence": 2.5})
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T6_GSI"]
        if show_output:
            print(f"GSI: {result.indicator_ids}")


class TestRawKeyMappings:
    """Sources where indicator depends on which raw_data keys are present."""

    def test_individual_country_index_epi(self, show_output):
        finding = _make_finding(source_id="epi", raw_data={"epi_score": 74.5})
        result = auto_map_indicators(finding)
        assert set(result.indicator_ids) == {"T4_LOW_EPI"}
        if show_output:
            print(f"EPI: {result.indicator_ids}")

    def test_individual_country_index_ituc(self, show_output):
        finding = _make_finding(source_id="ituc", raw_data={"ituc_rating": "1"})
        result = auto_map_indicators(finding)
        assert set(result.indicator_ids) == {"T6_ITUC"}
        if show_output:
            print(f"ITUC: {result.indicator_ids}")

    def test_individual_country_index_gsi(self, show_output):
        finding = _make_finding(source_id="gsi", raw_data={"gsi_prevalence": 2.5})
        result = auto_map_indicators(finding)
        assert set(result.indicator_ids) == {"T6_GSI"}
        if show_output:
            print(f"GSI: {result.indicator_ids}")

    def test_individual_country_index_tip(self, show_output):
        finding = _make_finding(source_id="tip", raw_data={"tip_tier": "Tier 1"})
        result = auto_map_indicators(finding)
        assert set(result.indicator_ids) == {"T3_TIP"}
        if show_output:
            print(f"TIP: {result.indicator_ids}")

    def test_worldbank_esg_both(self, show_output):
        finding = _make_finding(
            source_id="worldbank_esg",
            raw_data={"wgi_avg": 1.5, "child_labor_rate": 5.2},
        )
        result = auto_map_indicators(finding)
        assert set(result.indicator_ids) == {"T5_WGI_LOW", "T6_CHILD_LABOR"}
        if show_output:
            print(f"WB ESG (both): {result.indicator_ids}")

    def test_worldbank_esg_wgi_only(self, show_output):
        finding = _make_finding(
            source_id="worldbank_esg",
            raw_data={"wgi_avg": 1.5},
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T5_WGI_LOW"]
        if show_output:
            print(f"WB ESG (WGI only): {result.indicator_ids}")

    def test_worldbank_esg_child_labor_none(self, show_output):
        """child_labor_rate present but None should not map."""
        finding = _make_finding(
            source_id="worldbank_esg",
            raw_data={"wgi_avg": 1.5, "child_labor_rate": None},
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T5_WGI_LOW"]
        if show_output:
            print(f"WB ESG (child_labor=None): {result.indicator_ids}")


class TestGleif:
    """GLEIF-specific mapping logic."""

    def test_lei_found(self, show_output):
        finding = _make_finding(
            source_id="gleif",
            status="confirmed",
            raw_data={"lei": "529900QBVWXMWANH7H45"},
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T1_CLEAR"]
        if show_output:
            print(f"GLEIF found: {result.indicator_ids}")

    def test_lei_not_found(self, show_output):
        finding = _make_finding(
            source_id="gleif",
            status="negative",
            raw_data={},
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T1_NO_LEI"]
        if show_output:
            print(f"GLEIF not found: {result.indicator_ids}")


class TestOpenCorporates:
    """OpenCorporates mapping."""

    def test_found(self, show_output):
        finding = _make_finding(source_id="opencorporates", status="confirmed")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T1_CLEAR"]
        if show_output:
            print(f"OC found: {result.indicator_ids}")

    def test_not_found(self, show_output):
        finding = _make_finding(source_id="opencorporates", status="negative")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T1_NO_REGISTRY"]
        if show_output:
            print(f"OC not found: {result.indicator_ids}")


class TestOpenSanctions:
    """OpenSanctions screening match mapping."""

    def test_sanctions_confirmed(self, show_output):
        finding = _make_finding(
            source_id="opensanctions",
            category="sanctions",
            status="confirmed",
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T2_FUZZY_HIGH"]
        if show_output:
            print(f"OpenSanctions sanctions confirmed: {result.indicator_ids}")

    def test_sanctions_review(self, show_output):
        finding = _make_finding(
            source_id="opensanctions",
            category="sanctions",
            status="needs_review",
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T2_FUZZY_PARTIAL"]
        if show_output:
            print(f"OpenSanctions sanctions review: {result.indicator_ids}")

    def test_pep(self, show_output):
        finding = _make_finding(source_id="opensanctions", category="pep")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T1_PEP_HIT"]
        if show_output:
            print(f"OpenSanctions PEP: {result.indicator_ids}")

    def test_interpol(self, show_output):
        finding = _make_finding(source_id="opensanctions", category="interpol")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T1_INTERPOL"]
        if show_output:
            print(f"OpenSanctions INTERPOL: {result.indicator_ids}")

    def test_watchlist(self, show_output):
        finding = _make_finding(
            source_id="opensanctions",
            category="watchlist",
            status="confirmed",
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T2_FUZZY_HIGH"]
        if show_output:
            print(f"OpenSanctions watchlist: {result.indicator_ids}")

    def test_uflpa_dataset_adds_t3_uflpa(self, show_output):
        """OpenSanctions match with us_dhs_uflpa dataset gets T3_UFLPA indicator."""
        finding = _make_finding(
            source_id="opensanctions",
            category="sanctions",
            status="needs_review",
            raw_data={"datasets": ["us_dhs_uflpa", "us_trade_csl", "us_cbp_forced_labor"]},
        )
        result = auto_map_indicators(finding)
        if show_output:
            print(f"OpenSanctions UFLPA datasets: {result.indicator_ids}")
        assert "T2_FUZZY_PARTIAL" in result.indicator_ids
        assert "T3_UFLPA" in result.indicator_ids
        assert "T2_BIS" in result.indicator_ids

    def test_mdb_dataset_adds_t2_mdb(self, show_output):
        """OpenSanctions match with worldbank_debarred dataset gets T2_MDB indicator."""
        finding = _make_finding(
            source_id="opensanctions",
            category="sanctions",
            status="confirmed",
            raw_data={"datasets": ["worldbank_debarred"]},
        )
        result = auto_map_indicators(finding)
        if show_output:
            print(f"OpenSanctions MDB dataset: {result.indicator_ids}")
        assert "T2_FUZZY_HIGH" in result.indicator_ids
        assert "T2_MDB" in result.indicator_ids

    def test_ofac_dataset_adds_t2_sanctions(self, show_output):
        """OpenSanctions match with us_ofac_sdn dataset gets T2_SANCTIONS indicator."""
        finding = _make_finding(
            source_id="opensanctions",
            category="sanctions",
            status="confirmed",
            raw_data={"datasets": ["us_ofac_sdn"]},
        )
        result = auto_map_indicators(finding)
        if show_output:
            print(f"OpenSanctions OFAC dataset: {result.indicator_ids}")
        assert "T2_FUZZY_HIGH" in result.indicator_ids
        assert "T2_SANCTIONS" in result.indicator_ids

    def test_pep_dataset_wildcard(self, show_output):
        """OpenSanctions match with *_peps dataset gets T1_PEP_HIT indicator."""
        finding = _make_finding(
            source_id="opensanctions",
            category="sanctions",
            status="needs_review",
            raw_data={"datasets": ["ru_peps"]},
        )
        result = auto_map_indicators(finding)
        if show_output:
            print(f"OpenSanctions PEP wildcard: {result.indicator_ids}")
        assert "T1_PEP_HIT" in result.indicator_ids

    def test_no_datasets_falls_back_to_category(self, show_output):
        """OpenSanctions match without datasets in raw_data uses category-only mapping."""
        finding = _make_finding(
            source_id="opensanctions",
            category="sanctions",
            status="confirmed",
            raw_data={},
        )
        result = auto_map_indicators(finding)
        if show_output:
            print(f"OpenSanctions no datasets: {result.indicator_ids}")
        assert result.indicator_ids == ["T2_FUZZY_HIGH"]

    def test_extends_preset_indicator_ids(self, show_output):
        """Pre-set indicator_ids (from pre_compute) are extended with dataset indicators."""
        finding = _make_finding(
            source_id="opensanctions",
            category="sanctions",
            status="needs_review",
            indicator_ids=["T2_FUZZY_PARTIAL"],
            raw_data={"datasets": ["us_dhs_uflpa", "us_cbp_forced_labor"]},
        )
        result = auto_map_indicators(finding)
        if show_output:
            print(f"Extended preset ids: {result.indicator_ids}")
        assert "T2_FUZZY_PARTIAL" in result.indicator_ids
        assert "T3_UFLPA" in result.indicator_ids

    def test_extends_preset_does_not_duplicate(self, show_output):
        """Extending pre-set ids does not duplicate existing indicators."""
        finding = _make_finding(
            source_id="opensanctions",
            category="sanctions",
            status="confirmed",
            indicator_ids=["T2_FUZZY_HIGH"],
            raw_data={"datasets": ["us_ofac_sdn"]},
        )
        result = auto_map_indicators(finding)
        if show_output:
            print(f"No dupes after extend: {result.indicator_ids}")
        assert result.indicator_ids.count("T2_FUZZY_HIGH") == 1
        assert "T2_SANCTIONS" in result.indicator_ids

    def test_non_opensanctions_preset_still_preserved(self, show_output):
        """Non-opensanctions sources with pre-set ids are still preserved (not extended)."""
        finding = _make_finding(
            source_id="cpi",
            indicator_ids=["CUSTOM"],
            raw_data={"cpi_score": 77},
        )
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["CUSTOM"]
        if show_output:
            print(f"Non-opensanctions preserved: {result.indicator_ids}")

    def test_no_duplicate_indicators(self, show_output):
        """Dataset mapping does not duplicate category-derived indicators."""
        finding = _make_finding(
            source_id="opensanctions",
            category="interpol",
            status="confirmed",
            raw_data={"datasets": ["interpol_red_notices"]},
        )
        result = auto_map_indicators(finding)
        if show_output:
            print(f"OpenSanctions interpol no dupes: {result.indicator_ids}")
        assert result.indicator_ids.count("T1_INTERPOL") == 1


class TestSanctionsFiles:
    """XML sanctions file mappings."""

    @pytest.mark.parametrize("source_id", ["ofac_xml", "un_xml", "eu_xml", "uk_xml"])
    def test_confirmed_match(self, source_id, show_output):
        finding = _make_finding(source_id=source_id, status="confirmed", category="sanctions")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T2_EXACT_MATCH"]
        if show_output:
            print(f"{source_id} confirmed: {result.indicator_ids}")

    @pytest.mark.parametrize("source_id", ["ofac_xml", "un_xml", "eu_xml", "uk_xml"])
    def test_fuzzy_match(self, source_id, show_output):
        finding = _make_finding(source_id=source_id, status="needs_review", category="sanctions")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T2_FUZZY_HIGH"]
        if show_output:
            print(f"{source_id} fuzzy: {result.indicator_ids}")


class TestModernSlavery:
    """Modern slavery statement mappings."""

    def test_no_statement(self, show_output):
        finding = _make_finding(source_id="modern_slavery_uk", status="negative")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T7_NO_STATEMENT"]
        if show_output:
            print(f"MSA negative: {result.indicator_ids}")

    def test_statement_found(self, show_output):
        finding = _make_finding(source_id="modern_slavery_au", status="confirmed")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T7_FULL_DISCLOSURE"]
        if show_output:
            print(f"MSA found: {result.indicator_ids}")

    def test_ca_variant(self, show_output):
        finding = _make_finding(source_id="modern_slavery_ca", status="negative")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == ["T7_NO_STATEMENT"]
        if show_output:
            print(f"MSA CA negative: {result.indicator_ids}")


class TestUnknownSources:
    """Unknown/web sources get no auto-mapping."""

    def test_web_source(self, show_output):
        finding = _make_finding(source_id="web", source_type="web_scrape")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == []
        if show_output:
            print(f"Web source: {result.indicator_ids}")

    def test_brightdata(self, show_output):
        finding = _make_finding(source_id="web", source_type="web_search")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == []
        if show_output:
            print(f"Brightdata: {result.indicator_ids}")

    def test_unmapped_source(self, show_output):
        """Valid source_id with no indicator mapping returns empty."""
        finding = _make_finding(source_id="sanctions_files")
        result = auto_map_indicators(finding)
        assert result.indicator_ids == []
        if show_output:
            print(f"Unmapped: {result.indicator_ids}")
