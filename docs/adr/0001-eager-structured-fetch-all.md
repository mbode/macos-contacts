# Eager structured fetch-all, converted to frozen dataclasses at the boundary

The Contacts framework fetches key-by-key: any property not in `keysToFetch` raises
`CNContactPropertyNotFetchedException` on access, which is maximally hostile to Python.
We therefore fetch **all structured keys eagerly** and convert fully into frozen
dataclasses before anything reaches user code — partial/lazy fetching is not part of
the contract. Two refinements keep "eager" sane: image blobs (`imageData`,
`thumbnailImageData`, potentially ~100 KB per contact) are excluded — only
`image_data_available: bool` is mapped, with image data deferred to a later feature —
and malformed source values degrade to `None` with a `warnings.warn` naming the
offending contact rather than poisoning the whole read. `.raw` on every model keeps
the original ObjC object, so degraded values are never silently lost.

## Considered Options

- **Keys-to-fetch driven partial model** (lazy property loading): rejected — unfetched-key
  exceptions are a landmine, address books are small, and full conversion is the
  library's value proposition.
- **Strict conversion** (raise a typed error on malformed source data): rejected for
  reads — one broken CardDAV record would kill reading 1,000 healthy ones. Strict
  validation still applies to *user-constructed* values.
