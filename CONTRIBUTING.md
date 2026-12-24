# Contributing

Thanks for helping improve the Agent Knowledgebase and KB Harness.

## Ground rules

1. **Keep skills and wiki separate.**
   - `skills/` = lean, imperative checklists (*how to do it*, under 6,000 chars).
   - `wiki/` = readable, source-cited explanations (*what is true, how it works, why*).
2. **Every factual claim is cited from a primary source.** Never fabricate URLs, quotes, CVEs, or flag names.
3. **Abstract by default.** Never commit client data, personal host paths, credentials, API keys, or session databases. Every Markdown file must carry a `sensitivity: public` front-matter header.
4. **Stay cross-platform.** Anything added to `core/` or `core/harness/` must work on Windows, Linux, and macOS (or sit behind a clean OS compatibility layer with graceful fallbacks).
5. **Preserve the Tailscale-only remote access model.** Do not add unauthenticated network bindings or public-internet exposure helpers.

## Before submitting a PR

Run the full local validation suite:

```bash
# 1. Knowledgebase link, router, and tool integrity
.venv/bin/python core/skills/integrity/integrity_check.py --quick

# 2. Skill size & quality lint
.venv/bin/python core/skills/integrity/skill_lint.py

# 3. KB Harness unit tests (install the test packages once)
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m pytest core/harness/*_tests.py

# 3b. The same tests on x64 Linux (needs Docker)
.venv/bin/python -m core.harness.linux_test . --cmd "pytest -q core/harness/*_tests.py"

# 4. Secret / leak scan
python3 core/skills/share/share.py --oss --worktree --dry-run --strict-leaks
```

All checks must pass with zero errors and zero leaks.

## Versions

Releases follow [Semantic Versioning](https://semver.org), and every update published to `main` is a release with its own `vX.Y.Z` tag:

- **MAJOR:** something existing setups must change for (a removed command, a moved folder, a config format that isn't migrated).
- **MINOR:** new features, skills or articles that break nothing.
- **PATCH:** fixes and corrections, including docs.

The version lives in `pyproject.toml` and matches the tag.
