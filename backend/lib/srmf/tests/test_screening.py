"""Tests for ScreenEntityTool -- sanctions/PEP screening orchestrator.

Covers dataset routing, score classification, fuzzy match capping,
XML fallback, person screening, dedup, and summary computation.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from srmf.tools.base import ToolResult
from srmf.tools.entity_config import (
    EntityResolutionConfig,
    FrameworkIndicators,
    PepThresholds,
    ScreeningConfig,
    Thresholds,
)
from srmf.tools.models import (
    PersonScreeningRequest,
    SanctionsMatch,
    ScreenEntityData,
    ScreenEntityInput,
    ScreenEntityMatch,
    ScreenEntitySummary,
    ScreenSanctionsFilesData,
    OpenSanctionsMatch,
    OpenSanctionsMatchData,
)
from srmf.tools.screening import (
    ScreenEntityTool,
    classify_match,
    resolve_indicator,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ROUTING = {
    "us_ofac_sdn": "T2_SANCTIONS",
    "un_sc_sanctions": "T2_SANCTIONS",
    "eu_fsf": "T2_SANCTIONS",
    "gb_fcdo_sanctions": "T2_SANCTIONS",
    "us_bis_denied": "T2_BIS",
    "us_trade_csl": "T2_BIS",
    "worldbank_debarred": "T2_MDB",
    "us_sam_exclusions": "T2_MDB",
    "interpol_red_notices": "T1_INTERPOL",
    "us_dhs_uflpa": "T3_UFLPA",
    "*_peps": "T1_PEP_HIT",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


XML_LIST_ROUTING = {
    "ofac": "T2_SANCTIONS",
    "un": "T2_SANCTIONS",
    "eu": "T2_SANCTIONS",
    "uk": "T2_SANCTIONS",
}


def _make_screening_config(**overrides):
    defaults = {
        "pep_thresholds": PepThresholds(),
        "sanctions_dedup": "per_list",
        "dataset_routing": ROUTING,
        "xml_fuzzy_threshold": 85,
        "xml_list_routing": XML_LIST_ROUTING,
    }
    defaults.update(overrides)
    return ScreeningConfig(**defaults)


def _make_framework_indicators(**overrides):
    """Build a FrameworkIndicators matching production config defaults."""
    defaults = dict(
        pep_indicators={"T1_PEP_HIT"},
        interpol_indicators={"T1_INTERPOL"},
        sanctions_base_indicator="T2_SANCTIONS",
        sanctions_family_indicators={
            "T2_SANCTIONS", "T2_EXACT_MATCH", "T2_FUZZY_HIGH",
            "T2_FUZZY_PARTIAL", "T2_BIS", "T2_MDB",
        },
        sanctions_refinement_map={
            "exact": "T2_EXACT_MATCH",
            "fuzzy_high": "T2_FUZZY_HIGH",
            "fuzzy_partial": "T2_FUZZY_PARTIAL",
        },
    )
    defaults.update(overrides)
    return FrameworkIndicators(**defaults)


def _make_er_config(**overrides):
    defaults = {
        "thresholds": Thresholds(confirmed=90, needs_review=70, discard_below=70),
        "max_candidates_per_source": 5,
    }
    defaults.update(overrides)
    return EntityResolutionConfig(**defaults)


def _make_opensanctions_match(name="Test Entity", score=0.95, datasets=None, topics=None, opensanctions_id="Q123"):
    return OpenSanctionsMatch(
        opensanctions_id=opensanctions_id,
        name=name,
        score=score,
        datasets=datasets or ["us_ofac_sdn"],
        topics=topics or ["sanction"],
    )


def _patch_configs():
    """Return context managers that patch all config loaders."""
    sc = _make_screening_config()
    ec = _make_er_config()
    fi = _make_framework_indicators()
    return (
        patch("srmf.tools.screening.load_screening_config", return_value=sc),
        patch("srmf.tools.screening.load_entity_resolution_config", return_value=ec),
        patch("srmf.tools.screening.load_framework_indicators", return_value=fi),
    )


def _opensanctions_success(matches):
    """Build a ToolResult[OpenSanctionsMatchData] with ok=True."""
    return ToolResult[OpenSanctionsMatchData](
        ok=True,
        source_id="opensanctions",
        data=OpenSanctionsMatchData(matches=matches, total_matches=len(matches)),
    )


def _opensanctions_failure(error="OpenSanctions down"):
    return ToolResult[OpenSanctionsMatchData](ok=False, source_id="opensanctions", error=error)


def _xml_success(ofac=None, un=None, eu=None, uk=None):
    data = ScreenSanctionsFilesData(
        ofac=ofac or [],
        un=un or [],
        eu=eu or [],
        uk=uk or [],
        any_match=bool(ofac or un or eu or uk),
    )
    return ToolResult[ScreenSanctionsFilesData](ok=True, source_id="sanctions_files", data=data)


def _xml_failure(error="XML failed"):
    return ToolResult[ScreenSanctionsFilesData](ok=False, source_id="sanctions_files", error=error)


# ============================================================================
# resolve_indicator tests
# ============================================================================


class TestResolveIndicator:

    def test_exact_us_ofac_sdn(self):
        assert resolve_indicator("us_ofac_sdn", ROUTING) == "T2_SANCTIONS"

    def test_exact_un_sc_sanctions(self):
        assert resolve_indicator("un_sc_sanctions", ROUTING) == "T2_SANCTIONS"

    def test_exact_eu_fsf(self):
        assert resolve_indicator("eu_fsf", ROUTING) == "T2_SANCTIONS"

    def test_exact_gb_fcdo_sanctions(self):
        assert resolve_indicator("gb_fcdo_sanctions", ROUTING) == "T2_SANCTIONS"

    def test_exact_us_bis_denied(self):
        assert resolve_indicator("us_bis_denied", ROUTING) == "T2_BIS"

    def test_exact_us_trade_csl(self):
        assert resolve_indicator("us_trade_csl", ROUTING) == "T2_BIS"

    def test_exact_worldbank_debarred(self):
        assert resolve_indicator("worldbank_debarred", ROUTING) == "T2_MDB"

    def test_exact_us_sam_exclusions(self):
        assert resolve_indicator("us_sam_exclusions", ROUTING) == "T2_MDB"

    def test_exact_interpol_red_notices(self):
        assert resolve_indicator("interpol_red_notices", ROUTING) == "T1_INTERPOL"

    def test_exact_us_dhs_uflpa(self):
        assert resolve_indicator("us_dhs_uflpa", ROUTING) == "T3_UFLPA"

    def test_pattern_gb_peps(self):
        assert resolve_indicator("gb_peps", ROUTING) == "T1_PEP_HIT"

    def test_pattern_fr_peps(self):
        assert resolve_indicator("fr_peps", ROUTING) == "T1_PEP_HIT"

    def test_pattern_us_peps(self):
        assert resolve_indicator("us_peps", ROUTING) == "T1_PEP_HIT"

    def test_unknown_dataset(self):
        assert resolve_indicator("unknown_dataset", ROUTING) is None

    def test_dataset_routing_exhaustive(self):
        """Every known exact dataset in routing table resolves correctly."""
        expected = {
            "us_ofac_sdn": "T2_SANCTIONS",
            "un_sc_sanctions": "T2_SANCTIONS",
            "eu_fsf": "T2_SANCTIONS",
            "gb_fcdo_sanctions": "T2_SANCTIONS",
            "us_bis_denied": "T2_BIS",
            "us_trade_csl": "T2_BIS",
            "worldbank_debarred": "T2_MDB",
            "us_sam_exclusions": "T2_MDB",
            "interpol_red_notices": "T1_INTERPOL",
            "us_dhs_uflpa": "T3_UFLPA",
        }
        for ds, ind in expected.items():
            assert resolve_indicator(ds, ROUTING) == ind, f"Failed for {ds}"


# ============================================================================
# classify_match tests
# ============================================================================


class TestClassifyMatch:

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_sanctions_confirmed_fuzzy_high(self, _mock):
        """Score 95, T2_SANCTIONS -> confirmed, T2_FUZZY_HIGH."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(95, "T2_SANCTIONS", config, framework)
        assert result == ("confirmed", "T2_FUZZY_HIGH")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_sanctions_exact(self, _mock):
        """Score 99, T2_SANCTIONS -> confirmed, T2_EXACT_MATCH (W2: >= 99 threshold)."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(99, "T2_SANCTIONS", config, framework)
        assert result == ("confirmed", "T2_EXACT_MATCH")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_sanctions_exact_100(self, _mock):
        """Score 100 also maps to T2_EXACT_MATCH."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(100, "T2_SANCTIONS", config, framework)
        assert result == ("confirmed", "T2_EXACT_MATCH")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_sanctions_review(self, _mock):
        """Score 80, T2_SANCTIONS -> needs_review, T2_FUZZY_PARTIAL."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(80, "T2_SANCTIONS", config, framework)
        assert result == ("needs_review", "T2_FUZZY_PARTIAL")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_sanctions_discard(self, _mock):
        """Score 60, T2_SANCTIONS -> None (below discard_below=70)."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(60, "T2_SANCTIONS", config, framework)
        assert result is None

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_bis_preserved(self, _mock):
        """Score 95, T2_BIS -> confirmed, T2_BIS (NOT T2_FUZZY_HIGH) (C3)."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(95, "T2_BIS", config, framework)
        assert result == ("confirmed", "T2_BIS")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_mdb_preserved(self, _mock):
        """Score 80, T2_MDB -> needs_review, T2_MDB (NOT T2_FUZZY_PARTIAL) (C3)."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(80, "T2_MDB", config, framework)
        assert result == ("needs_review", "T2_MDB")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_interpol_preserved(self, _mock):
        """T1_INTERPOL is preserved as-is."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(95, "T1_INTERPOL", config, framework)
        assert result == ("confirmed", "T1_INTERPOL")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_uflpa_preserved(self, _mock):
        """T3_UFLPA is preserved as-is."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(95, "T3_UFLPA", config, framework)
        assert result == ("confirmed", "T3_UFLPA")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_pep_confirmed(self, _mock):
        """Score 96, T1_PEP_HIT -> confirmed (>= PEP 95 threshold)."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(96, "T1_PEP_HIT", config, framework)
        assert result == ("confirmed", "T1_PEP_HIT")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_pep_review(self, _mock):
        """Score 85, T1_PEP_HIT -> needs_review (between 80 and 95)."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(85, "T1_PEP_HIT", config, framework)
        assert result == ("needs_review", "T1_PEP_HIT")

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_pep_discard(self, _mock):
        """Score 75, T1_PEP_HIT -> None (below PEP discard_below=80)."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        result = classify_match(75, "T1_PEP_HIT", config, framework)
        assert result is None

    @patch("srmf.tools.screening.load_entity_resolution_config", return_value=_make_er_config())
    def test_pep_threshold_divergence(self, _mock):
        """Score 92: PEP -> needs_review (< 95); Sanctions -> confirmed (>= 90)."""
        config = _make_screening_config()
        framework = _make_framework_indicators()
        pep_result = classify_match(92, "T1_PEP_HIT", config, framework)
        sanctions_result = classify_match(92, "T2_SANCTIONS", config, framework)
        assert pep_result[0] == "needs_review"
        assert sanctions_result[0] == "confirmed"


# ============================================================================
# ScreenEntityTool integration tests
# ============================================================================


class TestScreenEntityToolOpenSanctions:

    @pytest.mark.asyncio
    async def test_opensanctions_sanctions_routing(self, show_output):
        """OpenSanctions match on us_ofac_sdn routes to T2_SANCTIONS family."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(score=0.95, datasets=["us_ofac_sdn"]),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_opensanctions_sanctions_routing ---")
            print(f"ok={result.ok}, error={result.error}")
            if result.data:
                print(f"matches={len(result.data.matches)} source={result.data.source_used}")
                for m in result.data.matches:
                    print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} quality={m.match_quality} source={m.source_id}")

        assert result.ok is True
        assert len(result.data.matches) == 1
        m = result.data.matches[0]
        assert m.indicator == "T2_FUZZY_HIGH"
        assert m.match_quality == "confirmed"
        assert m.source_id == "opensanctions"

    @pytest.mark.asyncio
    async def test_opensanctions_duplicate_indicator_collapsed(self, show_output):
        """OpenSanctionsMatch with datasets both mapping to T2_SANCTIONS emits 1 match (C4)."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(
                        score=0.95,
                        datasets=["us_ofac_sdn", "un_sc_sanctions"],
                    ),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_opensanctions_duplicate_indicator_collapsed ---")
            print(f"ok={result.ok}, matches={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} datasets={m.datasets}")

        assert result.ok is True
        # Both datasets map to T2_SANCTIONS -> collapsed to 1 match
        assert len(result.data.matches) == 1
        m = result.data.matches[0]
        assert "us_ofac_sdn" in m.datasets
        assert "un_sc_sanctions" in m.datasets

    @pytest.mark.asyncio
    async def test_opensanctions_different_indicators_separate(self, show_output):
        """OpenSanctionsMatch with datasets mapping to different indicators emits separate matches (C4)."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(
                        score=0.95,
                        datasets=["us_ofac_sdn", "us_bis_denied"],
                    ),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_opensanctions_different_indicators_separate ---")
            print(f"ok={result.ok}, matches={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} datasets={m.datasets}")

        assert result.ok is True
        # us_ofac_sdn -> T2_SANCTIONS, us_bis_denied -> T2_BIS -> 2 matches
        assert len(result.data.matches) == 2
        indicators = {m.indicator for m in result.data.matches}
        assert "T2_FUZZY_HIGH" in indicators  # T2_SANCTIONS refined
        assert "T2_BIS" in indicators

    @pytest.mark.asyncio
    async def test_no_matches_clean_entity(self, show_output):
        """Clean entity returns empty matches and summary with all false/zero."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([]))
                inp = ScreenEntityInput(name="Clean Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_no_matches_clean_entity ---")
            print(f"ok={result.ok}, matches={len(result.data.matches)}")
            s = result.data.summary
            print(f"  any_sanctions_hit={s.any_sanctions_hit} confirmed={s.any_sanctions_confirmed}")
            print(f"  confirmed_count={s.confirmed_count} review_count={s.review_count}")
            print(f"  pep_hit={s.pep_hit} interpol_hit={s.interpol_hit}")

        assert result.ok is True
        assert len(result.data.matches) == 0
        s = result.data.summary
        assert s.any_sanctions_hit is False
        assert s.any_sanctions_confirmed is False
        assert s.confirmed_count == 0
        assert s.review_count == 0
        assert s.pep_hit is False
        assert s.interpol_hit is False

    @pytest.mark.asyncio
    async def test_source_used_opensanctions(self, show_output):
        """source_used is 'opensanctions' when OpenSanctions succeeds."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(score=0.95),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_source_used_opensanctions ---")
            print(f"ok={result.ok}, source_used={result.data.source_used}")

        assert result.data.source_used == "opensanctions"


class TestScreenEntityToolXmlFallback:

    @pytest.mark.asyncio
    async def test_xml_fallback_trigger(self, show_output):
        """OpenSanctions failure triggers XML fallback with source_used='xml_fallback'."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_failure())
                tool._xml.run = AsyncMock(return_value=_xml_success(
                    ofac=[SanctionsMatch(list_name="ofac", matched_name="Test Corp", match_type="exact", score=100.0)],
                ))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_xml_fallback_trigger ---")
            print(f"ok={result.ok}, error={result.error}")
            if result.data:
                print(f"source_used={result.data.source_used} matches={len(result.data.matches)}")
                for m in result.data.matches:
                    print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} source={m.source_id}")

        assert result.ok is True
        assert result.data.source_used == "xml_fallback"
        assert len(result.data.matches) >= 1

    @pytest.mark.asyncio
    async def test_both_fail(self, show_output):
        """Both OpenSanctions and XML failure returns ok=False."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_failure())
                tool._xml.run = AsyncMock(return_value=_xml_failure())
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_both_fail ---")
            print(f"ok={result.ok}, error={result.error!r}")

        assert result.ok is False


class TestScreenEntityToolPersonScreening:

    @pytest.mark.asyncio
    async def test_person_pep_screening(self, show_output):
        """Person screening returns PEP match with role set."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                # Primary entity -- clean
                primary_result = _opensanctions_success([])
                # Person -- PEP match
                person_result = _opensanctions_success([
                    _make_opensanctions_match(name="John Director", score=0.96, datasets=["gb_peps"]),
                ])

                call_count = 0

                async def _side_effect(inp):
                    nonlocal call_count
                    call_count += 1
                    if call_count == 1:
                        return primary_result
                    return person_result

                tool._opensanctions.run = AsyncMock(side_effect=_side_effect)

                inp = ScreenEntityInput(
                    name="Test Corp",
                    country="US",
                    persons=[PersonScreeningRequest(name="John Director", role="director")],
                )
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_person_pep_screening ---")
            print(f"ok={result.ok}, matches={len(result.data.matches)}")
            s = result.data.summary
            print(f"  persons_screened={s.persons_screened} pep_hit={s.pep_hit}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} role={m.role} indicator={m.indicator} quality={m.match_quality}")

        assert result.ok is True
        person_matches = [m for m in result.data.matches if m.role == "director"]
        assert len(person_matches) >= 1
        assert person_matches[0].indicator == "T1_PEP_HIT"
        assert result.data.summary.persons_screened == 1

    @pytest.mark.asyncio
    async def test_person_xml_fallback(self, show_output):
        """Person OpenSanctions failure falls back to XML with correct role stamped (C2)."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                # Primary entity via OpenSanctions -- clean
                primary_opensanctions = _opensanctions_success([])
                # Person OpenSanctions -- fails
                person_opensanctions = _opensanctions_failure()

                call_count = 0

                async def _opensanctions_side_effect(inp):
                    nonlocal call_count
                    call_count += 1
                    if call_count == 1:
                        return primary_opensanctions
                    return person_opensanctions

                tool._opensanctions.run = AsyncMock(side_effect=_opensanctions_side_effect)
                tool._xml.run = AsyncMock(return_value=_xml_success(
                    ofac=[SanctionsMatch(list_name="ofac", matched_name="Jane BO", match_type="exact", score=100.0)],
                ))

                inp = ScreenEntityInput(
                    name="Test Corp",
                    country="US",
                    persons=[PersonScreeningRequest(name="Jane BO", role="beneficial_owner")],
                )
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_person_xml_fallback ---")
            print(f"ok={result.ok}, matches={len(result.data.matches)}")
            s = result.data.summary
            print(f"  persons_screened={s.persons_screened} persons_failed={s.persons_failed}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} role={m.role} indicator={m.indicator} source={m.source_id}")

        assert result.ok is True
        bo_matches = [m for m in result.data.matches if m.role == "beneficial_owner"]
        assert len(bo_matches) >= 1
        assert result.data.summary.persons_screened == 1
        assert result.data.summary.persons_failed == 0

    @pytest.mark.asyncio
    async def test_partial_person_failure(self, show_output):
        """3 persons, both OpenSanctions and XML fail for one, verify 2 succeed and persons_failed=1."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                # Primary entity -- clean
                primary_result = _opensanctions_success([])

                call_count = 0

                async def _opensanctions_side_effect(inp):
                    nonlocal call_count
                    call_count += 1
                    if call_count == 1:
                        return primary_result  # primary entity
                    elif call_count == 2:
                        return _opensanctions_success([])  # person 1 OK (no matches)
                    elif call_count == 3:
                        return _opensanctions_failure()  # person 2 fails OpenSanctions
                    else:
                        return _opensanctions_success([])  # person 3 OK

                xml_call_count = 0

                async def _xml_side_effect(inp):
                    nonlocal xml_call_count
                    xml_call_count += 1
                    return _xml_failure()  # XML also fails for person 2

                tool._opensanctions.run = AsyncMock(side_effect=_opensanctions_side_effect)
                tool._xml.run = AsyncMock(side_effect=_xml_side_effect)

                inp = ScreenEntityInput(
                    name="Test Corp",
                    country="US",
                    persons=[
                        PersonScreeningRequest(name="Alice", role="director"),
                        PersonScreeningRequest(name="Bob", role="director"),
                        PersonScreeningRequest(name="Carol", role="beneficial_owner"),
                    ],
                )
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_partial_person_failure ---")
            print(f"ok={result.ok}, matches={len(result.data.matches)}")
            s = result.data.summary
            print(f"  persons_screened={s.persons_screened} persons_failed={s.persons_failed}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} role={m.role} indicator={m.indicator}")

        assert result.ok is True
        assert result.data.summary.persons_screened == 2
        assert result.data.summary.persons_failed == 1


class TestFuzzyCap:

    @pytest.mark.asyncio
    async def test_fuzzy_cap_same_indicator(self, show_output):
        """3 fuzzy sanctions matches with same indicator -> only best score survives."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                # Mock OpenSanctions returning 3 fuzzy matches for different entities
                # All on us_ofac_sdn -> T2_SANCTIONS -> T2_FUZZY_PARTIAL (since score < 90)
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(name="Entity A", score=0.82, opensanctions_id="A"),
                    _make_opensanctions_match(name="Entity B", score=0.75, opensanctions_id="B"),
                    _make_opensanctions_match(name="Entity C", score=0.71, opensanctions_id="C"),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_fuzzy_cap_same_indicator ---")
            print(f"ok={result.ok}, total_matches={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} quality={m.match_quality}")

        assert result.ok is True
        review = [m for m in result.data.matches if m.match_quality == "needs_review"]
        # All 3 share T2_FUZZY_PARTIAL -> capped to 1 (best=82)
        partial_matches = [m for m in review if m.indicator == "T2_FUZZY_PARTIAL"]
        assert len(partial_matches) == 1
        assert partial_matches[0].score == 82.0

    @pytest.mark.asyncio
    async def test_fuzzy_cap_by_indicator(self, show_output):
        """Fuzzy matches with different indicators each kept (1 per indicator) (W3)."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                # Different datasets -> different indicators, all fuzzy
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(name="Entity A", score=0.80, datasets=["us_ofac_sdn"], opensanctions_id="A"),
                    _make_opensanctions_match(name="Entity B", score=0.80, datasets=["us_bis_denied"], opensanctions_id="B"),
                    _make_opensanctions_match(name="Entity C", score=0.80, datasets=["worldbank_debarred"], opensanctions_id="C"),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_fuzzy_cap_by_indicator ---")
            print(f"ok={result.ok}, total_matches={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} quality={m.match_quality}")

        assert result.ok is True
        review = [m for m in result.data.matches if m.match_quality == "needs_review"]
        # Each has different indicator -> each survives cap
        indicators = {m.indicator for m in review}
        assert "T2_FUZZY_PARTIAL" in indicators  # from us_ofac_sdn T2_SANCTIONS
        assert "T2_BIS" in indicators
        assert "T2_MDB" in indicators
        assert len(review) == 3

    @pytest.mark.asyncio
    async def test_fuzzy_cap_pep_exempt(self, show_output):
        """PEP needs_review matches are not capped."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                # Multiple PEP fuzzy matches
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(name="PEP Person A", score=0.85, datasets=["gb_peps"], opensanctions_id="PA"),
                    _make_opensanctions_match(name="PEP Person B", score=0.82, datasets=["fr_peps"], opensanctions_id="PB"),
                ]))
                inp = ScreenEntityInput(name="Test Person", schema_="Person", country="GB")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_fuzzy_cap_pep_exempt ---")
            print(f"ok={result.ok}, total_matches={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} quality={m.match_quality}")

        assert result.ok is True
        pep_matches = [m for m in result.data.matches if m.indicator == "T1_PEP_HIT"]
        # PEPs are exempt from fuzzy cap -- both should survive
        assert len(pep_matches) == 2


class TestDedup:

    @pytest.mark.asyncio
    async def test_dedup_per_list(self, show_output):
        """Same entity from same dataset deduped in per_list mode."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                # Simulate 2 matches with same name, same dataset, same indicator
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(name="Dup Entity", score=0.95, datasets=["us_ofac_sdn"], opensanctions_id="D1"),
                    _make_opensanctions_match(name="Dup Entity", score=0.93, datasets=["us_ofac_sdn"], opensanctions_id="D2"),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_dedup_per_list ---")
            print(f"ok={result.ok}, total_matches={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} datasets={m.datasets}")

        assert result.ok is True
        # Both have same query_name + matched_name + dataset + indicator -> only 1 survives
        ofac_matches = [m for m in result.data.matches if "us_ofac_sdn" in m.datasets]
        assert len(ofac_matches) == 1

    @pytest.mark.asyncio
    async def test_dedup_merged(self, show_output):
        """In merged mode, same entity from different datasets deduped."""
        sc = _make_screening_config(sanctions_dedup="merged")
        ec = _make_er_config()
        fi = _make_framework_indicators()
        with (
            patch("srmf.tools.screening.load_screening_config", return_value=sc),
            patch("srmf.tools.screening.load_entity_resolution_config", return_value=ec),
            patch("srmf.tools.screening.load_framework_indicators", return_value=fi),
        ):
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                # Same name, different datasets both mapping to T2_SANCTIONS
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(name="Dup Entity", score=0.95, datasets=["us_ofac_sdn"], opensanctions_id="D1"),
                    _make_opensanctions_match(name="Dup Entity", score=0.93, datasets=["un_sc_sanctions"], opensanctions_id="D2"),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_dedup_merged ---")
            print(f"ok={result.ok}, total_matches={len(result.data.matches)}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} datasets={m.datasets}")

        assert result.ok is True
        # Merged mode: same query_name + matched_name + indicator -> 1 match
        sanctions_matches = [m for m in result.data.matches if "T2" in m.indicator]
        assert len(sanctions_matches) == 1


class TestSummary:

    @pytest.mark.asyncio
    async def test_summary_any_sanctions_hit_includes_review(self, show_output):
        """needs_review-only sanctions matches still set any_sanctions_hit=True (W5)."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                # Score 0.80 -> needs_review for T2_SANCTIONS
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(score=0.80, datasets=["us_ofac_sdn"]),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_summary_any_sanctions_hit_includes_review ---")
            print(f"ok={result.ok}, matches={len(result.data.matches)}")
            s = result.data.summary
            print(f"  any_sanctions_hit={s.any_sanctions_hit} any_sanctions_confirmed={s.any_sanctions_confirmed}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} quality={m.match_quality}")

        assert result.ok is True
        s = result.data.summary
        assert s.any_sanctions_hit is True
        assert s.any_sanctions_confirmed is False

    @pytest.mark.asyncio
    async def test_summary_any_sanctions_confirmed(self, show_output):
        """Confirmed sanctions match sets both any_sanctions_hit and any_sanctions_confirmed (W5)."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(score=0.95, datasets=["us_ofac_sdn"]),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_summary_any_sanctions_confirmed ---")
            print(f"ok={result.ok}, matches={len(result.data.matches)}")
            s = result.data.summary
            print(f"  any_sanctions_hit={s.any_sanctions_hit} any_sanctions_confirmed={s.any_sanctions_confirmed}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} quality={m.match_quality}")

        assert result.ok is True
        s = result.data.summary
        assert s.any_sanctions_hit is True
        assert s.any_sanctions_confirmed is True

    @pytest.mark.asyncio
    async def test_summary_fields(self, show_output):
        """Verify confirmed_count, review_count, pep_hit, interpol_hit computed correctly."""
        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client)

                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([
                    _make_opensanctions_match(name="E1", score=0.95, datasets=["us_ofac_sdn"], opensanctions_id="E1"),
                    _make_opensanctions_match(name="E2", score=0.80, datasets=["us_bis_denied"], opensanctions_id="E2"),
                    _make_opensanctions_match(name="E3", score=0.96, datasets=["gb_peps"], opensanctions_id="E3"),
                    _make_opensanctions_match(name="E4", score=0.95, datasets=["interpol_red_notices"], opensanctions_id="E4"),
                ]))
                inp = ScreenEntityInput(name="Test Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_summary_fields ---")
            print(f"ok={result.ok}, matches={len(result.data.matches)}")
            s = result.data.summary
            print(f"  confirmed_count={s.confirmed_count} review_count={s.review_count}")
            print(f"  pep_hit={s.pep_hit} interpol_hit={s.interpol_hit}")
            print(f"  any_sanctions_hit={s.any_sanctions_hit} any_sanctions_confirmed={s.any_sanctions_confirmed}")
            for m in result.data.matches:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} quality={m.match_quality}")

        assert result.ok is True
        s = result.data.summary
        # E1: confirmed (T2_FUZZY_HIGH), E2: needs_review (T2_BIS), E3: confirmed (T1_PEP_HIT), E4: confirmed (T1_INTERPOL)
        assert s.confirmed_count == 3
        assert s.review_count == 1
        assert s.pep_hit is True
        assert s.interpol_hit is True
        assert s.any_sanctions_hit is True  # E1 and E2 are sanctions
        assert s.any_sanctions_confirmed is True  # E1 is confirmed sanctions

    @pytest.mark.asyncio
    async def test_screening_config_loads(self):
        """Verify load_screening_config returns config with routing entries."""
        from srmf.tools.entity_config import load_screening_config as real_load, reset_framework_indicators
        reset_framework_indicators()
        config = real_load()
        assert len(config.dataset_routing) > 0
        assert "us_ofac_sdn" in config.dataset_routing
        reset_framework_indicators()


# ============================================================================
# Integration tests — require live OpenSanctions at http://192.168.144.47:8002
# ============================================================================


def _opensanctions_is_available() -> bool:
    """Return True if the OpenSanctions server responds within 3 seconds."""
    import socket

    try:
        sock = socket.create_connection(("192.168.144.47", 8002), timeout=3)
        sock.close()
        return True
    except OSError:
        return False


_opensanctions_available = _opensanctions_is_available()

_skip_if_no_opensanctions = pytest.mark.skipif(
    not _opensanctions_available,
    reason="OpenSanctions server not reachable at http://192.168.144.47:8002",
)


@pytest.mark.integration
class TestScreenEntityToolIntegration:
    """End-to-end integration tests against the live OpenSanctions server.

    These tests exercise the full ScreenEntityTool pipeline (OpenSanctions primary,
    XML fallback, dataset routing, score classification) against the real
    OpenSanctions dataset hosted by the local OpenSanctions instance.

    All tests in this class are skipped gracefully when the OpenSanctions server is
    unavailable so the suite remains green in offline environments.
    """

    @_skip_if_no_opensanctions
    @pytest.mark.asyncio
    async def test_entity_screening_returns_ok_and_source_opensanctions(self):
        """ScreenEntityTool returns ok=True with source_used='opensanctions' for a live query."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            tool = ScreenEntityTool(client)
            inp = ScreenEntityInput(name="Huawei Technologies", country="CN")
            result = await tool.run(inp)

        print(f"\n--- test_entity_screening_returns_ok_and_source_opensanctions ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"source_used={result.data.source_used}")
            print(f"matches: {len(result.data.matches)}")
            for m in result.data.matches[:5]:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator}")

        assert result.ok is True, f"Expected ok=True but got error: {result.error}"
        assert result.data is not None
        assert result.data.source_used == "opensanctions"

    @_skip_if_no_opensanctions
    @pytest.mark.asyncio
    async def test_entity_screening_returns_non_empty_matches(self):
        """ScreenEntityTool finds matches for a known restricted-trade entity."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            tool = ScreenEntityTool(client)
            inp = ScreenEntityInput(name="Huawei Technologies", country="CN")
            result = await tool.run(inp)

        print(f"\n--- test_entity_screening_returns_non_empty_matches ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"source_used={result.data.source_used}")
            print(f"matches: {len(result.data.matches)}")
            for m in result.data.matches[:5]:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} datasets={m.datasets}")

        assert result.ok is True
        assert len(result.data.matches) > 0, (
            "Expected at least one match for Huawei Technologies against live OpenSanctions"
        )

    @_skip_if_no_opensanctions
    @pytest.mark.asyncio
    async def test_entity_screening_dataset_routing_produces_valid_indicators(self):
        """All matches carry a known framework indicator (not None or empty)."""
        known_indicators = {
            "T2_EXACT_MATCH",
            "T2_FUZZY_HIGH",
            "T2_FUZZY_PARTIAL",
            "T2_SANCTIONS",
            "T2_BIS",
            "T2_MDB",
            "T1_INTERPOL",
            "T3_UFLPA",
            "T1_PEP_HIT",
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            tool = ScreenEntityTool(client)
            inp = ScreenEntityInput(name="Huawei Technologies", country="CN")
            result = await tool.run(inp)

        print(f"\n--- test_entity_screening_dataset_routing_produces_valid_indicators ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            print(f"source_used={result.data.source_used}")
            print(f"matches: {len(result.data.matches)}")
            for m in result.data.matches[:5]:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} match_quality={m.match_quality} datasets={m.datasets}")

        assert result.ok is True
        for m in result.data.matches:
            assert m.indicator in known_indicators, (
                f"Unexpected indicator '{m.indicator}' for dataset(s) {m.datasets}"
            )
            assert m.match_quality in ("confirmed", "needs_review"), (
                f"Unexpected match_quality '{m.match_quality}'"
            )

    @_skip_if_no_opensanctions
    @pytest.mark.asyncio
    async def test_entity_screening_summary_fields_populated(self):
        """ScreenEntitySummary fields are consistent with the matches list."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            tool = ScreenEntityTool(client)
            inp = ScreenEntityInput(name="Huawei Technologies", country="CN")
            result = await tool.run(inp)

        print(f"\n--- test_entity_screening_summary_fields_populated ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            s = result.data.summary
            print(f"source_used={result.data.source_used}")
            print(f"matches: {len(result.data.matches)}")
            print(f"summary: confirmed_count={s.confirmed_count}, review_count={s.review_count}, any_sanctions_hit={s.any_sanctions_hit}, persons_screened={s.persons_screened}")
            for m in result.data.matches[:5]:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} match_quality={m.match_quality}")

        assert result.ok is True
        s = result.data.summary
        confirmed = [m for m in result.data.matches if m.match_quality == "confirmed"]
        review = [m for m in result.data.matches if m.match_quality == "needs_review"]

        assert s.confirmed_count == len(confirmed)
        assert s.review_count == len(review)
        # any_sanctions_hit must be True when there are sanctions-family matches
        sanctions_indicators = {
            "T2_EXACT_MATCH", "T2_FUZZY_HIGH", "T2_FUZZY_PARTIAL",
            "T2_SANCTIONS", "T2_BIS", "T2_MDB",
        }
        has_sanctions = any(m.indicator in sanctions_indicators for m in result.data.matches)
        if has_sanctions:
            assert s.any_sanctions_hit is True

    @_skip_if_no_opensanctions
    @pytest.mark.asyncio
    async def test_person_screening_via_screen_entity_tool(self):
        """PersonScreeningRequest screening runs end-to-end via ScreenEntityTool.

        Uses a well-known sanctioned individual (Kim Jong-un) as director of a
        dummy entity to verify person screening returns at least one match and
        correctly stamps the role field.
        """
        async with httpx.AsyncClient(timeout=15.0) as client:
            tool = ScreenEntityTool(client)
            inp = ScreenEntityInput(
                name="Clean Corp",
                country="KP",
                persons=[
                    PersonScreeningRequest(name="Kim Jong Un", role="director", country="KP"),
                ],
            )
            result = await tool.run(inp)

        print(f"\n--- test_person_screening_via_screen_entity_tool ---")
        print(f"ok={result.ok}, error={result.error}")
        if result.data:
            s = result.data.summary
            print(f"source_used={result.data.source_used}")
            print(f"persons_screened={s.persons_screened}")
            print(f"matches: {len(result.data.matches)}")
            for m in result.data.matches[:5]:
                print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} role={m.role} datasets={m.datasets}")

        assert result.ok is True, f"Expected ok=True but got: {result.error}"
        assert result.data.summary.persons_screened >= 1

        person_matches = [m for m in result.data.matches if m.role == "director"]
        assert len(person_matches) > 0, (
            "Expected at least one match for Kim Jong Un (sanctioned individual)"
        )
        # Verify the role field is correctly set on person matches
        for m in person_matches:
            assert m.role == "director"


# ============================================================================
# UFLPA curated fallback tests
# ============================================================================


class TestScreenEntityToolUflpaFallback:

    @pytest.mark.asyncio
    async def test_screening_uflpa_fallback_on_opensanctions_failure(self, show_output):
        """When OpenSanctions fails, screen_entity calls UFLPA curated fallback and includes T3_UFLPA matches."""
        from srmf.models import UflpaData

        uflpa_fixture = [
            {
                "name": "Test Sanctions Corp",
                "aliases": ["TSC"],
                "added": "2022-06-21",
                "basis": "UFLPA Strategy",
            },
        ]
        mock_ref_data = AsyncMock()
        mock_ref_data.uflpa.return_value = UflpaData(uflpa_fixture)

        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client, ref_data=mock_ref_data)
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_failure())
                tool._xml.run = AsyncMock(return_value=_xml_success(
                    ofac=[SanctionsMatch(list_name="ofac", matched_name="Other Corp", match_type="fuzzy", score=85.0)],
                ))
                inp = ScreenEntityInput(name="Test Sanctions Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_screening_uflpa_fallback_on_opensanctions_failure ---")
            print(f"ok={result.ok}, error={result.error}")
            if result.data:
                print(f"source_used={result.data.source_used} matches={len(result.data.matches)}")
                for m in result.data.matches:
                    print(f"  {m.matched_name!r} score={m.score} indicator={m.indicator} source={m.source_id}")

        assert result.ok is True
        uflpa_matches = [m for m in result.data.matches if m.indicator == "T3_UFLPA"]
        assert len(uflpa_matches) >= 1
        assert uflpa_matches[0].source_id == "uflpa_curated"

    @pytest.mark.asyncio
    async def test_screening_no_uflpa_fallback_when_opensanctions_ok(self, show_output):
        """When OpenSanctions succeeds, UFLPA curated fallback does NOT run (even with no UFLPA hits)."""
        from srmf.models import UflpaData

        uflpa_fixture = [
            {
                "name": "Test Sanctions Corp",
                "aliases": [],
                "added": "2022-06-21",
                "basis": "UFLPA Strategy",
            },
        ]
        mock_ref_data = AsyncMock()
        mock_ref_data.uflpa.return_value = UflpaData(uflpa_fixture)

        sc_patch, ec_patch, fi_patch = _patch_configs()
        with sc_patch, ec_patch, fi_patch:
            async with httpx.AsyncClient() as client:
                tool = ScreenEntityTool(client, ref_data=mock_ref_data)
                # OpenSanctions succeeds but returns no UFLPA matches
                tool._opensanctions.run = AsyncMock(return_value=_opensanctions_success([]))
                inp = ScreenEntityInput(name="Test Sanctions Corp", country="US")
                result = await tool.run(inp)

        if show_output:
            print(f"\n--- test_screening_no_uflpa_fallback_when_opensanctions_ok ---")
            print(f"ok={result.ok}, source_used={result.data.source_used if result.data else None}")
            if result.data:
                uflpa_curated = [m for m in result.data.matches if m.source_id == "uflpa_curated"]
                print(f"  uflpa_curated_count={len(uflpa_curated)} total_matches={len(result.data.matches)}")

        assert result.ok is True
        uflpa_curated = [m for m in result.data.matches if m.source_id == "uflpa_curated"]
        assert len(uflpa_curated) == 0
