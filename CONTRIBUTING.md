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

# 3. KB Harness unit tests
.venv/bin/python -m unittest \
  core/harness/guard_and_journal_tests.py \
  core/harness/efficiency_and_recall_tests.py \
  core/harness/routing_and_costs_tests.py \
  core/harness/colab_gpu_tests.py \
  core/harness/wiki_server_tests.py \
  core/harness/commit_own_tests.py

# 4. Secret / leak scan
python3 core/skills/share/share.py --oss --worktree --dry-run --strict-leaks
```

All checks must pass with zero errors and zero leaks.
