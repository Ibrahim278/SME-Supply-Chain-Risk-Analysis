"""Shared evidence embedding and similarity scoring.

Embeds parsed page sections and links, then scores them against an
instruction-aware query using asymmetric retrieval (Qwen3-Embedding format:
``Instruct: ...\\nQuery: ...`` on the query side, documents embedded raw).

The embedding model is always passed in by the caller (dependency inversion).

Public API:
    embed_evidence_documents()           -- embed sections + links (cacheable)
    compute_evidence_similarity_scores() -- score against a query
    embed_and_score_evidence()           -- convenience: both in one call
    format_instruction_query()           -- build Instruct:/Query: string

Data classes:
    EvidenceEmbeddings       -- cached document embeddings
    EvidenceSimilarityScores -- cosine similarity results
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

import numpy as np

from srmf.tools.models import LinkRecord, SectionRecord
from srmf.tools.ranking import cosine_similarity

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Protocol for embedding model (avoids importing langchain_openai)
# ---------------------------------------------------------------------------


@runtime_checkable
class EmbeddingsLike(Protocol):
    async def aembed_documents(self, texts: list[str]) -> list[list[float]]: ...
    async def aembed_query(self, text: str) -> list[float]: ...


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvidenceEmbeddings:
    """Pre-computed embeddings for sections and links (query-independent)."""

    section_embeddings: np.ndarray | None
    link_embeddings: np.ndarray | None

    def to_cache_payload(self) -> dict[str, list[list[float]]]:
        payload: dict[str, list[list[float]]] = {}
        if self.section_embeddings is not None:
            payload["section_embeddings"] = self.section_embeddings.tolist()
        if self.link_embeddings is not None:
            payload["link_embeddings"] = self.link_embeddings.tolist()
        return payload

    @classmethod
    def from_cache_payload(cls, payload: Mapping[str, Any]) -> EvidenceEmbeddings:
        raw_sections = payload.get("section_embeddings")
        raw_links = payload.get("link_embeddings")
        return cls(
            section_embeddings=np.array(raw_sections) if raw_sections else None,
            link_embeddings=np.array(raw_links) if raw_links else None,
        )


@dataclass(frozen=True)
class EvidenceSimilarityScores:
    """Cosine similarity scores between a query and document embeddings."""

    section_sims: list[float] | None
    link_sims: list[float] | None


# ---------------------------------------------------------------------------
# Text preparation
# ---------------------------------------------------------------------------


DEFAULT_INSTRUCTION = (
    "Given a supplier risk assessment query, retrieve page sections "
    "containing evidence about the supplier's risk profile"
)


def build_default_query(
    supplier_name: str,
    supplier_country: str,
    supplier_sector: str,
) -> str:
    """Build default embedding query from supplier context.

    Uses resolved country name for better semantic matching.
    Does NOT include extraction_goal — that signal is already
    captured by lexical ranking (50% weight) and would double-count.
    """
    from srmf.tools.ranking import resolve_country

    country = resolve_country(supplier_country) if supplier_country else ""
    parts = [p for p in [supplier_name, country, supplier_sector] if p]
    return " ".join(parts)


def format_instruction_query(instruction: str, query: str) -> str:
    """Build asymmetric retrieval query in Qwen3-Embedding format."""
    return f"Instruct: {instruction}\nQuery: {query}"


def build_section_texts(
    sections: Sequence[SectionRecord],
    max_section_chars: int,
) -> list[str]:
    """Prepare section texts for embedding (truncated, raw — no prefix)."""
    return [s.text[:max_section_chars] for s in sections]


def build_link_texts(links: Sequence[LinkRecord]) -> list[str]:
    """Prepare link texts for embedding (anchor + context, raw — no prefix)."""
    return [f"{lnk.anchor_text} {lnk.surrounding_text}".strip() for lnk in links]


# ---------------------------------------------------------------------------
# Layer 1: embed documents (cacheable, query-independent)
# ---------------------------------------------------------------------------


async def embed_evidence_documents(
    embeddings: EmbeddingsLike | None,
    *,
    sections: Sequence[SectionRecord],
    links: Sequence[LinkRecord],
    max_section_chars: int,
) -> EvidenceEmbeddings:
    """Embed sections and links in a single batch call.

    Documents are embedded raw (no prefix) per asymmetric retrieval convention.
    Returns EvidenceEmbeddings suitable for caching and later scoring.
    """
    if embeddings is None:
        return EvidenceEmbeddings(None, None)

    section_texts = build_section_texts(sections, max_section_chars)
    link_texts = build_link_texts(links)

    all_texts = section_texts + link_texts
    if not all_texts:
        return EvidenceEmbeddings(None, None)

    raw = await embeddings.aembed_documents(all_texts)
    all_embs = np.array(raw)

    n_sections = len(section_texts)
    section_embs = all_embs[:n_sections] if n_sections > 0 else None
    link_embs = all_embs[n_sections:] if len(link_texts) > 0 else None
    return EvidenceEmbeddings(section_embs, link_embs)


# ---------------------------------------------------------------------------
# Layer 2: score against a query
# ---------------------------------------------------------------------------


async def compute_evidence_similarity_scores(
    embeddings: EmbeddingsLike | None,
    *,
    instruction: str,
    query: str,
    evidence_embeddings: EvidenceEmbeddings,
) -> EvidenceSimilarityScores:
    """Compute cosine similarity between an instruction-aware query and evidence.

    The query is formatted as ``Instruct: {instruction}\\nQuery: {query}``
    and embedded via ``aembed_query``. Similarities are computed against
    the pre-computed document embeddings.
    """
    if embeddings is None:
        return EvidenceSimilarityScores(None, None)

    query_text = format_instruction_query(instruction, query)
    raw_query = await embeddings.aembed_query(query_text)
    query_emb = np.array(raw_query)

    section_sims = None
    if evidence_embeddings.section_embeddings is not None:
        section_sims = [
            cosine_similarity(query_emb, se)
            for se in evidence_embeddings.section_embeddings
        ]

    link_sims = None
    if evidence_embeddings.link_embeddings is not None:
        link_sims = [
            cosine_similarity(query_emb, le)
            for le in evidence_embeddings.link_embeddings
        ]

    return EvidenceSimilarityScores(section_sims, link_sims)


# ---------------------------------------------------------------------------
# Convenience: both in one call
# ---------------------------------------------------------------------------


async def embed_and_score_evidence(
    embeddings: EmbeddingsLike | None,
    *,
    instruction: str,
    query: str,
    sections: Sequence[SectionRecord],
    links: Sequence[LinkRecord],
    max_section_chars: int,
) -> tuple[EvidenceEmbeddings, EvidenceSimilarityScores]:
    """Embed documents and score against a query in one call.

    Convenience wrapper for callers that don't need caching between
    the embed and score steps.
    """
    evidence = await embed_evidence_documents(
        embeddings,
        sections=sections,
        links=links,
        max_section_chars=max_section_chars,
    )
    scores = await compute_evidence_similarity_scores(
        embeddings,
        instruction=instruction,
        query=query,
        evidence_embeddings=evidence,
    )
    return evidence, scores
