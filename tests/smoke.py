"""Distribution smoke test: run against an installed wheel or sdist, not the
source tree, via `uv run --isolated --no-project --with dist/<artifact>
tests/smoke.py` (see CI and the Release workflow). Proves the distribution is
complete and importable. Never touches the address book; imports only.
"""

import macos_contacts as mc

assert "ContactsStore" in mc.__all__
assert callable(mc.ContactsStore)
