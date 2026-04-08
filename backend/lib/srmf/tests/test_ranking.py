"""Tests for shared ranking module — hybrid scoring and evidence selection."""
from __future__ import annotations

import pytest

from srmf.tools.ranking import (
    apply_confidence_floor,
    is_short_content,
    rank_sections_and_links,
    score_link,
    score_section,
    tokenize,
)
from srmf.tools.models import SectionRecord, LinkRecord


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _section(
    section_id: str = "S-01",
    text: str = "Some generic content.",
    heading_path: list[str] | None = None,
    heading_text: str | None = None,
) -> SectionRecord:
    return SectionRecord(
        section_id=section_id,
        text=text,
        heading_path=heading_path or [],
        heading_text=heading_text,
    )


def _link(
    link_id: str = "L-01",
    href: str = "https://example.com/page",
    anchor_text: str = "Example Link",
    surrounding_text: str = "",
    nearest_heading: str = "",
) -> LinkRecord:
    return LinkRecord(
        link_id=link_id,
        href=href,
        anchor_text=anchor_text,
        surrounding_text=surrounding_text,
        nearest_heading=nearest_heading,
    )


# ---------------------------------------------------------------------------
# TestTokenize
# ---------------------------------------------------------------------------


class TestTokenize:
    """Tests for regex-based tokenizer."""

    def test_basic_tokenization(self, show_output):
        """Splits on non-alphanumeric, filters short tokens."""
        result = tokenize("Acme Corp (US) — sanctions")
        if show_output:
            print(f"Tokens: {sorted(result)}")
        assert "acme" in result
        assert "corp" in result
        assert "us" in result
        assert "sanctions" in result

    def test_filters_single_chars(self, show_output):
        """Single-character tokens are excluded (min length 2)."""
        result = tokenize("a b cd ef")
        if show_output:
            print(f"Tokens: {sorted(result)}")
        assert "a" not in result
        assert "b" not in result
        assert "cd" in result
        assert "ef" in result

    def test_handles_punctuation(self, show_output):
        """Punctuation-heavy text is split cleanly."""
        result = tokenize("risk-assessment, ESG/labor (forced)")
        if show_output:
            print(f"Tokens: {sorted(result)}")
        assert "risk" in result
        assert "assessment" in result
        assert "esg" in result
        assert "labor" in result
        assert "forced" in result

    def test_empty_string(self, show_output):
        result = tokenize("")
        if show_output:
            print(f"Tokens: {result}")
        assert result == set()


# ---------------------------------------------------------------------------
# TestSectionScoring
# ---------------------------------------------------------------------------


class TestSectionScoring:
    """Tests for score_section 5-signal computation."""

    def test_supplier_name_boosts_score(self, show_output):
        """Section containing supplier name scores higher than one without."""
        goal_tokens = {"sanctions", "risk"}
        entity_tokens = {"acme", "corp"}

        with_name = _section(text="Acme Corp was investigated for sanctions violations.")
        without_name = _section(text="The company was investigated for violations.")

        score_with = score_section(with_name, 0, 2, goal_tokens, entity_tokens, "Acme Corp", "", set())
        score_without = score_section(without_name, 1, 2, goal_tokens, entity_tokens, "Acme Corp", "", set())

        if show_output:
            print(f"Score with supplier name: {score_with:.4f}")
            print(f"Score without supplier name: {score_without:.4f}")

        assert score_with > score_without

    def test_risk_keyword_heading_boost(self, show_output):
        """Section with risk keyword in heading scores higher."""
        goal_tokens = {"sanctions"}
        entity_tokens = {"acme"}

        with_risk = _section(
            text="Content about the company.",
            heading_path=["Sanctions", "Enforcement Actions"],
        )
        without_risk = _section(
            text="Content about the company.",
            heading_path=["About Us", "Company History"],
        )

        score_with = score_section(with_risk, 0, 2, goal_tokens, entity_tokens, "Acme", "", set())
        score_without = score_section(without_risk, 0, 2, goal_tokens, entity_tokens, "Acme", "", set())

        if show_output:
            print(f"Score with risk heading: {score_with:.4f}")
            print(f"Score without risk heading: {score_without:.4f}")

        assert score_with > score_without

    def test_country_context_boosts_score(self, show_output):
        """Section mentioning the supplier's country scores higher."""
        goal_tokens = {"sanctions"}
        entity_tokens = {"acme"}

        with_country = _section(text="Acme operations in India face sanctions scrutiny.")
        without_country = _section(text="Acme operations face sanctions scrutiny.")

        score_with = score_section(with_country, 0, 2, goal_tokens, entity_tokens, "Acme", "India", set())
        score_without = score_section(without_country, 0, 2, goal_tokens, entity_tokens, "Acme", "India", set())

        if show_output:
            print(f"Score with country: {score_with:.4f}")
            print(f"Score without country: {score_without:.4f}")

        assert score_with > score_without

    def test_sector_context_boosts_score(self, show_output):
        """Section mentioning the supplier's sector scores higher."""
        goal_tokens = {"violations"}
        entity_tokens = set()

        with_sector = _section(text="Mining sector violations reported.")
        without_sector = _section(text="Violations reported in the area.")

        score_with = score_section(with_sector, 0, 2, goal_tokens, entity_tokens, "", "", {"mining"})
        score_without = score_section(without_sector, 0, 2, goal_tokens, entity_tokens, "", "", {"mining"})

        if show_output:
            print(f"Score with sector: {score_with:.4f}")
            print(f"Score without sector: {score_without:.4f}")

        assert score_with > score_without

    def test_position_decay(self, show_output):
        """Earlier sections get a slight position boost."""
        goal_tokens = set()
        entity_tokens = set()

        sec = _section(text="Same content for both.")
        score_first = score_section(sec, 0, 10, goal_tokens, entity_tokens, "", "", set())
        score_last = score_section(sec, 9, 10, goal_tokens, entity_tokens, "", "", set())

        if show_output:
            print(f"First section score: {score_first:.4f}")
            print(f"Last section score: {score_last:.4f}")

        assert score_first > score_last

    def test_scores_non_negative(self, show_output):
        """Scores are always >= 0 even for empty content."""
        score = score_section(_section(text=""), 0, 1, set(), set(), "", "", set())
        if show_output:
            print(f"Empty section score: {score}")
        assert score >= 0.0

    def test_partial_entity_match_with_longest_token_bonus(self, show_output):
        """Partial entity match gives bonus when longest token is found."""
        goal_tokens = set()
        entity_tokens = {"vedanta", "limited"}

        # Only "vedanta" (the longest token) present — should get partial + bonus
        partial = _section(text="Vedanta was investigated for environmental damage.")
        # Neither token present
        none_match = _section(text="The company was investigated for environmental damage.")

        score_partial = score_section(partial, 0, 2, goal_tokens, entity_tokens, "Vedanta Limited", "", set())
        score_none = score_section(none_match, 0, 2, goal_tokens, entity_tokens, "Vedanta Limited", "", set())

        if show_output:
            print(f"Partial entity (longest token): {score_partial:.4f}")
            print(f"No entity match: {score_none:.4f}")

        assert score_partial > score_none


# ---------------------------------------------------------------------------
# TestLinkScoring
# ---------------------------------------------------------------------------


class TestLinkScoring:
    """Tests for score_link hybrid signal computation."""

    def test_descriptive_anchor_scores_higher(self, show_output):
        """Link with risk keywords scores higher than one without."""
        goal_tokens = {"sanctions", "enforcement"}

        descriptive = _link(
            anchor_text="Sanctions enforcement actions report",
            surrounding_text="View the enforcement actions.",
        )
        vague = _link(
            anchor_text="click here",
            surrounding_text="Some general information.",
        )

        score_desc = score_link(descriptive, goal_tokens, set(), "")
        score_vague = score_link(vague, goal_tokens, set(), "")

        if show_output:
            print(f"Descriptive anchor score: {score_desc:.4f}")
            print(f"Vague anchor score: {score_vague:.4f}")

        assert score_desc > score_vague

    def test_entity_in_context_boosts_score(self, show_output):
        """Link with supplier name in context scores higher."""
        goal_tokens = {"risk"}

        with_entity = _link(
            anchor_text="View Report",
            surrounding_text="Acme Corp risk assessment details.",
        )
        without_entity = _link(
            anchor_text="View Report",
            surrounding_text="General risk assessment details.",
        )

        score_with = score_link(with_entity, goal_tokens, {"acme", "corp"}, "Acme Corp")
        score_without = score_link(without_entity, goal_tokens, {"acme", "corp"}, "Acme Corp")

        if show_output:
            print(f"With entity score: {score_with:.4f}")
            print(f"Without entity score: {score_without:.4f}")

        assert score_with > score_without

    def test_risk_keywords_boost_link(self, show_output):
        """Links with risk keywords in anchor/context score higher."""
        goal_tokens = set()

        with_risk = _link(
            anchor_text="Sanctions compliance report",
            surrounding_text="Enforcement actions listed.",
        )
        without_risk = _link(
            anchor_text="Company overview",
            surrounding_text="General information page.",
        )

        score_with = score_link(with_risk, goal_tokens, set(), "")
        score_without = score_link(without_risk, goal_tokens, set(), "")

        if show_output:
            print(f"Risk keywords score: {score_with:.4f}")
            print(f"No risk keywords score: {score_without:.4f}")

        assert score_with > score_without


# ---------------------------------------------------------------------------
# TestRankSectionsAndLinks
# ---------------------------------------------------------------------------


class TestRankSectionsAndLinks:
    """Tests for the top-level rank_sections_and_links function."""

    def test_top_n_sections_selected(self, show_output):
        """15 sections ranked with max_sections=10 returns 10."""
        sections = [
            _section(section_id=f"S-{i:02d}", text=f"Section {i} about sanctions risk.")
            for i in range(1, 16)
        ]
        links = [_link(link_id=f"L-{i:02d}") for i in range(1, 4)]

        top_sections, top_links, sec_scores, link_scores = rank_sections_and_links(
            sections=sections,
            links=links,
            extraction_goal="sanctions risk assessment",
            supplier_name="Acme Corp",
            supplier_country="US",
            supplier_sector="Manufacturing",
            max_sections=10,
            max_links=15,
        )

        if show_output:
            print(f"Sections returned: {len(top_sections)} / 15")
            print(f"Top scores: {sec_scores[:5]}")

        assert len(top_sections) == 10
        assert len(sec_scores) == 10

    def test_top_m_links_selected(self, show_output):
        """20 links ranked with max_links=15 returns 15."""
        sections = [_section()]
        links = [
            _link(link_id=f"L-{i:02d}", anchor_text=f"Link {i} about compliance")
            for i in range(1, 21)
        ]

        _, top_links, _, link_scores = rank_sections_and_links(
            sections=sections,
            links=links,
            extraction_goal="compliance check",
            supplier_name="Acme Corp",
            supplier_country="US",
            supplier_sector="Manufacturing",
            max_sections=10,
            max_links=15,
        )

        if show_output:
            print(f"Links returned: {len(top_links)} / 20")

        assert len(top_links) == 15
        assert len(link_scores) == 15

    def test_fewer_than_max(self, show_output):
        """3 sections with max_sections=10 returns all 3."""
        sections = [
            _section(section_id=f"S-{i:02d}", text=f"Section {i}")
            for i in range(1, 4)
        ]

        top_sections, _, _, _ = rank_sections_and_links(
            sections=sections,
            links=[],
            extraction_goal="risk",
            supplier_name="Test",
            supplier_country="US",
            supplier_sector="Tech",
            max_sections=10,
        )

        if show_output:
            print(f"Sections returned: {len(top_sections)}")

        assert len(top_sections) == 3

    def test_scores_are_sorted_descending(self, show_output):
        """Returned scores are in descending order."""
        sections = [
            _section(section_id="S-01", text="Acme Corp sanctions violation."),
            _section(section_id="S-02", text="Weather forecast for today."),
            _section(section_id="S-03", text="Acme compliance enforcement actions."),
        ]

        _, _, sec_scores, _ = rank_sections_and_links(
            sections=sections,
            links=[],
            extraction_goal="sanctions risk",
            supplier_name="Acme Corp",
            supplier_country="US",
        )

        if show_output:
            print(f"Scores: {sec_scores}")

        for i in range(len(sec_scores) - 1):
            assert sec_scores[i] >= sec_scores[i + 1]

    def test_no_embeddings_still_works(self, show_output):
        """Works with no embedding sims, using lexical/heading/entity signals."""
        sections = [
            _section(section_id="S-01", text="Acme Corp sanctions violation report."),
            _section(section_id="S-02", text="Weather forecast for tomorrow."),
        ]

        top_sections, _, sec_scores, _ = rank_sections_and_links(
            sections=sections,
            links=[_link()],
            extraction_goal="sanctions risk",
            supplier_name="Acme Corp",
            supplier_country="US",
            supplier_sector="Manufacturing",
        )

        if show_output:
            print(f"Sections: {len(top_sections)}, Scores: {sec_scores}")

        assert len(top_sections) == 2
        # The sanctions-related section should rank first
        assert top_sections[0].section_id == "S-01"

    def test_embedding_sims_influence_ranking(self, show_output):
        """Providing section_sims shifts ranking via hybrid blend."""
        sections = [
            _section(section_id="S-01", text="Weather forecast for tomorrow."),
            _section(section_id="S-02", text="Acme Corp sanctions violation report."),
        ]

        # Without embeddings: S-02 should rank first (has entity + goal tokens)
        top_no_emb, _, scores_no_emb, _ = rank_sections_and_links(
            sections=sections, links=[], extraction_goal="sanctions risk",
            supplier_name="Acme Corp",
        )

        # With embeddings: artificially boost S-01 via high similarity
        top_with_emb, _, scores_with_emb, _ = rank_sections_and_links(
            sections=sections, links=[], extraction_goal="sanctions risk",
            supplier_name="Acme Corp",
            section_sims=[0.99, 0.01],  # heavily favor S-01
        )

        if show_output:
            print(f"No embeddings: {[s.section_id for s in top_no_emb]}, scores={scores_no_emb}")
            print(f"With embeddings: {[s.section_id for s in top_with_emb]}, scores={scores_with_emb}")

        assert top_no_emb[0].section_id == "S-02"
        assert top_with_emb[0].section_id == "S-01"


# ---------------------------------------------------------------------------
# TestShortContent
# ---------------------------------------------------------------------------


class TestShortContent:
    """Tests for is_short_content helper."""

    def test_short_content_true(self, show_output):
        """5 sections of 1000 chars each (5k total) is short."""
        sections = [_section(text="x" * 1000) for _ in range(5)]
        result = is_short_content(sections)
        if show_output:
            print(f"5k chars -> is_short_content: {result}")
        assert result is True

    def test_long_content_false(self, show_output):
        """5 sections of 3000 chars each (15k total) is NOT short."""
        sections = [_section(text="x" * 3000) for _ in range(5)]
        result = is_short_content(sections)
        if show_output:
            print(f"15k chars -> is_short_content: {result}")
        assert result is False

    def test_custom_threshold(self, show_output):
        """Custom threshold overrides the default 10k."""
        sections = [_section(text="x" * 1000) for _ in range(5)]  # 5k total
        result = is_short_content(sections, threshold=3000)
        if show_output:
            print(f"5k chars with 3k threshold -> is_short_content: {result}")
        assert result is False


# ---------------------------------------------------------------------------
# TestConfidenceFloor
# ---------------------------------------------------------------------------


class TestConfidenceFloor:
    """Tests for apply_confidence_floor heuristic."""

    def test_zero_sections_forces_low(self, show_output):
        """0 relevant sections forces confidence to 'low'."""
        result = apply_confidence_floor("high", 0)
        if show_output:
            print(f"high + 0 sections -> {result}")
        assert result == "low"

    def test_one_section_caps_medium(self, show_output):
        """1 relevant section caps 'high' to 'medium'."""
        result = apply_confidence_floor("high", 1)
        if show_output:
            print(f"high + 1 section -> {result}")
        assert result == "medium"

    def test_medium_with_one_section_unchanged(self, show_output):
        """'medium' with 1 section stays 'medium'."""
        result = apply_confidence_floor("medium", 1)
        if show_output:
            print(f"medium + 1 section -> {result}")
        assert result == "medium"

    def test_low_with_one_section_unchanged(self, show_output):
        """'low' with 1 section stays 'low'."""
        result = apply_confidence_floor("low", 1)
        if show_output:
            print(f"low + 1 section -> {result}")
        assert result == "low"

    def test_sufficient_sections_no_cap(self, show_output):
        """5 relevant sections leaves 'high' unchanged."""
        result = apply_confidence_floor("high", 5)
        if show_output:
            print(f"high + 5 sections -> {result}")
        assert result == "high"
