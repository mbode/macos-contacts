# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-10

### Added
- Write support, value-shaped like the reads (`docs/adr/0006`):
  - `add(contact)` — create the contact in the default container and
    return the stored value under the store-assigned identifier; the
    input's `identifier` is ignored, and its `contact_type` is carried
    onto the created record — the store honors the kind set before the
    first save (measured, `docs/adr/0006`).
  - `update(contact)` — write the handed value to the record its
    identifier addresses, as a surgical diff: only the writable fields
    that differ from the store's current value are set — a changed
    `contact_type` among them, for the store honors kind changes on
    existing records (measured, `docs/adr/0006`) — on a `mutableCopy`
    of the fetched raw. A value that differs nowhere skips the save
    entirely (no `modification_date` bump).
  - `delete(contact)` — resolve the backing record(s) behind the
    identifier (the linked members for a linked contact), delete each
    individually, and re-verify afterwards, because the framework
    reports success for no-op deletes.
- `SaveError` (a `RuntimeError` subclass) raised when a save fails,
  carrying the framework error's `.code` and `.error`. Authorization
  denial on a save raises the existing `PermissionDenied`. macOS's block
  on third-party changes to note-bearing contacts
  (`NSCocoaErrorDomain` 134092) surfaces as a `SaveError` whose message
  names the escape hatches; partial dates are not pre-validated, so the
  store's `CNErrorDomain` 302 rejection — naming the offending key
  paths — surfaces as-is.

### Changed
- `LabeledValue`'s type parameter is covariant now — it is a frozen value
  class — so a `LabeledValue` constructed with a narrower inferred value
  type (a string literal) type-checks against the model's
  `LabeledValue[str]` field types.
- Model construction is keyword-only, and every `Contact` and
  `PostalAddress` field defaults to the store's fresh-contact state — `""`
  for unset strings, `[]` for empty property lists, `None` for absent
  dates — the same way fetched contacts spell absence, so
  `mc.Contact(given_name="Max", family_name="Mustermann")` is the
  idiomatic `add()` input and the whole-field spell-out is gone;
  `Contact()` (the fresh-contact state) is a valid value. Positional
  construction, legal since 0.1.0, was a transposition hazard across
  same-typed fields and is removed.

### Fixed
- `get()` returns `None` for a missing identifier on macOS 27, which
  reports it as `CNErrorDomain` 200 (`CNErrorCodeRecordDoesNotExist`)
  where the contract promised `None`; every other fetch error still
  raises `FetchError`. The write verbs' missing-record semantics build
  on this.

## [0.2.0] - 2026-12-09

### Added
- `FetchError` (a `RuntimeError` subclass) raised when the Contacts framework
  fails a fetch — previously a bare `RuntimeError`, so existing handlers keep
  working.
- `AuthorizationStatus.unknown`: a status value a future macOS may add that
  this wrapper does not know yet resolves to `unknown` instead of raising
  `ValueError`, keeping `authorization_status`'s never-raises contract true.
  `authorize()` treats it as not granted.

### Changed
- `get()` raises `FetchError` when the fetch fails instead of silently
  returning `None`; `None` now means "no such identifier" exclusively.
- Widened the supported Python floor from 3.14 to 3.11, the oldest Python
  supported by the pinned pyobjc-framework-Contacts 13.1, verified by a CI
  matrix over 3.11–3.14. `LabeledValue` was re-spelled from PEP 695 to the
  pre-3.12 `Generic[T]` form with no public-API change.

### Fixed
- `Contact.__eq__` no longer compares `.raw`, the ObjC escape hatch, so two
  fetches of the same contact compare equal. This restores the intended
  value semantics of the frozen model; `.raw` still carries the untouched
  original.

### Documentation
- `Contact.full_name`'s docstring now claims only what the property does —
  a locale-unaware given-then-family join whose organization-name fallback
  mirrors CNContactFormatter — and ADR-0005 records the sanctioned
  deviation from the mirroring rule.
- `DateComponents.__str__` now documents that vCard partial dates cannot
  express a year and day without a month, so the day is dropped in that
  case.
- README documents label comparison rules: canonical spellings, verbatim
  decoding of unknown labels, and exact (case-sensitive) string equality.

## [0.1.0] - 2026-12-09

### Added
- `ContactsStore` for read-only access to the macOS Address Book: enumerate
  all contacts, search by name, fetch by identifier, and request
  authorization (`PermissionDenied` on denial).
- Plain-Python models mirroring Apple's Contacts vocabulary — `Contact`,
  `PostalAddress`, `PhoneNumber`, `InstantMessageAddress`, `SocialProfile`,
  `ContactRelation`, `DateComponents`, plus `LabeledValue`/`Label` for
  multi-valued properties — as frozen dataclasses.
- `ConversionWarning` when malformed source data degrades a field to `None`;
  `.raw` on every model keeps the untouched original.

[Unreleased]: https://github.com/mbode/macos-contacts/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/mbode/macos-contacts/releases/tag/v0.3.0
[0.2.0]: https://github.com/mbode/macos-contacts/releases/tag/v0.2.0
[0.1.0]: https://github.com/mbode/macos-contacts/releases/tag/v0.1.0
