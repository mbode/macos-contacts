"""Raw CNContact -> Contact conversion (private, store-free module).

Every field is defined exactly once in ``_SPEC``: the wrapper field name,
the Contacts fetch key, and the converter. ``KEYS_TO_FETCH`` derives from
the same table, so the model and the fetch can never drift apart.

Malformed source data degrades instead of raising (ADR-0001): scalar
fields become ``None``, malformed entries are skipped from lists, and a
``ConversionWarning`` naming the contact is emitted. The untouched value
always remains on ``Contact.raw``.

Labels are normalized into the wrapper's owned vocabulary (ADR-0004).
"""

from __future__ import annotations

import datetime
import re
import warnings
from collections.abc import Callable
from typing import Any

from macos_contacts._pyobjc import CNContactTypeOrganization, CNContactTypePerson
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

# NSDateComponents reads unset calendar units as NSIntegerMax.
_NSDATECOMPONENTS_UNSET = 9223372036854775807


def _opt_str(value: Any) -> str:
    """Mirror an ObjC string property: nil becomes the empty string."""
    return "" if value is None else str(value)


def _opt_label(value: Any) -> str | None:
    """Labels stay None when absent, unlike plain string properties."""
    return None if value is None else str(value)


#: The envelope Apple wraps its standard label words in. On current macOS
#: this *is* the runtime value of the CNLabel* constants (``CNLabelWork``
#: literally equals ``"_$!<Work>!$_"``), and it is what the store holds for
#: every contact seeded by the old Address Book.
_LABEL_ENVELOPE = re.compile(r"^_\$!<(.*)>!\$_$")

#: Known Apple labels (envelope form -> the wrapper's canonical word,
#: ADR-0004). Unknown envelope labels fall back to their decoded inner word.
_LABELS: dict[str, str] = {
    # CNLabel* — shared by most property kinds.
    "_$!<Home>!$_": Label.HOME,
    "_$!<Work>!$_": Label.WORK,
    "_$!<Other>!$_": Label.OTHER,
    "_$!<School>!$_": Label.SCHOOL,
    # CNLabelPhoneNumber* — the fax/pager standards are envelope-encoded too.
    "_$!<Mobile>!$_": Label.MOBILE,
    "_$!<Main>!$_": Label.MAIN,
    "_$!<HomeFAX>!$_": Label.HOME_FAX,
    "_$!<WorkFAX>!$_": Label.WORK_FAX,
    "_$!<OtherFAX>!$_": Label.OTHER_FAX,
    "_$!<Pager>!$_": Label.PAGER,
    # Property-specific standards.
    "_$!<HomePage>!$_": Label.HOMEPAGE,
    "_$!<Anniversary>!$_": Label.ANNIVERSARY,
    # CNLabelContactRelation* — the common ones; the framework also defines
    # ~180 exotic variants, which decode to their inner word via the fallback.
    "_$!<Assistant>!$_": Label.ASSISTANT,
    "_$!<Brother>!$_": Label.BROTHER,
    "_$!<Child>!$_": Label.CHILD,
    "_$!<Colleague>!$_": Label.COLLEAGUE,
    "_$!<Daughter>!$_": Label.DAUGHTER,
    "_$!<Father>!$_": Label.FATHER,
    "_$!<Friend>!$_": Label.FRIEND,
    "_$!<Girlfriend>!$_": Label.GIRLFRIEND,
    "_$!<Husband>!$_": Label.HUSBAND,
    "_$!<Manager>!$_": Label.MANAGER,
    "_$!<Mother>!$_": Label.MOTHER,
    "_$!<Parent>!$_": Label.PARENT,
    "_$!<Partner>!$_": Label.PARTNER,
    "_$!<Sister>!$_": Label.SISTER,
    "_$!<Son>!$_": Label.SON,
    "_$!<Spouse>!$_": Label.SPOUSE,
    "_$!<Wife>!$_": Label.WIFE,
}


def _label(value: Any) -> Label | None:
    """Normalize a raw label into the wrapper's owned vocabulary (ADR-0004).

    Known Apple labels map to their canonical word; unknown envelope labels
    decode to their inner word; plain and custom labels pass through verbatim.
    An empty stored label — how vCard/CardDAV imports mark "no label" —
    normalizes to ``None`` so absence has exactly one representation.
    """
    if value is None:
        return None
    text = str(value)
    if not text:
        return None
    canonical = _LABELS.get(text)
    if canonical is not None:
        return Label(canonical)
    match = _LABEL_ENVELOPE.match(text)
    if match is not None:
        return Label(match.group(1))
    return Label(text)


def _date_components(raw: Any) -> DateComponents | None:
    if raw is None:
        return None

    def unit(value: int) -> int | None:
        return None if value == _NSDATECOMPONENTS_UNSET else value

    year, month, day = unit(raw.year()), unit(raw.month()), unit(raw.day())
    if year is None and month is None and day is None:
        return None
    return DateComponents(year=year, month=month, day=day)


def _datetime(raw: Any) -> datetime.datetime | None:
    if raw is None:
        return None
    return datetime.datetime.fromtimestamp(raw.timeIntervalSince1970(), tz=datetime.UTC)


def _contact_type(raw: Any) -> ContactType:
    if raw == CNContactTypePerson:
        return ContactType.person
    if raw == CNContactTypeOrganization:
        return ContactType.organization
    raise ValueError(f"unknown CNContactType: {raw!r}")


def _phone_number(raw: Any) -> PhoneNumber:
    return PhoneNumber(string_value=_opt_str(raw.stringValue()))


def _postal_address(raw: Any) -> PostalAddress:
    return PostalAddress(
        street=_opt_str(raw.street()),
        sub_locality=_opt_str(raw.subLocality()),
        city=_opt_str(raw.city()),
        sub_administrative_area=_opt_str(raw.subAdministrativeArea()),
        state=_opt_str(raw.state()),
        postal_code=_opt_str(raw.postalCode()),
        country=_opt_str(raw.country()),
        iso_country_code=_opt_str(raw.ISOCountryCode()),
        formatted_address=_opt_str(raw.formattedAddress()),
    )


def _instant_message_address(raw: Any) -> InstantMessageAddress:
    return InstantMessageAddress(
        username=_opt_str(raw.username()), service=_opt_str(raw.service())
    )


def _social_profile(raw: Any) -> SocialProfile:
    return SocialProfile(
        username=_opt_str(raw.username()),
        user_identifier=_opt_str(raw.userIdentifier()),
        url_string=_opt_str(raw.urlString()),
        service=_opt_str(raw.service()),
        displayname=_opt_str(raw.displayname()),
    )


def _contact_relation(raw: Any) -> ContactRelation:
    return ContactRelation(name=_opt_str(raw.name()))


def _degrade(key: str, identifier: str, exc: Exception) -> str:
    return (
        f"Contacts key {key!r} of contact {identifier!r} held malformed data "
        f"({type(exc).__name__}: {exc}); the field was degraded — the "
        "untouched value is available via Contact.raw"
    )


def _plain(
    convert_value: Callable[[Any], Any],
) -> Callable[[object, str, str], Any]:
    """Adapt a scalar converter to the uniform (value, key, identifier) shape."""

    def convert(raw_value: Any, key: str, identifier: str) -> Any:
        return convert_value(raw_value)

    return convert


def _labeled_list(
    convert_value: Callable[[Any], Any],
) -> Callable[[object, str, str], list[LabeledValue[Any]]]:
    """Convert CNLabeledValue lists, skipping malformed entries with a warning."""

    def convert(raw_values: Any, key: str, identifier: str) -> list[LabeledValue[Any]]:
        converted: list[LabeledValue[Any]] = []
        for labeled in raw_values or ():
            try:
                converted.append(
                    LabeledValue(
                        label=_label(labeled.label()),
                        value=convert_value(labeled.value()),
                        identifier=_opt_label(labeled.identifier()),
                    )
                )
            except Exception as exc:  # noqa: BLE001 - deliberate degrade path
                warnings.warn(
                    _degrade(f"{key}[]", identifier, exc),
                    ConversionWarning,
                    stacklevel=3,
                )
        return converted

    return convert


_SPEC: dict[str, tuple[str, Callable[[Any, str, str], Any]]] = {
    "identifier": ("identifier", _plain(_opt_str)),
    "contact_type": ("contactType", _plain(_contact_type)),
    "given_name": ("givenName", _plain(_opt_str)),
    "middle_name": ("middleName", _plain(_opt_str)),
    "family_name": ("familyName", _plain(_opt_str)),
    "previous_family_name": ("previousFamilyName", _plain(_opt_str)),
    "name_prefix": ("namePrefix", _plain(_opt_str)),
    "name_suffix": ("nameSuffix", _plain(_opt_str)),
    "nickname": ("nickname", _plain(_opt_str)),
    "phonetic_given_name": ("phoneticGivenName", _plain(_opt_str)),
    "phonetic_middle_name": ("phoneticMiddleName", _plain(_opt_str)),
    "phonetic_family_name": ("phoneticFamilyName", _plain(_opt_str)),
    "phonetic_organization_name": ("phoneticOrganizationName", _plain(_opt_str)),
    "organization_name": ("organizationName", _plain(_opt_str)),
    "department_name": ("departmentName", _plain(_opt_str)),
    "job_title": ("jobTitle", _plain(_opt_str)),
    "phone_numbers": ("phoneNumbers", _labeled_list(_phone_number)),
    "email_addresses": ("emailAddresses", _labeled_list(_opt_str)),
    "postal_addresses": ("postalAddresses", _labeled_list(_postal_address)),
    "url_addresses": ("urlAddresses", _labeled_list(_opt_str)),
    "dates": ("dates", _labeled_list(_date_components)),
    "birthday": ("birthday", _plain(_date_components)),
    "non_gregorian_birthday": ("nonGregorianBirthday", _plain(_date_components)),
    "instant_message_addresses": (
        "instantMessageAddresses",
        _labeled_list(_instant_message_address),
    ),
    "social_profiles": ("socialProfiles", _labeled_list(_social_profile)),
    "contact_relations": ("contactRelations", _labeled_list(_contact_relation)),
    "creation_date": ("creationDate", _plain(_datetime)),
    "modification_date": ("modificationDate", _plain(_datetime)),
    "image_data_available": ("imageDataAvailable", _plain(bool)),
}

#: Every Contacts key the wrapper fetches; one source of truth with the model.
KEYS_TO_FETCH: tuple[str, ...] = tuple(key for _, (key, _) in _SPEC.items())


def contact_from_raw(raw: Any) -> Contact:
    """Convert a raw CNContact into a Contact. Pure: touches no store."""
    identifier = _opt_str(raw.identifier())
    fields: dict[str, Any] = {}
    for field, (key, convert) in _SPEC.items():
        try:
            fields[field] = convert(getattr(raw, key)(), key, identifier)
        except Exception as exc:  # noqa: BLE001 - deliberate degrade path
            warnings.warn(
                _degrade(key, identifier, exc), ConversionWarning, stacklevel=2
            )
            fields[field] = None
    return Contact(**fields, raw=raw)
