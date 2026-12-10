"""Store tests (S4 seam): only the non-prompting surface.

Anything that could trigger a TCC dialog (authorize, fetches, get) is
exercised exclusively by the env-gated integration suite
(tests/test_integration.py), never here — except failure paths and the
write verbs, which run against fake store and save-request objects: no
real fetches, no real saves, no TCC (issue #3).
"""

import dataclasses
from dataclasses import replace
from typing import Any

import pytest

import macos_contacts.store as store_module
from macos_contacts import (
    AuthorizationStatus,
    ContactsStore,
    FetchError,
    PermissionDenied,
    SaveError,
)
from macos_contacts._convert import KEYS_TO_FETCH, contact_from_raw
from macos_contacts._pyobjc import (
    CNContactTypeOrganization,
    CNContactTypePerson,
    CNMutableContact,
)
from macos_contacts.models import Contact, ContactType, DateComponents


def _to_key(field_name: str) -> str:
    """The snake_case -> camelCase transform, computed independently of the code."""
    first, *rest = field_name.split("_")
    return first + "".join(part.capitalize() for part in rest)


class _FakeNSError:
    """Stands in for an NSError: domain, code, and a printable description."""

    def __init__(self, domain: str, code: int, text: str = "store exploded") -> None:
        self._domain = domain
        self._code = code
        self._text = text

    def domain(self) -> str:
        return self._domain

    def code(self) -> int:
        return self._code

    def __str__(self) -> str:
        return self._text


class _FakeRaw:
    """Stands in for a fetched CNContact: every _SPEC getter plus the
    write-path hooks (mutableCopy, linkedContacts), scripted per test
    through camelCase keyword overrides."""

    _DEFAULTS: dict[str, Any] = {
        "identifier": "fake:ABPerson",
        "contactType": CNContactTypePerson,
        "givenName": "",
        "middleName": "",
        "familyName": "",
        "previousFamilyName": "",
        "namePrefix": "",
        "nameSuffix": "",
        "nickname": "",
        "phoneticGivenName": "",
        "phoneticMiddleName": "",
        "phoneticFamilyName": "",
        "phoneticOrganizationName": "",
        "organizationName": "",
        "departmentName": "",
        "jobTitle": "",
        "phoneNumbers": [],
        "emailAddresses": [],
        "postalAddresses": [],
        "urlAddresses": [],
        "dates": [],
        "birthday": None,
        "nonGregorianBirthday": None,
        "instantMessageAddresses": [],
        "socialProfiles": [],
        "contactRelations": [],
        "creationDate": None,
        "modificationDate": None,
        "imageDataAvailable": False,
    }

    def __init__(
        self, linked: list["_FakeRaw"] | None = None, **overrides: Any
    ) -> None:
        self._values = {**self._DEFAULTS, **overrides}
        self._linked = list(linked) if linked else []

    def mutableCopy(self) -> "_FakeMutableRaw":
        return _FakeMutableRaw(self)

    def linkedContacts(self) -> list["_FakeRaw"]:
        return self._linked

    def identifier(self) -> Any:
        return self._values["identifier"]

    def __getattr__(self, name: str) -> Any:
        try:
            value = self.__dict__["_values"][name]
        except KeyError:
            raise AttributeError(name) from None
        return lambda: value


class _FakeMutableRaw:
    """Stands in for a CNMutableContact: records setter calls."""

    def __init__(self, source: _FakeRaw) -> None:
        self._values = dict(source._values)
        self.calls: list[tuple[str, Any]] = []

    def identifier(self) -> Any:
        return self._values["identifier"]

    def setIdentifier_(self, value: Any) -> None:
        self._values["identifier"] = value

    def __getattr__(self, name: str) -> Any:
        if name.startswith("set") and name.endswith("_"):

            def setter(value: Any, _name: str = name) -> None:
                self.calls.append((_name, value))
                key = _name[3:-1]
                self._values[key[0].lower() + key[1:]] = value

            return setter
        try:
            value = self.__dict__["_values"][name]
        except KeyError:
            raise AttributeError(name) from None
        return lambda: value


class _RecordingAlloc:
    """Mimics pyobjc's ``alloc()``/``init()`` chain for the request stand-in."""

    def __init__(self, cls: "type[_RecordingSaveRequest]") -> None:
        self._cls = cls

    def init(self) -> "_RecordingSaveRequest":
        return self._cls()


class _RecordingSaveRequest:
    """Stands in for a CNSaveRequest, recording the routed operations.

    The store module constructs it through its real ``_new_save_request``
    path (patched in for the ``CNSaveRequest`` name), so request
    authoring is exercised for real. ``instances`` tracks what production
    created; ``_fake_backed_store`` clears it per store.
    """

    instances: "list[_RecordingSaveRequest]" = []

    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.transaction_author: Any = None
        _RecordingSaveRequest.instances.append(self)

    @classmethod
    def alloc(cls) -> _RecordingAlloc:
        return _RecordingAlloc(cls)

    def setTransactionAuthor_(self, author: Any) -> None:
        self.transaction_author = author

    def addContact_toContainerWithIdentifier_(
        self, contact: Any, container: Any
    ) -> None:
        self.calls.append(("add", contact, container))

    def updateContact_(self, contact: Any) -> None:
        self.calls.append(("update", contact))

    def deleteContact_(self, contact: Any) -> None:
        self.calls.append(("delete", contact))


class _FakeStore:
    """Stands in for CNContactStore with scripted results: no ObjC, no TCC.

    ``gets`` sequences per-call fetch outcomes; without it, ``get`` reuses
    its single scripted outcome. ``save_calls`` records every executed
    save request, so tests can prove a save was never issued;
    ``get_calls`` and ``fetch_requests`` record fetch inputs and fetch
    requests for the write paths' assertions.
    """

    def __init__(
        self,
        fetch: tuple[bool, Any] = (True, None),
        get: tuple[Any, Any] = (None, None),
        gets: list[tuple[Any, Any]] | None = None,
        save: tuple[bool, Any] = (True, None),
        enumerate_raws: list[_FakeRaw] | None = None,
    ) -> None:
        self._fetch_outcome = fetch
        self._get_outcome = get
        self._get_outcomes = gets
        self._save_outcome = save
        self._enumerate_raws = enumerate_raws
        self.save_calls: list[Any] = []
        self.get_calls: list[tuple[str, Any]] = []
        self.fetch_requests: list[Any] = []

    def enumerateContactsWithFetchRequest_error_usingBlock_(
        self, request: Any, error: Any, block: Any
    ) -> tuple[bool, Any]:
        self.fetch_requests.append(request)
        for raw in self._enumerate_raws or ():
            block(raw, None)
        return self._fetch_outcome

    def unifiedContactWithIdentifier_keysToFetch_error_(
        self, identifier: str, keys: Any, error: Any
    ) -> tuple[Any, Any]:
        self.get_calls.append((identifier, keys))
        if self._get_outcomes is not None:
            return self._get_outcomes.pop(0)
        return self._get_outcome

    def executeSaveRequest_error_(self, request: Any, error: Any) -> tuple[bool, Any]:
        self.save_calls.append(request)
        return self._save_outcome


def _fake_backed_store(
    monkeypatch: pytest.MonkeyPatch,
    *,
    fetch: tuple[bool, Any] = (True, None),
    get: tuple[Any, Any] = (None, None),
    gets: list[tuple[Any, Any]] | None = None,
    save: tuple[bool, Any] = (True, None),
    enumerate_raws: list[_FakeRaw] | None = None,
) -> ContactsStore:
    """A ContactsStore whose ObjC store is a fake, authorized by fiat.

    The ``CNSaveRequest`` name is patched for a recording stand-in, so
    production's construct-and-author path runs for real against it —
    and fake mutables never meet real ObjC save requests, which
    type-check their arguments. Tests read ``_RecordingSaveRequest.instances``.
    """
    monkeypatch.setattr(ContactsStore, "_ensure_authorized", lambda self: None)
    monkeypatch.setattr(store_module, "CNSaveRequest", _RecordingSaveRequest)
    _RecordingSaveRequest.instances.clear()
    store = ContactsStore()
    store._store = _FakeStore(
        fetch=fetch,
        get=get,
        gets=gets,
        save=save,
        enumerate_raws=enumerate_raws,
    )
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
        store = _fake_backed_store(
            monkeypatch, get=(None, _FakeNSError("CNErrorDomain", 2))
        )
        with pytest.raises(FetchError, match="store exploded"):
            store.get("ABC-DEF-1234")

    def test_get_missing_identifier_is_still_none(self, monkeypatch) -> None:
        store = _fake_backed_store(monkeypatch, get=(None, None))
        assert store.get("ABC-DEF-1234") is None

    def test_get_treats_record_does_not_exist_as_missing(self, monkeypatch) -> None:
        # macOS 27 reports a missing identifier as CNErrorDomain 200
        # (CNErrorCodeRecordDoesNotExist) instead of a clean nil-result
        # miss, so get() must map it to None or its Contact | None
        # contract is a lie (issue #12).
        store = _fake_backed_store(
            monkeypatch, get=(None, _FakeNSError("CNErrorDomain", 200))
        )
        assert store.get("ABC-DEF-1234") is None

    def test_get_still_raises_for_other_fetch_errors(self, monkeypatch) -> None:
        # The repair must not swallow genuine fetch failures.
        store = _fake_backed_store(
            monkeypatch, get=(None, _FakeNSError("CNErrorDomain", 400))
        )
        with pytest.raises(FetchError, match="Contacts fetch failed"):
            store.get("ABC-DEF-1234")


class TestFetchKeyCoverage:
    def test_fetch_keys_cover_every_model_field(self) -> None:
        """A field missing from KEYS_TO_FETCH raises on access in the framework."""
        model_fields = {f.name for f in dataclasses.fields(Contact)} - {"raw"}
        assert {_to_key(field) for field in model_fields} == set(KEYS_TO_FETCH)


class TestAdd:
    def test_add_routes_a_fresh_mutable_into_the_default_container(
        self, monkeypatch
    ) -> None:
        # The nil container identifier means the default container, and
        # only a CNMutableContact may enter a save request (ADR-0006).
        raw = _FakeRaw(identifier="created:ABPerson", jobTitle="Seer")
        store = _fake_backed_store(monkeypatch, get=(raw, None))
        result = store.add(contact_from_raw(_FakeRaw(givenName="Max", jobTitle="Seer")))
        [request] = _RecordingSaveRequest.instances
        [(op, mutable, container)] = request.calls
        assert op == "add"
        assert container is None
        assert isinstance(mutable, CNMutableContact)
        assert mutable.givenName() == "Max"  # the full value was written
        assert mutable.contactType() == CNContactTypePerson  # the kind too (#15)
        assert request.transaction_author == "macos-contacts"
        # The return is the authoritative value under the store-assigned
        # identifier, never the input's.
        assert result.job_title == "Seer"
        assert result.identifier == "created:ABPerson"

    def test_add_carries_the_input_contact_type(self, monkeypatch) -> None:
        # The input's kind rides the created record: the store honors a
        # contactType set before the first save (measured, issue #15) —
        # an organization-typed input must not silently become a person.
        raw = _FakeRaw(
            identifier="created:ABPerson",
            contactType=CNContactTypeOrganization,
            organizationName="Musterfirma GmbH",
        )
        store = _fake_backed_store(monkeypatch, get=(raw, None))
        result = store.add(
            contact_from_raw(
                _FakeRaw(
                    contactType=CNContactTypeOrganization,
                    organizationName="Musterfirma GmbH",
                )
            )
        )
        [request] = _RecordingSaveRequest.instances
        [(op, mutable, _container)] = request.calls
        assert op == "add"
        assert mutable.contactType() == CNContactTypeOrganization
        assert result.contact_type is ContactType.organization

    def test_add_treats_success_without_a_visible_contact_as_failure(
        self, monkeypatch
    ) -> None:
        # Measured failure mode: this framework reports success for
        # no-ops, so the post-save fetch is the guard (ADR-0006).
        store = _fake_backed_store(monkeypatch, get=(None, None))
        with pytest.raises(SaveError, match="no contact is visible"):
            store.add(contact_from_raw(_FakeRaw()))
        [request] = _RecordingSaveRequest.instances
        assert request.calls  # the save was attempted

    def test_add_save_failure_raises_save_error_with_code_and_error(
        self, monkeypatch
    ) -> None:
        store = _fake_backed_store(
            monkeypatch, save=(False, _FakeNSError("CNErrorDomain", 500, "boom"))
        )
        with pytest.raises(SaveError, match="Contacts save failed") as caught:
            store.add(contact_from_raw(_FakeRaw()))
        assert caught.value.code == 500
        assert "boom" in str(caught.value)

    def test_add_maps_authorization_denied_to_permission_denied(
        self, monkeypatch
    ) -> None:
        store = _fake_backed_store(
            monkeypatch, save=(False, _FakeNSError("CNErrorDomain", 100, "denied"))
        )
        with pytest.raises(PermissionDenied, match="Privacy & Security"):
            store.add(contact_from_raw(_FakeRaw()))


class TestUpdate:
    def test_update_saves_only_the_differing_fields(self, monkeypatch) -> None:
        # The surgical diff (ADR-0006): a mutableCopy of the fetched raw,
        # only the differing writable fields set, routed as updateContact:,
        # and the return is the fresh post-save value.
        fresh_raw = _FakeRaw(
            identifier="real:ABPerson", givenName="Erika", jobTitle="Chef"
        )
        saved_raw = _FakeRaw(
            identifier="real:ABPerson", givenName="Max", jobTitle="Chef"
        )
        store = _fake_backed_store(
            monkeypatch, gets=[(fresh_raw, None), (saved_raw, None)]
        )
        handed = replace(contact_from_raw(fresh_raw), given_name="Max")
        result = store.update(handed)
        [request] = _RecordingSaveRequest.instances
        [(op, mutable)] = request.calls
        assert op == "update"
        assert mutable.calls == [("setGivenName_", "Max")]  # only the diff
        assert result.given_name == "Max"
        assert result.job_title == "Chef"

    def test_update_without_changes_skips_the_save(self, monkeypatch) -> None:
        # A no-diff update must not even build a save request: saves bump
        # modification_date (ADR-0006).
        raw = _FakeRaw(identifier="real:ABPerson", givenName="Erika")
        store = _fake_backed_store(monkeypatch, get=(raw, None))
        current = contact_from_raw(raw)
        assert store.update(current) == current
        assert _RecordingSaveRequest.instances == []
        assert store._store.save_calls == []

    def test_update_of_a_missing_contact_raises(self, monkeypatch) -> None:
        store = _fake_backed_store(monkeypatch, get=(None, None))
        with pytest.raises(SaveError, match="no longer exists"):
            store.update(contact_from_raw(_FakeRaw(identifier="gone:ABPerson")))

    def test_update_success_without_a_visible_contact_raises(self, monkeypatch) -> None:
        # add/update return a fresh get(); a None there raises (issue #12).
        fresh_raw = _FakeRaw(identifier="real:ABPerson", givenName="Erika")
        store = _fake_backed_store(monkeypatch, gets=[(fresh_raw, None), (None, None)])
        handed = replace(contact_from_raw(fresh_raw), given_name="Max")
        with pytest.raises(SaveError, match="no longer visible"):
            store.update(handed)

    def test_update_writes_a_changed_contact_type(self, monkeypatch) -> None:
        # The store accepts a kind change on an existing record (measured,
        # issue #15), so a differing contact_type joins the surgical diff
        # — and here it is the only difference, so it is the only write.
        fresh_raw = _FakeRaw(identifier="real:ABPerson", givenName="Erika")
        saved_raw = _FakeRaw(
            identifier="real:ABPerson",
            givenName="Erika",
            contactType=CNContactTypeOrganization,
        )
        store = _fake_backed_store(
            monkeypatch, gets=[(fresh_raw, None), (saved_raw, None)]
        )
        handed = replace(
            contact_from_raw(fresh_raw), contact_type=ContactType.organization
        )
        result = store.update(handed)
        [request] = _RecordingSaveRequest.instances
        [(op, mutable)] = request.calls
        assert op == "update"
        assert mutable.calls == [("setContactType_", CNContactTypeOrganization)]
        assert result.contact_type is ContactType.organization

    def test_update_maps_the_note_wall_to_a_plain_language_save_error(
        self, monkeypatch
    ) -> None:
        # NSCocoaErrorDomain 134092, measured on update (ADR-0006): macOS
        # rejects third-party changes to note-bearing contacts, and
        # nothing lands when it fires.
        raw = _FakeRaw(identifier="real:ABPerson")
        store = _fake_backed_store(
            monkeypatch,
            get=(raw, None),
            save=(False, _FakeNSError("NSCocoaErrorDomain", 134092, "faulted")),
        )
        with pytest.raises(SaveError, match="note-bearing") as caught:
            store.update(replace(contact_from_raw(raw), given_name="Max"))
        assert caught.value.code == 134092

    def test_update_surfaces_partial_date_rejection_as_is(self, monkeypatch) -> None:
        # No pre-validation (issue #12): the store's CNErrorDomain 302
        # names the offending key paths — richer than any wrapper
        # pre-check — so it surfaces through SaveError untouched.
        raw = _FakeRaw(identifier="real:ABPerson")
        store = _fake_backed_store(
            monkeypatch,
            get=(raw, None),
            save=(
                False,
                _FakeNSError(
                    "CNErrorDomain",
                    302,
                    "Partial date components are not allowed for key path birthday",
                ),
            ),
        )
        partial = DateComponents(year=1990, month=None, day=None)
        handed = replace(contact_from_raw(raw), birthday=partial)
        with pytest.raises(SaveError, match="key path birthday") as caught:
            store.update(handed)
        assert caught.value.code == 302


class TestDelete:
    def test_delete_resolves_and_deletes_each_backing_record(self, monkeypatch) -> None:
        # Unification does not span deletes: handing the unified mutable
        # to deleteContact: reports success and deletes nothing, so every
        # backing record is resolved and deleted individually (ADR-0006).
        member_1 = _FakeRaw(identifier="member-1:ABPerson")
        member_2 = _FakeRaw(identifier="member-2:ABPerson")
        unified = _FakeRaw(identifier="unified:ABPerson", linked=[member_1, member_2])
        store = _fake_backed_store(monkeypatch, get=(unified, None), enumerate_raws=[])
        store.delete(contact_from_raw(unified))
        [request] = _RecordingSaveRequest.instances
        assert [(op, mutable.identifier()) for op, mutable in request.calls] == [
            ("delete", "member-1:ABPerson"),
            ("delete", "member-2:ABPerson"),
        ]
        # Resolution starts from the unified raw, fetched with the
        # linkedContacts key — pyobjc exports no constant for it (issue #12).
        [(identifier, keys)] = store._store.get_calls
        assert identifier == "unified:ABPerson"
        assert "linkedContacts" in keys

    def test_delete_falls_back_to_the_raw_when_nothing_is_linked(
        self, monkeypatch
    ) -> None:
        raw = _FakeRaw(identifier="plain:ABPerson")
        store = _fake_backed_store(monkeypatch, get=(raw, None), enumerate_raws=[])
        store.delete(contact_from_raw(raw))
        [request] = _RecordingSaveRequest.instances
        [(op, mutable)] = request.calls
        assert (op, mutable.identifier()) == ("delete", "plain:ABPerson")

    def test_delete_of_a_missing_contact_raises(self, monkeypatch) -> None:
        store = _fake_backed_store(monkeypatch, get=(None, None))
        with pytest.raises(SaveError, match="no longer exists"):
            store.delete(contact_from_raw(_FakeRaw(identifier="gone:ABPerson")))

    def test_delete_raises_when_a_backing_record_survives(self, monkeypatch) -> None:
        # Never trust this path's success return (ADR-0006): the backing
        # records are re-resolved afterwards and a survivor raises. The
        # verification enumerates non-unified — a unified pass would
        # hide members behind the merged presentation.
        survivor = _FakeRaw(identifier="member-1:ABPerson")
        unified = _FakeRaw(
            identifier="unified:ABPerson",
            linked=[_FakeRaw(identifier="member-1:ABPerson")],
        )
        store = _fake_backed_store(
            monkeypatch, get=(unified, None), enumerate_raws=[survivor]
        )
        with pytest.raises(SaveError, match="member-1:ABPerson"):
            store.delete(contact_from_raw(unified))
        [request] = _RecordingSaveRequest.instances
        assert request.calls  # the delete was attempted before verification
        [verification] = store._store.fetch_requests
        assert verification.unifyResults() is False
