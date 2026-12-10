"""Conversion tests (S3 seam): raw CNContact -> Contact.

Fixtures are real ObjC objects built in memory — no store, no permission
prompt (agreed in the design session). Expected values are literals, never
recomputations of the conversion logic.
"""

import datetime
import warnings
from dataclasses import FrozenInstanceError, replace

import pytest

from macos_contacts._convert import (
    _SPEC,
    KEYS_TO_FETCH,
    WRITABLE_FIELDS,
    contact_from_raw,
    mutable_contact_from_contact,
    set_differing_fields,
)
from macos_contacts._pyobjc import (
    CNContactRelation,
    CNContactTypeOrganization,
    CNContactTypePerson,
    CNInstantMessageAddress,
    CNLabeledValue,
    CNMutableContact,
    CNPhoneNumber,
    CNPostalAddress,
    CNSocialProfile,
    NSDate,
    NSDateComponents,
)
from macos_contacts.errors import ConversionWarning
from macos_contacts.models import (
    Contact,
    ContactRelation,
    ContactType,
    DateComponents,
    InstantMessageAddress,
    Label,
    LabeledValue,
    PhoneNumber,
    PostalAddress,
    SocialProfile,
)


@pytest.fixture
def raw_contact():
    raw = CNMutableContact.alloc().init()
    raw.setGivenName_("Maximilian")
    raw.setMiddleName_("J.")
    raw.setFamilyName_("Mustermann")
    raw.setPreviousFamilyName_("Maiden")
    raw.setNamePrefix_("Dr.")
    raw.setNameSuffix_("Jr.")
    raw.setNickname_("Max")
    raw.setPhoneticGivenName_("maks")
    raw.setPhoneticMiddleName_("j")
    raw.setPhoneticFamilyName_("mustermann")
    raw.setPhoneticOrganizationName_("musterfirma")
    raw.setOrganizationName_("Musterfirma GmbH")
    raw.setDepartmentName_("Musterabteilung")
    raw.setJobTitle_("Software Engineer")
    # Deliberately *not* converted: macOS withholds note from third-party
    # apps (ADR-0003). Setting it here proves the wrapper ignores it.
    raw.setNote_("Met at PyCon")

    raw.setEmailAddresses_(
        [
            CNLabeledValue.labeledValueWithLabel_value_(
                "work", "max@mustermann.example"
            ),
            CNLabeledValue.labeledValueWithLabel_value_(None, "max@private.example"),
        ]
    )
    raw.setPhoneNumbers_(
        [
            CNLabeledValue.labeledValueWithLabel_value_(
                "iPhone", CNPhoneNumber.phoneNumberWithStringValue_("+49 170 1234567")
            )
        ]
    )

    postal = CNPostalAddress.alloc().init()
    postal.setStreet_("Musterstraße 54a")
    postal.setSubLocality_("Musterbezirk")
    postal.setCity_("Musterstadt")
    postal.setSubAdministrativeArea_("Obermusterland")
    postal.setState_("MS")
    postal.setPostalCode_("12345")
    postal.setCountry_("Germany")
    postal.setISOCountryCode_("DE")
    postal.setFormattedAddress_("Musterstraße 54a\n12345 Musterstadt")
    raw.setPostalAddresses_(
        [CNLabeledValue.labeledValueWithLabel_value_("work", postal)]
    )

    raw.setUrlAddresses_(
        [CNLabeledValue.labeledValueWithLabel_value_("homepage", "https://max.example")]
    )
    raw.setInstantMessageAddresses_(
        [
            CNLabeledValue.labeledValueWithLabel_value_(
                "Jabber",
                CNInstantMessageAddress.alloc().initWithUsername_service_(
                    "maxmustermann", "jabber"
                ),
            )
        ]
    )
    raw.setSocialProfiles_(
        [
            CNLabeledValue.labeledValueWithLabel_value_(
                "Twitter",
                CNSocialProfile.alloc().initWithUrlString_username_userIdentifier_service_displayname_(
                    "https://x.com/maxmustermann",
                    "maxmustermann",
                    "user-123",
                    "twitter",
                    "Max",
                ),
            )
        ]
    )
    raw.setContactRelations_(
        [
            CNLabeledValue.labeledValueWithLabel_value_(
                "spouse", CNContactRelation.alloc().initWithName_("Jane Doe")
            )
        ]
    )

    anniversary = NSDateComponents.alloc().init()
    anniversary.setYear_(2015)
    anniversary.setMonth_(6)
    anniversary.setDay_(15)
    raw.setDates_(
        [CNLabeledValue.labeledValueWithLabel_value_("anniversary", anniversary)]
    )

    birthday = NSDateComponents.alloc().init()
    birthday.setYear_(1980)
    birthday.setMonth_(2)
    birthday.setDay_(29)
    raw.setBirthday_(birthday)

    non_gregorian = NSDateComponents.alloc().init()
    non_gregorian.setYear_(5785)
    non_gregorian.setMonth_(1)
    non_gregorian.setDay_(1)
    raw.setNonGregorianBirthday_(non_gregorian)

    raw.setCreationDate_(NSDate.dateWithTimeIntervalSince1970_(1000000000))
    raw.setModificationDate_(NSDate.dateWithTimeIntervalSince1970_(1234567890))
    return raw


class TestConvertContact:
    def test_converts_every_field(self, raw_contact) -> None:
        contact = contact_from_raw(raw_contact)
        assert isinstance(contact, Contact)

        assert isinstance(contact.identifier, str) and contact.identifier
        assert contact.contact_type is ContactType.person
        assert contact.given_name == "Maximilian"
        assert contact.middle_name == "J."
        assert contact.family_name == "Mustermann"
        assert contact.previous_family_name == "Maiden"
        assert contact.name_prefix == "Dr."
        assert contact.name_suffix == "Jr."
        assert contact.nickname == "Max"
        assert contact.phonetic_given_name == "maks"
        assert contact.phonetic_middle_name == "j"
        assert contact.phonetic_family_name == "mustermann"
        assert contact.phonetic_organization_name == "musterfirma"
        assert contact.organization_name == "Musterfirma GmbH"
        assert contact.department_name == "Musterabteilung"
        assert contact.job_title == "Software Engineer"

        assert contact.phone_numbers == [
            LabeledValue(
                label=Label("iPhone"),
                value=PhoneNumber(string_value="+49 170 1234567"),
                identifier=contact.phone_numbers[0].identifier,
            )
        ]
        assert contact.email_addresses[0].label == "work"
        assert contact.email_addresses[0].value == "max@mustermann.example"
        assert contact.email_addresses[1].label is None
        assert contact.email_addresses[1].value == "max@private.example"
        assert contact.postal_addresses == [
            LabeledValue(
                label=Label("work"),
                value=PostalAddress(
                    street="Musterstraße 54a",
                    sub_locality="Musterbezirk",
                    city="Musterstadt",
                    sub_administrative_area="Obermusterland",
                    state="MS",
                    postal_code="12345",
                    country="Germany",
                    iso_country_code="DE",
                    formatted_address="Musterstraße 54a\n12345 Musterstadt",
                ),
                identifier=contact.postal_addresses[0].identifier,
            )
        ]
        assert contact.url_addresses == [
            LabeledValue(
                label=Label("homepage"),
                value="https://max.example",
                identifier=contact.url_addresses[0].identifier,
            )
        ]
        assert contact.instant_message_addresses == [
            LabeledValue(
                label=Label("Jabber"),
                value=InstantMessageAddress(username="maxmustermann", service="jabber"),
                identifier=contact.instant_message_addresses[0].identifier,
            )
        ]
        assert contact.social_profiles == [
            LabeledValue(
                label=Label("Twitter"),
                value=SocialProfile(
                    username="maxmustermann",
                    user_identifier="user-123",
                    url_string="https://x.com/maxmustermann",
                    service="twitter",
                    displayname="Max",
                ),
                identifier=contact.social_profiles[0].identifier,
            )
        ]
        assert contact.contact_relations == [
            LabeledValue(
                label=Label("spouse"),
                value=ContactRelation(name="Jane Doe"),
                identifier=contact.contact_relations[0].identifier,
            )
        ]
        assert contact.dates == [
            LabeledValue(
                label=Label("anniversary"),
                value=DateComponents(year=2015, month=6, day=15),
                identifier=contact.dates[0].identifier,
            )
        ]
        assert contact.birthday == DateComponents(year=1980, month=2, day=29)
        assert contact.non_gregorian_birthday == DateComponents(
            year=5785, month=1, day=1
        )
        assert contact.creation_date == datetime.datetime(
            2001, 9, 9, 1, 46, 40, tzinfo=datetime.UTC
        )
        assert contact.modification_date == datetime.datetime(
            2009, 2, 13, 23, 31, 30, tzinfo=datetime.UTC
        )
        assert contact.image_data_available is False

    def test_note_is_not_exposed(self, raw_contact) -> None:
        """macOS withholds note from third-party apps; never fetched (ADR-0003)."""
        contact = contact_from_raw(raw_contact)
        assert "note" not in KEYS_TO_FETCH
        assert not hasattr(contact, "note")

    def test_converts_organization_type(self) -> None:
        raw = CNMutableContact.alloc().init()
        raw.setContactType_(1)
        assert contact_from_raw(raw).contact_type is ContactType.organization

    def test_keeps_raw(self, raw_contact) -> None:
        assert contact_from_raw(raw_contact).raw is raw_contact

    def test_full_name_joins_given_and_family(self, raw_contact) -> None:
        assert contact_from_raw(raw_contact).full_name == "Maximilian Mustermann"

    def test_full_name_falls_back_to_organization_name(self) -> None:
        raw = CNMutableContact.alloc().init()
        raw.setContactType_(1)
        raw.setOrganizationName_("ACME GmbH")
        assert contact_from_raw(raw).full_name == "ACME GmbH"

    def test_full_name_is_empty_for_nameless_person(self) -> None:
        raw = CNMutableContact.alloc().init()
        assert contact_from_raw(raw).full_name == ""

    def _email_label(self, label: str | None) -> Label | None:
        raw = CNMutableContact.alloc().init()
        raw.setEmailAddresses_(
            [CNLabeledValue.labeledValueWithLabel_value_(label, "x@example.com")]
        )
        return contact_from_raw(raw).email_addresses[0].label

    def test_known_apple_labels_normalize_to_canonical_words(self) -> None:
        assert self._email_label("_$!<Work>!$_") == Label.WORK == "work"
        assert self._email_label("_$!<Home>!$_") == Label.HOME
        assert self._email_label("_$!<Other>!$_") == Label.OTHER
        assert self._email_label("_$!<Mobile>!$_") == Label.MOBILE
        assert self._email_label("_$!<HomeFAX>!$_") == Label.HOME_FAX == "home_fax"
        assert self._email_label("_$!<Anniversary>!$_") == Label.ANNIVERSARY
        assert self._email_label("_$!<Father>!$_") == Label.FATHER == "father"

    def test_unknown_envelope_label_decodes_to_inner_word(self) -> None:
        assert self._email_label("_$!<EX-EmailAddress1>!$_") == "EX-EmailAddress1"

    def test_plain_and_custom_labels_pass_through_verbatim(self) -> None:
        assert self._email_label("iPhone") == Label.IPHONE
        assert self._email_label("Mobil") == "Mobil"

    def test_labels_are_label_instances_even_when_custom(self) -> None:
        assert isinstance(self._email_label("_$!<Work>!$_"), Label)
        assert isinstance(self._email_label("Mobil"), Label)

    def test_unlabeled_value_keeps_label_none(self) -> None:
        assert self._email_label(None) is None

    def test_empty_string_label_normalizes_to_none(self) -> None:
        # CardDAV/vCard imports store "no label" as an empty string.
        assert self._email_label("") is None

    def test_label_normalization_leaves_identifier_alone(self) -> None:
        raw = CNMutableContact.alloc().init()
        raw.setEmailAddresses_(
            [
                CNLabeledValue.labeledValueWithLabel_value_(
                    "_$!<Work>!$_", "x@example.com"
                )
            ]
        )
        converted = contact_from_raw(raw).email_addresses[0]
        assert converted.identifier == raw.emailAddresses()[0].identifier()

    def test_repr_is_compact(self, raw_contact) -> None:
        assert repr(contact_from_raw(raw_contact)) == (
            f"Contact(identifier={raw_contact.identifier()!r}, "
            "full_name='Maximilian Mustermann')"
        )

    def test_contact_is_frozen(self, raw_contact) -> None:
        with pytest.raises(FrozenInstanceError):
            contact_from_raw(raw_contact).given_name = "X"  # ty: ignore[invalid-assignment]


def _components(
    year: int | None, month: int | None, day: int | None
) -> NSDateComponents:
    dc = NSDateComponents.alloc().init()
    if year is not None:
        dc.setYear_(year)
    if month is not None:
        dc.setMonth_(month)
    if day is not None:
        dc.setDay_(day)
    return dc


class TestDegradeMalformedSourceData:
    """ADR-0001: one broken record must not poison reading healthy ones."""

    def test_malformed_birthday_degrades_to_none_with_warning(self) -> None:
        raw = CNMutableContact.alloc().init()
        raw.setGivenName_("Broken")
        raw.setBirthday_(_components(year=None, month=31, day=15))

        with pytest.warns(ConversionWarning) as caught:
            contact = contact_from_raw(raw)

        assert contact.birthday is None
        assert contact.raw is raw
        message = str(caught[0].message)
        assert "birthday" in message
        assert raw.identifier() in message

    def test_malformed_labeled_date_entry_is_skipped_not_whole_list(self) -> None:
        raw = CNMutableContact.alloc().init()
        raw.setDates_(
            [
                CNLabeledValue.labeledValueWithLabel_value_(
                    "anniversary", _components(year=2015, month=6, day=15)
                ),
                CNLabeledValue.labeledValueWithLabel_value_(
                    "bad", _components(year=None, month=42, day=1)
                ),
            ]
        )

        with pytest.warns(ConversionWarning) as caught:
            contact = contact_from_raw(raw)

        assert [entry.value for entry in contact.dates] == [
            DateComponents(year=2015, month=6, day=15)
        ]
        assert any("dates" in str(w.message) for w in caught)

    def test_healthy_contact_produces_no_warning(self, raw_contact) -> None:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            contact_from_raw(raw_contact)


class TestMutableContactFromContact:
    """Model -> CNMutableContact: the write path's conversion (ADR-0006).

    Round-tripped through the proven read converters; expected values are
    the fixture's literals.
    """

    def test_round_trips_every_writable_field(self, raw_contact) -> None:
        contact = contact_from_raw(raw_contact)
        # formattedAddress is Apple-derived (geocoding) and never written
        # back, so the fixture-set string cannot survive: clear it first.
        contact = replace(
            contact,
            postal_addresses=[
                replace(entry, value=replace(entry.value, formatted_address=""))
                for entry in contact.postal_addresses
            ],
        )
        back = contact_from_raw(mutable_contact_from_contact(contact))

        for field in WRITABLE_FIELDS:
            original = getattr(contact, field)
            round_tripped = getattr(back, field)
            if isinstance(original, list):
                # Labeled Value identifiers are assigned per construction
                # (measured), so a round trip carries fresh ones: compare
                # (label, value) pairs.
                assert [(lv.label, lv.value) for lv in round_tripped] == [
                    (lv.label, lv.value) for lv in original
                ], field
            else:
                assert round_tripped == original, field

    def test_carries_the_contact_type(self) -> None:
        # contactType is a writable field (issue #15's measurements: the
        # store honors the kind before the first save, and on existing
        # records), so the conversion carries the input's kind — an
        # organization-typed input must not silently become a person.
        person = mutable_contact_from_contact(Contact(given_name="Rita"))
        assert person.contactType() == CNContactTypePerson
        organization = mutable_contact_from_contact(
            Contact(
                contact_type=ContactType.organization,
                organization_name="Musterfirma GmbH",
            )
        )
        assert organization.contactType() == CNContactTypeOrganization

    def test_standard_labels_re_encode_into_apples_envelope(self, raw_contact) -> None:
        # The read side normalizes envelope labels to canonical words
        # (ADR-0004); the write side inverts that map so Contacts.app keeps
        # showing standard labels instead of custom ones.
        mutable = mutable_contact_from_contact(contact_from_raw(raw_contact))
        assert mutable.emailAddresses()[0].label() == "_$!<Work>!$_"
        assert mutable.urlAddresses()[0].label() == "_$!<HomePage>!$_"
        assert mutable.dates()[0].label() == "_$!<Anniversary>!$_"
        assert mutable.contactRelations()[0].label() == "_$!<Spouse>!$_"

    def test_exotic_standard_labels_re_encode_too(self, raw_contact) -> None:
        # The framework wraps ~200 exotic standard labels (the relation
        # vocabulary) in the same envelope; the read fallback decodes
        # them to their inner word, so the write side must restore the
        # envelope from the exported CNLabel* constants — a plain word
        # would degrade the standard label to a custom one in
        # Contacts.app (issue #12).
        contact = replace(
            contact_from_raw(raw_contact),
            contact_relations=[
                LabeledValue(Label("Nephew"), ContactRelation("Neff Mustermann"))
            ],
        )
        mutable = mutable_contact_from_contact(contact)
        assert mutable.contactRelations()[0].label() == "_$!<Nephew>!$_"

    def test_plain_era_and_custom_labels_write_verbatim(self, raw_contact) -> None:
        # Newer standard labels (CNLabelPhoneNumberiPhone literally is
        # "iPhone") and user-custom labels have no envelope to restore.
        mutable = mutable_contact_from_contact(contact_from_raw(raw_contact))
        assert mutable.phoneNumbers()[0].label() == "iPhone"
        assert mutable.instantMessageAddresses()[0].label() == "Jabber"
        assert mutable.emailAddresses()[1].label() is None

    def test_empty_values_write_cleanly(self) -> None:
        contact = contact_from_raw(CNMutableContact.alloc().init())
        mutable = mutable_contact_from_contact(contact)
        assert mutable.givenName() == ""
        assert len(mutable.phoneNumbers()) == 0
        assert mutable.birthday() is None

    def test_writable_fields_exclude_the_read_only_ones(self) -> None:
        # The store-assigned and framework-derived fields never carry a
        # write converter, so update()'s diff skips them and add() never
        # sets them (issue #12). contact_type left this exclusion when
        # #15's measurements showed the store honors the kind on both
        # save paths. The set is the literal list — independent of the
        # _SPEC derivation.
        assert set(WRITABLE_FIELDS) == set(_SPEC) - {
            "identifier",
            "creation_date",
            "modification_date",
            "image_data_available",
        }

    def test_input_identifier_never_reaches_the_record(self, raw_contact) -> None:
        # The store owns identifiers: a fresh mutable already carries the
        # platform's non-persisted one, and add() verifies the record under
        # whatever the store ends up assigning (issue #12).
        contact = replace(
            contact_from_raw(raw_contact), identifier="caller-made-up:ABPerson"
        )
        mutable = mutable_contact_from_contact(contact)
        assert mutable.identifier() != "caller-made-up:ABPerson"


class TestSetDifferingFields:
    """Surgical-diff application: only differing fields are set (ADR-0006)."""

    def test_sets_only_changed_fields(self, raw_contact) -> None:
        fresh = contact_from_raw(raw_contact)
        mutable = fresh.raw.mutableCopy()
        changed = set_differing_fields(
            mutable, fresh, replace(fresh, given_name="Max", job_title="Baker")
        )
        assert set(changed) == {"given_name", "job_title"}
        assert mutable.givenName() == "Max"
        assert mutable.jobTitle() == "Baker"
        assert mutable.familyName() == "Mustermann"  # untouched

    def test_no_changes_sets_nothing(self, raw_contact) -> None:
        fresh = contact_from_raw(raw_contact)
        mutable = fresh.raw.mutableCopy()
        assert set_differing_fields(mutable, fresh, fresh) == []

    def test_changed_contact_type_joins_the_diff(self, raw_contact) -> None:
        # Measured (issue #15): the store accepts a kind change on an
        # existing record, so a differing contact_type is written like
        # any other differing writable field.
        fresh = contact_from_raw(raw_contact)
        mutable = fresh.raw.mutableCopy()
        changed = set_differing_fields(
            mutable, fresh, replace(fresh, contact_type=ContactType.organization)
        )
        assert changed == ["contact_type"]
        assert mutable.contactType() == CNContactTypeOrganization
