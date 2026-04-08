"""Tests for srmf.errors -- error taxonomy hierarchy.

Validates:
- SrmfError base exception
- ConfigurationError subclass (existing)
- ExternalServiceError with service/status_code/retriable metadata
- AssessmentExecutionError for fatal pipeline logic errors
"""
import pytest

from srmf.errors import (
    AssessmentExecutionError,
    ConfigurationError,
    ExternalServiceError,
    SrmfError,
)


class TestSrmfErrorHierarchy:
    """All SRMF exceptions derive from SrmfError."""

    def test_configuration_error_is_srmf_error(self, show_output):
        err = ConfigurationError("bad config")
        assert isinstance(err, SrmfError)
        if show_output:
            print(f"ConfigurationError isinstance SrmfError: {isinstance(err, SrmfError)}")

    def test_external_service_error_is_srmf_error(self, show_output):
        err = ExternalServiceError("timeout")
        assert isinstance(err, SrmfError)
        if show_output:
            print(f"ExternalServiceError isinstance SrmfError: {isinstance(err, SrmfError)}")

    def test_assessment_execution_error_is_srmf_error(self, show_output):
        err = AssessmentExecutionError("graph failed")
        assert isinstance(err, SrmfError)
        if show_output:
            print(f"AssessmentExecutionError isinstance SrmfError: {isinstance(err, SrmfError)}")

    def test_except_srmf_error_catches_all_subclasses(self, show_output):
        """A single except SrmfError catches all three subclass types."""
        caught = []
        for exc_cls, msg in [
            (ConfigurationError, "cfg"),
            (ExternalServiceError, "svc"),
            (AssessmentExecutionError, "exec"),
        ]:
            try:
                raise exc_cls(msg)
            except SrmfError as e:
                caught.append(type(e).__name__)

        assert caught == [
            "ConfigurationError",
            "ExternalServiceError",
            "AssessmentExecutionError",
        ]
        if show_output:
            print(f"Caught via except SrmfError: {caught}")


class TestExternalServiceError:
    """ExternalServiceError carries structured metadata for retry decisions."""

    def test_stores_all_metadata(self, show_output):
        err = ExternalServiceError(
            "yente down",
            service="yente",
            status_code=500,
            retriable=True,
        )
        assert err.service == "yente"
        assert err.status_code == 500
        assert err.retriable is True
        assert str(err) == "yente down"
        if show_output:
            print(f"service={err.service} status_code={err.status_code} retriable={err.retriable}")

    def test_defaults(self, show_output):
        err = ExternalServiceError("generic failure")
        assert err.service is None
        assert err.status_code is None
        assert err.retriable is True
        if show_output:
            print(f"defaults: service={err.service} status_code={err.status_code} retriable={err.retriable}")

    def test_non_retriable(self, show_output):
        err = ExternalServiceError("auth denied", service="openrouter", status_code=401, retriable=False)
        assert err.retriable is False
        if show_output:
            print(f"non-retriable: retriable={err.retriable}")


class TestAssessmentExecutionError:
    """AssessmentExecutionError wraps pipeline logic failures."""

    def test_stores_message(self, show_output):
        err = AssessmentExecutionError("graph routing failed")
        assert str(err) == "graph routing failed"
        if show_output:
            print(f"message: {err}")

    def test_chains_cause(self, show_output):
        original = ValueError("missing state key")
        err = AssessmentExecutionError("pipeline crashed")
        err.__cause__ = original
        assert err.__cause__ is original
        assert isinstance(err.__cause__, ValueError)
        if show_output:
            print(f"__cause__: {err.__cause__}")

    def test_raise_from_chains_cause(self, show_output):
        """raise ... from ... sets __cause__ automatically."""
        original = KeyError("findings")
        try:
            try:
                raise original
            except KeyError as e:
                raise AssessmentExecutionError("pipeline failed") from e
        except AssessmentExecutionError as caught:
            assert caught.__cause__ is original
            if show_output:
                print(f"raise from __cause__: {caught.__cause__}")
