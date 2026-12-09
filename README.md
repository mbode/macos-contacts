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

store = mc.ContactsStore()

contacts = store.contacts()  # list[Contact] — all structured fields
hits = store.search("max")  # name-matching search
me = store.get(contacts[0].identifier)  # Contact | None

for contact in contacts:
    print(contact.full_name, [e.value for e in contact.email_addresses])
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
- Image data is not fetched in v0.1 — only the `image_data_available` flag.
- v0.1 is read-only (`contacts()`, `search()`, `get()`); write support is planned.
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

Unit tests build in-memory `CNMutableContact` fixtures — no address book
access, no permission prompt, safe in CI.

The opt-in integration suite runs against the real address book (and triggers
the permission prompt on first use). It never runs in CI:

```bash
MACOS_CONTACTS_INTEGRATION=1 uv run pytest
```

[pyobjc-framework-Contacts]: https://pypi.org/project/pyobjc-framework-Contacts/
