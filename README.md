# macos-contacts

A higher-level, Pythonic wrapper around the macOS Contacts framework, built on
[pyobjc-framework-Contacts].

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
from dataclasses import replace

store = mc.ContactsStore()

contacts = store.contacts()  # list[Contact] — all structured fields
hits = store.search("max")  # name-matching search
me = store.get(contacts[0].identifier)  # Contact | None

for contact in contacts:
    print(contact.full_name, [e.value for e in contact.email_addresses])

# Writes, value-shaped like the reads (docs/adr/0006). Construction is
# keyword-only and every field defaults to the store's absence encoding,
# so it spells only what it means.
created = store.add(mc.Contact(given_name="Max", family_name="Mustermann"))
updated = store.update(replace(created, given_name="Maximilian"))
store.delete(updated)
```

- The macOS permission prompt fires lazily on the first data access, and denial
  raises `PermissionDenied` (a `PermissionError`). For explicit control use
  `store.authorize()` and the non-prompting `store.authorization_status`.
- Names mirror Apple's Contacts vocabulary in snake_case: `given_name`,
  `family_name`, `email_addresses`, … Multi-valued properties are
  `LabeledValue` objects that keep their labels — normalized into the
  wrapper's owned `Label` vocabulary (`mc.Label.WORK == "work"`; Apple
  stores the standards in an opaque `_$!<Work>!$_` envelope), custom labels
  verbatim (`docs/adr/0004`).
- Label comparison is exact string equality — `Label` adds no behavior.
  Known labels normalize to the canonical spelling (`Label.BROTHER ==
  "brother"`, `Label.ICLOUD == "iCloud"`); labels Apple doesn't recognize
  decode to their inner word verbatim (`"IceSkating"`); custom labels pass
  through as entered. Compare case-insensitively (`label.lower() ==
  Label.WORK`) when arbitrary user-entered casing must not matter.
- Contact `note` is deliberately absent: since macOS 15 (Sequoia), Apple
  withholds contact notes from third-party apps, so the field could never
  carry a value (`docs/adr/0003`).
- Birthdays and anniversaries are `DateComponents` — validated on construction
  like `datetime.date`, but supporting year-less dates ("Feb 29");
  `birthday.as_date()` gives a `datetime.date | None` for the common case.
- Every model exposes `.raw`, the underlying pyobjc object, as the escape hatch.
- Malformed source data degrades to `None` with a `ConversionWarning` naming the
  contact; `.raw` always keeps the untouched original.
- Image data is not fetched — only the `image_data_available` flag.
- Writes are value-shaped like the reads (`docs/adr/0006`): `add(contact)`
  creates in the default container and returns the stored value under the
  store-assigned identifier, carrying the input's `contact_type` onto the
  created record; `update(contact)` applies the handed value as a
  surgical diff — only the writable fields that differ from the store's
  current value are set, a changed `contact_type` included, and a value
  that differs nowhere skips the save entirely; `delete(contact)` resolves
  the backing record(s) behind the identifier and deletes each, then
  verifies, because the framework reports success for no-ops.
- Model construction is keyword-only, and every `Contact` and
  `PostalAddress` field defaults to the store's fresh-contact state — `""`
  for unset strings, `[]` for empty property lists, `None` for absent
  dates, the same way fetched contacts spell absence — so
  `mc.Contact(given_name="Max", family_name="Mustermann")` is the idiomatic
  `add()` input. `Contact()` is that state, a valid value.
- A failed save raises `SaveError` (a `RuntimeError`) carrying the
  framework error's `.code` and `.error`; denial raises the same
  `PermissionDenied` as reads. macOS blocks third-party changes to
  note-bearing contacts (`NSCocoaErrorDomain` 134092) — nothing lands, and
  the error message says to edit the note in Contacts.app instead. Partial
  dates are not pre-validated: the store's own rejection, naming the
  offending key paths, surfaces as-is.
- `search()` prefix-matches name words, case-insensitively but diacritic-sensitively
  (`"muster"` finds "Mustermann", `"mueller"` misses "Müller"), word-order-insensitively,
  and matches organization names; email addresses don't match. An empty query
  raises `ValueError`.
- A failed fetch raises `FetchError` (a `RuntimeError`); `get()` returns
  `None` only for a genuinely missing identifier.
- `contacts()` returns the store's enumeration order — stable across calls,
  but not sorted.
- `PostalAddress.formatted_address` is mostly empty: Apple fills it only for
  addresses it geocoded itself (Contacts-UI-created); use the structured fields.

Design decisions are recorded in `docs/adr/`; the domain language lives in
`GLOSSARY.md`.

## Versioning

This project follows [semantic versioning](https://semver.org/).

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

Unit tests build in-memory ObjC fixtures and fake stores — no address book
access, no permission prompt, safe in CI.

The opt-in integration suite runs against the real address book (and triggers
the permission prompt on first use). It never runs in CI:

```bash
MACOS_CONTACTS_INTEGRATION=1 uv run pytest
```

[pyobjc-framework-Contacts]: https://pypi.org/project/pyobjc-framework-Contacts/
