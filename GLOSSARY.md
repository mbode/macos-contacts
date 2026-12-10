# macos-contacts

A higher-level, Pythonic wrapper around the macOS Contacts framework,
letting scripts and applications consume the user's address book as plain Python objects.

## Language

**Address Book**:
The user's complete collection of **Contacts** across all **Accounts**.
_Avoid_: contacts list, contacts database

**Contact**:
A person or organization in the **Address Book**, as presented by the Contacts framework's unified view — one **Contact** may combine records from several **Accounts**. It is a presentation over those records, not one of them: its identifier names the unified whole, and an edit to it reaches every record it combines.
_Avoid_: person, vCard, card, record

**Fresh-Contact State**:
The value a brand-new **Contact** carries before anything is set: absence throughout — empty strings, empty **Labeled Value** lists, no dates, no image — under the store's default kind, a person.
_Avoid_: blank contact, empty contact

**Account**:
A synchronized contacts source (e.g. iCloud, Exchange) contributing records to the **Address Book**.
_Avoid_: provider, service

**Labeled Value**:
A value paired with a **Label**, such as a work email or a home phone number. The shape of every multi-valued **Contact** property.
_Avoid_: tagged value, labeled entry

**Label**:
The name marking a **Labeled Value**'s purpose, such as work, home, or mobile. An open vocabulary: Contacts offers standard labels and users can invent their own.
_Avoid_: tag, category
