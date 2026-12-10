# Write support: value-shaped API, surgical application, backing-record deletes

Through 0.2.0 the wrapper was deliberately read-only. 0.3.0 adds the three
Apple write verbs — `add()`, `update()`, `delete()` — on the same value
model the reads use. The framework's write semantics are undocumented
exactly where they matter, so the design was settled empirically
(macOS 27.2.1; probe-created contacts in the default iCloud account and a
second CardDAV account, including a cross-account linked pair):

- **Unification spans updates.** Setting a field on a unified contact
  applies it to *every* backing record, across accounts; untouched fields
  keep each record's own values. The unified identifier is a bare-UUID
  presentation id matching no backing record, and member identifiers
  resolve only to the unified presentation — a member record is not
  addressable through the unified API.
- **Unification groups form on their own.** A contact created in a second
  account with the same given and family names as a default-container one
  unified with it immediately — no manual link, no user action (0.3.0
  test drive). Unification is not something a user opts into: same-name
  contacts may already share a group, and `delete` resolves whatever the
  group contains.
- **Unification does not span deletes.** Handing a unified contact to
  `deleteContact:` reports success and deletes *nothing*. Only backing
  records can be deleted, each as a `CNMutableContact`.
- **Only `CNMutableContact` objects may enter a `CNSaveRequest`.** A
  fetched `CNContact` raw commits the change, then crashes the process
  (`-[CNContact setSnapshot:]`).
- **`contactType` is writable on both save paths** (measured, issue #15):
  the kind set on a `CNMutableContact` before the first save persists —
  `add()` creates with the input's kind, so an organization-typed input
  no longer silently becomes a person — and a changed kind on an existing
  record is honored by `updateContact:`, person→organization and back.
  `contact_type` therefore joined the diff's writable set; `identifier`,
  the store dates, and the image flag stay excluded.
- **Note-bearing contacts reject third-party updates** with
  `NSCocoaErrorDomain` 134092 — daemon-side, no client-side workaround (the
  write-side twin of ADR-0003's read-side withholding). The live error's
  description is nil — nested "during faulting" debris, no usable message;
  domain and code carry all the signal. Deletes of the same contacts
  succeed. Notes accumulate through ordinary Contacts.app
  behavior (merges park unmergeable fields in the note), so the affected
  population — ~8% of one measured real book — replenishes itself.

The API is value-shaped, like the reads: `add(Contact) -> Contact`
(default container only until #8 lands a containers API),
`update(Contact) -> Contact` taking the *new* value —
`store.update(replace(contact, given_name="Max"))` — and
`delete(Contact) -> None`. `update` applies the value as a **surgical
diff**: fetch fresh, `mutableCopy`, set only the writable fields that
differ, save. This mirrors Apple's own fetch → mutableCopy → set → save
idiom, spares concurrent edits and per-record divergence in untouched
fields, and lets a no-op update skip the save (no spurious
`modification_date` bumps) — the one deliberate softening of "the value
is the truth". `delete` resolves the backing record(s) behind the handed
contact, deletes each individually, then re-resolves and raises if any
survived — because this framework reports success for no-ops. Every save
sets `transactionAuthor = "macos-contacts"`. `get()`'s missing-identifier
contract ships repaired in the same release: missing identifiers
currently raise `CNErrorDomain` 200 where the contract promises `None`,
and `delete`'s missing-record semantics build on the fix. Errors stay
coarse: a new `SaveError(RuntimeError)` exposing `.code` and `.error`;
`CNErrorCode` 100 maps to the existing `PermissionDenied`; the note wall
surfaces as a `SaveError` whose message says plainly that macOS blocks
third-party updates of note-bearing contacts and names the escape hatches
(edit it in Contacts.app; use an app holding Apple's notes entitlement).
Partial dates are not pre-validated — the store's `CNErrorDomain` 302
rejection of year-only values names the offending key paths
(`CNKeyPaths = [birthday.month, birthday.day]`), which is richer than any
pre-check (cross-project citation, re-measured in the 0.3.0 test drive).

## Considered Options

- **Mutable mirror** (live objects, saved on mutation): rejected — it
  contradicts the frozen-value model the reads built (ADR-0001) and welds
  a write lifecycle onto every read.
- **Patch API** (`store.update(contact, given_name=...)`): rejected — a
  second editing vocabulary beside `dataclasses.replace`, solving nothing
  the value shape could not.
- **Whole-value push** (set all writable fields on every update):
  rejected — it harmonizes linked records' untouched fields to stale
  merged values, clobbers concurrent edits, and rewrites ~20 fields to
  change one.
- **Legacy AddressBook fallback** past the note wall: it works (the
  deprecated framework writes note-bearing contacts — every field except
  the note itself — with a first-save-always-fails quirk), but a second,
  deprecated write stack is not 0.3.0 material. Parked as a follow-up
  issue; the wall is documented instead.
- **AppleScript-driven Contacts.app** as the note route: works, but
  launches a GUI app and needs a second TCC grant — an escape hatch to
  document, not code to ship.

## Consequences

- Note-bearing contacts (the ~8%) are not updatable through the library;
  the failure is loud, typed, and self-explaining.
- `delete` costs a resolution fetch plus a verification pass — the price
  of distrusting a success return that lies.
- The surgical diff must stay in lockstep with `_convert.py`'s
  one-source-of-truth field table; the write path needs that table's
  reverse (model values → ObjC values).
- `update` means diff-against-current: handing back a value whose fields
  differ from the store writes those fields. The value is the truth about
  *what changed*, not a whole-record overwrite.
