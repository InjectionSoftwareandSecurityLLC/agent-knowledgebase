---
title: Pi Coding Agent Harness
summary: "How Pi discovers configuration, resolves Keychain credentials via `!command`, separates subscription and API-key terms, and runs non-interactively under another harness."
sensitivity: public
skills:
  - ../../../core/skills/ask_gemini/SKILL.md
external: []
last_verified: 2026-12-12
---

# Pi Coding Agent Harness

> **In short:** Pi (`@earendil-works/pi-coding-agent`) is a terminal coding-agent harness that loads user instructions from `~/.pi/agent/`, resolves secrets on demand through `!command` hooks in `auth.json`, and runs non-interactively in print (`-p`), JSON, or RPC mode so another agent can delegate second opinions or long reads to it.

A primary coding harness with a fixed provider can delegate read-only analysis, comparisons, or large-context passes to another model through `pi` without changing the main environment. Because `pi` executes tools directly under the invoking user's permissions, non-interactive calls need explicit tool and context flags, and free-tier keys need strict data-sensitivity limits.

## Configuration and discovery

User-level configuration lives in `~/.pi/agent/` (overridable via `PI_CODING_AGENT_DIR`), while project configuration lives in `.pi/` under the working directory.[^config] Pi loads user-level instructions across all working directories from `AGENTS.md`, `AGENTS.override.md`, or `CLAUDE.md` inside `~/.pi/agent/`, and reads project context files regardless of project trust unless context loading is disabled.[^config][^security]

Skills are loaded from `~/.pi/agent/skills/`, `~/.agents/skills/`, and project `.pi/skills/` or `.agents/skills/` folders.[^skills] Pi scans skill directories recursively, and stops recursing as soon as a directory contains `SKILL.md`, so symlinking a router folder that already has a `SKILL.md` registers only that router at startup without pulling nested skills into the system prompt.[^skills] Model cycling (`Ctrl+P`) and startup selection can be restricted to verified `provider/model` entries via `enabledModels` in `settings.json`.[^settings]

```json
{
  "defaultProvider": "google",
  "defaultModel": "gemini-4-hydrogen",
  "defaultThinkingLevel": "medium",
  "enabledModels": [
    "google/gemini-4-hydrogen",
    "google/gemini-flash-latest",
    "google/gemini-3.8-flash"
  ]
}
```

## Credentials and subscription boundaries

Pi stores credentials in `auth.json` inside `~/.pi/agent/`.[^config] Rather than writing plaintext keys to disk, any provider entry can prefix a shell command with `!` in its `key` field; `pi` executes the command when the key is first needed and caches stdout for the process lifetime.[^providers]

```json
{
  "google": {
    "type": "api_key",
    "key": "!security find-generic-password -a \"$USER\" -s pi-gemini-api-key -w"
  }
}
```

If that command outputs nothing, times out, or exits non-zero, `/login` reports `stored key did not resolve`.[^providers]

Subscriptions and API keys follow different terms:

- **Google AI Ultra (`google-ai-ultra`):** `pi` supports browser OAuth for Google AI Ultra (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, and `gemini-3.5-flash-lite`), but the login expires after 7 days and requests follow Google's Unpaid Services terms, under which Google may log and review prompts and responses.[^subs]
- **Google Gemini API key (`google`):** requests use a Gemini API key (`GEMINI_API_KEY` or `auth.json`).[^providers][^subs] Unpaid or free-tier AI Studio keys are likewise governed by unpaid-service terms where prompts may be used for product improvement until billing is enabled on the backing Google Cloud project; keep confidential, client, and private files off free-tier keys.
- **Pay-per-use providers without third-party OAuth:** providers whose consumer subscriptions do not appear in Pi's supported subscriptions table require an API key (`ANTHROPIC_API_KEY` or `auth.json`).[^providers][^subs]

## Non-interactive delegation (`-p`)

With `--print` (`-p`), `pi` processes the supplied prompt, writes the final assistant text to stdout, and exits.[^cli] Two input mechanisms feed context without enabling filesystem tools:

- **Piped `stdin`:** "Prepend its contents to the first prompt"[^cli] (e.g. `pi -p ... "<prompt>" < file.txt`).
- **`@path` arguments:** "Include a text file or image in the first prompt"[^cli] resolved relative to the current working directory (keep `< /dev/null` when no `stdin` is piped).

For read-only delegation from another harness, isolate `pi` from tools, saved sessions, extensions, skills, MCP servers, and context files:

```sh
pi -p --no-session -nt -nc -ne -ns --no-mcp \
  --provider google --model gemini-flash-latest --thinking low \
  "@context.md" "Summarize the key differences." < /dev/null
```

## Security model

Unlike harnesses that prompt before tool execution, "Pi can read, change, and execute files with the permissions of the account that started it, and it does not ask for approval before every tool call."[^security] Project trust gates project-level `.pi/settings.json`, `.pi/mcp.json`, extensions, skills, prompts, themes, and `.agents/skills`, whereas context files such as `AGENTS.override.md`, `AGENTS.md`, and `CLAUDE.md` still load unless context loading is disabled.[^security] Use `--no-tools` (`-nt`) for pure text calls, or restrict tools with `--tools` / `--exclude-tools` when file inspection is required.[^cli][^security]

## Multi-harness knowledgebase wiring

Because skills and instructions follow plain Markdown conventions, multiple harnesses can point to one repository without copying files:

| Harness | Global instructions | Skill routers |
|---|---|---|
| **Claude Code** | `~/.claude/CLAUDE.md` | `~/.claude/skills/<name>` |
| **Antigravity** | `~/.gemini/GEMINI.md`[^agydisc] | `~/.gemini/config/skills/<name>`[^agydisc] |
| **Pi** | `~/.pi/agent/AGENTS.md`[^config] | `~/.pi/agent/skills/<name>`[^skills] |

## Further reading

- Earendil Works, *Providers* (`packages/coding-agent/docs/providers.md`): full provider table, environment variables, and ambient cloud auth.[^providers]
- Earendil Works, *Subscriptions* (`packages/coding-agent/docs/subscriptions.md`): supported plans, OAuth flows, and per-plan caveats.[^subs]
- Earendil Works, *Run Pi safely* (`packages/coding-agent/docs/security.md`): isolation options and project trust boundaries.[^security]

## References

[^config]: Earendil Works, *Configuration* (`packages/coding-agent/docs/configuration.md`), Pi repository, 2026. https://raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/docs/configuration.md (accessed 2026-12-12).
[^skills]: Earendil Works, *Skills* (`packages/coding-agent/docs/skills.md`), Pi repository, 2026. https://raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/docs/skills.md (accessed 2026-12-12).
[^settings]: Earendil Works, *Settings Reference* (`packages/coding-agent/docs/settings.md`), Pi repository, 2026. https://raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/docs/settings.md (accessed 2026-12-12).
[^providers]: Earendil Works, *Providers* (`packages/coding-agent/docs/providers.md`), Pi repository, 2026. https://raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/docs/providers.md (accessed 2026-12-12).
[^subs]: Earendil Works, *Subscriptions* (`packages/coding-agent/docs/subscriptions.md`), Pi repository, 2026. https://raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/docs/subscriptions.md (accessed 2026-12-12).
[^cli]: Earendil Works, *Command Line* (`packages/coding-agent/docs/cli.md`), Pi repository, 2026. https://raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/docs/cli.md (accessed 2026-12-12).
[^security]: Earendil Works, *Run Pi safely* (`packages/coding-agent/docs/security.md`), Pi repository, 2026. https://raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/docs/security.md (accessed 2026-12-12).
[^agydisc]: Google Antigravity, *Customization discovery*, Antigravity Docs, 2026. https://antigravity.google/docs/customization-discovery.md (accessed 2026-12-12).
