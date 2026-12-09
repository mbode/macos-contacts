"""Exceptions and warnings for macos-contacts."""

from __future__ import annotations


class ConversionWarning(UserWarning):
    """A Contact field held malformed source data and was degraded.

    The field is set to ``None`` (or omitted from a list); the untouched
    original remains on ``Contact.raw``. See ADR-0001.
    """


class PermissionDenied(PermissionError):
    """Contacts access is denied or restricted (the stdlib permission model)."""
