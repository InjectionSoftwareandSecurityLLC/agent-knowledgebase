---
sensitivity: public
---

# Host Resources: Clean Up After Yourself

Agents work on the maintainer's own machines. Treat their disk, memory and processes as shared and limited, in the knowledgebase and in every other project. (Maintainer, 2026-12-11.)

## Why

On 2026-12-11 the laptop's disk was down to about 9 GB free. The merge gate built the whole wiki site (about 280 MB) into a fresh temporary folder on every run and never deleted it. After four days, 305 of those folders filled 55 GB. Nobody noticed because each run was small and the operating system rarely clears its temp folder.

## Rules

- **Anything temporary gets removed when the job ends,** on success and on failure. In code, use something that cleans up by itself (Python's `tempfile.TemporaryDirectory`, `trap 'rm -rf "$tmp"' EXIT` in shell), not a bare `mkdtemp` or `mktemp -d`.
- **Keep only what is meant to be permanent.** If an output should outlive the run, write it to a named place on purpose (an option or environment variable, as with the gate's `KB_SITE_OUT`), never as a side effect.
- **Big downloads and builds need a reason.** Before pulling something large (a model, a dataset, a container image), check free space and say how much it will take.
- **Stop what you start.** Background servers, watchers and other long-running processes are stopped when the work no longer needs them.
- **Report what you leave behind.** If something has to stay (a cache worth keeping, a running service), tell the maintainer what it is, where it is, and how big it is.
- **Deleting the maintainer's own files** (their caches, apps, libraries) still needs their OK for each job; this rule covers cleaning up after the agents' own work.
