"""Tests for sanctions XML file parsers and ScreenSanctionsFilesTool."""
from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from srmf.tools.models import SanctionsMatch, ScreenSanctionsFilesInput
from srmf.tools.sanctions_files import (
    NameEntry,
    SanctionsIndex,
    ScreenSanctionsFilesTool,
    _build_index,
    get_sanctions_index,
    parse_eu,
    parse_ofac,
    parse_uk,
    parse_un,
    reset_sanctions_index,
)

FIXTURES = Path(__file__).parent / "fixtures"


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_index():
    """Reset module-level sanctions index before and after each test."""
    reset_sanctions_index()
    yield
    reset_sanctions_index()


def _write_tmp_xml(content: str) -> Path:
    """Write XML content to a temporary file and return its path."""
    f = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
    f.write(content)
    f.close()
    return Path(f.name)


# ---------------------------------------------------------------------------
# OFAC parser tests
# ---------------------------------------------------------------------------


class TestParseOfac:
    def test_parse_ofac_entities(self, show_output):
        """OFAC parser extracts entity names from fixture (PartySubTypeID=3)."""
        results = parse_ofac(FIXTURES / "ofac_snippet.xml", "Entity")

        if show_output:
            print(f"\n--- test_parse_ofac_entities ---")
            print(f"count={len(results)}")
            for e in results[:5]:
                print(f"  {e.name!r} list={e.list_name} type={e.entity_type}")

        assert len(results) > 0
        for entry in results:
            assert entry.list_name == "ofac"
            assert entry.entity_type == "Entity"
        # Check known entity names
        names = [e.name for e in results]
        assert "AEROCARIBBEAN AIRLINES" in names
        assert "BANCO NACIONAL DE CUBA" in names

    def test_parse_ofac_individuals(self, show_output):
        """OFAC parser extracts individual names (PartySubTypeID=4) -- inline fixture."""
        xml = """\
<?xml version="1.0" encoding="utf-8"?>
<Sanctions xmlns="https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ADVANCED_XML">
  <DistinctParties>
    <DistinctParty FixedRef="9999">
      <Profile ID="9999" PartySubTypeID="4">
        <Identity ID="8888" FixedRef="9999" Primary="true" False="false">
          <Alias FixedRef="9999" AliasTypeID="1403" Primary="true" LowQuality="false">
            <DocumentedName ID="7777" FixedRef="9999" DocNameStatusID="1">
              <DocumentedNamePart>
                <NamePartValue NamePartGroupID="1" ScriptID="215" ScriptStatusID="1" Acronym="false">DOE</NamePartValue>
              </DocumentedNamePart>
              <DocumentedNamePart>
                <NamePartValue NamePartGroupID="2" ScriptID="215" ScriptStatusID="1" Acronym="false">John</NamePartValue>
              </DocumentedNamePart>
            </DocumentedName>
          </Alias>
        </Identity>
      </Profile>
    </DistinctParty>
  </DistinctParties>
</Sanctions>"""
        path = _write_tmp_xml(xml)
        results = parse_ofac(path, "Individual")

        if show_output:
            print(f"\n--- test_parse_ofac_individuals ---")
            print(f"count={len(results)}")
            for e in results:
                print(f"  {e.name!r} list={e.list_name} type={e.entity_type}")

        assert len(results) == 1
        assert results[0].name == "DOE John"
        assert results[0].entity_type == "Individual"
        assert results[0].list_name == "ofac"
        # Verify no entities when filtering for Individual
        entities = parse_ofac(path, "Entity")
        assert len(entities) == 0

    def test_parse_ofac_namespace(self):
        """OFAC parser requires namespace -- plain XML without namespace yields nothing."""
        xml = """\
<?xml version="1.0"?>
<Sanctions>
  <DistinctParties>
    <DistinctParty FixedRef="1">
      <Profile ID="1" PartySubTypeID="3">
        <Identity ID="1" FixedRef="1" Primary="true">
          <Alias FixedRef="1" AliasTypeID="1403" Primary="true">
            <DocumentedName ID="1" FixedRef="1">
              <DocumentedNamePart>
                <NamePartValue>Test Entity</NamePartValue>
              </DocumentedNamePart>
            </DocumentedName>
          </Alias>
        </Identity>
      </Profile>
    </DistinctParty>
  </DistinctParties>
</Sanctions>"""
        path = _write_tmp_xml(xml)
        results = parse_ofac(path, "Entity")
        assert len(results) == 0  # No namespace => no matches

    def test_parse_ofac_entity_type_filter(self):
        """OFAC parser returns empty when filtering for type not in fixture."""
        results = parse_ofac(FIXTURES / "ofac_snippet.xml", "Individual")
        assert len(results) == 0  # Fixture only has PartySubTypeID=3 (Entity)


# ---------------------------------------------------------------------------
# UN parser tests
# ---------------------------------------------------------------------------


class TestParseUn:
    def test_parse_un_entities(self, show_output):
        """UN parser extracts entity names and aliases from fixture."""
        results = parse_un(FIXTURES / "un_snippet.xml", "Entity")

        if show_output:
            print(f"\n--- test_parse_un_entities ---")
            print(f"count={len(results)}")
            for e in results[:5]:
                print(f"  {e.name!r} list={e.list_name} type={e.entity_type}")

        assert len(results) > 0
        for entry in results:
            assert entry.list_name == "un"
            assert entry.entity_type == "Entity"
        names = [e.name for e in results]
        assert "ADF" in names
        assert "Allied Democratic Forces" in names

    def test_parse_un_individuals(self, show_output):
        """UN parser extracts individual multi-part names -- inline fixture."""
        xml = """\
<?xml version="1.0" encoding="UTF-8"?>
<CONSOLIDATED_LIST>
  <INDIVIDUALS>
    <INDIVIDUAL>
      <DATAID>1001</DATAID>
      <FIRST_NAME>JOHN</FIRST_NAME>
      <SECOND_NAME>WILLIAM</SECOND_NAME>
      <THIRD_NAME>SMITH</THIRD_NAME>
      <INDIVIDUAL_ALIAS>
        <ALIAS_NAME>Johnny S</ALIAS_NAME>
      </INDIVIDUAL_ALIAS>
    </INDIVIDUAL>
  </INDIVIDUALS>
  <ENTITIES></ENTITIES>
</CONSOLIDATED_LIST>"""
        path = _write_tmp_xml(xml)
        results = parse_un(path, "Individual")

        if show_output:
            print(f"\n--- test_parse_un_individuals ---")
            print(f"count={len(results)}")
            for e in results:
                print(f"  {e.name!r} list={e.list_name} type={e.entity_type}")

        names = [e.name for e in results]
        assert "JOHN WILLIAM SMITH" in names
        assert "Johnny S" in names
        assert len(results) == 2

    def test_parse_un_semicolon_names(self):
        """UN parser splits semicolon-delimited FIRST_NAME into separate entries."""
        xml = """\
<?xml version="1.0" encoding="UTF-8"?>
<CONSOLIDATED_LIST>
  <INDIVIDUALS></INDIVIDUALS>
  <ENTITIES>
    <ENTITY>
      <DATAID>2001</DATAID>
      <FIRST_NAME>Alpha Corp; Beta Inc; Gamma LLC</FIRST_NAME>
    </ENTITY>
  </ENTITIES>
</CONSOLIDATED_LIST>"""
        path = _write_tmp_xml(xml)
        results = parse_un(path, "Entity")
        names = [e.name for e in results]
        assert "Alpha Corp" in names
        assert "Beta Inc" in names
        assert "Gamma LLC" in names
        assert len(results) == 3

    def test_parse_un_individual_semicolon(self):
        """UN parser handles semicolon FIRST_NAME for individuals -- uses first for primary."""
        xml = """\
<?xml version="1.0" encoding="UTF-8"?>
<CONSOLIDATED_LIST>
  <INDIVIDUALS>
    <INDIVIDUAL>
      <DATAID>3001</DATAID>
      <FIRST_NAME>AHMED; AHMAD</FIRST_NAME>
      <SECOND_NAME>KHAN</SECOND_NAME>
    </INDIVIDUAL>
  </INDIVIDUALS>
  <ENTITIES></ENTITIES>
</CONSOLIDATED_LIST>"""
        path = _write_tmp_xml(xml)
        results = parse_un(path, "Individual")
        names = [e.name for e in results]
        assert "AHMED KHAN" in names
        assert "AHMAD KHAN" in names
        assert len(results) == 2

    def test_parse_un_entity_type_filter(self):
        """UN parser returns empty for Individuals when fixture only has entities."""
        # The un_snippet.xml has no INDIVIDUAL section with entries
        results = parse_un(FIXTURES / "un_snippet.xml", "Individual")
        assert len(results) == 0


# ---------------------------------------------------------------------------
# EU parser tests
# ---------------------------------------------------------------------------


class TestParseEu:
    def test_parse_eu_individuals(self, show_output):
        """EU parser extracts individual names (classificationCode P) from fixture."""
        results = parse_eu(FIXTURES / "eu_snippet.xml", "Individual")

        if show_output:
            print(f"\n--- test_parse_eu_individuals ---")
            print(f"count={len(results)}")
            for e in results[:5]:
                print(f"  {e.name!r} list={e.list_name} type={e.entity_type}")

        assert len(results) > 0
        for entry in results:
            assert entry.list_name == "eu"
            assert entry.entity_type == "Individual"
        names = [e.name for e in results]
        assert "Saddam Hussein Al-Tikriti" in names

    def test_parse_eu_entities(self, show_output):
        """EU parser extracts entity names (classificationCode E) -- inline fixture."""
        xml = """\
<?xml version="1.0" encoding="utf-8"?>
<export xmlns="http://eu.europa.ec/fpi/fsd/export">
  <sanctionEntity logicalId="100">
    <subjectType code="enterprise" classificationCode="E" />
    <nameAlias wholeName="Evil Corp" logicalId="101" />
    <nameAlias wholeName="E-Corp" logicalId="102" />
  </sanctionEntity>
</export>"""
        path = _write_tmp_xml(xml)
        results = parse_eu(path, "Entity")

        if show_output:
            print(f"\n--- test_parse_eu_entities ---")
            print(f"count={len(results)}")
            for e in results:
                print(f"  {e.name!r} list={e.list_name} type={e.entity_type}")

        names = [e.name for e in results]
        assert "Evil Corp" in names
        assert "E-Corp" in names
        assert len(results) == 2

    def test_parse_eu_entity_type_filter(self):
        """EU parser returns empty for Entity when fixture only has Persons."""
        results = parse_eu(FIXTURES / "eu_snippet.xml", "Entity")
        assert len(results) == 0  # Fixture only has classificationCode="P"


# ---------------------------------------------------------------------------
# UK parser tests
# ---------------------------------------------------------------------------


class TestParseUk:
    def test_parse_uk_entities(self, show_output):
        """UK parser extracts entity names with Name1-Name6 concatenation."""
        results = parse_uk(FIXTURES / "uk_snippet.xml", "Entity")

        if show_output:
            print(f"\n--- test_parse_uk_entities ---")
            print(f"count={len(results)}")
            for e in results[:5]:
                print(f"  {e.name!r} list={e.list_name} type={e.entity_type}")

        assert len(results) > 0
        for entry in results:
            assert entry.list_name == "uk"
            assert entry.entity_type == "Entity"
        names = [e.name for e in results]
        assert "HAQQANI NETWORK (HQN)" in names

    def test_parse_uk_individuals(self, show_output):
        """UK parser extracts individual names from fixture."""
        results = parse_uk(FIXTURES / "uk_snippet.xml", "Individual")

        if show_output:
            print(f"\n--- test_parse_uk_individuals ---")
            print(f"count={len(results)}")
            for e in results[:5]:
                print(f"  {e.name!r} list={e.list_name} type={e.entity_type}")

        assert len(results) > 0
        for entry in results:
            assert entry.entity_type == "Individual"
        names = [e.name for e in results]
        # AFG0006: Name1=MOHAMMAD Name2=HASSAN Name6=AKHUND
        assert "MOHAMMAD HASSAN AKHUND" in names

    def test_parse_uk_entity_type_filter(self):
        """UK parser returns empty for Individual when filtering by Entity."""
        entities = parse_uk(FIXTURES / "uk_snippet.xml", "Entity")
        individuals = parse_uk(FIXTURES / "uk_snippet.xml", "Individual")
        # All entries should have the correct type
        for e in entities:
            assert e.entity_type == "Entity"
        for e in individuals:
            assert e.entity_type == "Individual"


# ---------------------------------------------------------------------------
# SanctionsIndex tests
# ---------------------------------------------------------------------------


class TestSanctionsIndex:
    def _make_index(self) -> SanctionsIndex:
        entries = [
            NameEntry("1", "ACME Corporation", "Entity", "ofac"),
            NameEntry("2", "Beta Industries Ltd", "Entity", "un"),
            NameEntry("3", "John Smith", "Individual", "ofac"),
            NameEntry("4", "Jane Doe", "Individual", "eu"),
            NameEntry("5", "ACME Corp", "Entity", "uk"),
        ]
        return SanctionsIndex(entries)

    def test_sanctions_index_fuzzy_match(self, show_output):
        """SanctionsIndex returns fuzzy matches above threshold."""
        idx = self._make_index()
        hits = idx.search("ACME Corporation", "Entity", threshold=85)

        if show_output:
            print(f"\n--- test_sanctions_index_fuzzy_match ---")
            print(f"hits={len(hits)}")
            for h in hits:
                print(f"  {h.matched_name!r} score={h.score} type={h.match_type} list={h.list_name}")

        assert len(hits) >= 1
        assert any(h.matched_name == "ACME Corporation" for h in hits)

    def test_sanctions_index_exact_match(self, show_output):
        """SanctionsIndex returns score=100 and match_type='exact' for exact name."""
        idx = self._make_index()
        hits = idx.search("ACME Corporation", "Entity", threshold=85)
        exact = [h for h in hits if h.matched_name == "ACME Corporation"]

        if show_output:
            print(f"\n--- test_sanctions_index_exact_match ---")
            print(f"exact hits={len(exact)}")
            if exact:
                print(f"  score={exact[0].score} match_type={exact[0].match_type} list={exact[0].list_name}")

        assert len(exact) == 1
        assert exact[0].score == 100.0
        assert exact[0].match_type == "exact"

    def test_sanctions_index_no_match(self):
        """SanctionsIndex returns empty for unrelated query."""
        idx = self._make_index()
        hits = idx.search("ZZZZZ Completely Unrelated Name ZZZZZ", "Entity", threshold=85)
        assert len(hits) == 0

    def test_sanctions_index_entity_type_filter(self, show_output):
        """SanctionsIndex filters by entity_type -- Entity search skips Individuals."""
        idx = self._make_index()
        entity_hits = idx.search("John Smith", "Entity", threshold=85)
        individual_hits = idx.search("John Smith", "Individual", threshold=85)

        if show_output:
            print(f"\n--- test_sanctions_index_entity_type_filter ---")
            print(f"entity_hits={len(entity_hits)} individual_hits={len(individual_hits)}")
            for h in individual_hits:
                print(f"  individual: {h.matched_name!r} score={h.score} list={h.list_name}")

        assert len(entity_hits) == 0
        assert len(individual_hits) >= 1

    def test_sanctions_index_sorted_descending(self, show_output):
        """SanctionsIndex returns results sorted by score descending."""
        idx = self._make_index()
        hits = idx.search("ACME Corporation", "Entity", threshold=50)

        if show_output:
            print(f"\n--- test_sanctions_index_sorted_descending ---")
            print(f"hits={len(hits)}")
            for h in hits:
                print(f"  {h.matched_name!r} score={h.score} list={h.list_name}")

        if len(hits) > 1:
            for i in range(len(hits) - 1):
                assert hits[i].score >= hits[i + 1].score


# ---------------------------------------------------------------------------
# ScreenSanctionsFilesTool tests
# ---------------------------------------------------------------------------


class TestScreenSanctionsFilesTool:
    @pytest.mark.asyncio
    async def test_screen_sanctions_files_tool_hit(self, show_output):
        """Tool returns matches bucketed by list with any_match=True."""
        test_entries = [
            NameEntry("1", "Test Entity Corp", "Entity", "ofac"),
            NameEntry("2", "Test Entity Corp", "Entity", "un"),
        ]
        test_index = SanctionsIndex(test_entries)

        from srmf.tools.entity_config import ScreeningConfig

        test_config = ScreeningConfig(xml_fuzzy_threshold=85)

        with patch("srmf.tools.sanctions_files.get_sanctions_index", return_value=test_index), \
             patch("srmf.tools.sanctions_files.load_screening_config", return_value=test_config):
            tool = ScreenSanctionsFilesTool()
            result = await tool.run(ScreenSanctionsFilesInput(name="Test Entity Corp"))

        if show_output:
            print(f"\n--- test_screen_sanctions_files_tool_hit ---")
            print(f"ok={result.ok}, error={result.error}")
            if result.data:
                print(f"any_match={result.data.any_match}")
                print(f"ofac={len(result.data.ofac)} un={len(result.data.un)} eu={len(result.data.eu)} uk={len(result.data.uk)}")
                for m in result.data.ofac[:3]:
                    print(f"  ofac: {m.matched_name!r} score={m.score} match_type={m.match_type}")
                for m in result.data.un[:3]:
                    print(f"  un: {m.matched_name!r} score={m.score} match_type={m.match_type}")

        assert result.ok is True
        assert result.data is not None
        assert result.data.any_match is True
        assert len(result.data.ofac) >= 1
        assert len(result.data.un) >= 1
        assert result.data.ofac[0].matched_name == "Test Entity Corp"

    @pytest.mark.asyncio
    async def test_screen_sanctions_files_tool_no_hit(self, show_output):
        """Tool returns empty lists and any_match=False for clean name."""
        test_entries = [
            NameEntry("1", "Sanctioned Entity", "Entity", "ofac"),
        ]
        test_index = SanctionsIndex(test_entries)

        from srmf.tools.entity_config import ScreeningConfig

        test_config = ScreeningConfig(xml_fuzzy_threshold=85)

        with patch("srmf.tools.sanctions_files.get_sanctions_index", return_value=test_index), \
             patch("srmf.tools.sanctions_files.load_screening_config", return_value=test_config):
            tool = ScreenSanctionsFilesTool()
            result = await tool.run(
                ScreenSanctionsFilesInput(name="ZZZZZ No Match ZZZZZ")
            )

        if show_output:
            print(f"\n--- test_screen_sanctions_files_tool_no_hit ---")
            print(f"ok={result.ok}, error={result.error}")
            if result.data:
                print(f"any_match={result.data.any_match}")
                print(f"ofac={len(result.data.ofac)} un={len(result.data.un)} eu={len(result.data.eu)} uk={len(result.data.uk)}")

        assert result.ok is True
        assert result.data is not None
        assert result.data.any_match is False
        assert len(result.data.ofac) == 0
        assert len(result.data.un) == 0
        assert len(result.data.eu) == 0
        assert len(result.data.uk) == 0


# ---------------------------------------------------------------------------
# Edge-case tests (W8)
# ---------------------------------------------------------------------------


class TestEdgeCases:
    def test_missing_xml_file(self):
        """_build_index gracefully skips missing XML files without raising."""
        index = _build_index(data_dir=Path("/nonexistent/path"))
        assert isinstance(index, SanctionsIndex)
        assert len(index.entries) == 0

    def test_malformed_xml_file(self):
        """_build_index gracefully handles malformed XML -- logs error, continues."""
        bad_xml = _write_tmp_xml("<<<NOT VALID XML>>>")
        with patch.dict(
                 "srmf.tools.sanctions_files.XML_FILES",
                 {"ofac": bad_xml.name, "un": bad_xml.name, "eu": bad_xml.name, "uk": bad_xml.name},
             ):
            index = _build_index(data_dir=bad_xml.parent)
        assert isinstance(index, SanctionsIndex)
        # Should have 0 entries (all parsing failed gracefully)
        assert len(index.entries) == 0

    def test_empty_name_node_ofac(self):
        """OFAC parser does not crash on empty NamePartValue text."""
        xml = """\
<?xml version="1.0"?>
<Sanctions xmlns="https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ADVANCED_XML">
  <DistinctParties>
    <DistinctParty FixedRef="1">
      <Profile ID="1" PartySubTypeID="3">
        <Identity ID="1" FixedRef="1" Primary="true" False="false">
          <Alias FixedRef="1" AliasTypeID="1403" Primary="true" LowQuality="false">
            <DocumentedName ID="1" FixedRef="1" DocNameStatusID="1">
              <DocumentedNamePart>
                <NamePartValue NamePartGroupID="1" ScriptID="215" ScriptStatusID="1" Acronym="false"></NamePartValue>
              </DocumentedNamePart>
            </DocumentedName>
          </Alias>
        </Identity>
      </Profile>
    </DistinctParty>
  </DistinctParties>
</Sanctions>"""
        path = _write_tmp_xml(xml)
        results = parse_ofac(path, "Entity")
        # Empty text should produce no entries (not crash)
        assert len(results) == 0

    def test_empty_name_node_un(self):
        """UN parser does not crash on empty FIRST_NAME."""
        xml = """\
<?xml version="1.0" encoding="UTF-8"?>
<CONSOLIDATED_LIST>
  <INDIVIDUALS></INDIVIDUALS>
  <ENTITIES>
    <ENTITY>
      <DATAID>9999</DATAID>
      <FIRST_NAME/>
    </ENTITY>
  </ENTITIES>
</CONSOLIDATED_LIST>"""
        path = _write_tmp_xml(xml)
        results = parse_un(path, "Entity")
        assert len(results) == 0

    def test_empty_name_node_eu(self):
        """EU parser does not crash on empty wholeName."""
        xml = """\
<?xml version="1.0" encoding="utf-8"?>
<export xmlns="http://eu.europa.ec/fpi/fsd/export">
  <sanctionEntity logicalId="1">
    <subjectType code="enterprise" classificationCode="E" />
    <nameAlias wholeName="" logicalId="1" />
    <nameAlias wholeName="   " logicalId="2" />
  </sanctionEntity>
</export>"""
        path = _write_tmp_xml(xml)
        results = parse_eu(path, "Entity")
        assert len(results) == 0

    def test_empty_name_node_uk(self):
        """UK parser does not crash on empty Name1-Name6."""
        xml = """\
<?xml version="1.0" encoding="utf-8"?>
<Designations>
  <Designation>
    <UniqueID>TEST001</UniqueID>
    <IndividualEntityShip>Entity</IndividualEntityShip>
    <Names>
      <Name>
        <Name1/>
        <Name2/>
        <NameType>Primary Name</NameType>
      </Name>
    </Names>
  </Designation>
</Designations>"""
        path = _write_tmp_xml(xml)
        results = parse_uk(path, "Entity")
        assert len(results) == 0

    def test_unicode_matching(self, show_output):
        """SanctionsIndex handles non-ASCII names (Arabic, Cyrillic, CJK) without crashing."""
        entries = [
            NameEntry("1", "\u0645\u062d\u0645\u062f \u0627\u0644\u0639\u0644\u064a", "Individual", "un"),  # Arabic
            NameEntry("2", "\u0418\u0432\u0430\u043d\u043e\u0432 \u041f\u0435\u0442\u0440", "Individual", "eu"),  # Cyrillic
            NameEntry("3", "\u4e09\u83f1\u5546\u4e8b", "Entity", "ofac"),  # CJK
        ]
        idx = SanctionsIndex(entries)
        # Exact match should work
        hits_arabic = idx.search("\u0645\u062d\u0645\u062f \u0627\u0644\u0639\u0644\u064a", "Individual", threshold=85)

        # Near match -- may or may not match, but must not crash
        hits_cyrillic = idx.search("\u0418\u0432\u0430\u043d\u043e\u0432", "Individual", threshold=50)

        # CJK exact
        hits_cjk = idx.search("\u4e09\u83f1\u5546\u4e8b", "Entity", threshold=85)

        if show_output:
            print(f"\n--- test_unicode_matching ---")
            print(f"arabic hits={len(hits_arabic)}")
            for h in hits_arabic:
                print(f"  {h.matched_name!r} score={h.score} list={h.list_name}")
            print(f"cyrillic partial hits={len(hits_cyrillic)}")
            for h in hits_cyrillic:
                print(f"  {h.matched_name!r} score={h.score} list={h.list_name}")
            print(f"cjk hits={len(hits_cjk)}")
            for h in hits_cjk:
                print(f"  {h.matched_name!r} score={h.score} list={h.list_name}")

        assert len(hits_arabic) >= 1
        assert hits_arabic[0].score == 100.0
        assert isinstance(hits_cyrillic, list)  # No crash
        assert len(hits_cjk) >= 1
