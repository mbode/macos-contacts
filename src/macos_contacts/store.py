"""The ContactsStore: read-only entry point to the user's Address Book."""

from __future__ import annotations

import enum
import threading
from typing import Any

from macos_contacts._convert import KEYS_TO_FETCH, contact_from_raw
from macos_contacts._pyobjc import (
    CNContact,
    CNContactFetchRequest,
    CNContactStore,
    CNEntityTypeContacts,
    NSDate,
    NSRunLoop,
)
from macos_contacts.errors import FetchError, PermissionDenied
from macos_contacts.models import Contact


class AuthorizationStatus(enum.Enum):
    """TCC authorization state for Contacts (mirrors CNAuthorizationStatus).

    Total over the framework's integer values: one Apple may add that this
    wrapper does not know yet (``limited`` joined in macOS 14) resolves to
    ``unknown`` rather than raising ``ValueError``, keeping the pure
    status query true to its never-raises contract. ``unknown``'s ``-1``
    is a sentinel, not a real framework value; non-integers still raise.
    """

    not_determined = 0
    restricted = 1
    denied = 2
    authorized = 3
    limited = 4
    unknown = -1

    @classmethod
    def _missing_(cls, value: object) -> AuthorizationStatus | None:
        return cls.unknown if isinstance(value, int) else None


_GRANTED = (AuthorizationStatus.authorized, AuthorizationStatus.limited)


def _authorization_status() -> AuthorizationStatus:
    return AuthorizationStatus(
        CNContactStore.authorizationStatusForEntityType_(CNEntityTypeContacts)
    )


class ContactsStore:
    """Read-only access to the Address Book through the Contacts framework.

    Authorization follows the stdlib permission model: the TCC prompt fires
    lazily on the first data access, and denial raises :class:`PermissionDenied`
    (a ``PermissionError``). :meth:`authorize` and :attr:`authorization_status`
    provide explicit control for callers who want the dialog at a chosen
    moment.
    """

    def __init__(self) -> None:
        self._store = CNContactStore.alloc().init()

    @property
    def authorization_status(self) -> AuthorizationStatus:
        """The current TCC status. Pure query: never prompts, never raises.

        A status value this wrapper does not know yet resolves to
        :attr:`AuthorizationStatus.unknown`.
        """
        return _authorization_status()

    def authorize(self) -> None:
        """Ensure Contacts access, prompting only if undetermined. Idempotent.

        Raises:
            PermissionDenied: Access is unavailable. TCC never re-prompts
                once decided, so the fix is in System Settings under
                Privacy & Security > Contacts.
        """
        status = self.authorization_status
        if status in _GRANTED:
            return
        if status is not AuthorizationStatus.not_determined:
            raise PermissionDenied(
                f"Contacts access is {status.name.replace('_', ' ')}; grant it in "
                "System Settings under Privacy & Security > Contacts."
            )
        granted, _error = self._request_access()
        if not granted:
            raise PermissionDenied(
                "Contacts access was denied; grant it in System Settings under "
                "Privacy & Security > Contacts."
            )

    def _request_access(self) -> tuple[bool, Any]:
        """Bridge the completion-handler authorization API synchronously."""
        event = threading.Event()
        outcome: dict[str, Any] = {}

        def completion(granted: bool, error: Any) -> None:
            outcome["granted"] = granted
            outcome["error"] = error
            event.set()

        self._store.requestAccessForEntityType_completionHandler_(
            CNEntityTypeContacts, completion
        )
        # The system dialog is served by this thread's runloop; pump it
        # until TCC delivers the answer.
        while not event.wait(0.05):
            NSRunLoop.currentRunLoop().runUntilDate_(NSDate.distantPast())
        return bool(outcome.get("granted")), outcome.get("error")

    def _ensure_authorized(self) -> None:
        if self.authorization_status not in _GRANTED:
            self.authorize()

    def contacts(self) -> list[Contact]:
        """All unified Contacts in the Address Book, eagerly converted.

        The store's enumeration order — stable across calls, but not
        sorted (roughly insertion/account order); sort the result when
        order matters.

        Raises:
            FetchError: The enumeration failed (store-level failure).
        """
        self._ensure_authorized()
        return self._fetch(predicate=None)

    def search(self, name: str) -> list[Contact]:
        """All Contacts matching a name, eagerly converted.

        Matching is Apple's ``matchingName`` predicate, verified empirically:
        case-insensitive; prefix-matching per name word ("muster" finds
        "Mustermann", "rika" does not find "Erika"); word-order-insensitive
        ("Mustermann Erika" finds "Erika Mustermann"); diacritic-sensitive
        ("Mueller" does not find "Müller"); in effect for organization
        names as well. Email addresses do not match.

        Raises:
            ValueError: ``name`` is empty or whitespace only.
            FetchError: The fetch failed (store-level failure).
        """
        if not name.strip():
            raise ValueError("name must be a non-empty string")
        self._ensure_authorized()
        return self._fetch(predicate=CNContact.predicateForContactsMatchingName_(name))

    def get(self, identifier: str) -> Contact | None:
        """The unified Contact with this identifier, or ``None``.

        ``None`` means no such identifier; a failed fetch raises instead.

        Raises:
            FetchError: The fetch failed (store-level failure, distinct
                from a missing identifier).
        """
        self._ensure_authorized()
        raw, error = self._store.unifiedContactWithIdentifier_keysToFetch_error_(
            identifier, list(KEYS_TO_FETCH), None
        )
        if raw is None:
            if error is not None:
                raise FetchError(f"Contacts fetch failed: {error}")
            return None
        return contact_from_raw(raw)

    def _fetch(self, predicate: Any) -> list[Contact]:
        request = CNContactFetchRequest.alloc().initWithKeysToFetch_(
            list(KEYS_TO_FETCH)
        )
        request.setPredicate_(predicate)
        request.setUnifyResults_(True)
        collected: list[Contact] = []

        def collect(raw: Any, _stop: Any) -> None:
            collected.append(contact_from_raw(raw))

        ok, error = self._store.enumerateContactsWithFetchRequest_error_usingBlock_(
            request, None, collect
        )
        if not ok:
            raise FetchError(f"Contacts fetch failed: {error}")
        return collected
