---
sensitivity: public
---

# Host Resources: Clean Up After Yourself

Agents work on the maintainer's own machines. Treat their disk, memory and processes as shared and limited, in the knowledgebase and in every other project. (Maintainer, 2026-12-11.)

## Why

On 2026-12-11 the laptop's disk was down to about 9 GB free. The merge gate built the whole wiki site (about 280 MB) into a fresh temporary folder on every run and never deleted it. After four days, 305 of those folders filled 55 GB. Nobody noticed because each run was small and the operating system rarely clears its temp folder. On 2026-12-23 it was full again, from Chrome copies, caches, old downloads and a Time Machine snapshot holding on to deleted files.

## The disk floor: 10 GB

**When free space on the machine falls below 10 GB, everything halts for a cleanup review with the maintainer** (maintainer, 2026-12-23). Code enforces it ([`disk_watchdog.py`](../harness/disk_watchdog.py)), and it applies to every agent in every project:

1. The first tool to notice turns on one shared halt. The harness stops every running turn and what those turns started; queued messages, auto-resumes, subagents, the gate and the software factory all wait.
2. Agents may look, but **deleting is refused**. Run `kb-tool disk review`, then put what should go in front of the maintainer: `kb-tool disk propose PATH... --why "..."`.
3. The maintainer ticks what may go on the harness banner and confirms, or presses **Keep** to say no. Each answer is stored as true or false, and a job deletes only the items stored as true ([`disk_cleanup.py`](../harness/disk_cleanup.py)). `kb-tool disk pending` shows the answers. A no sticks for 30 days: don't propose it again.
4. Only the maintainer clears the halt, with **Resume work** on the harness banner or `python3 core/harness/disk_watchdog.py resume` in their own terminal. It needs 15 GB free, so the halt doesn't come straight back. Never clear it, delete its file or lower the floor for them.

Below 20 GB you get a warning: don't start large downloads or builds. The numbers are `disk_halt_gb`, `disk_warn_gb` and `disk_resume_margin_gb` under `maintenance` in the harness's `config.json`.

Where it can't see: agents run in a plain terminal are covered only if their own settings call the hook (OpenCode, Gemini CLI and Pi get it from the harness's hook files; for Claude Code and Antigravity, `disk_watchdog.py hook` has to be added as a pre-tool hook in their settings, which is the maintainer's call).

## Rules

- **Anything temporary gets removed when the job ends,** on success and on failure. In code, use something that cleans up by itself (Python's `tempfile.TemporaryDirectory`, `trap 'rm -rf "$tmp"' EXIT` in shell), not a bare `mkdtemp` or `mktemp -d`.
- **Keep only what is meant to be permanent.** If an output should outlive the run, write it to a named place on purpose (an option or environment variable, as with the gate's `KB_SITE_OUT`), never as a side effect.
- **Big downloads and builds need a reason.** Before pulling something large (a model, a dataset, a container image), check free space and say how much it will take.
- **Headless Chrome on macOS gets `--disable-features=MacAppCodeSignClone`.** Otherwise every launch copies the whole Chrome app into `$TMPDIR/../X/com.google.Chrome.code_sign_clone/` and leaves the copy there, even after a clean exit (75 copies piled up from the harness UI checks, 2026-12-23). Chrome reads only the last `--disable-features` switch, so put every disabled feature in that one switch. The harness's launch sites share `NO_CODE_SIGN_CLONE` in `core/harness/ui_check.py`.
- **Stop what you start.** Background servers, watchers and other long-running processes are stopped when the work no longer needs them.
- **Check before you call a task done:** the temp folders, containers and images, background processes, and downloads. The harness lists anything over 50 MB that appeared in the temp folders during your turn and tells you on the next one.
- **Memory counts as disk.** When memory runs out, macOS writes swap files to the same disk (17 GB on 2026-12-23, with four test browsers running at once). Keep parallel browsers, builds and agents to what the machine can hold.
- **Report what you leave behind.** If something has to stay (a cache worth keeping, a running service), tell the maintainer what it is, where it is, and how big it is.
- **Deleting the maintainer's own files** (their caches, apps, libraries) needs their OK for each item, halt or no halt: propose it (`kb-tool disk propose`) and let their click do it. Your own work's leftovers you clean up yourself.
