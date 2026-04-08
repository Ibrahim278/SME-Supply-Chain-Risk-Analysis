"""DEPRECATED: Use srmf.tools.ranking instead.

Thin re-export shim for backward compatibility.
"""
from srmf.tools.ranking import (  # noqa: F401
    apply_confidence_floor,
    cosine_similarity,
    is_short_content,
    rank_sections_and_links,
    score_link,
    score_section,
    tokenize,
)

# Preserve old names for any lingering callers
rank_evidence = rank_sections_and_links
_score_section = score_section
_score_link = score_link
_tokenize = tokenize
