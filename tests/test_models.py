"""Tests for the pure-Python value models (S2 seam)."""

import dataclasses
import datetime
from dataclasses import FrozenInstanceError

import pytest

from macos_contacts import (
    Contact,
    ContactType,
    DateComponents,
    Label,
    LabeledValue,
    PhoneNumber,
    PostalAddress,
)


class TestLabel:
    def test_is_a_str_subclass_for_an_open_vocabulary(self) -> None:
        label = Label("Mobil")
        assert isinstance(label, Label)
        assert isinstance(label, str)
        assert label == "Mobil"

    def test_constants_are_the_canonical_words(self) -> None:
        assert Label.WORK == "work"
        assert Label.MOBILE == "mobile"
        assert Label.HOME_FAX == "home_fax"
        assert Label.ANNIVERSARY == "anniversary"
        assert Label.IPHONE == "iPhone"
        assert Label.FATHER == "father"


class TestLabeledValue:
    def test_subscripted_alias_constructs_like_the_bare_class(self) -> None:
        """Subscripting is part of the public generic contract, so the
        pre-3.12 spelling must keep it (issue #1's only source change)."""
        aliased = LabeledValue[PhoneNumber]
        value = aliased(
            label=Label("iPhone"), value=PhoneNumber(string_value="+49 170 1234567")
        )
        assert isinstance(value, LabeledValue)
        assert value.label == "iPhone"
        assert value.value == PhoneNumber(string_value="+49 170 1234567")
        assert value.identifier is None

    def test_fields_are_label_value_identifier(self) -> None:
        value = LabeledValue(
            label=Label("work"), value="max@mustermann.example", identifier="work-1"
        )
        assert (value.label, value.value, value.identifier) == (
            Label.WORK,
            "max@mustermann.example",
            "work-1",
        )


class TestDateComponentsValidation:
    def test_accepts_fully_specified_date(self) -> None:
        dc = DateComponents(year=1980, month=2, day=29)
        assert (dc.year, dc.month, dc.day) == (1980, 2, 29)

    def test_accepts_yearless_leap_day(self) -> None:
        dc = DateComponents(year=None, month=2, day=29)
        assert dc.day == 29

    def test_accepts_year_only(self) -> None:
        dc = DateComponents(year=1980, month=None, day=None)
        assert dc.year == 1980

    def test_accepts_month_day_only(self) -> None:
        dc = DateComponents(year=None, month=7, day=4)
        assert (dc.month, dc.day) == (7, 4)

    def test_accepts_negative_year(self) -> None:
        # Apple's date components allow out-of-datetime.range years (BC dates).
        dc = DateComponents(year=-44, month=3, day=15)
        assert dc.year == -44

    def test_rejects_all_none(self) -> None:
        with pytest.raises(ValueError, match="at least one"):
            DateComponents(year=None, month=None, day=None)

    def test_rejects_month_out_of_range(self) -> None:
        for bad_month in (0, 13):
            with pytest.raises(ValueError, match="month"):
                DateComponents(year=1980, month=bad_month, day=1)

    def test_rejects_day_out_of_range(self) -> None:
        for bad_day in (0, 32):
            with pytest.raises(ValueError, match="day"):
                DateComponents(year=None, month=None, day=bad_day)

    def test_rejects_impossible_day_for_month_and_year(self) -> None:
        with pytest.raises(ValueError, match="day"):
            DateComponents(year=2026, month=2, day=30)

    def test_allows_leap_day_in_leap_year(self) -> None:
        dc = DateComponents(year=2024, month=2, day=29)
        assert dc.day == 29

    def test_rejects_thirty_first_of_thirty_day_month(self) -> None:
        with pytest.raises(ValueError, match="day"):
            DateComponents(year=1980, month=4, day=31)

    def test_rejects_thirtieth_of_february_when_yearless(self) -> None:
        # Yearless February allows 29 (a leap year is possible) but not 30.
        with pytest.raises(ValueError, match="day"):
            DateComponents(year=None, month=2, day=30)

    def test_is_frozen(self) -> None:
        dc = DateComponents(year=1980, month=2, day=29)
        with pytest.raises(FrozenInstanceError):
            dc.year = 1981  # ty: ignore[invalid-assignment]


class TestDateComponentsAsDate:
    def test_fully_specified_maps_to_datetime_date(self) -> None:
        assert DateComponents(year=1980, month=2, day=29).as_date() == datetime.date(
            1980, 2, 29
        )

    def test_partial_maps_to_none(self) -> None:
        assert DateComponents(year=None, month=2, day=29).as_date() is None
        assert DateComponents(year=1980, month=None, day=None).as_date() is None

    def test_out_of_datetime_range_maps_to_none(self) -> None:
        assert DateComponents(year=99999, month=1, day=1).as_date() is None
        assert DateComponents(year=-44, month=3, day=15).as_date() is None


class TestDateComponentsStr:
    """Partial dates format like vCard BDAY values (the source format)."""

    def test_full_date(self) -> None:
        assert str(DateComponents(year=1980, month=2, day=29)) == "1980-02-29"

    def test_month_day_only(self) -> None:
        assert str(DateComponents(year=None, month=2, day=29)) == "--02-29"

    def test_year_only(self) -> None:
        assert str(DateComponents(year=1980, month=None, day=None)) == "1980"

    def test_year_month_only(self) -> None:
        assert str(DateComponents(year=1980, month=2, day=None)) == "1980-02"

    def test_year_and_day_without_month_drops_the_day(self) -> None:
        # vCard partial dates cannot express a year and day with no month;
        # the drop is documented behavior (issue #3).
        assert str(DateComponents(year=1984, month=None, day=15)) == "1984"


def _contact() -> Contact:
    """A minimal well-formed Contact with fictional data.

    Each call builds a fresh ``object()`` as ``raw``, so two independently
    built contacts never share the escape hatch.
    """
    return Contact(
        identifier="ABC-DEF-1234",
        contact_type=ContactType.person,
        given_name="Erika",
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
        organization_name="",
        department_name="",
        job_title="",
        phone_numbers=[],
        email_addresses=[],
        postal_addresses=[],
        url_addresses=[],
        dates=[],
        birthday=None,
        non_gregorian_birthday=None,
        instant_message_addresses=[],
        social_profiles=[],
        contact_relations=[],
        creation_date=None,
        modification_date=None,
        image_data_available=False,
        raw=object(),
    )


class TestContactEquality:
    """The value of a Contact is its structured fields; ``raw`` is not part of it."""

    def test_identical_fields_with_different_raw_compare_equal(self) -> None:
        assert _contact() == _contact()

    def test_replacing_raw_preserves_equality(self) -> None:
        assert dataclasses.replace(_contact(), raw=object()) == _contact()

    def test_a_structured_field_difference_still_compares_unequal(self) -> None:
        different = dataclasses.replace(_contact(), given_name="Max")
        assert _contact() != different


class TestContactConstruction:
    """Every field defaults to the store's fresh-contact state.

    Absence encodes exactly as the store round-trips it — ``""`` for
    unset strings, ``[]`` for empty property lists, ``None`` for absent
    dates — so construction spells only what it means and ``add()``
    accepts the result. A factory was rejected: an all-empty value is
    already coherent (the store's own state for a brand-new contact),
    so there is no stricter constructor for it to preserve.
    """

    def test_no_arguments_is_the_fresh_contact_state(self) -> None:
        contact = Contact()
        assert dataclasses.asdict(contact) == {
            "identifier": "",
            "contact_type": ContactType.person,
            "given_name": "",
            "middle_name": "",
            "family_name": "",
            "previous_family_name": "",
            "name_prefix": "",
            "name_suffix": "",
            "nickname": "",
            "phonetic_given_name": "",
            "phonetic_middle_name": "",
            "phonetic_family_name": "",
            "phonetic_organization_name": "",
            "organization_name": "",
            "department_name": "",
            "job_title": "",
            "phone_numbers": [],
            "email_addresses": [],
            "postal_addresses": [],
            "url_addresses": [],
            "dates": [],
            "birthday": None,
            "non_gregorian_birthday": None,
            "instant_message_addresses": [],
            "social_profiles": [],
            "contact_relations": [],
            "creation_date": None,
            "modification_date": None,
            "image_data_available": False,
            "raw": None,
        }

    def test_minimal_construction_spells_only_what_it_means(self) -> None:
        contact = Contact(given_name="Erika", family_name="Mustermann")
        assert contact.full_name == "Erika Mustermann"
        assert contact.phone_numbers == []

    def test_list_defaults_are_independent_instances(self) -> None:
        # default_factory, never a shared default: one instance's list
        # must not be another's object.
        assert Contact().phone_numbers is not Contact().phone_numbers

    def test_positional_construction_is_rejected(self) -> None:
        # A 29-field flat value is a transposition hazard; keywords only.
        with pytest.raises(TypeError):
            Contact("", ContactType.person)  # ty: ignore[too-many-positional-arguments]


class TestPostalAddressConstruction:
    """Every field defaults to ``""`` — the absence encoding the store
    round-trips for unset address parts — and construction is keyword-only.
    """

    def test_no_arguments_is_the_absent_address(self) -> None:
        assert dataclasses.asdict(PostalAddress()) == {
            "street": "",
            "sub_locality": "",
            "city": "",
            "sub_administrative_area": "",
            "state": "",
            "postal_code": "",
            "country": "",
            "iso_country_code": "",
            "formatted_address": "",
        }

    def test_minimal_construction_spells_only_the_parts_it_has(self) -> None:
        address = PostalAddress(street="Musterstraße 1", city="Musterstadt")
        assert (address.street, address.city, address.country) == (
            "Musterstraße 1",
            "Musterstadt",
            "",
        )

    def test_positional_construction_is_rejected(self) -> None:
        with pytest.raises(TypeError):
            PostalAddress("", "")  # ty: ignore[too-many-positional-arguments]
