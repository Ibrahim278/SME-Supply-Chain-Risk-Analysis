"""SRMF error hierarchy.

Phase 10: SrmfError base + ConfigurationError.
Phase 14: ExternalServiceError, AssessmentExecutionError.
"""
from __future__ import annotations


class SrmfError(Exception):
    """Base exception for all SRMF errors."""


class ConfigurationError(SrmfError):
    """Raised for missing or invalid configuration."""


class ExternalServiceError(SrmfError):
    """External API/service failure (BrightData, OpenSanctions, LLM provider).

    Carries structured metadata for platform retry decisions.
    """

    def __init__(
        self,
        message: str,
        *,
        service: str | None = None,
        status_code: int | None = None,
        retriable: bool = True,
    ) -> None:
        super().__init__(message)
        self.service = service
        self.status_code = status_code
        self.retriable = retriable


class AssessmentExecutionError(SrmfError):
    """Fatal error during pipeline graph execution.

    Wraps unexpected errors with the original as __cause__ for debugging.
    """
