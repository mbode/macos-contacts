# Mirror Apple's Contacts vocabulary in snake_case

Public names mirror the Contacts framework (`given_name`, `family_name`,
`email_addresses`, `DateComponents`) rather than inventing friendlier alternatives
(`first_name`, `emails`, `date`). Users of a Contacts wrapper arrive knowing the
CNContact vocabulary; a parallel invented vocabulary forces them to learn a second
mapping. Mirroring also resolves the date-representation question: Apple models
birthdays as date components because they can be year-less, so we mirror with a
validated `DateComponents` type (validating like `datetime.date` does) instead of a
silently lossy `datetime.date` conversion.

## Consequences

- Convenience flattening (e.g. `contact.email_set`) that discards labels is not offered;
  **Labeled Value** structure is preserved wherever the framework has it.
- Every wrapper object exposes its underlying ObjC object as `.raw` as the escape hatch,
  so mirroring never becomes a cage.
