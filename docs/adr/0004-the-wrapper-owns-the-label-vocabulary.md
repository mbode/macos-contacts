# The wrapper owns the Label vocabulary

The Contacts framework stores standard labels in an opaque envelope form that
is itself the runtime value of its own constants on current macOS
(`CNLabelWork` literally equals `_$!<Work>!$_`, verified empirically), and
real address books mix that form with plain strings, Exchange seeds
(`EX-EmailAddress1`) and user-custom labels (`Mobil`, `Privat`). Contacts.app
never displays the envelope form to users.

We therefore stop mirroring labels and own their vocabulary:
`LabeledValue.label` has the wrapper's type `Label`, a `str` subclass — not
an `Enum`, which would be closed over what is an open vocabulary. Known Apple
labels normalize to canonical words (`_$!<Work>!$_` → `work`,
`_$!<HomeFAX>!$_` → `home_fax`, `_$!<Father>!$_` → `father`); unknown
envelope labels decode to their inner word verbatim; plain and custom labels
pass through unchanged; an empty stored label — how vCard/CardDAV imports
mark "no label" — normalizes to `None`. The untouched original string stays
on `.raw`. This is the sanctioned exception to ADR-0002.

## Considered Options

- **Verbatim (= the live constants)** — pure mirroring, but every label reads
  as machine noise, and grouping still splits when an import wrote plain
  `work` next to 75 envelope `Work`s.
- **Decode the envelope only** (`Work`) — readable, but still splits against
  plain `work` and matches neither the runtime constants nor the docs.
- **A strict Enum** — a closed vocabulary; real address books carry
  user-custom labels, which would break conversion or the type.
