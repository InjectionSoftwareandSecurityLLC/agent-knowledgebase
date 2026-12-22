---
title: What Client-Side Secrets Can and Can't Protect
summary: Why nothing shipped to a browser stays secret, and how far hashing, packing and hiding can still take a game or puzzle.
sensitivity: public
skills:
  - ../../../skills/engineering/web/client_side_puzzles/SKILL.md
external: []
last_verified: 2026-12-06
---

# What Client-Side Secrets Can and Can't Protect

> **In short:** Everything a browser receives, the player can read. Encoding and packing only add effort. Hashing hides an answer's text but not from guessing, and short answers fall quickly. That's fine for games, where the effort is part of the fun, and never acceptable for real secrets, which need a server.

A static site has no server to keep secrets on. Games and puzzle hunts on such sites still want to hide answers, so it helps to know exactly what each technique buys, and what it doesn't.

## The basic rule

The browser must receive code and data to run them, and the person at the keyboard controls the browser. Developer tools, "view source", and the site's public repository all expose what was shipped. So the question is never *can they find it?* but *how much effort will it take, and is that effort part of the game?* Anything that must truly stay secret (prize claims, leaderboard integrity, anything with money or personal data) has to be checked on a server the player doesn't control.

## Techniques, from weakest to strongest

| Technique | What it hides | What defeats it |
|---|---|---|
| Hiding in plain sight (comments, metadata, image chunks) | Nothing, from anyone who looks | Reading the files |
| Encoding (base64, base32, layered) | The text, from a casual glance | Decoding; tools detect and peel layers automatically |
| Packing the game code | The logic and data, from view-source | Decoding the pack, then reading the code |
| Hash-checked answers | The answer's text | Guessing: computing the hash of candidates offline |
| Server-side check | The answer, completely | Nothing on the client side |

**Encoding is not encryption.** RFC 4648, which defines base16, base32 and base64, says plainly that base encoding "does not provide any computational confidentiality".[^rfc4648] Layering doesn't change that: CyberChef's *Magic* operation speculatively applies decoders and checks each result again, so "data under multiple levels of encoding can be unwrapped recursively".[^cyberchef] See [Base Encodings as Obfuscation](base_encodings_as_obfuscation.md).

**Image metadata is meant to be read.** PNG's `tEXt` chunk is simply a keyword (1–79 bytes) and a text string, and the standard predefines keywords such as `Title`, `Author` and `Comment`. Keywords should be self-explanatory, "since the aim is to let other human users understand what the chunk contains".[^png] Ordinary metadata tools display it. That makes it a good hiding place for a *hunt*, where finding it is the point, and no protection at all.

## Hashing answers, and its limit

Storing a hash of the answer, and comparing the hash of what the player types, keeps the answer's text out of the files. In the browser, `SubtleCrypto.digest()` computes SHA-256 (it's available only in secure contexts, i.e. over HTTPS).[^digest]

The limit is guessing. A player who copies the stored hash can try candidate answers offline, as fast as their hardware allows. General-purpose hashes are "designed to be fast", which lets attackers "perform large numbers of guesses quickly".[^owasp] A salt or prefix stops precomputed "rainbow tables", but it doesn't slow down guessing one target.[^owasp] So:

- **Long, unguessable answers** (a phrase, or a code assembled from several clues) hold up; a single dictionary word doesn't.
- **A slow hash** raises the cost of each guess. Real password systems salt and hash with a scheme whose cost factor makes "the cost of a guessing attack high or prohibitive" (NIST),[^nist] using algorithms such as Argon2id, scrypt or PBKDF2 (OWASP).[^owasp] PBKDF2 is available in the browser through Web Crypto, at the price of a short delay on every check.

**Deliberately crackable hashes** are a puzzle design, not a mistake. Old Unix `md5crypt` hashes (`$1$salt$checksum`, a fixed 1,000 rounds) are "not considered secure by modern standards" and "increasingly vulnerable to brute force attacks".[^passlib] That makes them a fair challenge for players with password-cracking tools, provided the password itself is within reach of a wordlist.

## The one mistake that undoes everything

If the plaintext answer ships anywhere next to its hash, even inside packed code, the hash protects nothing: decoding the pack reveals the answer directly. Keep plaintext only in local tools that generate the hashes, and out of everything that's published.

## Further reading

- OWASP, *Password Storage Cheat Sheet*: why fast hashes fail and what the current recommendations are.
- NIST SP 800-63B, §3.1.1.2: the formal requirements for storing secrets against offline attack.
- [Base Encodings as Obfuscation](base_encodings_as_obfuscation.md): the encodings themselves.

## References

[^rfc4648]: S. Josefsson, *The Base16, Base32, and Base64 Data Encodings*, RFC 4648, October 2006, §12 "Security Considerations". https://www.rfc-editor.org/rfc/rfc4648 (accessed 2026-12-06).
[^cyberchef]: GCHQ, "Automatic detection of encoded data using CyberChef Magic", CyberChef wiki, GitHub. https://github.com/gchq/CyberChef/wiki/Automatic-detection-of-encoded-data-using-CyberChef-Magic (accessed 2026-12-06).
[^png]: W3C, *Portable Network Graphics (PNG) Specification (Third Edition)*, Recommendation, 24 June 2025, §11.3.3.1–11.3.3.2. https://www.w3.org/TR/png-3/ (accessed 2026-12-06).
[^digest]: MDN Web Docs, *SubtleCrypto: digest() method*. https://developer.mozilla.org/en-US/docs/Web/API/SubtleCrypto/digest (accessed 2026-12-06).
[^owasp]: OWASP, *Password Storage Cheat Sheet*, OWASP Cheat Sheet Series. https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html (accessed 2026-12-06).
[^nist]: NIST, *Digital Identity Guidelines: Authentication and Authenticator Management*, SP 800-63B (revision 4 web edition), §3.1.1.2 "Password Verifiers". https://pages.nist.gov/800-63-4/sp800-63b.html (accessed 2026-12-06).
[^passlib]: Passlib documentation, *passlib.hash.md5_crypt – MD5 Crypt*. https://passlib.readthedocs.io/en/stable/lib/passlib.hash.md5_crypt.html (accessed 2026-12-06).
