---
name: hacking_sim_game
description: >
  Build a browser game where the player "hacks" a chain of fictional targets
  with a simulated pentest toolkit (Metasploit-style recon and exploit
  modules, C2-style sessions, loot and exfiltration), with staged progression
  and rewards. Use when designing or extending a hacking ARG or puzzle game.
sensitivity: public
wiki: []
external: []
---

# Hacking Simulation Game

**Use this when:** players progress by recon → exploit → loot → exfiltrate against fictional hosts. Scope: client-side games with no server.

## Rules
- **The engine is separate from the interfaces.** One game module holds the data and the logic. Every action returns a result object (`{ ok, msg, … }`). The terminal and the GUI windows only *render* results, and the **whole game can be finished from either one.**
- **Targets are data, not code.** Each target record has:
  - a label and theme
  - a fictional IP address (see the IP choice below), a port, a service name and version
  - a vulnerability (id, name, search keyword)
  - the matching module path
  - `needs`: an option name and expected value, or `null`
  - loot files
  - an in-world hint
- **IP choice is a design decision.** The safe option is an RFC 5737 documentation range (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`): reserved for examples, never routed, so a curious player who scans it outside the game reaches no one. A real address is a legitimate creative choice too, e.g. an easter egg the designer controls. Ask the maintainer which one; don't pick a real address by accident.
- **Progression is an `ORDER` array.** The current stage is the first one not yet completed. Out-of-order attempts get an in-world refusal that names what has to come first.
- **Clues chain:** loot from stage *N* holds what stage *N+1* needs. Make the puzzle names and contents come from the creator's own work so the game *is* the art.
- **Copy the real tools' grammar** (`search`, `use`, `set`, `options`, `run`/`exploit`, `back`, `sessions`, `interact`, `ls`, `cat`, `exfil`). Authenticity is the fun. Decoy modules fail the way the real tool fails ("no session was created").
- **All state is saved under one localStorage key.** Provide a reset (e.g. in Settings). Keep it in sync with the host page's unlock state.
- **Rewards go through the host page's API:** unlock content, change the theme, light up an indicator.
- Hints are a command in the game world, not a help page.
- **Nothing real:** no working exploit code, no real hosts. The realism is entirely in the presentation.

## Steps
1. Write the chain on paper: stages, the order, what each one needs, what it gives.
2. Engine module: `ORDER`, `TARGETS`, `ARMORY` (module list including decoys), state with load and save, and pure-ish functions: `scan`, `vulnscan`, `search`, `run(module, opts)`, `sessions`, `loot`, `exfil`. Expose them on a `window` API.
3. Terminal commands that call the engine and print results ([browser_terminal](../browser_terminal/SKILL.md)). A session sub-shell is a second command registry.
4. GUI windows (exploit console, sessions) that call the same functions.
5. Rewards: on exfil, call the host's unlock API and return `{ fresh, nextStage }` for the message.
6. Hide answers per [client_side_puzzles](../client_side_puzzles/SKILL.md).
7. Playtest the whole chain from a fresh state through each interface.

## Decisions
- If a stage needs a secret → use `needs` with an answer check, and give the clue as loot from the previous stage.
- If the game should launch "sealed" → gate `run` behind a global flag that only a hash-verified key can lift.
- If unsure → grill the maintainer.
