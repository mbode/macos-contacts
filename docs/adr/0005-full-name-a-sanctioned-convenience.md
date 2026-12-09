# `full_name`: a sanctioned convenience, not a mirror

ADR-0002 keeps the public vocabulary mirrored on the Contacts framework.
`Contact.full_name` is the one sanctioned deviation: `CNContact` has no such
property, and the display-name join is `CNContactFormatter`'s job — which is
locale-aware, and therefore does not belong inside the eagerly converted,
structured-data layer (ADR-0001). The convenience earns its deviation: the
display name is the most-read field of an address-book wrapper, and routing
every caller through `CNContactFormatter` on `.raw` for it would negate much
of the wrapper's purpose.

`full_name` therefore stays, deliberately simple: given name then family name,
joined with a space, locale-unaware — falling back to `organization_name`
when the contact has no personal name, the one behavior it does mirror from
CNContactFormatter. Locale-aware display formatting remains available
through the `.raw` escape hatch (ADR-0002).

## Considered Options

- **Delegate to CNContactFormatter via `.raw`** — the "true mirror": have the
  property call the formatter on the underlying ObjC object. Rejected — it
  puts a locale-dependent value inside an otherwise deterministic,
  pure-Python model (the same contact would render differently per machine),
  drags ObjC into the model layer, and hides a trivial join behind a
  formatter call. Callers who truly need locale-aware formatting have
  `.raw`.
- **Drop the property** — strict mirroring, no exception. Rejected — the
  display name is too useful to omit; the README's very first example
  prints it.
