"""Store tests (S4 seam): only the non-prompting surface.

Anything that could trigger a TCC dialog (authorize, fetches, get) is
exercised exclusively by the env-gated integration suite
(tests/test_integration.py), never here.
"""

import dataclasses

import pytest

from macos_contacts import AuthorizationStatus, ContactsStore
from macos_contacts._convert import KEYS_TO_FETCH
from macos_contacts.models import Contact


def _to_key(field_name: str) -> str:
    """The snake_case -> camelCase transform, computed independently of the code."""
    first, *rest = field_name.split("_")
    return first + "".join(part.capitalize() for part in rest)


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


class TestFetchKeyCoverage:
    def test_fetch_keys_cover_every_model_field(self) -> None:
        """A field missing from KEYS_TO_FETCH raises on access in the framework."""
        model_fields = {f.name for f in dataclasses.fields(Contact)} - {"raw"}
        assert {_to_key(field) for field in model_fields} == set(KEYS_TO_FETCH)
