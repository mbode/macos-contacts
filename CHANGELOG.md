# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Widened the supported Python floor from 3.14 to 3.11, the oldest Python
  supported by the pinned pyobjc-framework-Contacts 13.1, verified by a CI
  matrix over 3.11–3.14. `LabeledValue` was re-spelled from PEP 695 to the
  pre-3.12 `Generic[T]` form with no public-API change.

### Fixed
- `Contact.__eq__` no longer compares `.raw`, the ObjC escape hatch, so two
  fetches of the same contact compare equal. This restores the intended
  value semantics of the frozen model; `.raw` still carries the untouched
  original.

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

[Unreleased]: https://github.com/mbode/macos-contacts/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/mbode/macos-contacts/releases/tag/v0.1.0
