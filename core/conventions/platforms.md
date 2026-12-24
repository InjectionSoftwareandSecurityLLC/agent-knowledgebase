---
sensitivity: public
---

# Platforms

**Code we write runs natively on x64 Linux as well as on the machine it was written on** (maintainer, 2026-12-23). The agent's host is a Linux machine, so a project that only works on a Mac can't be run by the agent that maintains it. The exact target is `agent_host` in `core/state.md`.

- **Exempt:** a project the agent's host will never run (an Apple-only app, a site that lives on someone else's platform). Say so in its README or project skill. If it isn't clear, ask.
- **When:** for new code, and for a project while you're working on it. It's not a reason to go through old repos ([projects_vs_kb](projects_vs_kb.md)).
- **The KB Harness runs three ways,** all supported: natively on macOS, natively on Linux, and in its Docker container.

## What breaks between macOS and Linux

| Subject | Do this |
|---|---|
| Secrets | Look in the environment, then the macOS Keychain (`security`), then the Linux keyring (`secret-tool`), then a file only the user can read (mode 600, created that way). A server, an SSH session or a container has no unlocked keyring, so the file must work by itself. Put a time limit on keyring calls: a locked one waits for a person. Pass secrets over stdin, never as arguments |
| Files written by containers | Native Linux keeps the container's user ID on a mounted folder; Docker Desktop on macOS hides it. Pass `--user "$(id -u):$(id -g)"` on Linux |
| `/tmp` | Often in memory on Linux, and small. Don't put large files there, and don't read its free space as the disk's |
| Programs | No `security`, `say`, `open`, `osascript`, `pbcopy`, `launchctl` or `/opt/homebrew`. Look programs up on `PATH` and have a fallback. `sed -i`, `stat`, `date` and `readlink` take different options. Minimal container images lack even `ps` (`procps`), `git` and `curl` |
| Services | A systemd user unit on Linux where macOS uses launchd |
| File names | Linux tells `Readme` from `README`; macOS usually doesn't |
| Architecture | Container images and downloaded programs need an `amd64` build as well as `arm64`. Use `TARGETARCH` in Dockerfiles |

## Checking it

A pass on macOS says nothing about these. Before calling a change done, run its tests on Linux too:

```sh
kb-tool linux-test [REPO]                      # x64 Arch Linux, which Omarchy is built on
kb-tool linux-test [REPO] --images tag1,tag2   # also inside a real Linux Docker daemon, with these local images
```

Use `--docker` or `--images` for anything that starts containers: Docker Desktop alone can't show ownership faults. Python, Node, Go and Rust projects are recognised; otherwise give `--cmd`, `--setup` and `--packages`. It tests a copy as a normal user, then removes everything it made ([`linux_test.py`](../harness/linux_test.py)). It covers the system and Docker, not a desktop session, an unlocked keyring or a GPU: check those on the machine itself. If a project needs particular options, write the command in its project skill.

To test a systemd service, boot a throwaway privileged container of the Mac's own architecture (`debian` with `systemd`); an x64 one hangs under emulation. Put `RUN systemctl mask systemd-binfmt.service` in its image: with Python installed, that service clears Docker Desktop's x64 emulation at boot, and every x64 container then fails with "exec format error" until `docker desktop restart`.

## Ready to move

**Everything we build moves to another machine with one command** (maintainer, 2026-12-24: no time, tokens or attention spent on setting things up again). [`kb-tool move`](../harness/move.py) packs and restores it all; the steps are in the [harness skill](../skills/harness/SKILL.md).

- Data goes in the project's folder or in `~/.config/<app>/`. A new folder outside the knowledgebase and `app_workspace` is added to `SETTINGS` in `move.py` in the same task.
- No absolute home paths, host names or addresses in code: read them from settings. Paths in settings and chats are rewritten during a move; paths in project files aren't.
- A secret that only lives in the macOS Keychain doesn't move by itself. Give it a file fallback (mode 600), as in the table above.
- Setup a person would do by hand becomes a step in `move.py` (`Setup`) that looks first and can run twice.

## Related

- [containerize_app](../../skills/engineering/infrastructure/containerize_app/SKILL.md): building the images themselves.
- [harness](../skills/harness/SKILL.md): moving the KB Harness to a Linux host.
