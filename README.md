# macos-contacts

[![PyPI](https://img.shields.io/pypi/v/macos-contacts.svg)](https://pypi.org/project/macos-contacts/)
[![Python](https://img.shields.io/pypi/pyversions/macos-contacts.svg)](https://pypi.org/project/macos-contacts/)
[![License: MIT](https://img.shields.io/pypi/l/macos-contacts.svg)](https://github.com/mbode/macos-contacts/blob/main/LICENSE)
[![CI](https://github.com/mbode/macos-contacts/actions/workflows/ci.yml/badge.svg)](https://github.com/mbode/macos-contacts/actions/workflows/ci.yml)

A higher-level, Pythonic wrapper around the macOS Contacts framework, built on
[pyobjc-framework-Contacts].

## Why

Raw `pyobjc-framework-Contacts` hands you the framework exactly as Apple ships
it: untyped ObjC objects, opaque label envelopes (`_$!<Work>!$_`). This
wrapper gives scripts and applications the user's Address Book as plain frozen
dataclasses — typed, keyword-constructed, diff-on-write — with the prompt, the
label vocabulary, and the error taxonomy handled, and the underlying ObjC
object always one `.raw` away.

## Installation

Requires macOS and Python 3.11+.

```bash
pip install macos-contacts
# or, in a uv-managed project
uv add macos-contacts
```

## Usage

```python
import macos_contacts as mc

store = mc.ContactsStore()

contacts = store.contacts()  # list[Contact] — all structured fields
hits = store.search("max")  # name-matching search
fetched = store.get(contacts[0].identifier)  # Contact | None

for contact in contacts:
    print(contact.full_name, [e.value for e in contact.email_addresses])
```

Writes are value-shaped like the reads
([docs/adr/0006](https://github.com/mbode/macos-contacts/blob/main/docs/adr/0006-write-support.md)):

```python
from dataclasses import replace

created = store.add(
    mc.Contact(
        given_name="Max",
        family_name="Mustermann",
        email_addresses=[mc.LabeledValue(mc.Label.WORK, "max@example.org")],
        birthday=mc.DateComponents(None, 2, 29),  # year-less "Feb 29"
    )
)
updated = store.update(replace(created, given_name="Maximilian"))
store.delete(updated)
```

### Permissions

The macOS permission prompt fires lazily on the first data access, and denial
raises `PermissionDenied` (a `PermissionError`). For explicit control use
`store.authorize()` and the non-prompting `store.authorization_status`.

### Reading

- Names mirror Apple's Contacts vocabulary in snake_case: `given_name`,
  `family_name`, `email_addresses`, …
- `contacts()` returns the store's enumeration order — stable across calls,
  but not sorted.
- `search()` prefix-matches name words, case-insensitively but
  diacritic-sensitively (`"muster"` finds "Mustermann", `"mueller"` misses
  "Müller"), word-order-insensitively, and matches organization names; email
  addresses don't match. An empty query raises `ValueError`.
- `get()` returns `None` only for a genuinely missing identifier; a failed
  fetch raises `FetchError`.
- Birthdays and anniversaries are `DateComponents` — validated on construction
  like `datetime.date`, but supporting year-less dates ("Feb 29");
  `birthday.as_date()` gives a `datetime.date | None` for the common case.
- Every contact exposes `.raw`, the underlying pyobjc object, as the escape
  hatch.

### Labels

- Multi-valued properties are `LabeledValue` objects that keep their labels —
  normalized into the wrapper's owned `Label` vocabulary (`mc.Label.WORK ==
  "work"`; Apple stores the standards in an opaque `_$!<Work>!$_` envelope),
  custom labels verbatim
  ([docs/adr/0004](https://github.com/mbode/macos-contacts/blob/main/docs/adr/0004-the-wrapper-owns-the-label-vocabulary.md)).
- Label comparison is exact string equality — `Label` adds no behavior.
  Known labels normalize to the canonical spelling (`Label.BROTHER ==
  "brother"`, `Label.ICLOUD == "iCloud"`); labels Apple doesn't recognize
  decode to their inner word verbatim (`"IceSkating"`); custom labels pass
  through as entered. Compare case-insensitively (`label.lower() ==
  Label.WORK`) when arbitrary user-entered casing must not matter.

### Writing

- `add(contact)` creates in the default container and returns the stored
  value under the store-assigned identifier, carrying the input's
  `contact_type` onto the created record; `update(contact)` applies the handed
  value as a surgical diff — only the writable fields that differ from the
  store's current value are set, a changed `contact_type` included — and
  returns the post-save value; a value that differs nowhere skips the save
  entirely (no `modification_date` bump); `delete(contact)` resolves the
  backing record(s) behind the identifier and deletes each, then verifies,
  because the framework reports success for no-ops.
- Model construction is keyword-only, and every `Contact` and `PostalAddress`
  field defaults to the store's fresh-contact state — `""` for unset
  strings, `[]` for empty property lists, `None` for absent dates, the same
  way fetched contacts spell absence — so
  `mc.Contact(given_name="Max", family_name="Mustermann")` is the idiomatic
  `add()` input. `Contact()` is that state, a valid value.
- A failed save raises `SaveError` carrying the framework error's `.code` and
  `.error`; denial raises the same `PermissionDenied` as reads.
- macOS blocks third-party changes to note-bearing contacts
  (`NSCocoaErrorDomain` 134092) — nothing lands, and the error message says to
  edit the note in Contacts.app instead. Partial dates are not pre-validated:
  the store's own rejection, naming the offending key paths, surfaces as-is.

### Errors & degraded data

- `PermissionDenied` (a `PermissionError`) — the user denied Address Book
  access, on reads and writes alike.
- `FetchError` and `SaveError` (both `RuntimeError`s, so plain `RuntimeError`
  handlers keep working) — the framework failed a fetch or a save.
- Malformed source data degrades to `None` with a `ConversionWarning` naming
  the contact; the untouched original remains on `Contact.raw`.

### Limitations

- Contact `note` is deliberately absent: since macOS 15 (Sequoia), Apple
  withholds contact notes from third-party apps, so the field could never
  carry a value
  ([docs/adr/0003](https://github.com/mbode/macos-contacts/blob/main/docs/adr/0003-note-withheld-by-macos.md)).
- Image data is not fetched — only the `image_data_available` flag.
- `PostalAddress.formatted_address` is mostly empty: Apple fills it only for
  addresses it geocoded itself (Contacts-UI-created); use the structured
  fields.

Design decisions are recorded in
[docs/adr/](https://github.com/mbode/macos-contacts/tree/main/docs/adr); the
domain language lives in
[GLOSSARY.md](https://github.com/mbode/macos-contacts/blob/main/GLOSSARY.md).

## Versioning

This project follows [semantic versioning](https://semver.org/). Notable
changes are recorded in
[CHANGELOG.md](https://github.com/mbode/macos-contacts/blob/main/CHANGELOG.md).

## Development

This project uses [uv](https://docs.astral.sh/uv/) for dependency management and
[prek](https://prek.j178.dev/) for Git hooks.

```bash
uv sync              # create the virtualenv and install dev dependencies
uv run prek install  # install the Git hooks (once after cloning)
```

Every commit runs the prek hooks: whitespace hygiene, `ruff check --fix`,
`ruff format`, `ty`, and `uv lock` freshness.

```bash
uv run prek run --all-files  # run every hook manually
uv run pytest                # run the tests
```

CI runs the same hooks plus the test suite on `macos-latest` runners over
Python 3.11–3.14 (see `.github/workflows/ci.yml`).

ruff and ty are intentionally not dev dependencies — they run in prek-managed
hook environments. For ad-hoc invocations use `uvx ruff …` / `uvx ty …`.

## Tests

Unit tests build in-memory ObjC fixtures and fake stores — no Address Book
access, no permission prompt, safe in CI.

The opt-in integration suite runs against the user's real Address Book (and
triggers the permission prompt on first use). It never runs in CI:

```bash
MACOS_CONTACTS_INTEGRATION=1 uv run pytest
```

[pyobjc-framework-Contacts]: https://pypi.org/project/pyobjc-framework-Contacts/
