"""The ContactsStore: read and write entry point to the user's Address Book."""

from __future__ import annotations

import enum
import threading
from collections.abc import Callable
from typing import Any

from macos_contacts._convert import (
    KEYS_TO_FETCH,
    contact_from_raw,
    mutable_contact_from_contact,
    set_differing_fields,
)
from macos_contacts._pyobjc import (
    CNContact,
    CNContactFetchRequest,
    CNContactStore,
    CNEntityTypeContacts,
    CNErrorCodeAuthorizationDenied,
    CNErrorCodeRecordDoesNotExist,
    CNErrorDomain,
    CNSaveRequest,
    NSCocoaErrorDomain,
    NSDate,
    NSRunLoop,
)
from macos_contacts.errors import FetchError, PermissionDenied, SaveError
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


def _is_error(error: Any, domain: Any, code: Any) -> bool:
    """Whether an ``NSError`` reports this domain and code."""
    return str(error.domain()) == str(domain) and int(error.code()) == int(code)


def _is_record_not_found(error: Any) -> bool:
    """Whether a fetch error reports a missing record, not a failure.

    macOS 27 reports a missing identifier as ``CNErrorDomain`` code 200
    (``CNErrorCodeRecordDoesNotExist``) with a nil result, instead of the
    clean nil-with-no-error miss the API suggests — measured against a
    real store (issue #12). ``get()`` must treat it as missing or its
    ``Contact | None`` contract is a lie.
    """
    return _is_error(error, CNErrorDomain, CNErrorCodeRecordDoesNotExist)


#: Every save runs as a transaction on the library's name (ADR-0006).
_TRANSACTION_AUTHOR = "macos-contacts"

#: NSCocoaErrorDomain code for the note wall: macOS rejects third-party
#: saves that touch note-bearing contacts — measured on macOS 27; no
#: public constant is known. Nothing lands when it fires.
_NS_ERROR_NOTE_BLOCKED = 134092


def _save_failure(error: Any) -> Exception:
    """Map a failed save to the typed errors (issue #12, ADR-0006)."""
    if _is_error(error, CNErrorDomain, CNErrorCodeAuthorizationDenied):
        return PermissionDenied(
            "Contacts access was denied; grant it in System Settings under "
            "Privacy & Security > Contacts."
        )
    if _is_error(error, NSCocoaErrorDomain, _NS_ERROR_NOTE_BLOCKED):
        return SaveError(
            "macOS blocked the save: the contact carries a note, and only "
            "apps holding Apple's contacts-notes entitlement (such as "
            "Contacts.app) may change note-bearing contacts — remove or "
            "edit the note in Contacts.app, or make the change there.",
            code=int(error.code()),
            error=error,
        )
    return SaveError(
        f"Contacts save failed: {error}", code=int(error.code()), error=error
    )


#: The delete path resolves backing records, which needs the linked
#: members — a store detail the model never exposes. pyobjc does not
#: export ``CNContactLinkedContactsKey`` (measured), so the key rides in
#: as a literal, like ADR-0001's date keys; ``TestFetchKeyCoverage``
#: guards that the model's own keys stay ``_SPEC``-derived (issue #12).
_DELETE_KEYS_TO_FETCH: tuple[str, ...] = KEYS_TO_FETCH + ("linkedContacts",)


def _authorization_status() -> AuthorizationStatus:
    return AuthorizationStatus(
        CNContactStore.authorizationStatusForEntityType_(CNEntityTypeContacts)
    )


class ContactsStore:
    """Read and write access to the Address Book through the Contacts framework.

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

        ``None`` means no such identifier — including the
        ``CNErrorCodeRecordDoesNotExist`` report macOS 27 delivers for
        one; a failed fetch raises instead.

        Raises:
            FetchError: The fetch failed (store-level failure, distinct
                from a missing identifier).
        """
        raw = self._fetch_raw(identifier, KEYS_TO_FETCH)
        return None if raw is None else contact_from_raw(raw)

    def add(self, contact: Contact) -> Contact:
        """Create ``contact`` in the default container and return the stored value.

        The input's ``identifier`` is ignored — the store assigns one, and
        the returned :class:`Contact` carries it. The input's
        ``contact_type`` is carried onto the created record (measured:
        the store honors the kind set before the first save, issue #15).
        Only the default container is targeted; containers arrive with
        the groups/accounts API (#8). Read-only fields (the store dates,
        the image flag) and the OS-withheld ``note`` (ADR-0003) are never
        written.

        The save is verified — this framework reports success for no-ops,
        so ``add`` re-fetches and raises if nothing became visible
        (ADR-0006).

        Raises:
            SaveError: The store rejected the save, or reported success
                while nothing became visible.
            PermissionDenied: Contacts access was denied for this save.
            FetchError: The verification fetch failed.
        """
        self._ensure_authorized()
        mutable = mutable_contact_from_contact(contact)
        request = self._new_save_request()
        request.addContact_toContainerWithIdentifier_(mutable, None)
        self._execute_save(request)
        # Measured (issue #12's integration round-trip): the save assigns
        # the persisted identifier onto the mutable — how add() knows what
        # to fetch. The fake-backed tests cannot falsify this; the
        # env-gated suite is the guard.
        created = self.get(str(mutable.identifier()))
        if created is None:
            raise SaveError(
                "the save reported success but no contact is visible under "
                f"identifier {str(mutable.identifier())!r}"
            )
        return created

    def update(self, contact: Contact) -> Contact:
        """Write ``contact`` as the new value of the Contact it addresses.

        The Contact addressed is ``contact.identifier``. Its current value
        is fetched fresh and the handed value applied as a surgical diff
        (ADR-0006): only the writable fields that differ are set, on a
        ``mutableCopy`` of the fetched raw — the one object kind a save
        request accepts. A value that differs nowhere skips the save
        entirely (no ``modification_date`` bump) and returns the current
        value. ``contact_type`` is among the diffed fields — the store
        accepts a kind change on an existing record (measured, issue #15)
        — while ``identifier``, the store dates, the image flag, and the
        OS-withheld ``note`` (ADR-0003) are never written.

        The return is the authoritative post-save value, fetched fresh.

        Raises:
            SaveError: The Contact no longer exists, the store rejected
                the save, or nothing is visible after a reported success.
            PermissionDenied: Contacts access was denied for this save.
            FetchError: A fetch in the flow failed.
        """
        fresh = self.get(contact.identifier)
        if fresh is None:
            raise SaveError(
                f"cannot update contact {contact.identifier!r}: it no longer exists"
            )
        mutable = fresh.raw.mutableCopy()
        if not set_differing_fields(mutable, fresh, contact):
            return fresh
        request = self._new_save_request()
        request.updateContact_(mutable)
        self._execute_save(request)
        after = self.get(contact.identifier)
        if after is None:
            raise SaveError(
                f"the save reported success but contact "
                f"{contact.identifier!r} is no longer visible"
            )
        return after

    def delete(self, contact: Contact) -> None:
        """Delete the record(s) behind the contact from the Address Book.

        The Contact addressed is ``contact.identifier``. Unification does
        not span deletes (ADR-0006), so the backing records are resolved
        — the linked members for a linked contact, the fetched raw itself
        otherwise — and each is deleted individually, because handing the
        unified value to ``deleteContact:`` reports success while
        deleting nothing. The success return is never trusted: the
        backing identifiers are re-checked afterwards, and a survivor
        raises.

        Raises:
            SaveError: The Contact no longer exists, the store rejected
                the delete, or a backing record survived a reported
                success.
            PermissionDenied: Contacts access was denied for this delete.
            FetchError: A fetch in the flow failed.
        """
        identifier = contact.identifier
        raw = self._fetch_raw(identifier, _DELETE_KEYS_TO_FETCH)
        if raw is None:
            raise SaveError(
                f"cannot delete contact {identifier!r}: it no longer exists"
            )
        backing = list(raw.linkedContacts()) or [raw]
        request = self._new_save_request()
        for record in backing:
            request.deleteContact_(record.mutableCopy())
        self._execute_save(request)
        survivors = self._surviving_identifiers(
            [str(record.identifier()) for record in backing]
        )
        if survivors:
            raise SaveError(
                "the delete reported success but backing record(s) are "
                f"still present: {survivors}"
            )

    def _enumerate(self, request: Any, collect: Callable[[Any, Any], None]) -> None:
        """Run a fetch request to completion, raising on a reported failure."""
        ok, error = self._store.enumerateContactsWithFetchRequest_error_usingBlock_(
            request, None, collect
        )
        if not ok:
            raise FetchError(f"Contacts fetch failed: {error}")

    def _fetch(self, predicate: Any) -> list[Contact]:
        request = CNContactFetchRequest.alloc().initWithKeysToFetch_(
            list(KEYS_TO_FETCH)
        )
        request.setPredicate_(predicate)
        request.setUnifyResults_(True)
        collected: list[Contact] = []

        def collect(raw: Any, _stop: Any) -> None:
            collected.append(contact_from_raw(raw))

        self._enumerate(request, collect)
        return collected

    def _fetch_raw(self, identifier: str, keys: tuple[str, ...]) -> Any:
        """The unified raw under ``identifier``, fetched with ``keys``.

        ``None`` covers a clean miss and the record-not-found report
        macOS 27 delivers for one (see :func:`_is_record_not_found`);
        every other failure raises. ``get()`` and ``delete()`` share
        this preflight — with their own key lists.
        """
        self._ensure_authorized()
        raw, error = self._store.unifiedContactWithIdentifier_keysToFetch_error_(
            identifier, list(keys), None
        )
        if raw is None:
            if error is None or _is_record_not_found(error):
                return None
            raise FetchError(f"Contacts fetch failed: {error}")
        return raw

    def _surviving_identifiers(self, identifiers: list[str]) -> list[str]:
        """Which of ``identifiers`` still exist, per non-unified enumeration.

        Unified enumeration hides members behind the merged presentation
        (measured, ADR-0006), so the check runs with
        ``unifyResults = False`` over the backing record identifiers.
        """
        request = CNContactFetchRequest.alloc().initWithKeysToFetch_(["identifier"])
        request.setPredicate_(
            CNContact.predicateForContactsWithIdentifiers_(identifiers)
        )
        request.setUnifyResults_(False)
        survivors: list[str] = []

        def collect(raw: Any, _stop: Any) -> None:
            survivors.append(str(raw.identifier()))

        self._enumerate(request, collect)
        return survivors

    def _new_save_request(self) -> Any:
        """A save request authored ``macos-contacts`` (ADR-0006)."""
        request = CNSaveRequest.alloc().init()
        request.setTransactionAuthor_(_TRANSACTION_AUTHOR)
        return request

    def _execute_save(self, request: Any) -> None:
        """Run a save request, mapping a reported failure to typed errors."""
        ok, error = self._store.executeSaveRequest_error_(request, None)
        if not ok:
            raise _save_failure(error)
