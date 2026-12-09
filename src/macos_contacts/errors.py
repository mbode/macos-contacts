"""Exceptions and warnings for macos-contacts."""

from __future__ import annotations

from typing import Any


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


class SaveError(RuntimeError):
    """A save to the Address Book failed (a store-level Contacts error).

    Raised by ``add()``, ``update()``, and ``delete()`` when the framework
    rejects the save — never for a permissions problem (that is
    :class:`PermissionDenied`). :attr:`code` and :attr:`error` carry the
    framework error's code and the ``NSError`` itself when the store
    reported the failure; both are ``None`` for wrapper-detected failures
    (a missing record, a save that changed nothing observable), where
    there is no ``NSError``. Subclasses ``RuntimeError``, like
    :class:`FetchError`, so plain ``RuntimeError`` handlers keep working.
    """

    def __init__(
        self, message: str, *, code: int | None = None, error: Any | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.error = error
