# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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

[0.1.0]: https://github.com/mbode/macos-contacts/releases/tag/v0.1.0
