---
name: ask_deepseek
description: >
  Send a read-only prompt or file context to the Colab-hosted abliterated
  DeepSeek-V4-Flash llama-server through the local `ask_deepseek.py` CLI over
  the SSH tunnel. Use when an agent wants an uncensored second opinion, a
  security or offensive slice where cloud classifiers refuse, or open-weight
  reasoning on the maintainer's Google Colab GPU (free T4 by default) without touching the active
  harness session.
sensitivity: public
wiki: []
external: []
---

# Ask DeepSeek via the Colab Tunnel

**Use this when:** delegating a read-only prompt, uncensored comparison, or cloud-classifier-blocked security/offensive slice to the abliterated DeepSeek-V4-Flash (284B MoE) through [`ask_deepseek.py`](ask_deepseek.py).

## Rules
- **Free T4 first.** `colab-deepseek` defaults to the `free` profile: a T4 running the 9.8 GB DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic (Q8_0). Use `--a100` (the 284B V4-Flash, ~13.10 CU/hr from the 200 CU/mo plan) only when the 9B model fails the task *and* there's a compute balance. `colab usage` showed 0.00 CU on 2026-12-17, so the A100 profile can't start until the balance refills.
- **One warm session per batch.** A cold start (provision, download, load) costs minutes; queue every prompt first, then run them all in one session. For many prompts use `batch`: it fills both server slots (`--parallel 2`). On the A100 it stops the VM when the queue is empty, even on error or Ctrl-C; the free T4 stays warm for the next batch until its 12-hour timer fires (maintainer, 2026-12-17).
- **Nothing runs unattended without a timer.** Every `start`, `start-free` and `up` arms an auto-stop watchdog (12 hours free, 60 min A100). `extend N` **resets** the timer to N minutes from now; it doesn't add N to what's left, so check `watchdog` first and pass the total you want (it refuses when no session is running). `watchdog` shows the time left. On the A100, always `stop` as soon as you're done; the free T4 may stay up for its 12 hours ([host_resources](../../conventions/host_resources.md)).
- **Budget reasoning tokens:** set `--max-tokens` to at least 512 (default 2048); `reasoning_content` consumes completion tokens and `finish_reason=length` inside thinking exits with code 3 and no answer.
- **Allow generous timeouts:** measured on the A100 at ~96 tok/s prompt eval and ~9.6–11.3 tok/s generation; keep `--timeout 600` (the default) for multi-file reasoning prompts.
- **The background tunnel reconnects by itself.** Colab sometimes drops the SSH link while the VM stays healthy (seen 2026-12-17); `tunnel --bg` (and `up`) runs a supervisor that reconnects with backoff (5 s doubling to 2 min) and exits once the session is gone. It logs to `~/.config/colab-deepseek/tunnel.log` and writes its state (`connecting`, `connected`, `reconnecting`, `vm-gone`, `stopped`) to `tunnel.state`, which `ask_deepseek.py` reads to explain a refused port.
- **The free T4 isn't guaranteed.** Colab can reclaim a free VM early, and `up` can fail with "HTTP 503 while allocating T4" when there's no free capacity (both seen 2026-12-17). Wait and retry later; nothing is running in either case.
- **Don't open a second SSH session while tunneled:** Colab caps concurrent `colab ssh` connections (HTTP 429). Use `status`, `logs` and `restart`, which run over `colab exec` instead of SSH.
- **Avoid 3+ heavy concurrent `pi` sessions:** `llama-server` runs `--parallel 2`. Keep `compaction.modelOverrides["colab-deepseek/deepseek-v4-flash-abliterated"]` set to `reserveTokens: 12000` / `keepRecentTokens: 6000` in `~/.pi/agent/settings.json` — `pi`'s default `keepRecentTokens: 20000` leaves a 32K slot stuck at ~26K tokens after compaction, causing `pi` to clamp `max_tokens` to `1`.
- **Always offload DeepSeek compaction when a faster model is available:** `pi` auto-loads `~/.pi/agent/extensions/fast-deepseek-compaction.ts` (`session_before_compact`), which switches compaction for `colab-deepseek/*` sessions to the fastest available non-Colab model (preferring `google/gemini-flash-latest`) and falls back to DeepSeek if unavailable or refused. Set `PI_FAST_COMPACT=0` only when a session contains private/sensitive material that must not touch a free-tier cloud API.
- **Keep calls read-only and isolated:** `ask_deepseek.py` sends only the prompt, `-f` files, or piped `stdin` and writes nothing unless `--out` is passed. Close `stdin` (`< /dev/null`) when not piping input. It asks the server which model is loaded, so the same command works on either profile.
- **Mind sensitivity:** the server runs on the maintainer's Google Colab VM rather than a third-party LLM API, but it is still cloud infrastructure — follow [sensitivity](../../conventions/sensitivity.md) before sending client or private data.

## Which free worker
| Job | Use | Why |
|---|---|---|
| Scoped coding with a spec and a check | [ask_opencode](../ask_opencode/SKILL.md) (zero-retention free models) | no VM to start; no cold-start wait |
| Refused or classifier-blocked slices (authorized offensive security), uncensored second opinions | **this skill**, free T4 | abliterated/uncensored weights |
| A queue of independent read-only prompts (reviews, drafts, comparisons) | **this skill**, `batch` | one cold start, two parallel slots, guaranteed stop |
| Fast read-only check of public material | [ask_gemini](../ask_gemini/SKILL.md) | no VM at all |

## Steps
1. Check whether a server is already up:
   ```sh
   .venv/bin/python -I core/skills/ask_deepseek/ask_deepseek.py --check
   ```
2. **One or a few prompts:** bring it up (start if needed, background tunnel, wait for health, auto-stop armed), ask, then stop:
   ```sh
   ~/tools/colab-deepseek/colab-deepseek up                 # free T4 by default; add --a100 before `up` for the 284B
   .venv/bin/python -I core/skills/ask_deepseek/ask_deepseek.py "Compare these two approaches." < /dev/null
   .venv/bin/python -I core/skills/ask_deepseek/ask_deepseek.py -f notes.md --out /tmp/reply.md "Review the gaps." < /dev/null
   ~/tools/colab-deepseek/colab-deepseek stop
   ```
3. **Many prompts (the cheapest pattern):** write one prompt per file, then run the batch. It starts the VM, runs two at a time, writes `DIR/out/<name>.reply.md` plus `batch.log`, and on the A100 stops the VM at the end (`--keep` leaves it up; the free T4 always stays up until its 12-hour timer):
   ```sh
   mkdir -p "$TMPDIR/ds-batch" && cp prompts/*.md "$TMPDIR/ds-batch/"
   ~/tools/colab-deepseek/colab-deepseek batch "$TMPDIR/ds-batch" --max-tokens 2048
   ```
4. For an interactive, tool-using KB session powered by DeepSeek (loads `~/.pi/agent/AGENTS.md`, the KB skill routers, and `pi`'s file/bash tools via the `colab-deepseek` provider in `~/.pi/agent/models.json`):
   ```sh
   ~/tools/colab-deepseek/colab-deepseek up && ~/tools/colab-deepseek/colab-deepseek chat
   ```
   *(The raw `llama-server` web UI at `http://127.0.0.1:11434` is stateless and has no access to the Mac's filesystem or KB — use `pi` / `chat` for KB-aware work, or `ask_deepseek.py -f` for isolated read-only delegation.)*
5. Check GPU, RAM, balance, logs or the timer while it runs: `colab-deepseek status`, `logs`, `watchdog`, `extend N` (sets the time left to N minutes).
6. When finished: `~/tools/colab-deepseek/colab-deepseek stop` (also closes the background tunnel and the watchdog). `colab usage` can keep showing the assignment and its rate for ~5 minutes after the stop (seen 2026-12-17); `colab sessions` is the immediate truth.

Measured on the free T4 (2026-12-17): cold `up` ~6 min (provision, 9.8 GB download, load), then ~21–23 tok/s generation; a two-prompt batch ran in 73 s and stopped the VM itself.

## Decisions
- If `--check` reports the server unreachable → follow the hint it prints (from the tunnel state): "VM is gone" → `up`; "reconnecting by itself" → wait a minute; "no background tunnel" → `tunnel --bg` if the VM is up, else `up`. If the session is up but unhealthy, check `logs`.
- If a cloud model (Claude/Gemini) refuses or hedges on an authorized offensive/security slice → delegate the read/draft to `ask_deepseek.py` and still run the lead's gate and citation checks on the output.
- If `ask_deepseek.py` exits with code 3 (`finish_reason=length` inside `reasoning_content`) → re-run with a larger `--max-tokens` (e.g. `4096`).
- If a task only needs a fast, lightweight read-only check on public material → prefer [ask_gemini](../ask_gemini/SKILL.md) (`gemini-flash-latest`) over starting a cold VM.
- If the free T4 model's answer is too weak and there's a compute balance → rerun just those prompts with `--a100` (`colab-deepseek --a100 batch DIR`).
- If unsure → grill the maintainer.
