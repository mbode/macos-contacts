"""Plain-Python value models mirroring the Contacts framework's vocabulary.

Mirroring (ADR-0002) is the naming rule for everything in this module:
the framework's terms are kept, in snake_case, with no friendlier renaming —
except ``Label`` (ADR-0004), the one name whose vocabulary the wrapper owns.
"""

import calendar
import datetime
import enum
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

_MAX_DAY_BY_MONTH = {4: 30, 6: 30, 9: 30, 11: 30}


@dataclass(frozen=True)
class DateComponents:
    """A possibly-partial calendar date, mirroring ``NSDateComponents``.

    Dates are partial because the framework models year-less birthdays
    ("Feb 29") and year-month anniversaries. Construction validates like
    ``datetime.date`` does: impossible combinations raise ``ValueError``.
    The year is deliberately unbounded (Apple's model allows years that
    ``datetime.date`` cannot represent); use :meth:`as_date` for the
    fully-specified, in-range case.
    """

    year: int | None
    month: int | None
    day: int | None

    def __post_init__(self) -> None:
        if self.year is None and self.month is None and self.day is None:
            raise ValueError("at least one of year, month, day must be set")
        if self.month is not None and not 1 <= self.month <= 12:
            raise ValueError(f"month must be in 1..12, got {self.month}")
        if self.day is not None and not 1 <= self.day <= 31:
            raise ValueError(f"day must be in 1..31, got {self.day}")
        if self.day is not None and self.month is not None:
            if self.year is not None:
                limit = calendar.monthrange(self.year, self.month)[1]
            elif self.month == 2:
                # A yearless February must allow leap day.
                limit = 29
            else:
                limit = _MAX_DAY_BY_MONTH.get(self.month, 31)
            if self.day > limit:
                raise ValueError(
                    f"day {self.day} is not valid in month {self.month}"
                    + (f" of year {self.year}" if self.year is not None else "")
                )

    def as_date(self) -> datetime.date | None:
        """The date as a ``datetime.date``, or ``None`` if partial or out of range."""
        if self.year is None or self.month is None or self.day is None:
            return None
        try:
            return datetime.date(self.year, self.month, self.day)
        except ValueError:
            return None

    def __str__(self) -> str:
        """Format like a vCard partial date, the source format.

        vCard partial dates cannot express a year with a day but no month,
        so that combination — constructible, and preserved on the
        instance — drops the day here:
        ``str(DateComponents(1984, None, 15))`` is ``"1984"``.
        """
        if self.month is None and self.day is None:
            return f"{self.year}"
        if self.year is None:
            month = f"{self.month:02d}" if self.month is not None else ""
            day = f"-{self.day:02d}" if self.day is not None else ""
            return f"--{month}{day}"
        if self.month is None:
            return f"{self.year}"
        if self.day is None:
            return f"{self.year}-{self.month:02d}"
        return f"{self.year}-{self.month:02d}-{self.day:02d}"


class ContactType(enum.StrEnum):
    """What kind of entity a Contact is (mirrors CNContactType)."""

    person = "person"
    organization = "organization"


class Label(str):
    """The wrapper's owned label vocabulary for Labeled Values (ADR-0004).

    The framework stores standard labels in an opaque envelope form that is
    itself the runtime value of its constants (``CNLabelWork`` literally
    equals ``"_$!<Work>!$_"`` on current macOS) and never displays them;
    real address books mix those with plain strings and user-custom labels.
    The wrapper therefore owns this vocabulary: known Apple labels
    normalize to the canonical words below, unknown envelope labels decode
    to their inner word, custom labels pass through verbatim, and an empty
    stored label normalizes to ``None`` (absence).

    A ``str`` subclass, so labels compare equal to plain strings.
    Deliberately not an ``Enum``: labels are an open vocabulary (users
    invent their own in Contacts.app), and enums are closed.
    """

    # Standard labels shared by most property kinds (CNLabel*).
    HOME = "home"
    WORK = "work"
    OTHER = "other"
    SCHOOL = "school"
    # Phone-specific labels (CNLabelPhoneNumber*); the newer ones are plain.
    MOBILE = "mobile"
    IPHONE = "iPhone"
    MAIN = "main"
    HOME_FAX = "home_fax"
    WORK_FAX = "work_fax"
    OTHER_FAX = "other_fax"
    PAGER = "pager"
    APPLE_WATCH = "Apple Watch"
    # Property-specific standards.
    ICLOUD = "iCloud"  # email (CNLabelEmailiCloud)
    HOMEPAGE = "homepage"  # URL (CNLabelURLAddressHomePage)
    ANNIVERSARY = "anniversary"  # date (CNLabelDateAnniversary)
    # Common relationship labels (CNLabelContactRelation*).
    ASSISTANT = "assistant"
    BROTHER = "brother"
    CHILD = "child"
    COLLEAGUE = "colleague"
    DAUGHTER = "daughter"
    FATHER = "father"
    FRIEND = "friend"
    GIRLFRIEND = "girlfriend"
    HUSBAND = "husband"
    MANAGER = "manager"
    MOTHER = "mother"
    PARENT = "parent"
    PARTNER = "partner"
    SISTER = "sister"
    SON = "son"
    SPOUSE = "spouse"
    WIFE = "wife"


T = TypeVar("T", covariant=True)


@dataclass(frozen=True)
class LabeledValue(Generic[T]):
    """A labeled value, the shape of every multi-valued Contact property.

    Mirrors ``CNLabeledValue``: a :class:`Label` (``None`` when unlabeled),
    the value, and the framework-assigned identifier.
    """

    label: Label | None
    value: T
    identifier: str | None = None


@dataclass(frozen=True)
class PhoneNumber:
    """A phone number (mirrors CNPhoneNumber)."""

    string_value: str


@dataclass(frozen=True)
class ContactRelation:
    """A named relationship to another person (mirrors CNContactRelation)."""

    name: str


@dataclass(frozen=True)
class InstantMessageAddress:
    """An instant-messaging handle (mirrors CNInstantMessageAddress)."""

    username: str
    service: str


@dataclass(frozen=True)
class SocialProfile:
    """A social-network profile (mirrors CNSocialProfile)."""

    username: str
    user_identifier: str
    url_string: str
    service: str
    displayname: str


@dataclass(frozen=True)
class PostalAddress:
    """A postal address (mirrors CNPostalAddress).

    ``formatted_address`` mirrors ``formattedAddress``, which Apple fills
    only for addresses it geocoded itself (Contacts-UI-created); imported
    and legacy addresses carry an empty string — assemble from the
    structured fields instead.
    """

    street: str
    sub_locality: str
    city: str
    sub_administrative_area: str
    state: str
    postal_code: str
    country: str
    iso_country_code: str
    formatted_address: str


@dataclass(frozen=True)
class Contact:
    """A person or organization in the Address Book, fully converted.

    Eagerly converted at the boundary (ADR-0001): every structured field is
    present, image blobs excepted (``image_data_available`` carries the flag).
    ``raw`` keeps the underlying ObjC object as the escape hatch — it is not
    part of the value: two contacts with identical structured fields compare
    equal regardless of their ``raw`` objects.
    """

    identifier: str
    contact_type: ContactType
    given_name: str
    middle_name: str
    family_name: str
    previous_family_name: str
    name_prefix: str
    name_suffix: str
    nickname: str
    phonetic_given_name: str
    phonetic_middle_name: str
    phonetic_family_name: str
    phonetic_organization_name: str
    organization_name: str
    department_name: str
    job_title: str
    phone_numbers: list[LabeledValue[PhoneNumber]]
    email_addresses: list[LabeledValue[str]]
    postal_addresses: list[LabeledValue[PostalAddress]]
    url_addresses: list[LabeledValue[str]]
    dates: list[LabeledValue[DateComponents]]
    birthday: DateComponents | None
    non_gregorian_birthday: DateComponents | None
    instant_message_addresses: list[LabeledValue[InstantMessageAddress]]
    social_profiles: list[LabeledValue[SocialProfile]]
    contact_relations: list[LabeledValue[ContactRelation]]
    creation_date: datetime.datetime | None
    modification_date: datetime.datetime | None
    image_data_available: bool
    raw: Any = field(compare=False)

    @property
    def full_name(self) -> str:
        """The display name: given name then family name, joined with a
        space — a wrapper convenience, not a mirrored CNContact property,
        and locale-unaware. Falls back to the organization name when the
        contact has no personal name, the one behavior mirrored from
        CNContactFormatter. For locale-aware display formatting, use
        CNContactFormatter via ``raw`` (ADR-0005)."""
        joined = " ".join(part for part in (self.given_name, self.family_name) if part)
        return joined or self.organization_name

    def __repr__(self) -> str:
        return f"Contact(identifier={self.identifier!r}, full_name={self.full_name!r})"
