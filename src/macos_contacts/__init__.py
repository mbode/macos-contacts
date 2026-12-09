"""macos-contacts: a Pythonic wrapper around the macOS Contacts framework."""

import sys

if sys.platform != "darwin":
    raise ImportError(
        "macos-contacts requires macOS: it wraps the macOS Contacts framework."
    )

from macos_contacts.errors import (
    ConversionWarning,
    FetchError,
    PermissionDenied,
    SaveError,
)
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
from macos_contacts.store import AuthorizationStatus, ContactsStore

__all__ = [
    "AuthorizationStatus",
    "Contact",
    "ContactRelation",
    "ContactType",
    "ContactsStore",
    "ConversionWarning",
    "DateComponents",
    "FetchError",
    "InstantMessageAddress",
    "Label",
    "LabeledValue",
    "PermissionDenied",
    "PhoneNumber",
    "PostalAddress",
    "SaveError",
    "SocialProfile",
]
