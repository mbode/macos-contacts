# Drop `note`: macOS withholds it from third-party apps

Since macOS 15 (Sequoia) / iOS 18, Apple withholds a contact's `note` from
third-party apps: the key may be requested in `keysToFetch`, but the system
silently drops it, and reading it raises `CNPropertyNotFetchedException` —
observed against a real address book for every contact, on every fetch.
A wrapper field could therefore never hold a value, so `Contact` has no `note`
field and the key is never requested. This is the only deliberate gap in
mirroring Apple's vocabulary (ADR-0002): we do not expose what the OS will
never hand us.

## Considered Options

- **Keep the field, degrade silently** — treat `CNPropertyNotFetchedException`
  on a requested key as `None` without a warning. Keeps `note` working on
  macOS ≤ 14, but a permanently-`None` field is a quiet lie on every macOS we
  actually target, and the silent path would also mask genuine fetch-key bugs
  that the loud degradation path exists to surface.
- **Keep the field, warn per contact** — honest, but on a real address book it
  produced ~2,000 `ConversionWarning`s per `contacts()` call, burying the
  genuine malformed-data signals the warnings exist for.
