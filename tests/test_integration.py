"""Real-store integration suite (S5 seam). Opt-in only.

Never runs in CI. Enable with ``MACOS_CONTACTS_INTEGRATION=1``; the first
run triggers the macOS permission prompt (attributed to your terminal
app). This suite is also the acceptance test for the fetchability of the
``creationDate``/``modificationDate`` keys, whose constants are absent
from pyobjc's metadata (see ADR-0001).
"""

import datetime
import os

import pytest

from macos_contacts import AuthorizationStatus, Contact, ContactsStore

pytestmark = pytest.mark.skipif(
    os.environ.get("MACOS_CONTACTS_INTEGRATION") != "1",
    reason="set MACOS_CONTACTS_INTEGRATION=1 to run against the real Address Book",
)


@pytest.fixture(scope="module")
def store() -> ContactsStore:
    store = ContactsStore()
    store.authorize()  # prompts on the very first run only
    return store


def test_authorize_is_idempotent(store: ContactsStore) -> None:
    store.authorize()  # already granted; must be a no-op


def test_status_is_granted(store: ContactsStore) -> None:
    assert store.authorization_status in (
        AuthorizationStatus.authorized,
        AuthorizationStatus.limited,
    )


def test_contacts_roundtrip(store: ContactsStore) -> None:
    """The main path: enumerate, eagerly convert, and keep .raw everywhere."""
    contacts = store.contacts()
    assert contacts, "Address Book unexpectedly empty"
    sample = contacts[0]
    assert isinstance(sample, Contact)
    assert sample.raw is not None
    # Verified assumption: these keys are fetchable even though pyobjc does
    # not export their constants.
    assert isinstance(sample.creation_date, datetime.datetime | None)
    assert isinstance(sample.modification_date, datetime.datetime | None)


def test_search_finds_a_known_contact(store: ContactsStore) -> None:
    contacts = store.contacts()
    named = [c for c in contacts if c.given_name]
    if not named:
        pytest.skip("no named contacts in the Address Book")
    needle = named[0].given_name
    hits = store.search(needle)
    assert named[0].identifier in {h.identifier for h in hits}


def test_get_roundtrip_and_not_found(store: ContactsStore) -> None:
    target = store.contacts()[0]
    fetched = store.get(target.identifier)
    assert fetched is not None
    assert fetched.identifier == target.identifier
    # Full value equality: two fetches of the same contact must compare
    # equal even though each carries a distinct ObjC object as .raw (issue #2).
    assert fetched == target
    assert store.get("macos-contacts-nonexistent-identifier") is None
