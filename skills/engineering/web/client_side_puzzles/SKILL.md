---
name: client_side_puzzles
description: >
  Hide puzzle answers, unlock keys, and secret content in a static site with
  no server: hash-checked answers, obfuscated game sources, steganographic
  images, gated media, and in-game decoders. Use when building ARGs, puzzle
  hunts, or any game whose solutions must not be trivially readable.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/limits_of_client_side_secrets.md
external: []
---

# Client-Side Puzzles

**Use this when:** a static site has to keep answers out of plain sight. Scope: games and ARGs. **Never for real security.**

## Rules
- **Accept the limit:** everything shipped to a browser can be recovered by a determined player. The goal is that *the effort fits the game*. Real secrets never go client-side.
- **Check answers by hash where the flow allows.** Compare SHA-256 (via `crypto.subtle.digest`) of a prefixed or salted input against a stored hex digest, rather than storing the plaintext.
- **Obfuscate the game sources** by packing them: [source_packing](../source_packing/SKILL.md). The readable sources and any secret-input scripts stay local, with a private backup.
- **Crackable credentials as a puzzle.** For a fake `/etc/shadow`, ship *real* crypt hashes so players can crack them with real tools (john, hashcat). Generate them with a small local script:
  - Use `passlib` (`md5_crypt`) in the project's `.venv`. md5crypt is deliberately weak, so cracking a reasonable password takes minutes, not years. Pick the password's difficulty to fit the game (wordlist reach, length).
  - Give each entry a **fixed salt** so reruns produce identical output and the diff stays clean.
  - **Assert** each hash verifies its password and rejects a wrong one.
  - Print ready-to-paste lines; the game source stores only the hashes. An empty field means "no password".
  - If a cracked password is also a key elsewhere in the game, cracking is a legitimate alternative route. Design for that on purpose.
  - The generator holds plaintext, so it is gitignored like the raw sources.
- **Never keep the plaintext beside its hash in shipped code**, even packed code. Packing is reversible.
- **Steganography for the hunt:** put payloads in a PNG `tEXt` chunk so standard tools (exiftool, strings, pngcheck) find them. The build verifies the payload survives whenever the image is regenerated. Mirror the payload in an in-game command for players without tools.
- **Gated media** (e.g. demo tracks) can ship as base64 text and be decoded to a Blob URL when unlocked. It's obscurity, not protection.
- **Provide the decoders inside the game** (base64, base32, Caesar, Morse, …) so players can solve everything within the site.
- **Answers never go in documentation or shared knowledge files.** A guide that can be shared says *where* answers live, never *what* they are.

## Steps
1. List every secret and pick its protection: a hash check, packing, steganography, or plain obscurity.
2. Gitignore the raw sources and secret-input scripts. Set up [source_packing](../source_packing/SKILL.md).
3. Add the hash-check helpers and any shadow-hash generator. Store only digests.
4. Write the steganography embed tool and a `--verify-only` mode for the build.
5. Wire packing, steganography verification and source-parse checks into the build ([build_automation](../../build_and_release/build_automation/SKILL.md)).

## Decisions
- If a puzzle *is* finding the hidden thing → plain obscurity is fine, and part of the fun.
- If a leak would spoil the experience for everyone → hash it.
- If unsure → grill the maintainer.
