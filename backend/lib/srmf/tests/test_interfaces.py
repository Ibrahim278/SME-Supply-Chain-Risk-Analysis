"""Tests for srmf.interfaces Protocol definitions (PROV-01).

Validates:
    - All 7 Protocol classes importable
    - All Protocols are @runtime_checkable
    - NullEventSink satisfies EventSink Protocol
    - NullEventSink.emit() is awaitable and returns None
    - Import has zero side effects on os.environ
    - Method counts match contracts for each Protocol
    - Parameter names and return type annotations match between Protocols
      and concrete implementations
"""
from __future__ import annotations

import inspect
import os

import pytest

from srmf.interfaces import (
    AssessmentStore,
    BrightDataClient,
    ConfigProvider,
    EventSink,
    LlmProvider,
    NullEventSink,
    PromptProvider,
    ReferenceDataProvider,
)


# ---------------------------------------------------------------------------
# Importability
# ---------------------------------------------------------------------------


def test_all_protocols_importable(show_output):
    """All 7 Protocol classes and NullEventSink import from srmf.interfaces."""
    protocols = [
        ConfigProvider,
        PromptProvider,
        ReferenceDataProvider,
        AssessmentStore,
        LlmProvider,
        BrightDataClient,
        EventSink,
    ]
    for proto in protocols:
        assert proto is not None, f"{proto.__name__} is None"
    assert NullEventSink is not None
    if show_output:
        names = [p.__name__ for p in protocols] + ["NullEventSink"]
        print(f"Imported {len(names)} names: {', '.join(names)}")


# ---------------------------------------------------------------------------
# @runtime_checkable
# ---------------------------------------------------------------------------


def test_all_protocols_runtime_checkable(show_output):
    """Every Protocol has @runtime_checkable decorator."""
    protocols = {
        "ConfigProvider": ConfigProvider,
        "PromptProvider": PromptProvider,
        "ReferenceDataProvider": ReferenceDataProvider,
        "AssessmentStore": AssessmentStore,
        "LlmProvider": LlmProvider,
        "BrightDataClient": BrightDataClient,
        "EventSink": EventSink,
    }
    for name, proto in protocols.items():
        # runtime_checkable sets _is_runtime_protocol = True
        is_rc = getattr(proto, "_is_runtime_protocol", False)
        assert is_rc, f"{name} is not @runtime_checkable"
        if show_output:
            print(f"{name}: _is_runtime_protocol={is_rc}")


# ---------------------------------------------------------------------------
# NullEventSink
# ---------------------------------------------------------------------------


def test_null_event_sink_isinstance(show_output):
    """NullEventSink() passes isinstance check against EventSink Protocol."""
    sink = NullEventSink()
    result = isinstance(sink, EventSink)
    assert result, "NullEventSink() is not an instance of EventSink"
    if show_output:
        print(f"isinstance(NullEventSink(), EventSink) = {result}")


@pytest.mark.asyncio
async def test_null_event_sink_emit(show_output):
    """NullEventSink.emit() is awaitable and returns None."""
    sink = NullEventSink()
    result = await sink.emit({"type": "test", "data": "hello"})
    assert result is None, f"Expected None, got {result}"
    if show_output:
        print(f"NullEventSink.emit() returned: {result}")


# ---------------------------------------------------------------------------
# Zero side effects
# ---------------------------------------------------------------------------


def test_import_no_side_effects(show_output):
    """Importing srmf.interfaces does not modify os.environ."""
    env_before = dict(os.environ)
    # Force re-evaluation of the module namespace (already imported above,
    # but this proves the import path itself is side-effect-free).
    import importlib
    import srmf.interfaces
    importlib.reload(srmf.interfaces)
    env_after = dict(os.environ)
    assert env_before == env_after, "os.environ was modified during import"
    if show_output:
        print(f"os.environ unchanged: {len(env_before)} vars before and after")


# ---------------------------------------------------------------------------
# Method contract verification helpers
# ---------------------------------------------------------------------------


def _protocol_method_names(proto_cls: type) -> set[str]:
    """Extract method names defined on a Protocol class (excluding dunders)."""
    # Protocol classes store their required attrs in __protocol_attrs__
    attrs = getattr(proto_cls, "__protocol_attrs__", set())
    return {a for a in attrs if not a.startswith("_")}


# ---------------------------------------------------------------------------
# LlmProvider: exactly 3 methods
# ---------------------------------------------------------------------------


def test_llm_provider_methods(show_output):
    """LlmProvider has exactly get_llm, get_summarize_llm, get_embeddings."""
    expected = {"get_llm", "get_summarize_llm", "get_embeddings"}
    actual = _protocol_method_names(LlmProvider)
    assert actual == expected, f"Expected {expected}, got {actual}"

    # Positive isinstance check: a conforming class passes
    class _Good:
        def get_llm(self, model=None): ...
        def get_summarize_llm(self): ...
        def get_embeddings(self): ...

    assert isinstance(_Good(), LlmProvider)

    # Negative isinstance check: missing method fails
    class _Bad:
        def get_llm(self, model=None): ...
        def get_summarize_llm(self): ...

    assert not isinstance(_Bad(), LlmProvider)

    if show_output:
        print(f"LlmProvider methods: {sorted(actual)}")
        print(f"Conforming class passes: True, Non-conforming fails: True")


# ---------------------------------------------------------------------------
# BrightDataClient: exactly 4 methods
# ---------------------------------------------------------------------------


def test_brightdata_client_methods(show_output):
    """BrightDataClient has scrape, scrape_html, scrape_batch, search, search_batch."""
    expected = {"scrape", "scrape_html", "scrape_batch", "search", "search_batch"}
    actual = _protocol_method_names(BrightDataClient)
    assert actual == expected, f"Expected {expected}, got {actual}"

    class _Good:
        async def scrape(self, url): ...
        async def scrape_html(self, url): ...
        async def scrape_batch(self, urls): ...
        async def search(self, query, engine="google", geo_location=None): ...
        async def search_batch(self, queries): ...

    assert isinstance(_Good(), BrightDataClient)

    class _Bad:
        async def scrape(self, url): ...

    assert not isinstance(_Bad(), BrightDataClient)

    if show_output:
        print(f"BrightDataClient methods: {sorted(actual)}")


# ---------------------------------------------------------------------------
# ReferenceDataProvider: exactly 11 methods
# ---------------------------------------------------------------------------


def test_reference_data_provider_methods(show_output):
    """ReferenceDataProvider has 12 methods including resolve_snapshot (Phase 12)."""
    expected = {
        "cpi", "ilab", "tip", "uflpa", "wgi",
        "epi", "gsi", "ituc", "child_labor",
        "sanctions_path", "modern_slavery_statements",
        "resolve_snapshot",
    }
    actual = _protocol_method_names(ReferenceDataProvider)
    assert actual == expected, f"Expected {expected}, got {actual}"

    if show_output:
        print(f"ReferenceDataProvider methods ({len(actual)}): {sorted(actual)}")


# ---------------------------------------------------------------------------
# ConfigProvider: exactly 3 methods
# ---------------------------------------------------------------------------


def test_config_provider_methods(show_output):
    """ConfigProvider has 4 methods including create_snapshot (Phase 12)."""
    expected = {"risk_framework", "source_trust_catalog", "entity_resolution_config", "create_snapshot"}
    actual = _protocol_method_names(ConfigProvider)
    assert actual == expected, f"Expected {expected}, got {actual}"

    if show_output:
        print(f"ConfigProvider methods: {sorted(actual)}")


# ---------------------------------------------------------------------------
# AssessmentStore: exactly 11 methods (clear_run_state removed in Phase 12 D-07)
# ---------------------------------------------------------------------------


def test_assessment_store_methods(show_output):
    """AssessmentStore has all 11 persistence methods (no clear_run_state)."""
    expected = {
        "persist", "fetch", "fetch_all",
        "save_entity_profile", "entity_profile",
        "save_scoring_outcome", "scoring_outcome",
        "save_report", "report",
        "save_pipeline_input", "pipeline_input",
    }
    actual = _protocol_method_names(AssessmentStore)
    assert actual == expected, f"Expected {expected}, got {actual}"

    if show_output:
        print(f"AssessmentStore methods ({len(actual)}): {sorted(actual)}")


# ---------------------------------------------------------------------------
# PromptProvider: exactly 1 method
# ---------------------------------------------------------------------------


def test_prompt_provider_methods(show_output):
    """PromptProvider has load_prompts and create_snapshot (Phase 12)."""
    expected = {"load_prompts", "create_snapshot"}
    actual = _protocol_method_names(PromptProvider)
    assert actual == expected, f"Expected {expected}, got {actual}"

    if show_output:
        print(f"PromptProvider methods: {sorted(actual)}")


# ---------------------------------------------------------------------------
# EventSink: exactly 1 method
# ---------------------------------------------------------------------------


def test_event_sink_methods(show_output):
    """EventSink has exactly emit."""
    expected = {"emit"}
    actual = _protocol_method_names(EventSink)
    assert actual == expected, f"Expected {expected}, got {actual}"

    if show_output:
        print(f"EventSink methods: {sorted(actual)}")


# ---------------------------------------------------------------------------
# Protocol method signature verification
# ---------------------------------------------------------------------------


def _param_names(cls: type, method_name: str) -> list[str]:
    """Return parameter names (excluding 'self') for a method on a class."""
    method = getattr(cls, method_name)
    sig = inspect.signature(method)
    return [p for p in sig.parameters if p != "self"]


def _return_annotation(cls: type, method_name: str):
    """Return the resolved return annotation for a method, or inspect.Parameter.empty.

    Uses typing.get_type_hints() to resolve string annotations from
    ``from __future__ import annotations``.
    """
    import typing
    method = getattr(cls, method_name)
    try:
        hints = typing.get_type_hints(method)
        return hints.get("return", inspect.Parameter.empty)
    except Exception:
        # Fall back to raw signature if resolution fails
        sig = inspect.signature(method)
        return sig.return_annotation


_PROTOCOL_IMPL_PAIRS: list[tuple[str, type, type]] = []


def _load_protocol_impl_pairs() -> list[tuple[str, type, type]]:
    """Lazily load all (label, protocol, impl) tuples."""
    if _PROTOCOL_IMPL_PAIRS:
        return _PROTOCOL_IMPL_PAIRS

    from srmf.providers.brightdata import DefaultBrightDataClient, NullBrightDataClient
    from srmf.providers.config import FileConfigProvider
    from srmf.providers.llm import DefaultLlmProvider
    from srmf.providers.prompts import FilePromptProvider
    from srmf.providers.reference_data import FileReferenceDataProvider
    from srmf.providers.store import FileAssessmentStore

    pairs = [
        ("ConfigProvider / FileConfigProvider", ConfigProvider, FileConfigProvider),
        ("PromptProvider / FilePromptProvider", PromptProvider, FilePromptProvider),
        ("ReferenceDataProvider / FileReferenceDataProvider", ReferenceDataProvider, FileReferenceDataProvider),
        ("AssessmentStore / FileAssessmentStore", AssessmentStore, FileAssessmentStore),
        ("LlmProvider / DefaultLlmProvider", LlmProvider, DefaultLlmProvider),
        ("BrightDataClient / DefaultBrightDataClient", BrightDataClient, DefaultBrightDataClient),
        ("BrightDataClient / NullBrightDataClient", BrightDataClient, NullBrightDataClient),
        ("EventSink / NullEventSink", EventSink, NullEventSink),
    ]
    _PROTOCOL_IMPL_PAIRS.extend(pairs)
    return _PROTOCOL_IMPL_PAIRS


def test_protocol_parameter_names_match(show_output):
    """Parameter names on concrete implementations match their Protocol definitions."""
    pairs = _load_protocol_impl_pairs()
    mismatches: list[str] = []

    for label, proto, impl in pairs:
        method_names = _protocol_method_names(proto)
        for method_name in sorted(method_names):
            proto_params = _param_names(proto, method_name)
            impl_params = _param_names(impl, method_name)
            if proto_params != impl_params:
                mismatches.append(
                    f"  {label}.{method_name}: "
                    f"protocol={proto_params}, impl={impl_params}"
                )
            elif show_output:
                print(f"  {label}.{method_name}: params match {proto_params}")

    if mismatches:
        detail = "\n".join(mismatches)
        pytest.fail(f"Parameter name mismatches:\n{detail}")


def _is_union_type(annotation) -> bool:
    """Check if annotation is a Union type (typing.Union or types.UnionType)."""
    import types
    import typing
    if isinstance(annotation, types.UnionType):
        return True
    return getattr(annotation, "__origin__", None) is typing.Union


def _is_covariant_return(proto_ret, impl_ret) -> bool:
    """Check if impl_ret is a covariant (subtype-compatible) return of proto_ret.

    Handles:
    - Exact match
    - Unresolved string annotation matching type __name__ (from __future__ annotations)
    - impl is a subclass of proto (e.g., ChatOpenAI <: BaseChatModel)
    - Union types (typing.Union and Python 3.10+ X | Y) where impl narrows members
    """
    import typing

    if proto_ret == impl_ret:
        return True

    # Unresolved string annotation (from __future__ import annotations in Protocol)
    # matches a resolved type on the implementation side.
    if isinstance(proto_ret, str) and isinstance(impl_ret, type):
        return proto_ret == impl_ret.__name__
    if isinstance(impl_ret, str) and isinstance(proto_ret, type):
        return impl_ret == proto_ret.__name__

    # Both are concrete classes -- check subclass
    if isinstance(proto_ret, type) and isinstance(impl_ret, type):
        return issubclass(impl_ret, proto_ret)

    # Handle Union types (both typing.Union and types.UnionType)
    if _is_union_type(proto_ret) and _is_union_type(impl_ret):
        proto_args = set(typing.get_args(proto_ret))
        impl_args = set(typing.get_args(impl_ret))
        # Each impl arg must be a subtype of some proto arg
        for ia in impl_args:
            if not any(
                (isinstance(ia, type) and isinstance(pa, type) and issubclass(ia, pa))
                or ia == pa
                for pa in proto_args
            ):
                return False
        return True

    return False


def test_protocol_return_annotations_present(show_output):
    """Concrete implementations have return annotations for all Protocol methods."""
    pairs = _load_protocol_impl_pairs()
    missing: list[str] = []
    empty = inspect.Parameter.empty

    for label, proto, impl in pairs:
        method_names = _protocol_method_names(proto)
        for method_name in sorted(method_names):
            proto_ret = _return_annotation(proto, method_name)
            impl_ret = _return_annotation(impl, method_name)

            if proto_ret != empty and impl_ret == empty:
                missing.append(
                    f"  {label}.{method_name}: protocol annotates {proto_ret}, "
                    f"impl has no return annotation"
                )
            elif show_output:
                status = "both annotated" if proto_ret != empty else "both unannotated"
                print(f"  {label}.{method_name}: {status}")

    if missing:
        detail = "\n".join(missing)
        pytest.fail(f"Missing return annotations on implementations:\n{detail}")


def test_protocol_return_annotations_covariant(show_output):
    """Return types on implementations are covariant with Protocol definitions.

    Implementations may return narrower types (e.g., ChatOpenAI for BaseChatModel)
    which is valid per Liskov Substitution Principle.
    """
    pairs = _load_protocol_impl_pairs()
    violations: list[str] = []
    empty = inspect.Parameter.empty

    for label, proto, impl in pairs:
        method_names = _protocol_method_names(proto)
        for method_name in sorted(method_names):
            proto_ret = _return_annotation(proto, method_name)
            impl_ret = _return_annotation(impl, method_name)

            if proto_ret == empty or impl_ret == empty:
                continue

            if _is_covariant_return(proto_ret, impl_ret):
                if show_output:
                    match_type = "exact" if proto_ret == impl_ret else "covariant"
                    print(f"  {label}.{method_name}: {match_type} ({impl_ret})")
            else:
                violations.append(
                    f"  {label}.{method_name}: "
                    f"protocol={proto_ret}, impl={impl_ret} (not covariant)"
                )

    if violations:
        detail = "\n".join(violations)
        pytest.fail(f"Non-covariant return types:\n{detail}")
