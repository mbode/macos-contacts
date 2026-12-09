# Releasing

One-time setup, done 2026-12-09: trusted publishing configured — pending
publishers registered on pypi.org and test.pypi.org, GitHub environments
`pypi`/`testpypi` created. Nothing per-release.

## Cut a release

1. `uv version X.Y.Z` — bumps `pyproject.toml` and re-locks.
2. Add a `CHANGELOG.md` entry for X.Y.Z.
3. Push to `main`; CI must be green.
4. `git tag -a vX.Y.Z -m "macos-contacts X.Y.Z" && git push origin vX.Y.Z`
5. The Release workflow builds, smoke-tests, and publishes to PyPI with
   attestations. It refuses a tag that doesn't match the pyproject version.
   To follow a run without flooding the transcript: `gh run watch <id>
   --exit-status --interval 10` (the default 3-second refresh is very
   chatty) or poll `gh run view <id> --json status,conclusion`.
6. Verify: `https://pypi.org/simple/macos-contacts/` lists X.Y.Z (the project
   page can lag a few minutes), then install-check:

   ```bash
   uv run --with macos-contacts --no-project -- python -c "import macos_contacts"
   ```

7. Create the GitHub Release from the tag, changelog entry as notes.

## TestPyPI dress rehearsal

Manually dispatch the Release workflow (workflow_dispatch): it publishes to
TestPyPI instead of PyPI. pyobjc is not on TestPyPI — installing from TestPyPI
needs `--extra-index-url https://pypi.org/simple/`.
