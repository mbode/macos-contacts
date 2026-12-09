"""Store tests (S4 seam): only the non-prompting surface.

Anything that could trigger a TCC dialog (authorize, fetches, get) is
exercised exclusively by the env-gated integration suite
(tests/test_integration.py), never here — except fetch *failure* paths,
which run against a fake store object: no ObjC, no TCC (issue #3).
"""

import dataclasses
from typing import Any

import pytest

from macos_contacts import AuthorizationStatus, ContactsStore, FetchError
from macos_contacts._convert import KEYS_TO_FETCH
from macos_contacts.models import Contact


def _to_key(field_name: str) -> str:
    """The snake_case -> camelCase transform, computed independently of the code."""
    first, *rest = field_name.split("_")
    return first + "".join(part.capitalize() for part in rest)


class _FakeStore:
    """Stands in for CNContactStore with scripted results: no ObjC, no TCC."""

    def __init__(
        self,
        fetch: tuple[bool, str | None] = (True, None),
        get: tuple[Any, str | None] = (None, None),
    ) -> None:
        self._fetch_outcome = fetch
        self._get_outcome = get

    def enumerateContactsWithFetchRequest_error_usingBlock_(
        self, request: Any, error: Any, block: Any
    ) -> tuple[bool, str | None]:
        return self._fetch_outcome

    def unifiedContactWithIdentifier_keysToFetch_error_(
        self, identifier: str, keys: Any, error: Any
    ) -> tuple[Any, str | None]:
        return self._get_outcome


def _fake_backed_store(
    monkeypatch: pytest.MonkeyPatch,
    *,
    fetch: tuple[bool, str | None] = (True, None),
    get: tuple[Any, str | None] = (None, None),
) -> ContactsStore:
    """A ContactsStore whose ObjC store is a fake, authorized by fiat."""
    monkeypatch.setattr(ContactsStore, "_ensure_authorized", lambda self: None)
    store = ContactsStore()
    store._store = _FakeStore(fetch=fetch, get=get)
    return store


class TestContactsStore:
    def test_constructs(self) -> None:
        assert isinstance(ContactsStore(), ContactsStore)

    def test_authorization_status_is_a_pure_query(self) -> None:
        # Must answer without any permission prompt.
        status = ContactsStore().authorization_status
        assert isinstance(status, AuthorizationStatus)


class TestSearchValidation:
    """Invalid queries must be rejected before any store (or TCC) access."""

    def test_empty_query_raises_value_error(self) -> None:
        # Apple would reject the predicate with an opaque fetch error.
        with pytest.raises(ValueError, match="non-empty"):
            ContactsStore().search("")

    def test_whitespace_query_raises_value_error(self) -> None:
        # Apple would silently match every contact in the book.
        with pytest.raises(ValueError, match="non-empty"):
            ContactsStore().search("   ")


class TestAuthorizationStatus:
    """The enum is total over integers: an unknown future framework value
    resolves to ``unknown`` instead of raising (issue #3)."""

    def test_unknown_framework_value_maps_to_unknown(self) -> None:
        # Apple grew the enum once already (`limited`, macOS 14); the next
        # addition must not make the pure query raise.
        assert AuthorizationStatus(5) is AuthorizationStatus.unknown

    def test_non_integer_value_still_raises(self) -> None:
        with pytest.raises(ValueError):
            AuthorizationStatus("authorized")


class TestFetchError:
    """Fetch failures raise the typed error; ``get()`` tells a failed fetch
    apart from a missing identifier (issue #3)."""

    def test_enumeration_failure_raises_fetch_error(self, monkeypatch) -> None:
        store = _fake_backed_store(monkeypatch, fetch=(False, "store exploded"))
        with pytest.raises(FetchError, match="store exploded"):
            store.contacts()

    def test_search_failure_raises_fetch_error(self, monkeypatch) -> None:
        store = _fake_backed_store(monkeypatch, fetch=(False, "store exploded"))
        with pytest.raises(FetchError, match="fetch failed"):
            store.search("max")

    def test_get_failure_raises_fetch_error(self, monkeypatch) -> None:
        store = _fake_backed_store(monkeypatch, get=(None, "store exploded"))
        with pytest.raises(FetchError, match="store exploded"):
            store.get("ABC-DEF-1234")

    def test_get_missing_identifier_is_still_none(self, monkeypatch) -> None:
        store = _fake_backed_store(monkeypatch, get=(None, None))
        assert store.get("ABC-DEF-1234") is None


class TestFetchKeyCoverage:
    def test_fetch_keys_cover_every_model_field(self) -> None:
        """A field missing from KEYS_TO_FETCH raises on access in the framework."""
        model_fields = {f.name for f in dataclasses.fields(Contact)} - {"raw"}
        assert {_to_key(field) for field in model_fields} == set(KEYS_TO_FETCH)
