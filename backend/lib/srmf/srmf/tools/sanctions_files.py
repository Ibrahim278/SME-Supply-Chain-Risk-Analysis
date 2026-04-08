"""Screen entity names against local sanctions XML files (OFAC, UN, EU, UK).

XML files are pre-downloaded in data/cache/. Parsed lazily on first use,
cached in module-level _INDEX for process lifetime.
"""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from collections import namedtuple
from pathlib import Path

from thefuzz import fuzz

from srmf.settings import PathSettings
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.entity_config import load_screening_config
from srmf.tools.models import (
    SanctionsMatch,
    ScreenSanctionsFilesData,
    ScreenSanctionsFilesInput,
)

logger = logging.getLogger(__name__)

NameEntry = namedtuple("NameEntry", ["entity_id", "name", "entity_type", "list_name"])

# Namespaces
OFAC_NS = {"ns": "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ADVANCED_XML"}
EU_NS = {"eu": "http://eu.europa.ec/fpi/fsd/export"}

# XML file paths (relative to DATA_DIR/cache/)
XML_FILES = {
    "ofac": "sdn_advanced.xml",
    "un": "consolidatedLegacyByPRN.xml",
    "eu": "eu_sanctions.xml",
    "uk": "uk_sanctions.xml",
}

# OFAC PartySubTypeID mapping
_OFAC_TYPE_MAP = {"3": "Entity", "4": "Individual"}


def parse_ofac(xml_path: Path, entity_type: str) -> list[NameEntry]:
    """Parse OFAC ADVANCED_XML format for entity or individual names."""
    entries: list[NameEntry] = []
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError as exc:
        logger.error("Failed to parse OFAC XML %s: %s", xml_path, exc)
        return entries

    root = tree.getroot()
    for party in root.findall(".//ns:DistinctParty", OFAC_NS):
        entity_id = party.get("FixedRef", "")
        for profile in party.findall("ns:Profile", OFAC_NS):
            party_sub_type = profile.get("PartySubTypeID", "")
            mapped_type = _OFAC_TYPE_MAP.get(party_sub_type)
            if mapped_type != entity_type:
                continue
            for identity in profile.findall(".//ns:Identity", OFAC_NS):
                for alias in identity.findall("ns:Alias", OFAC_NS):
                    for doc_name in alias.findall("ns:DocumentedName", OFAC_NS):
                        parts = []
                        for npv in doc_name.findall(".//ns:NamePartValue", OFAC_NS):
                            text = npv.text
                            if text is not None:
                                text = text.strip()
                                if text:
                                    parts.append(text)
                        if parts:
                            name = " ".join(parts)
                            entries.append(NameEntry(
                                entity_id=entity_id,
                                name=name,
                                entity_type=entity_type,
                                list_name="ofac",
                            ))
    return entries


def parse_un(xml_path: Path, entity_type: str) -> list[NameEntry]:
    """Parse UN consolidated sanctions list XML for entity or individual names."""
    entries: list[NameEntry] = []
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError as exc:
        logger.error("Failed to parse UN XML %s: %s", xml_path, exc)
        return entries

    root = tree.getroot()

    if entity_type == "Entity":
        for entity in root.findall(".//ENTITY"):
            data_id = ""
            data_id_el = entity.find("DATAID")
            if data_id_el is not None and data_id_el.text:
                data_id = data_id_el.text.strip()

            # Primary name from FIRST_NAME (may contain semicolon alternates)
            first_name_el = entity.find("FIRST_NAME")
            if first_name_el is not None and first_name_el.text:
                raw = first_name_el.text.strip()
                if ";" in raw:
                    for part in raw.split(";"):
                        part = part.strip()
                        if part:
                            entries.append(NameEntry(
                                entity_id=data_id,
                                name=part,
                                entity_type="Entity",
                                list_name="un",
                            ))
                elif raw:
                    entries.append(NameEntry(
                        entity_id=data_id,
                        name=raw,
                        entity_type="Entity",
                        list_name="un",
                    ))

            # Aliases
            for alias_el in entity.findall("ENTITY_ALIAS"):
                alias_name_el = alias_el.find("ALIAS_NAME")
                if alias_name_el is not None and alias_name_el.text:
                    alias_name = alias_name_el.text.strip()
                    if alias_name:
                        entries.append(NameEntry(
                            entity_id=data_id,
                            name=alias_name,
                            entity_type="Entity",
                            list_name="un",
                        ))

    elif entity_type == "Individual":
        for individual in root.findall(".//INDIVIDUAL"):
            data_id = ""
            data_id_el = individual.find("DATAID")
            if data_id_el is not None and data_id_el.text:
                data_id = data_id_el.text.strip()

            # Build primary name from FIRST_NAME + SECOND_NAME + THIRD_NAME + FOURTH_NAME
            first_name_el = individual.find("FIRST_NAME")
            raw_first = ""
            if first_name_el is not None and first_name_el.text:
                raw_first = first_name_el.text.strip()

            name_parts_for_join: list[str] = []
            remaining_parts: list[str] = []
            for field in ("SECOND_NAME", "THIRD_NAME", "FOURTH_NAME"):
                el = individual.find(field)
                if el is not None and el.text:
                    val = el.text.strip()
                    if val:
                        remaining_parts.append(val)

            if raw_first and ";" in raw_first:
                # First part is the primary FIRST_NAME; alternates get separate entries
                parts = [p.strip() for p in raw_first.split(";") if p.strip()]
                if parts:
                    name_parts_for_join = [parts[0]] + remaining_parts
                    primary_name = " ".join(name_parts_for_join)
                    if primary_name:
                        entries.append(NameEntry(
                            entity_id=data_id,
                            name=primary_name,
                            entity_type="Individual",
                            list_name="un",
                        ))
                    # Alternates: each alternate FIRST_NAME + remaining parts
                    for alt in parts[1:]:
                        alt_name = " ".join([alt] + remaining_parts)
                        if alt_name:
                            entries.append(NameEntry(
                                entity_id=data_id,
                                name=alt_name,
                                entity_type="Individual",
                                list_name="un",
                            ))
            else:
                if raw_first:
                    name_parts_for_join.append(raw_first)
                name_parts_for_join.extend(remaining_parts)
                primary_name = " ".join(name_parts_for_join)
                if primary_name:
                    entries.append(NameEntry(
                        entity_id=data_id,
                        name=primary_name,
                        entity_type="Individual",
                        list_name="un",
                    ))

            # Aliases
            for alias_el in individual.findall("INDIVIDUAL_ALIAS"):
                alias_name_el = alias_el.find("ALIAS_NAME")
                if alias_name_el is not None and alias_name_el.text:
                    alias_name = alias_name_el.text.strip()
                    if alias_name:
                        entries.append(NameEntry(
                            entity_id=data_id,
                            name=alias_name,
                            entity_type="Individual",
                            list_name="un",
                        ))

    return entries


def parse_eu(xml_path: Path, entity_type: str) -> list[NameEntry]:
    """Parse EU sanctions XML for entity or individual names."""
    entries: list[NameEntry] = []
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError as exc:
        logger.error("Failed to parse EU XML %s: %s", xml_path, exc)
        return entries

    root = tree.getroot()
    # Map entity_type to EU classificationCode
    target_code = "E" if entity_type == "Entity" else "P"

    for sanction_entity in root.findall(".//eu:sanctionEntity", EU_NS):
        entity_id = sanction_entity.get("logicalId", "")
        subject_type_el = sanction_entity.find("eu:subjectType", EU_NS)
        if subject_type_el is None:
            continue
        classification = subject_type_el.get("classificationCode", "")
        if classification != target_code:
            continue

        for name_alias in sanction_entity.findall("eu:nameAlias", EU_NS):
            whole_name = name_alias.get("wholeName", "")
            if whole_name and whole_name.strip():
                entries.append(NameEntry(
                    entity_id=entity_id,
                    name=whole_name.strip(),
                    entity_type=entity_type,
                    list_name="eu",
                ))

    return entries


def parse_uk(xml_path: Path, entity_type: str) -> list[NameEntry]:
    """Parse UK OFSI sanctions XML for entity or individual names."""
    entries: list[NameEntry] = []
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError as exc:
        logger.error("Failed to parse UK XML %s: %s", xml_path, exc)
        return entries

    root = tree.getroot()
    for designation in root.findall(".//Designation"):
        ies_el = designation.find("IndividualEntityShip")
        if ies_el is None or ies_el.text is None:
            continue
        ies_text = ies_el.text.strip()
        if ies_text != entity_type:
            continue

        unique_id = ""
        uid_el = designation.find("UniqueID")
        if uid_el is not None and uid_el.text:
            unique_id = uid_el.text.strip()

        for name_el in designation.findall(".//Names/Name"):
            parts: list[str] = []
            for i in range(1, 7):
                field_el = name_el.find(f"Name{i}")
                if field_el is not None and field_el.text:
                    val = field_el.text.strip()
                    if val:
                        parts.append(val)
            if parts:
                name = " ".join(parts)
                entries.append(NameEntry(
                    entity_id=unique_id,
                    name=name,
                    entity_type=entity_type,
                    list_name="uk",
                ))

    return entries


class SanctionsIndex:
    """In-memory name index for fuzzy matching against XML sanctions entries."""

    def __init__(self, entries: list[NameEntry]) -> None:
        self.entries = entries

    def search(self, query: str, entity_type: str, threshold: int = 85) -> list[SanctionsMatch]:
        """Search index for fuzzy matches above threshold."""
        hits: list[SanctionsMatch] = []
        for entry in self.entries:
            if entry.entity_type != entity_type:
                continue
            score = fuzz.token_sort_ratio(query, entry.name)
            if score >= threshold:
                match_type = "exact" if score == 100 else "fuzzy"
                hits.append(SanctionsMatch(
                    list_name=entry.list_name,
                    matched_name=entry.name,
                    match_type=match_type,
                    score=float(score),
                ))
        # Sort by score descending
        hits.sort(key=lambda m: m.score, reverse=True)
        return hits


_DATA_DIR = PathSettings().data_dir
_INDEX: SanctionsIndex | None = None


def _build_index(data_dir: Path | None = None) -> SanctionsIndex:
    """Parse all 4 XML files and build combined name index."""
    cache_dir = (data_dir or _DATA_DIR) / "cache"
    entries: list[NameEntry] = []
    parsers = {
        "ofac": parse_ofac,
        "un": parse_un,
        "eu": parse_eu,
        "uk": parse_uk,
    }
    for list_name, filename in XML_FILES.items():
        path = cache_dir / filename
        if not path.exists():
            logger.warning("XML file not found: %s", path)
            continue
        try:
            # Parse both entity types to build complete index
            for etype in ("Entity", "Individual"):
                entries.extend(parsers[list_name](path, etype))
        except ET.ParseError as exc:
            logger.error("Failed to parse %s: %s", path, exc)
    logger.info("Sanctions index built: %d name entries", len(entries))
    return SanctionsIndex(entries)


def get_sanctions_index(data_dir: Path | None = None) -> SanctionsIndex:
    """Return cached SanctionsIndex, building on first call."""
    global _INDEX
    if _INDEX is None:
        _INDEX = _build_index(data_dir)
    return _INDEX


def reset_sanctions_index() -> None:
    """Reset the module-level index (for testing)."""
    global _INDEX
    _INDEX = None


class ScreenSanctionsFilesTool(ToolBase[ScreenSanctionsFilesInput, ScreenSanctionsFilesData]):
    input_model = ScreenSanctionsFilesInput
    source_id = "sanctions_files"
    name = "screen_sanctions_files"
    description = "Screen an entity name against local sanctions XML files (OFAC, UN, EU, UK)."

    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = data_dir

    async def run(self, inp: ScreenSanctionsFilesInput) -> ToolResult[ScreenSanctionsFilesData]:
        try:
            config = load_screening_config()
            index = get_sanctions_index(self._data_dir)
            threshold = config.xml_fuzzy_threshold

            entity_type = inp.entity_type
            all_matches = index.search(inp.name, entity_type, threshold)

            # Bucket by list
            ofac = [m for m in all_matches if m.list_name == "ofac"]
            un = [m for m in all_matches if m.list_name == "un"]
            eu = [m for m in all_matches if m.list_name == "eu"]
            uk = [m for m in all_matches if m.list_name == "uk"]

            any_match = bool(all_matches)

            return self.success(ScreenSanctionsFilesData(
                ofac=ofac, un=un, eu=eu, uk=uk, any_match=any_match,
            ))
        except Exception as exc:
            return self.failure(f"XML sanctions screening failed: {exc}")
