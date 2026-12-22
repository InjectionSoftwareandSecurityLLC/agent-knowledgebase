---
title: Base Encodings as Obfuscation
summary: What base16, base32 and base64 actually are, what they cost, and how packed scripts are decoded and run in the browser.
sensitivity: public
skills:
  - ../../../skills/engineering/web/source_packing/SKILL.md
external: []
last_verified: 2026-12-06
---

# Base Encodings as Obfuscation

> **In short:** Base encodings turn bytes into safe printable text. They have no key and are reversible by design, so they disguise data without protecting it. Packing a script as layered base32 costs size and a small loader, and works against a casual look only.

Base encodings show up in games and puzzles as a cheap way to keep code or clues from being readable at a glance. Knowing how they work explains both why they're useful there and why they're no defence against anyone determined.

## What they are

RFC 4648 defines the common family:[^rfc]

| Encoding | Alphabet | Bits per character | Grouping | Size vs. original |
|---|---|---|---|---|
| base16 (hex) | `0–9`, `A–F` | 4 | 1 byte → 2 characters | 2× |
| base32 | `A–Z`, `2–7` | 5 | 5 bytes (40 bits) → 8 characters | 8/5 ≈ 1.6× |
| base64 | `A–Z`, `a–z`, `0–9`, `+`, `/` | 6 | 3 bytes (24 bits) → 4 characters | 4/3 ≈ 1.33× |

Incomplete final groups are padded with `=`. Size ratios follow from the bits per character; layers multiply, so base32 applied twice is about 1.6 × 1.6 ≈ 2.56× the original.

The RFC's security section is blunt: base encoding "does not provide any computational confidentiality".[^rfc] It also notes that decoders which silently skip non-alphabet characters create a covert channel for smuggling extra data.[^rfc]

## Why it isn't protection

There's no key. Anyone who recognises the alphabet can decode it, and tools do the recognising for them: CyberChef's *Magic* operation tries decoders speculatively and repeats on each result, so "data under multiple levels of encoding can be unwrapped recursively".[^cyberchef] Base32 is still a reasonable *disguise*, because its upper-case-and-digits look resembles nothing a reader expects code to look like. For what this means for game secrets, see [What Client-Side Secrets Can and Can't Protect](limits_of_client_side_secrets.md).

## Decoding and running packed code in the browser

A packed script is fetched as text, decoded, and run by inserting a `<script>` element whose `textContent` is the decoded source. Three details matter:

- **Text encoding.** Decoding base32 yields bytes, not characters. Non-ASCII text must be decoded as UTF-8. `TextDecoder` does this directly: it "takes an array of bytes as input and returns a JavaScript string", UTF-8 by default.[^textdecoder] The older idiom `decodeURIComponent(escape(s))` works too: `escape()` turns each byte into a `%XX` sequence, which `decodeURIComponent()` reads as UTF-8. But `escape()` is a legacy Annex B function: "Avoid using this feature in new projects."[^escape] Passing `{ fatal: true }` makes `TextDecoder` throw on malformed bytes instead of inserting `U+FFFD`.[^textdecoder-ctor]
- **Order.** Each inserted script runs when inserted, so a module that depends on another must be inserted after it. Chain the fetches.
- **Content Security Policy.** An injected script is an inline script. A site with a CSP must allow it explicitly, with `'unsafe-inline'`, "a nonce-source or a hash-source that matches the inline block".[^csp] A hash fits well here: the packed content changes only when the site is rebuilt.

## Further reading

- RFC 4648: the alphabets, padding rules and security considerations in full.
- CyberChef: try the Magic operation on a doubly encoded string to see how quickly layers fall.

## References

[^rfc]: S. Josefsson, *The Base16, Base32, and Base64 Data Encodings*, RFC 4648, October 2006, §4 (base64), §6 (base32), §8 (base16), §12 "Security Considerations". https://www.rfc-editor.org/rfc/rfc4648 (accessed 2026-12-06).
[^cyberchef]: GCHQ, "Automatic detection of encoded data using CyberChef Magic", CyberChef wiki, GitHub. https://github.com/gchq/CyberChef/wiki/Automatic-detection-of-encoded-data-using-CyberChef-Magic (accessed 2026-12-06).
[^textdecoder]: MDN Web Docs, *TextDecoder*. https://developer.mozilla.org/en-US/docs/Web/API/TextDecoder (accessed 2026-12-06).
[^textdecoder-ctor]: MDN Web Docs, *TextDecoder() constructor*. https://developer.mozilla.org/en-US/docs/Web/API/TextDecoder/TextDecoder (accessed 2026-12-06).
[^escape]: MDN Web Docs, *escape()* (deprecated). https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/escape (accessed 2026-12-06).
[^csp]: MDN Web Docs, *Content-Security-Policy: script-src directive*. https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/script-src (accessed 2026-12-06).
