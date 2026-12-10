"""Real-store integration suite (S5 seam). Opt-in only.

Never runs in CI. Enable with ``MACOS_CONTACTS_INTEGRATION=1``; the first
run triggers the macOS permission prompt (attributed to your terminal
app). This suite is also the acceptance test for the fetchability of the
``creationDate``/``modificationDate`` keys, whose constants are absent
from pyobjc's metadata (see ADR-0001), and for the write path's
real-save semantics (ADR-0006): post-save identifier assignment, label
re-encoding through the store, deletes that really delete, minimal
construction landing as the store's fresh-contact state, and the
contact-type semantics measured for issue #15 — the kind set before the
first save persists, and a changed kind on an existing record is
honored.
"""

import datetime
import os
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace

import pytest

from macos_contacts import (
    AuthorizationStatus,
    Contact,
    ContactRelation,
    ContactsStore,
    ContactType,
    DateComponents,
    InstantMessageAddress,
    Label,
    LabeledValue,
    PhoneNumber,
    PostalAddress,
    SocialProfile,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("MACOS_CONTACTS_INTEGRATION") != "1",
    reason="set MACOS_CONTACTS_INTEGRATION=1 to run against the real Address Book",
)


@pytest.fixture(scope="module")
def store() -> ContactsStore:
    store = ContactsStore()
    store.authorize()  # prompts on the very first run only
    return store


@contextmanager
def _added_probe(
    store: ContactsStore, probe: Contact
) -> Generator[Contact, None, None]:
    """The probe, added — and removed again whatever happens inside.

    Issue #12's cleanup-on-failure convention, shared by every
    write-path probe: the ``finally`` sweep deletes a surviving probe,
    but only if it is still there.
    """
    created = store.add(probe)
    try:
        yield created
    finally:
        survivor = store.get(created.identifier)
        if survivor is not None:
            store.delete(survivor)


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


def test_write_roundtrip_add_update_delete(store: ContactsStore) -> None:
    """The write path end to end (issue #12): add, surgical update, delete.

    Everything runs on one fictional probe contact (the Mustermann
    pattern, AGENTS.md); ``_added_probe`` removes it whatever happens, so
    this suite only ever touches a contact it created. Labeled Value
    identifiers are store-assigned, so list fields compare by
    (label, value) pairs, never by identifier.
    """
    # The probe's labels are constructed as Label instances: the
    # vocabulary constants are the canonical *words* — plain strs, per
    # ADR-0004's str-subclass design — and LabeledValue's label field is
    # typed Label, so the constants wrap (follow-up issue: make the
    # constants Label instances; no ty-compatible pattern exists yet).
    probe = Contact(
        identifier="",  # ignored by add(): the store assigns the real one
        contact_type=ContactType.person,
        given_name="Max",
        middle_name="",
        family_name="Mustermann",
        previous_family_name="",
        name_prefix="",
        name_suffix="",
        nickname="",
        phonetic_given_name="",
        phonetic_middle_name="",
        phonetic_family_name="",
        phonetic_organization_name="",
        organization_name="Example Org",
        department_name="",
        job_title="Seer",
        phone_numbers=[
            LabeledValue(Label(Label.MOBILE), PhoneNumber("+49 170 555 0134"))
        ],
        email_addresses=[LabeledValue(Label(Label.WORK), "max@example.org")],
        postal_addresses=[
            LabeledValue(
                Label(Label.HOME),
                PostalAddress(
                    street="Musterstraße 1",
                    sub_locality="",
                    city="Musterstadt",
                    sub_administrative_area="",
                    state="",
                    postal_code="12345",
                    country="Deutschland",
                    iso_country_code="DE",
                    formatted_address="",  # Apple-derived; never written back
                ),
            )
        ],
        url_addresses=[LabeledValue(Label(Label.HOMEPAGE), "https://example.org")],
        dates=[LabeledValue(Label(Label.ANNIVERSARY), DateComponents(2020, 9, 5))],
        birthday=DateComponents(1990, 3, 14),
        non_gregorian_birthday=None,
        instant_message_addresses=[
            LabeledValue(None, InstantMessageAddress("max", "Jabber"))
        ],
        social_profiles=[
            LabeledValue(
                None,
                SocialProfile(
                    username="max",
                    user_identifier="",
                    url_string="https://example.org/max",
                    service="Example",
                    displayname="Max Mustermann",
                ),
            )
        ],
        contact_relations=[
            LabeledValue(Label(Label.SPOUSE), ContactRelation("Erika Mustermann"))
        ],
        creation_date=None,
        modification_date=None,
        image_data_available=False,
        raw=None,
    )
    with _added_probe(store, probe) as created:
        assert created.identifier  # the store assigned one, add() returned it
        assert created.contact_type is ContactType.person  # the kind too (#15)
        assert created.given_name == "Max"
        assert created.family_name == "Mustermann"
        assert created.job_title == "Seer"
        assert created.birthday == DateComponents(1990, 3, 14)
        assert [(lv.label, lv.value.string_value) for lv in created.phone_numbers] == [
            (Label.MOBILE, "+49 170 555 0134")
        ]
        assert [(lv.label, lv.value) for lv in created.email_addresses] == [
            (Label.WORK, "max@example.org")
        ]
        assert [(lv.label, lv.value) for lv in created.url_addresses] == [
            (Label.HOMEPAGE, "https://example.org")
        ]
        assert [(lv.label, lv.value) for lv in created.dates] == [
            (Label.ANNIVERSARY, DateComponents(2020, 9, 5))
        ]
        assert [(lv.label, lv.value) for lv in created.contact_relations] == [
            (Label.SPOUSE, ContactRelation("Erika Mustermann"))
        ]
        [postal] = created.postal_addresses
        assert postal.label == Label.HOME
        assert postal.value.city == "Musterstadt"
        assert postal.value.postal_code == "12345"
        [im] = created.instant_message_addresses
        assert (im.label, im.value.username, im.value.service) == (
            None,
            "max",
            "Jabber",
        )
        [profile] = created.social_profiles
        # Measured: the store defaults an unlabeled social profile to the
        # home label — Contacts.app's own UI default — while unlabeled
        # instant-message addresses stay unlabeled.
        assert (profile.label, profile.value.username, profile.value.service) == (
            Label.HOME,
            "max",
            "Example",
        )

        updated = store.update(
            replace(created, given_name="Maximilian", job_title="Baker")
        )
        assert updated.given_name == "Maximilian"
        assert updated.job_title == "Baker"
        assert updated.family_name == "Mustermann"  # untouched by the diff
        assert updated.contact_type is ContactType.person  # kind untouched too

        store.delete(updated)
        # The deleted id must read back as missing — the code-200 repair
        # in get() is load-bearing here (issue #12).
        assert store.get(created.identifier) is None


def test_write_roundtrip_organization_kind(store: ContactsStore) -> None:
    """The contact-type semantics measured for issue #15: the store
    honors the kind set before the first save, so ``add()`` creates an
    organization record — and a kind change on the existing record is
    honored too, in both directions.
    """
    probe = Contact(
        contact_type=ContactType.organization, organization_name="Musterfirma GmbH"
    )
    with _added_probe(store, probe) as created:
        assert created.identifier  # the store assigned one, add() returned it
        assert created.contact_type is ContactType.organization
        assert created.organization_name == "Musterfirma GmbH"
        # An organization-typed contact's display name is its org name.
        assert created.full_name == "Musterfirma GmbH"

        as_person = store.update(replace(created, contact_type=ContactType.person))
        assert as_person.contact_type is ContactType.person

        as_org = store.update(replace(as_person, contact_type=ContactType.organization))
        assert as_org.contact_type is ContactType.organization


def test_write_roundtrip_minimal_construction(store: ContactsStore) -> None:
    """Minimal construction is the idiomatic add() input: every omitted
    field lands as the store's fresh-contact state (the construction
    defaults' rationale), not as an error.
    """
    probe = Contact(given_name="Rita", family_name="Mustermann")
    with _added_probe(store, probe) as created:
        assert created.identifier  # the store assigned one, add() returned it
        assert created.full_name == "Rita Mustermann"
        assert created.contact_type is ContactType.person  # the default kind (#15)
        assert created.given_name == "Rita"
        assert created.family_name == "Mustermann"
        assert created.middle_name == ""
        assert created.organization_name == ""
        assert created.job_title == ""
        assert created.phone_numbers == []
        assert created.email_addresses == []
        assert created.postal_addresses == []
        assert created.url_addresses == []
        assert created.dates == []
        assert created.birthday is None
        assert created.instant_message_addresses == []
        assert created.social_profiles == []
        assert created.contact_relations == []

        store.delete(created)
        assert store.get(created.identifier) is None
