"""Typed event dataclasses for SRMF pipeline observability.

Provides 11 typed event subclasses and a base AssessmentEvent for structured
pipeline event emission. All events support to_dict() for JSON serialization.

Events are emitted via EventSink.emit() and consumed by CLI display,
logging, and future platform integration.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field

__all__ = [
    "AssessmentEvent",
    "AssessmentStarted",
    "NodeStarted",
    "NodeCompleted",
    "ToolCalled",
    "ToolCompleted",
    "ToolFailed",
    "LlmCompleted",
    "RunWarning",
    "RunCompleted",
    "RunFailed",
    "RunCancelled",
]


# ---------------------------------------------------------------------------
# Base event
# ---------------------------------------------------------------------------


@dataclass
class AssessmentEvent:
    """Base class for all pipeline events.

    Fields:
        run_id:         Unique identifier for the assessment run.
        event_type:     Discriminator string, overridden by each subclass.
        timestamp:      Unix epoch (float), auto-set via time.time() if not provided.
        schema_version: Event schema version for forward compatibility.
    """

    run_id: str
    event_type: str = ""
    timestamp: float = 0.0
    schema_version: str = "1"

    def __post_init__(self) -> None:
        if self.timestamp == 0.0:
            self.timestamp = time.time()

    def to_dict(self) -> dict:
        """Serialize to a JSON-compatible dict."""
        return asdict(self)


# ---------------------------------------------------------------------------
# Lifecycle events
# ---------------------------------------------------------------------------


@dataclass
class AssessmentStarted(AssessmentEvent):
    """Emitted when an assessment run begins."""

    event_type: str = "assessment_started"
    supplier_name: str = ""
    country_code: str = ""


@dataclass
class NodeStarted(AssessmentEvent):
    """Emitted when a pipeline graph node begins execution."""

    event_type: str = "node_started"
    node_name: str = ""


@dataclass
class NodeCompleted(AssessmentEvent):
    """Emitted when a pipeline graph node finishes execution."""

    event_type: str = "node_completed"
    node_name: str = ""
    duration_seconds: float = 0.0


# ---------------------------------------------------------------------------
# Tool events
# ---------------------------------------------------------------------------


@dataclass
class ToolCalled(AssessmentEvent):
    """Emitted when a tool invocation starts."""

    event_type: str = "tool_called"
    tool_name: str = ""
    node_name: str = ""
    args: str = ""


@dataclass
class ToolCompleted(AssessmentEvent):
    """Emitted when a tool invocation completes successfully."""

    event_type: str = "tool_completed"
    tool_name: str = ""
    node_name: str = ""
    result_preview: str = ""


@dataclass
class ToolFailed(AssessmentEvent):
    """Emitted when a tool invocation fails."""

    event_type: str = "tool_failed"
    tool_name: str = ""
    node_name: str = ""
    error: str = ""


# ---------------------------------------------------------------------------
# LLM events
# ---------------------------------------------------------------------------


@dataclass
class LlmCompleted(AssessmentEvent):
    """Emitted when an LLM call completes (success or error)."""

    event_type: str = "llm_completed"
    node_name: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    elapsed_seconds: float = 0.0
    model: str = ""
    content: str = ""
    tool_calls: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Run-level events
# ---------------------------------------------------------------------------


@dataclass
class RunWarning(AssessmentEvent):
    """Emitted for non-fatal runtime warnings (recursion limit, fallback, etc.)."""

    event_type: str = "run_warning"
    message: str = ""
    context: dict = field(default_factory=dict)


@dataclass
class RunCompleted(AssessmentEvent):
    """Emitted when the full assessment run completes successfully."""

    event_type: str = "run_completed"
    duration_seconds: float = 0.0
    findings_count: int = 0


@dataclass
class RunFailed(AssessmentEvent):
    """Emitted when the assessment run fails with an unrecoverable error."""

    event_type: str = "run_failed"
    error_type: str = ""
    error_message: str = ""


@dataclass
class RunCancelled(AssessmentEvent):
    """Emitted when the assessment run is cancelled."""

    event_type: str = "run_cancelled"
    reason: str = "unknown"
