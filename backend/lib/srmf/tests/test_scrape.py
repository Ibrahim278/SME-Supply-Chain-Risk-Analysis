"""Tests for scrape.py — failed domain tracking, scrape_url, scrape_batch."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from srmf.tools.brightdata_mcp import BrightDataError
from srmf.tools.scrape import (
    _failed_domains,
    reset_failed_domains,
    scrape_batch,
    scrape_url,
)


# ---------------------------------------------------------------------------
# scrape_url: domain blocked after thin content
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@patch("srmf.tools.scrape.brightdata_scrape", new_callable=AsyncMock)
async def test_scrape_url_thin_content_blocks_domain(mock_scrape, show_output):
    """Domain is added to _failed_domains when content < 100 chars (thin)."""
    mock_scrape.return_value = "short"  # 5 chars, well under 100

    content, failed = await scrape_url("https://example.com/page")

    if show_output:
        print("\n--- test_scrape_url_thin_content_blocks_domain ---")
        print(f"content={content!r}, failed={failed}")
        print(f"_failed_domains={_failed_domains}")

    assert content == "short"
    assert "example.com" in _failed_domains


# ---------------------------------------------------------------------------
# scrape_url: domain NOT blocked after BrightDataError
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@patch("srmf.tools.scrape.brightdata_scrape", new_callable=AsyncMock)
async def test_scrape_url_brightdata_error_does_not_block_domain(mock_scrape, show_output):
    """BrightDataError should NOT add domain to _failed_domains."""
    mock_scrape.side_effect = BrightDataError("captcha blocked")

    content, failed = await scrape_url("https://example.com/page")

    if show_output:
        print("\n--- test_scrape_url_brightdata_error_does_not_block_domain ---")
        print(f"content={content!r}, failed={failed}")
        print(f"_failed_domains={_failed_domains}")

    assert content is None
    assert len(failed) > 0
    assert "example.com" not in _failed_domains


# ---------------------------------------------------------------------------
# scrape_url: second call to blocked domain returns immediately
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@patch("srmf.tools.scrape.brightdata_scrape", new_callable=AsyncMock)
async def test_scrape_url_blocked_domain_skips_network(mock_scrape, show_output):
    """Second call to a blocked domain returns None without calling brightdata_scrape."""
    # First call: thin content triggers domain block
    mock_scrape.return_value = "tiny"
    await scrape_url("https://blocked.org/page1")

    # Reset mock so we can verify it is NOT called on second attempt
    mock_scrape.reset_mock()

    content, failed = await scrape_url("https://blocked.org/page2")

    if show_output:
        print("\n--- test_scrape_url_blocked_domain_skips_network ---")
        print(f"content={content!r}, failed={failed}")
        print(f"brightdata_scrape called: {mock_scrape.called}")
        print(f"_failed_domains={_failed_domains}")

    assert content is None
    assert "no usable content" in failed[0].lower()
    assert mock_scrape.call_count == 0, "brightdata_scrape should not be called for blocked domain"


# ---------------------------------------------------------------------------
# scrape_batch: already-failed domains filtered out
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@patch("srmf.tools.scrape.brightdata_scrape_batch", new_callable=AsyncMock)
@patch("srmf.tools.scrape.brightdata_scrape", new_callable=AsyncMock)
async def test_scrape_batch_filters_failed_domains(mock_scrape, mock_batch, show_output):
    """scrape_batch should skip URLs on already-failed domains."""
    # Pre-populate failed domains
    _failed_domains.add("bad.com")

    # Mock batch to return good content for the live URL
    mock_batch.return_value = '["Good long content that is definitely over one hundred characters so it passes the minimum content threshold check easily."]'

    urls = [
        "https://bad.com/report",
        "https://good.com/report",
    ]
    results = await scrape_batch(urls)

    if show_output:
        print("\n--- test_scrape_batch_filters_failed_domains ---")
        print(f"results={results}")
        print(f"batch called with: {mock_batch.call_args}")

    # bad.com should be None (skipped), good.com should have content
    assert results["https://bad.com/report"] is None
    # Verify the batch call only included the live URL
    batch_urls = mock_batch.call_args[0][0]
    assert "https://bad.com/report" not in batch_urls
    assert "https://good.com/report" in batch_urls


# ---------------------------------------------------------------------------
# reset_failed_domains: clears the set
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@patch("srmf.tools.scrape.brightdata_scrape", new_callable=AsyncMock)
async def test_reset_failed_domains_clears_set(mock_scrape, show_output):
    """reset_failed_domains() should empty the _failed_domains set."""
    # Block a domain via thin content
    mock_scrape.return_value = "tiny"
    await scrape_url("https://willreset.com/page")

    if show_output:
        print("\n--- test_reset_failed_domains_clears_set ---")
        print(f"Before reset: _failed_domains={_failed_domains}")

    assert "willreset.com" in _failed_domains

    reset_failed_domains()

    if show_output:
        print(f"After reset: _failed_domains={_failed_domains}")

    assert len(_failed_domains) == 0
    assert "willreset.com" not in _failed_domains
