"""Tests for Phase 16 evidence pipeline Pydantic models."""
from __future__ import annotations

import pytest
from pydantic import ValidationError


def test_section_record_basic(show_output):
    """SectionRecord validates with required fields only."""
    from srmf.tools.models import SectionRecord

    s = SectionRecord(section_id="S-01", text="content")
    assert s.section_id == "S-01"
    assert s.text == "content"
    assert s.heading_path == []
    assert s.source_format == "html"
    if show_output:
        print(f"SectionRecord: {s.model_dump()}")


def test_section_record_full(show_output):
    """SectionRecord validates with all optional fields."""
    from srmf.tools.models import SectionRecord

    s = SectionRecord(
        section_id="S-01",
        heading_path=["About"],
        heading_text="About Us",
        text="content",
        char_start=0,
        char_end=100,
        source_format="html",
        metadata={"lang": "en"},
    )
    assert s.heading_path == ["About"]
    assert s.heading_text == "About Us"
    if show_output:
        print(f"SectionRecord full: {s.model_dump()}")


def test_section_record_forbids_extra():
    """SectionRecord rejects extra fields (extra='forbid')."""
    from srmf.tools.models import SectionRecord

    with pytest.raises(ValidationError):
        SectionRecord(section_id="S-01", text="content", bogus_field="nope")


def test_link_record_basic(show_output):
    """LinkRecord validates with required fields."""
    from srmf.tools.models import LinkRecord

    lr = LinkRecord(
        link_id="L-01",
        href="https://example.com",
        anchor_text="SEC Filing",
        surrounding_text="View the SEC Filing...",
        heading_path=["Documents"],
        source_format="html",
    )
    assert lr.link_id == "L-01"
    assert lr.href == "https://example.com"
    if show_output:
        print(f"LinkRecord: {lr.model_dump()}")


def test_link_record_optional_fields(show_output):
    """LinkRecord validates with is_same_domain and source_section_id."""
    from srmf.tools.models import LinkRecord

    lr = LinkRecord(
        link_id="L-01",
        href="https://example.com",
        is_same_domain=True,
        source_section_id="S-01",
    )
    assert lr.is_same_domain is True
    assert lr.source_section_id == "S-01"
    if show_output:
        print(f"LinkRecord optional: {lr.model_dump()}")


def test_evidence_item(show_output):
    """EvidenceItem validates with kind and id."""
    from srmf.tools.models import EvidenceItem

    e = EvidenceItem(kind="section", id="S-01", quote="relevant text", why_used="matches goal")
    assert e.kind == "section"
    assert e.id == "S-01"
    if show_output:
        print(f"EvidenceItem: {e.model_dump()}")


def test_relevant_link(show_output):
    """RelevantLink validates."""
    from srmf.tools.models import RelevantLink

    rl = RelevantLink(
        link_id="L-03",
        href="https://sec.gov/filing",
        anchor_text="SEC filing",
        why_relevant="Leads to financial data",
        evidence="Near section S-02",
    )
    assert rl.href == "https://sec.gov/filing"
    if show_output:
        print(f"RelevantLink: {rl.model_dump()}")


def test_page_metadata(show_output):
    """PageMetadata validates with url, title, source_format."""
    from srmf.tools.models import PageMetadata

    pm = PageMetadata(url="https://example.com", title="Test", source_format="html")
    assert pm.url == "https://example.com"
    assert pm.source_format == "html"
    if show_output:
        print(f"PageMetadata: {pm.model_dump()}")


def test_ranked_evidence(show_output):
    """RankedEvidence validates with sections and links."""
    from srmf.tools.models import RankedEvidence, SectionRecord, LinkRecord

    re_obj = RankedEvidence(
        sections=[SectionRecord(section_id="S-01", text="content")],
        links=[LinkRecord(link_id="L-01", href="https://x.com")],
        section_scores=[0.95],
        link_scores=[0.8],
        total_sections_parsed=5,
        total_links_parsed=10,
    )
    assert len(re_obj.sections) == 1
    assert len(re_obj.links) == 1
    if show_output:
        print(f"RankedEvidence: {re_obj.model_dump()}")


def test_summarize_data_backward_compat(show_output):
    """SummarizeData with NO new fields still validates (backward compat)."""
    from srmf.tools.models import SummarizeData

    d = SummarizeData(url="x", summary="y")
    assert d.url == "x"
    assert d.summary == "y"
    assert d.evidence_used == []
    assert d.relevant_links == []
    assert d.answers == {}
    assert d.gaps == []
    assert d.extraction_confidence == "low"
    if show_output:
        print(f"SummarizeData backward compat: {d.model_dump()}")


def test_summarize_data_new_fields(show_output):
    """SummarizeData with new structured evidence fields validates."""
    from srmf.tools.models import SummarizeData

    d = SummarizeData(
        url="x",
        summary="y",
        evidence_used=[{"kind": "section", "id": "S-01"}],
        relevant_links=[{"href": "https://example.com"}],
        answers={"key": "val"},
        gaps=["missing info"],
        extraction_confidence="high",
    )
    assert len(d.evidence_used) == 1
    assert d.evidence_used[0].kind == "section"
    assert len(d.relevant_links) == 1
    assert d.answers == {"key": "val"}
    assert d.gaps == ["missing info"]
    assert d.extraction_confidence == "high"
    if show_output:
        print(f"SummarizeData new fields: {d.model_dump()}")
