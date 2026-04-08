"""Shared relevance ranking for parsed page sections and links.

Provides a 5-signal lexical scorer (lexical overlap, entity match, heading
boost, country/sector context, position decay) with optional hybrid blending
when pre-computed embedding similarities are supplied.

Public API:
    rank_sections_and_links() -- score + select top-N sections and top-M links
    apply_confidence_floor()  -- heuristic confidence cap from evidence volume
    is_short_content()        -- check if content is short enough to skip ranking

Also exposed for direct use / testing:
    score_section(), score_link(), tokenize(), resolve_country(),
    cosine_similarity(), RISK_KEYWORDS
"""
from __future__ import annotations

import logging
import math
import re

import numpy as np

from srmf.tools.models import LinkRecord, SectionRecord

logger = logging.getLogger(__name__)

_MIN_TOKEN_LEN = 2

# ---------------------------------------------------------------------------
# Risk vocabulary
# ---------------------------------------------------------------------------

RISK_KEYWORDS: set[str] = {
    "sanction", "sanctions", "compliance", "violation", "penalty", "fine",
    "enforcement", "investigation", "lawsuit", "fraud", "corruption",
    "bribery", "esg", "environmental", "labor", "labour", "trafficking",
    "slavery", "embargo", "banned", "debarment", "debarred", "blacklist",
    "pep", "ownership", "beneficial", "director", "officer", "board",
    "subsidiary", "human rights", "pollution", "contamination", "incident",
    "fatality", "death", "protest", "displacement", "tribal", "indigenous",
    "grievance", "whistleblower", "audit", "certification", "exclusion",
}

# ---------------------------------------------------------------------------
# Scoring weights (lexical path)
# ---------------------------------------------------------------------------

W_LEXICAL = 0.30
W_ENTITY = 0.25
W_HEADING = 0.20
W_CONTEXT = 0.15   # country + sector
W_POSITION = 0.10


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------


def tokenize(text: str) -> set[str]:
    """Split text into lowercase alphanumeric tokens, filtering short ones."""
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= _MIN_TOKEN_LEN}


def ngrams(text: str, n: int) -> set[str]:
    """Generate character n-grams for fuzzy substring matching."""
    text = text.lower()
    return {text[i:i + n] for i in range(len(text) - n + 1)} if len(text) >= n else {text}


def substring_match(needle: str, haystack: str) -> bool:
    """Case-insensitive substring check."""
    return needle.lower() in haystack.lower()


def resolve_country(code: str) -> str:
    """Resolve ISO-2/ISO-3 country code to full name. Returns original if unresolvable."""
    if not code or len(code) > 3:
        return code
    import pycountry
    c = pycountry.countries.get(alpha_2=code.upper())
    if c is None:
        c = pycountry.countries.get(alpha_3=code.upper())
    return c.name if c else code


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two vectors."""
    norm = np.linalg.norm(a) * np.linalg.norm(b)
    if norm == 0:
        return 0.0
    return float(np.dot(a, b) / norm)


# ---------------------------------------------------------------------------
# Section scoring — 5 signals
# ---------------------------------------------------------------------------


def score_section(
    section: SectionRecord,
    index: int,
    total: int,
    goal_tokens: set[str],
    entity_tokens: set[str],
    supplier_name: str,
    country_name: str,
    sector_tokens: set[str],
) -> float:
    """Score a section across all five signals."""
    text_tokens = tokenize(section.text)
    heading_text = " ".join(section.heading_path).lower() if section.heading_path else ""
    heading_tokens = tokenize(heading_text)

    # 1. Lexical overlap: what fraction of goal tokens appear in section
    if goal_tokens:
        lexical = len(goal_tokens & text_tokens) / len(goal_tokens)
    else:
        lexical = 0.0

    # 2. Entity match: supplier name presence (substring for multi-word names)
    entity = 0.0
    if supplier_name:
        if substring_match(supplier_name, section.text):
            entity = 1.0
        elif entity_tokens:
            entity = len(entity_tokens & text_tokens) / len(entity_tokens)
            longest = max(entity_tokens, key=len)
            if longest in text_tokens:
                entity = min(1.0, entity + 0.3)

    # 3. Heading boost: risk keywords or entity in heading
    heading = 0.0
    if heading_tokens:
        risk_in_heading = len(RISK_KEYWORDS & heading_tokens)
        entity_in_heading = len(entity_tokens & heading_tokens) if entity_tokens else 0
        goal_in_heading = len(goal_tokens & heading_tokens) if goal_tokens else 0
        heading = min(1.0, (risk_in_heading * 0.2) + (entity_in_heading * 0.3) + (goal_in_heading * 0.15))

    # 4. Context: country and sector presence
    context = 0.0
    context_signals = 0
    context_total = 0
    if country_name:
        context_total += 1
        if substring_match(country_name, section.text):
            context_signals += 1
    if sector_tokens:
        context_total += 1
        if sector_tokens & text_tokens:
            context_signals += 1
    if context_total > 0:
        context = context_signals / context_total

    # 5. Position: slight preference for earlier sections (inverse log decay)
    if total > 1:
        position = 1.0 - (math.log1p(index) / math.log1p(total))
    else:
        position = 1.0

    return (
        W_LEXICAL * lexical
        + W_ENTITY * entity
        + W_HEADING * heading
        + W_CONTEXT * context
        + W_POSITION * position
    )


# ---------------------------------------------------------------------------
# Link scoring
# ---------------------------------------------------------------------------


def score_link(
    link: LinkRecord,
    goal_tokens: set[str],
    entity_tokens: set[str],
    supplier_name: str,
) -> float:
    """Score a link by anchor text and surrounding context relevance."""
    combined = f"{link.anchor_text} {link.surrounding_text}".lower()
    combined_tokens = tokenize(combined)

    lexical = len(goal_tokens & combined_tokens) / len(goal_tokens) if goal_tokens else 0.0

    entity = 0.0
    if supplier_name and substring_match(supplier_name, combined):
        entity = 1.0
    elif entity_tokens:
        entity = len(entity_tokens & combined_tokens) / len(entity_tokens)

    risk_match = len(RISK_KEYWORDS & combined_tokens)
    risk = min(1.0, risk_match * 0.25)

    return 0.4 * lexical + 0.3 * entity + 0.3 * risk


# ---------------------------------------------------------------------------
# Top-level ranking
# ---------------------------------------------------------------------------


def rank_sections_and_links(
    sections: list[SectionRecord],
    links: list[LinkRecord],
    extraction_goal: str,
    supplier_name: str = "",
    supplier_country: str = "",
    supplier_sector: str = "",
    max_sections: int = 10,
    max_links: int = 15,
    section_sims: list[float] | None = None,
    link_sims: list[float] | None = None,
) -> tuple[list[SectionRecord], list[LinkRecord], list[float], list[float]]:
    """Rank sections and links by relevance.

    When section_sims/link_sims are provided (pre-computed cosine similarities
    from instruction-aware embeddings), uses hybrid scoring: 50% semantic +
    50% lexical. Otherwise pure lexical.
    """
    goal_tokens = tokenize(extraction_goal)
    entity_tokens = tokenize(supplier_name)
    country_name = resolve_country(supplier_country)
    sector_tokens = tokenize(supplier_sector)

    use_semantic = section_sims is not None and len(section_sims) == len(sections)

    # Score sections
    scored_sections: list[tuple[int, float]] = []
    for i, s in enumerate(sections):
        lexical = score_section(
            s, i, len(sections), goal_tokens, entity_tokens,
            supplier_name, country_name, sector_tokens,
        )
        if use_semantic:
            score = 0.50 * section_sims[i] + 0.50 * lexical
        else:
            score = lexical
        scored_sections.append((i, score))

    scored_sections.sort(key=lambda x: x[1], reverse=True)
    top = scored_sections[:max_sections]

    # Score links
    use_semantic_links = link_sims is not None and len(link_sims) == len(links)
    scored_links: list[tuple[int, float]] = []
    for i, lnk in enumerate(links):
        lexical = score_link(lnk, goal_tokens, entity_tokens, supplier_name)
        if use_semantic_links:
            score = 0.50 * link_sims[i] + 0.50 * lexical
        else:
            score = lexical
        scored_links.append((i, score))

    scored_links.sort(key=lambda x: x[1], reverse=True)
    top_links = scored_links[:max_links]

    logger.info(
        "Ranked %d/%d sections, %d/%d links",
        len(top), len(sections), len(top_links), len(links),
    )

    return (
        [sections[i] for i, _ in top],
        [links[i] for i, _ in top_links],
        [s for _, s in top],
        [s for _, s in top_links],
    )


# ---------------------------------------------------------------------------
# Utility helpers (from evidence_ranker)
# ---------------------------------------------------------------------------


def apply_confidence_floor(llm_confidence: str, num_relevant_sections: int) -> str:
    """Apply heuristic confidence floor based on evidence volume.

    Prevents hallucinated high-confidence from sparse pages.
    """
    if num_relevant_sections == 0:
        return "low"
    if num_relevant_sections < 2 and llm_confidence == "high":
        return "medium"
    return llm_confidence


def is_short_content(sections: list[SectionRecord], threshold: int = 10000) -> bool:
    """Check if total content is short enough to skip ranking.

    Content under threshold chars includes ALL sections without
    running embedding/ranking.
    """
    total_chars = sum(len(s.text) for s in sections)
    return total_chars < threshold
