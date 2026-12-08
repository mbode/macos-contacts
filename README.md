# macos-contacts

Python bindings for the macOS Contacts framework.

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

CI runs the same hooks plus the test suite on a `macos-latest` runner (see
`.github/workflows/ci.yml`).

ruff and ty are intentionally not dev dependencies — they run in prek-managed
hook environments. For ad-hoc invocations use `uvx ruff …` / `uvx ty …`.
