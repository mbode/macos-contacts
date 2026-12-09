"""Single import point for pyobjc's dynamically-populated framework modules.

pyobjc fills these modules from Objective-C metadata at runtime, so static
checkers cannot see any of their members. Routing every member access
through ``getattr`` here keeps the rest of the package fully type-checked:
what pyobjc hands us is untyped (``Any``) anyway, and typos in these names
are caught by the test suite instead.
"""

from typing import Any

import Contacts as _contacts
import Foundation as _foundation


def _get(module: object, name: str) -> Any:
    return getattr(module, name)


CNContact: Any = _get(_contacts, "CNContact")
CNContactFetchRequest: Any = _get(_contacts, "CNContactFetchRequest")
CNContactRelation: Any = _get(_contacts, "CNContactRelation")
CNContactStore: Any = _get(_contacts, "CNContactStore")
CNContactTypeOrganization: Any = _get(_contacts, "CNContactTypeOrganization")
CNContactTypePerson: Any = _get(_contacts, "CNContactTypePerson")
CNEntityTypeContacts: Any = _get(_contacts, "CNEntityTypeContacts")
CNErrorDomain: Any = _get(_contacts, "CNErrorDomain")
CNErrorCodeAuthorizationDenied: Any = _get(_contacts, "CNErrorCodeAuthorizationDenied")
CNErrorCodeRecordDoesNotExist: Any = _get(_contacts, "CNErrorCodeRecordDoesNotExist")
CNInstantMessageAddress: Any = _get(_contacts, "CNInstantMessageAddress")
CNLabeledValue: Any = _get(_contacts, "CNLabeledValue")
CNMutableContact: Any = _get(_contacts, "CNMutableContact")
CNMutableInstantMessageAddress: Any = _get(_contacts, "CNMutableInstantMessageAddress")
CNMutablePostalAddress: Any = _get(_contacts, "CNMutablePostalAddress")
CNMutableSocialProfile: Any = _get(_contacts, "CNMutableSocialProfile")
CNPhoneNumber: Any = _get(_contacts, "CNPhoneNumber")
CNPostalAddress: Any = _get(_contacts, "CNPostalAddress")
CNSaveRequest: Any = _get(_contacts, "CNSaveRequest")
CNSocialProfile: Any = _get(_contacts, "CNSocialProfile")

NSDate: Any = _get(_foundation, "NSDate")
NSDateComponents: Any = _get(_foundation, "NSDateComponents")
NSCocoaErrorDomain: Any = _get(_foundation, "NSCocoaErrorDomain")
NSRunLoop: Any = _get(_foundation, "NSRunLoop")

#: Apple's label envelope: ``_$!<Work>!$_`` wraps the standard word.
_ENVELOPE_PREFIX = "_$!<"
_ENVELOPE_SUFFIX = ">!$_"


def _envelope_labels(module: object) -> dict[str, str]:
    """Every envelope-form ``CNLabel*`` constant, keyed by wrapped word.

    pyobjc's Contacts metadata is thin, but the label constants export
    completely (measured on macOS 27: 228 envelopes, the relation
    exotics included), so scanning them — instead of hand-listing — is
    what lets the write path re-encode every standard label (issue #12).
    """
    labels: dict[str, str] = {}
    for name in dir(module):
        if not name.startswith("CNLabel"):
            continue
        value = getattr(module, name)
        if (
            isinstance(value, str)
            and value.startswith(_ENVELOPE_PREFIX)
            and value.endswith(_ENVELOPE_SUFFIX)
        ):
            word = value[len(_ENVELOPE_PREFIX) : -len(_ENVELOPE_SUFFIX)]
            labels[word] = value
    return labels


#: Standard label words -> their envelope form (see :func:`_envelope_labels`).
ENVELOPE_LABELS: dict[str, str] = _envelope_labels(_contacts)
