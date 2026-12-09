"""Exceptions and warnings for macos-contacts."""

from __future__ import annotations


class ConversionWarning(UserWarning):
    """A Contact field held malformed source data and was degraded.

    The field is set to ``None`` (or omitted from a list); the untouched
    original remains on ``Contact.raw``. See ADR-0001.
    """


class PermissionDenied(PermissionError):
    """Contacts access is denied or restricted (the stdlib permission model)."""


class FetchError(RuntimeError):
    """A fetch from the Address Book failed (a store-level Contacts error).

    Raised by ``contacts()``, ``search()``, and ``get()`` when the
    framework reports the fetch itself failed — never for a missing
    identifier, and never for a permissions problem (that is
    :class:`PermissionDenied`). Subclasses ``RuntimeError``, which fetch
    failures raised bare in 0.1.0, so existing handlers keep working.
    """
