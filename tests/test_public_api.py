"""Package surface tests (S1 seam): the export list *is* the API contract.

EXPECTED_SURFACE is the designed public API from the design session — an
independent literal, so drift between design and code fails loudly here.
"""

import importlib
import sys

import pytest

import macos_contacts

EXPECTED_SURFACE = {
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
}


class TestPublicSurface:
    def test_all_matches_designed_surface(self) -> None:
        assert set(macos_contacts.__all__) == EXPECTED_SURFACE

    def test_permission_denied_is_stdlib_permission_error(self) -> None:
        assert issubclass(macos_contacts.PermissionDenied, PermissionError)

    def test_fetch_error_subclasses_runtime_error(self) -> None:
        # 0.1.0 raised bare RuntimeError on fetch failure; handlers keep working.
        assert issubclass(macos_contacts.FetchError, RuntimeError)

    def test_save_error_subclasses_runtime_error(self) -> None:
        # Writes raise the typed error, but plain RuntimeError handlers
        # written before 0.3.0 keep working.
        assert issubclass(macos_contacts.SaveError, RuntimeError)


class TestPlatformGuard:
    def test_friendly_import_error_off_darwin(self, monkeypatch) -> None:
        monkeypatch.setattr(sys, "platform", "linux")
        try:
            with pytest.raises(ImportError, match="requires macOS"):
                importlib.reload(macos_contacts)
        finally:
            monkeypatch.undo()
            importlib.reload(macos_contacts)
