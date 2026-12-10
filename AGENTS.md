## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues (`mbode/macos-contacts`) via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-label triage vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Releases

To cut a release, follow `docs/release.md`.

## Personal data

Nothing in the repo names a real person or carries their data. Fixtures,
examples, and docstrings use fictional data — the `Mustermann` pattern in
`tests/test_convert.py` is the exemplar. Drive the user's address book only
as far as the task needs; whatever is seen along the way (probe output,
logs, integration runs) never reaches committed text.

## Quality gates

`prek run --all-files` reaches only files git tracks. Stage new files first
(`git add -A`, or `git add -N` to keep them unstaged) or the hooks skip
them silently. The hook suite is configured under `[tool.prek]` in
`pyproject.toml` — there is no `.pre-commit-config.yaml`.

Write-path and conversion changes also need the real-store integration
suite, which never runs in CI (a plain `pytest` skips it): run
`MACOS_CONTACTS_INTEGRATION=1 uv run pytest tests/test_integration.py`
locally — the first run triggers the macOS permission prompt, attributed
to your terminal app.
