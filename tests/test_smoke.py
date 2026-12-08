"""Smoke tests."""

import macos_contacts


def test_package_imports() -> None:
    """The package can be imported."""
    assert macos_contacts.__name__ == "macos_contacts"
