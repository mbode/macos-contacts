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
CNInstantMessageAddress: Any = _get(_contacts, "CNInstantMessageAddress")
CNLabeledValue: Any = _get(_contacts, "CNLabeledValue")
CNMutableContact: Any = _get(_contacts, "CNMutableContact")
CNPhoneNumber: Any = _get(_contacts, "CNPhoneNumber")
CNPostalAddress: Any = _get(_contacts, "CNPostalAddress")
CNSocialProfile: Any = _get(_contacts, "CNSocialProfile")

NSDate: Any = _get(_foundation, "NSDate")
NSDateComponents: Any = _get(_foundation, "NSDateComponents")
NSRunLoop: Any = _get(_foundation, "NSRunLoop")
