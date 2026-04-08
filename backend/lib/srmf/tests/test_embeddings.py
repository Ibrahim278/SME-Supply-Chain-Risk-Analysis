"""Tests for shared evidence embedding and similarity scoring."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

from srmf.tools.embeddings import (
    DEFAULT_INSTRUCTION,
    EvidenceEmbeddings,
    EvidenceSimilarityScores,
    build_default_query,
    build_link_texts,
    build_section_texts,
    compute_evidence_similarity_scores,
    embed_and_score_evidence,
    embed_evidence_documents,
    format_instruction_query,
)
from srmf.tools.models import LinkRecord, SectionRecord


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _section(text: str = "Some content.", section_id: str = "S-01") -> SectionRecord:
    return SectionRecord(section_id=section_id, text=text, heading_path=[], heading_text=None)


def _link(
    anchor_text: str = "Example",
    surrounding_text: str = "context",
    link_id: str = "L-01",
) -> LinkRecord:
    return LinkRecord(
        link_id=link_id, href="https://example.com",
        anchor_text=anchor_text, surrounding_text=surrounding_text,
        nearest_heading="",
    )


class FakeEmbeddings:
    """Mock embeddings model that returns deterministic vectors."""

    def __init__(self, dim: int = 4):
        self._dim = dim
        self._call_count = 0

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        self._call_count += 1
        # Return unique vectors based on text index
        return [
            [float(i + 1) / (len(texts) + 1)] * self._dim
            for i in range(len(texts))
        ]

    async def aembed_query(self, text: str) -> list[float]:
        self._call_count += 1
        # Return a vector aligned with high-index documents
        return [0.9] * self._dim


# ---------------------------------------------------------------------------
# TestFormatInstructionQuery
# ---------------------------------------------------------------------------


class TestFormatInstructionQuery:

    def test_basic_format(self, show_output):
        result = format_instruction_query("Find sanctions", "Acme Corp US")
        if show_output:
            print(f"Result: {result!r}")
        assert result == "Instruct: Find sanctions\nQuery: Acme Corp US"

    def test_empty_strings(self, show_output):
        result = format_instruction_query("", "")
        if show_output:
            print(f"Result: {result!r}")
        assert result == "Instruct: \nQuery: "


# ---------------------------------------------------------------------------
# TestBuildDefaultQuery
# ---------------------------------------------------------------------------


class TestBuildDefaultQuery:

    def test_full_context(self, show_output):
        result = build_default_query("Acme Corp", "US", "Manufacturing")
        if show_output:
            print(f"Result: {result!r}")
        assert "Acme Corp" in result
        assert "United States" in result  # resolved from US
        assert "Manufacturing" in result

    def test_empty_fields_excluded(self, show_output):
        result = build_default_query("Acme Corp", "", "")
        if show_output:
            print(f"Result: {result!r}")
        assert result == "Acme Corp"

    def test_all_empty(self, show_output):
        result = build_default_query("", "", "")
        if show_output:
            print(f"Result: {result!r}")
        assert result == ""

    def test_country_resolved(self, show_output):
        result = build_default_query("", "IN", "")
        if show_output:
            print(f"Result: {result!r}")
        assert "India" in result


# ---------------------------------------------------------------------------
# TestBuildTexts
# ---------------------------------------------------------------------------


class TestBuildTexts:

    def test_section_texts_truncated(self, show_output):
        sections = [_section(text="x" * 100)]
        result = build_section_texts(sections, max_section_chars=50)
        if show_output:
            print(f"Length: {len(result[0])}")
        assert len(result) == 1
        assert len(result[0]) == 50

    def test_link_texts_combined(self, show_output):
        links = [_link(anchor_text="Report", surrounding_text="annual filing")]
        result = build_link_texts(links)
        if show_output:
            print(f"Result: {result}")
        assert result == ["Report annual filing"]


# ---------------------------------------------------------------------------
# TestEvidenceEmbeddings
# ---------------------------------------------------------------------------


class TestEvidenceEmbeddings:

    def test_cache_round_trip(self, show_output):
        """Serialize to cache payload and deserialize back."""
        original = EvidenceEmbeddings(
            section_embeddings=np.array([[1.0, 2.0], [3.0, 4.0]]),
            link_embeddings=np.array([[5.0, 6.0]]),
        )
        payload = original.to_cache_payload()
        if show_output:
            print(f"Payload keys: {list(payload.keys())}")

        restored = EvidenceEmbeddings.from_cache_payload(payload)
        assert restored.section_embeddings is not None
        assert restored.link_embeddings is not None
        np.testing.assert_array_almost_equal(
            restored.section_embeddings, original.section_embeddings,
        )
        np.testing.assert_array_almost_equal(
            restored.link_embeddings, original.link_embeddings,
        )

    def test_cache_round_trip_none(self, show_output):
        """None embeddings serialize as empty and restore as None."""
        original = EvidenceEmbeddings(None, None)
        payload = original.to_cache_payload()
        if show_output:
            print(f"Payload: {payload}")

        restored = EvidenceEmbeddings.from_cache_payload(payload)
        assert restored.section_embeddings is None
        assert restored.link_embeddings is None

    def test_cache_round_trip_partial(self, show_output):
        """One None, one populated."""
        original = EvidenceEmbeddings(
            section_embeddings=np.array([[1.0, 2.0]]),
            link_embeddings=None,
        )
        payload = original.to_cache_payload()
        restored = EvidenceEmbeddings.from_cache_payload(payload)
        if show_output:
            print(f"Section: {restored.section_embeddings}, Link: {restored.link_embeddings}")
        assert restored.section_embeddings is not None
        assert restored.link_embeddings is None


# ---------------------------------------------------------------------------
# TestEmbedEvidenceDocuments
# ---------------------------------------------------------------------------


class TestEmbedEvidenceDocuments:

    @pytest.mark.asyncio
    async def test_returns_embeddings(self, show_output):
        emb = FakeEmbeddings(dim=3)
        sections = [_section("Section one"), _section("Section two", section_id="S-02")]
        links = [_link()]

        result = await embed_evidence_documents(
            emb, sections=sections, links=links, max_section_chars=100,
        )

        if show_output:
            print(f"Section shape: {result.section_embeddings.shape}")
            print(f"Link shape: {result.link_embeddings.shape}")

        assert result.section_embeddings is not None
        assert result.section_embeddings.shape == (2, 3)
        assert result.link_embeddings is not None
        assert result.link_embeddings.shape == (1, 3)

    @pytest.mark.asyncio
    async def test_none_embeddings_returns_none(self, show_output):
        result = await embed_evidence_documents(
            None, sections=[_section()], links=[_link()], max_section_chars=100,
        )
        if show_output:
            print(f"Section: {result.section_embeddings}, Link: {result.link_embeddings}")
        assert result.section_embeddings is None
        assert result.link_embeddings is None

    @pytest.mark.asyncio
    async def test_empty_inputs(self, show_output):
        emb = FakeEmbeddings()
        result = await embed_evidence_documents(
            emb, sections=[], links=[], max_section_chars=100,
        )
        if show_output:
            print(f"Section: {result.section_embeddings}, Link: {result.link_embeddings}")
        assert result.section_embeddings is None
        assert result.link_embeddings is None

    @pytest.mark.asyncio
    async def test_sections_only_no_links(self, show_output):
        emb = FakeEmbeddings(dim=2)
        result = await embed_evidence_documents(
            emb, sections=[_section()], links=[], max_section_chars=100,
        )
        if show_output:
            print(f"Section: {result.section_embeddings}, Link: {result.link_embeddings}")
        assert result.section_embeddings is not None
        assert result.link_embeddings is None


# ---------------------------------------------------------------------------
# TestComputeEvidenceSimilarityScores
# ---------------------------------------------------------------------------


class TestComputeEvidenceSimilarityScores:

    @pytest.mark.asyncio
    async def test_returns_scores(self, show_output):
        emb = FakeEmbeddings(dim=3)
        evidence = EvidenceEmbeddings(
            section_embeddings=np.array([[0.1, 0.2, 0.3], [0.9, 0.8, 0.7]]),
            link_embeddings=np.array([[0.5, 0.5, 0.5]]),
        )

        result = await compute_evidence_similarity_scores(
            emb,
            instruction="Find sanctions",
            query="Acme Corp",
            evidence_embeddings=evidence,
        )

        if show_output:
            print(f"Section sims: {result.section_sims}")
            print(f"Link sims: {result.link_sims}")

        assert result.section_sims is not None
        assert len(result.section_sims) == 2
        assert result.link_sims is not None
        assert len(result.link_sims) == 1
        # All should be valid floats in [-1, 1] (with float tolerance)
        for s in result.section_sims + result.link_sims:
            assert -1.0 - 1e-9 <= s <= 1.0 + 1e-9

    @pytest.mark.asyncio
    async def test_none_embeddings_returns_none(self, show_output):
        result = await compute_evidence_similarity_scores(
            None,
            instruction="x",
            query="y",
            evidence_embeddings=EvidenceEmbeddings(None, None),
        )
        if show_output:
            print(f"Section: {result.section_sims}, Link: {result.link_sims}")
        assert result.section_sims is None
        assert result.link_sims is None

    @pytest.mark.asyncio
    async def test_partial_evidence(self, show_output):
        """Sections have embeddings, links don't."""
        emb = FakeEmbeddings(dim=2)
        evidence = EvidenceEmbeddings(
            section_embeddings=np.array([[0.5, 0.5]]),
            link_embeddings=None,
        )

        result = await compute_evidence_similarity_scores(
            emb, instruction="x", query="y", evidence_embeddings=evidence,
        )
        if show_output:
            print(f"Section: {result.section_sims}, Link: {result.link_sims}")
        assert result.section_sims is not None
        assert result.link_sims is None


# ---------------------------------------------------------------------------
# TestEmbedAndScoreEvidence
# ---------------------------------------------------------------------------


class TestEmbedAndScoreEvidence:

    @pytest.mark.asyncio
    async def test_convenience_wrapper(self, show_output):
        emb = FakeEmbeddings(dim=3)
        sections = [_section("Section one"), _section("Section two", section_id="S-02")]
        links = [_link()]

        evidence, scores = await embed_and_score_evidence(
            emb,
            instruction="Find risks",
            query="Acme Corp",
            sections=sections,
            links=links,
            max_section_chars=100,
        )

        if show_output:
            print(f"Evidence sections: {evidence.section_embeddings.shape}")
            print(f"Scores: {scores.section_sims}")

        assert evidence.section_embeddings is not None
        assert evidence.link_embeddings is not None
        assert scores.section_sims is not None
        assert len(scores.section_sims) == 2
        assert scores.link_sims is not None
        assert len(scores.link_sims) == 1

    @pytest.mark.asyncio
    async def test_none_embeddings(self, show_output):
        evidence, scores = await embed_and_score_evidence(
            None,
            instruction="x",
            query="y",
            sections=[_section()],
            links=[],
            max_section_chars=100,
        )
        if show_output:
            print(f"Evidence: {evidence}, Scores: {scores}")
        assert evidence.section_embeddings is None
        assert scores.section_sims is None


# ---------------------------------------------------------------------------
# TestDefaultInstruction
# ---------------------------------------------------------------------------


class TestDefaultInstruction:

    def test_default_instruction_is_nonempty(self, show_output):
        if show_output:
            print(f"DEFAULT_INSTRUCTION: {DEFAULT_INSTRUCTION!r}")
        assert len(DEFAULT_INSTRUCTION) > 20
        assert "risk" in DEFAULT_INSTRUCTION.lower()
