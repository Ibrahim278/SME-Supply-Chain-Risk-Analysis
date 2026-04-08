"""Tool dependency container."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from srmf.interfaces import AssessmentStore
from srmf.settings import SrmfSettings
from srmf.snapshots import RunContext


@dataclass(frozen=True)
class ToolDeps:
    run_context: RunContext              # required -- carries all snapshots
    assessment_store: AssessmentStore    # required -- mutable state
    http_client: httpx.AsyncClient
    llm: Any = None              # BaseChatModel | None -- Any to avoid import cycle
    summarize_llm: Any = None    # BaseChatModel | None -- separate model for summarize tool
    embeddings: Any = None       # Embeddings | None -- Any to avoid import cycle
    supplier_country: str = ""   # ISO-2 country code, injected at run start
    settings: SrmfSettings | None = None  # settings tree for config access
    reference_data_provider: Any = None  # ReferenceDataProvider | None -- for Plan 2 tools
    usage_tracker: Any = None    # UsageTracker | None -- for out-of-band LLM call tracking
