"""Raw CNContact <-> Contact conversion (private, store-free module).

Every field is defined exactly once in ``_SPEC``: the wrapper field name,
the Contacts fetch key, the raw->model converter, and the model->raw write
converter (``None`` for read-only fields). ``KEYS_TO_FETCH`` and
``WRITABLE_FIELDS`` derive from the same table, so the model, the fetch,
and the write path can never drift apart.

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
from collections.abc import Callable, Iterable
from typing import Any, NamedTuple

from macos_contacts._pyobjc import (
    ENVELOPE_LABELS,
    CNContactRelation,
    CNContactTypeOrganization,
    CNContactTypePerson,
    CNLabeledValue,
    CNMutableContact,
    CNMutableInstantMessageAddress,
    CNMutablePostalAddress,
    CNMutableSocialProfile,
    CNPhoneNumber,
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

#: The inverse of the read-side label maps: canonical word -> envelope
#: form. ``ENVELOPE_LABELS`` (scanned from the exported ``CNLabel*``
#: constants) covers every standard word the framework wraps — the
#: relation exotics included — in the envelope's own spelling; inverting
#: ``_LABELS`` adds the wrapper's canonical re-spellings (``work``,
#: ``home_fax``) that the read side normalizes those to. Together they
#: let the write path restore Apple's standard labels (ADR-0004's
#: write-side counterpart, issue #12).
_LABELS_REVERSE: dict[str, str] = {
    **ENVELOPE_LABELS,
    **{str(canonical): envelope for envelope, canonical in _LABELS.items()},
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


def _encoded_label(label: Label | None) -> str | None:
    """Model label -> storage form: the inverse of :func:`_label`.

    Standard words — the canonical spellings and every word the
    framework wraps, taken from the exported ``CNLabel*`` constants —
    go back into Apple's envelope so Contacts.app keeps showing
    standard labels; everything else writes verbatim — plain-era
    standard constants (``"iPhone"``, ``"iCloud"``) and custom labels
    have no envelope to restore (ADR-0004).
    """
    if label is None:
        return None
    word = str(label)
    return _LABELS_REVERSE.get(word, word)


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


def _cn_contact_type(value: ContactType) -> Any:
    """Model -> ``CNContactType``: the reverse of :func:`_contact_type`.

    The field is writable per issue #15's measurements: the store honors
    the kind set before the first save (``add()``) and changed on an
    existing record (``update()``), in both directions.
    """
    if value is ContactType.person:
        return CNContactTypePerson
    if value is ContactType.organization:
        return CNContactTypeOrganization
    raise ValueError(f"unknown ContactType: {value!r}")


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


def _identity(value: Any) -> Any:
    """Pass a model value straight through: pyobjc bridges str and None."""
    return value


def _ns_date_components(value: DateComponents | None) -> Any:
    """Model -> ``NSDateComponents``; ``None`` clears the property, and
    unset calendar units are the sentinel NSDateComponents itself reads
    back as unset (measured)."""
    if value is None:
        return None
    raw = NSDateComponents.alloc().init()
    raw.setYear_(value.year if value.year is not None else _NSDATECOMPONENTS_UNSET)
    raw.setMonth_(value.month if value.month is not None else _NSDATECOMPONENTS_UNSET)
    raw.setDay_(value.day if value.day is not None else _NSDATECOMPONENTS_UNSET)
    return raw


def _cn_phone_number(value: PhoneNumber) -> Any:
    return CNPhoneNumber.phoneNumberWithStringValue_(value.string_value)


def _cn_postal_address(value: PostalAddress) -> Any:
    postal = CNMutablePostalAddress.alloc().init()
    postal.setStreet_(value.street)
    postal.setSubLocality_(value.sub_locality)
    postal.setCity_(value.city)
    postal.setSubAdministrativeArea_(value.sub_administrative_area)
    postal.setState_(value.state)
    postal.setPostalCode_(value.postal_code)
    postal.setCountry_(value.country)
    postal.setISOCountryCode_(value.iso_country_code)
    # formattedAddress is Apple-derived (geocoding): never written back.
    return postal


def _cn_instant_message_address(value: InstantMessageAddress) -> Any:
    address = CNMutableInstantMessageAddress.alloc().init()
    address.setUsername_(value.username)
    address.setService_(value.service)
    return address


def _cn_social_profile(value: SocialProfile) -> Any:
    profile = CNMutableSocialProfile.alloc().init()
    profile.setUsername_(value.username)
    profile.setUserIdentifier_(value.user_identifier)
    profile.setUrlString_(value.url_string)
    profile.setService_(value.service)
    profile.setDisplayname_(value.displayname)
    return profile


def _cn_contact_relation(value: ContactRelation) -> Any:
    # pyobjc does not export CNMutableContactRelation (measured);
    # CNContactRelation's initializer carries the name.
    return CNContactRelation.alloc().initWithName_(value.name)


def _from_labeled_list(convert_value: Callable[[Any], Any]) -> Callable[[Any], Any]:
    """Adapt a value converter to model Labeled Value lists (write side).
    pyobjc bridges the resulting list to NSArray at the setter call."""

    def convert(labeled_values: Any) -> Any:
        return [
            CNLabeledValue.labeledValueWithLabel_value_(
                _encoded_label(entry.label), convert_value(entry.value)
            )
            for entry in labeled_values
        ]

    return convert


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


class _FieldSpec(NamedTuple):
    """One row of the one-source field table: the Contacts fetch key, the
    raw->model read converter, and the model->raw write converter
    (``None`` for read-only fields)."""

    key: str
    read: Callable[[Any, str, str], Any]
    write: Callable[[Any], Any] | None


_SPEC: dict[str, _FieldSpec] = {
    "identifier": _FieldSpec("identifier", _plain(_opt_str), None),
    "contact_type": _FieldSpec("contactType", _plain(_contact_type), _cn_contact_type),
    "given_name": _FieldSpec("givenName", _plain(_opt_str), _identity),
    "middle_name": _FieldSpec("middleName", _plain(_opt_str), _identity),
    "family_name": _FieldSpec("familyName", _plain(_opt_str), _identity),
    "previous_family_name": _FieldSpec(
        "previousFamilyName", _plain(_opt_str), _identity
    ),
    "name_prefix": _FieldSpec("namePrefix", _plain(_opt_str), _identity),
    "name_suffix": _FieldSpec("nameSuffix", _plain(_opt_str), _identity),
    "nickname": _FieldSpec("nickname", _plain(_opt_str), _identity),
    "phonetic_given_name": _FieldSpec("phoneticGivenName", _plain(_opt_str), _identity),
    "phonetic_middle_name": _FieldSpec(
        "phoneticMiddleName", _plain(_opt_str), _identity
    ),
    "phonetic_family_name": _FieldSpec(
        "phoneticFamilyName", _plain(_opt_str), _identity
    ),
    "phonetic_organization_name": _FieldSpec(
        "phoneticOrganizationName", _plain(_opt_str), _identity
    ),
    "organization_name": _FieldSpec("organizationName", _plain(_opt_str), _identity),
    "department_name": _FieldSpec("departmentName", _plain(_opt_str), _identity),
    "job_title": _FieldSpec("jobTitle", _plain(_opt_str), _identity),
    "phone_numbers": _FieldSpec(
        "phoneNumbers",
        _labeled_list(_phone_number),
        _from_labeled_list(_cn_phone_number),
    ),
    "email_addresses": _FieldSpec(
        "emailAddresses",
        _labeled_list(_opt_str),
        _from_labeled_list(_identity),
    ),
    "postal_addresses": _FieldSpec(
        "postalAddresses",
        _labeled_list(_postal_address),
        _from_labeled_list(_cn_postal_address),
    ),
    "url_addresses": _FieldSpec(
        "urlAddresses",
        _labeled_list(_opt_str),
        _from_labeled_list(_identity),
    ),
    "dates": _FieldSpec(
        "dates",
        _labeled_list(_date_components),
        _from_labeled_list(_ns_date_components),
    ),
    "birthday": _FieldSpec("birthday", _plain(_date_components), _ns_date_components),
    "non_gregorian_birthday": _FieldSpec(
        "nonGregorianBirthday",
        _plain(_date_components),
        _ns_date_components,
    ),
    "instant_message_addresses": _FieldSpec(
        "instantMessageAddresses",
        _labeled_list(_instant_message_address),
        _from_labeled_list(_cn_instant_message_address),
    ),
    "social_profiles": _FieldSpec(
        "socialProfiles",
        _labeled_list(_social_profile),
        _from_labeled_list(_cn_social_profile),
    ),
    "contact_relations": _FieldSpec(
        "contactRelations",
        _labeled_list(_contact_relation),
        _from_labeled_list(_cn_contact_relation),
    ),
    "creation_date": _FieldSpec("creationDate", _plain(_datetime), None),
    "modification_date": _FieldSpec("modificationDate", _plain(_datetime), None),
    "image_data_available": _FieldSpec("imageDataAvailable", _plain(bool), None),
}

#: Every Contacts key the wrapper fetches; one source of truth with the model.
KEYS_TO_FETCH: tuple[str, ...] = tuple(spec.key for spec in _SPEC.values())

#: The writable model fields mapped to their (key, write converter)
#: pairs — exactly the fields carrying a write converter in ``_SPEC``.
#: The store-assigned and framework-derived fields (identifier, the
#: dates, the image flag) are excluded; ``update()`` diffs over these
#: and nothing else (ADR-0006). ``contact_type`` carries a write
#: converter too — the store honors the kind on both save paths
#: (measured, issue #15) — so ``add()`` creates with the input's kind
#: and a changed kind joins the update diff.
_WRITABLE_SPEC: dict[str, tuple[str, Callable[[Any], Any]]] = {
    field: (spec.key, spec.write)
    for field, spec in _SPEC.items()
    if spec.write is not None
}

#: The writable model field names, in ``_SPEC`` order.
WRITABLE_FIELDS: tuple[str, ...] = tuple(_WRITABLE_SPEC)


def contact_from_raw(raw: Any) -> Contact:
    """Convert a raw CNContact into a Contact. Pure: touches no store."""
    identifier = _opt_str(raw.identifier())
    fields: dict[str, Any] = {}
    for field, spec in _SPEC.items():
        try:
            fields[field] = spec.read(getattr(raw, spec.key)(), spec.key, identifier)
        except Exception as exc:  # noqa: BLE001 - deliberate degrade path
            warnings.warn(
                _degrade(spec.key, identifier, exc), ConversionWarning, stacklevel=2
            )
            fields[field] = None
    return Contact(**fields, raw=raw)


def _apply_fields(mutable: Any, contact: Contact, fields: Iterable[str]) -> None:
    """Set ``fields`` from ``contact`` on a ``CNMutableContact``."""
    for field in fields:
        key, write = _WRITABLE_SPEC[field]
        setter = f"set{key[0].upper()}{key[1:]}_"
        getattr(mutable, setter)(write(getattr(contact, field)))


def mutable_contact_from_contact(contact: Contact) -> Any:
    """Build a fresh ``CNMutableContact`` carrying every writable field.

    The ``add()`` path's conversion: pure, touches no store. The result
    is the only object kind a ``CNSaveRequest`` accepts (ADR-0006).
    """
    mutable = CNMutableContact.alloc().init()
    _apply_fields(mutable, contact, WRITABLE_FIELDS)
    return mutable


def set_differing_fields(mutable: Any, fresh: Contact, updated: Contact) -> list[str]:
    """Set on ``mutable`` the writable fields where ``updated`` differs
    from ``fresh``, returning them (empty = nothing to save).

    The surgical diff (ADR-0006): equality is the frozen models'
    structural equality; a differing Labeled Value list is written whole.
    """
    changed = [
        field
        for field in WRITABLE_FIELDS
        if getattr(fresh, field) != getattr(updated, field)
    ]
    _apply_fields(mutable, updated, changed)
    return changed
