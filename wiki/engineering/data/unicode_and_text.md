---
title: Unicode and Text
summary: The model every program needs to handle text correctly — code points versus bytes versus what a user calls a character — plus UTF-8, normalization, and the bugs that come from confusing those layers.
sensitivity: public
skills:
  - ../../../skills/engineering/data/data_files_and_etl/SKILL.md
external: []
last_verified: 2026-12-11
---

# Unicode and Text

> **In short:** Text has three layers that programs routinely confuse: the abstract **code point** (a number Unicode assigns to a character), the **encoding** (the bytes that represent code points — use UTF-8), and the **grapheme** (what a user perceives as one character, which may be several code points). Most text bugs come from treating one layer as another: slicing UTF-8 bytes mid-character, comparing strings that look identical but differ in code points, or counting code points and calling it "length". Store and exchange UTF-8, decode to code points to process, and normalize before you compare.

A string is not a sequence of "characters" in any simple sense. Getting text right means keeping three layers straight.

## The three layers

**Code points.** Unicode assigns each character a number, a *code point*, written `U+` and hex — `A` is `U+0041`, `é` is `U+00E9`, `🎸` is `U+1F3B8`. Code points run from `U+0000` to `U+10FFFF`.[^utffaq] A code point is an abstract number; it is not bytes and not a "character" as a user sees one.

**Encoding (bytes).** To store or send code points you encode them to bytes. A Unicode transformation format (UTF) is "an algorithmic mapping from every Unicode code point (except surrogate code points) to a unique byte sequence".[^utffaq] **UTF-8 is the one to use.** In UTF-8, characters across the whole Unicode range are "encoded using sequences of 1 to 4 octets".[^rfc] Crucially it is ASCII-compatible: "any part of the data that was in ASCII is still in ASCII (and without change in relative location)".[^utf8faq] So an ASCII byte is one UTF-8 byte, and a byte with the high bit set is part of a multi-byte sequence.

**Graphemes.** What a user calls "one character" is a *grapheme cluster*, which can be several code points: `é` may be one code point (`U+00E9`) or two (`e` + a combining acute accent), and an emoji like a flag or a family is several code points joined. The number of graphemes, the number of code points, and the number of bytes are three different counts.

## The bug this model prevents

The classic failure is slicing text at a byte offset. `"café"[0:4]` in bytes may cut the `é` in half and produce invalid UTF-8. Operate on decoded code points, not bytes, and never assume one code point is one byte or one visible character.

<!-- check: run -->
```python
s = "café🎸"
print(len(s))                       # code points
print(len(s.encode("utf-8")))       # bytes in UTF-8
print(s.encode("utf-8")[:4])        # first 4 bytes: splits é mid-character
```
<!-- check: output -->
```text
5
9
b'caf\xc3'
```

The string is 5 code points but 9 bytes (`é` is 2 bytes, `🎸` is 4). Cutting at byte 4 leaves `b'caf\xc3'` — a dangling first byte of `é`, invalid UTF-8. Languages also differ in what their "string length" counts: decide which layer you mean.

## Normalization: when equal-looking isn't equal

Because `é` can be written as one code point or as `e` plus a combining mark, two strings can look identical and print identically yet differ byte-for-byte — so `==` says false and a database lookup misses. Unicode defines *canonical equivalence* for exactly this: sequences that "represent the same" abstract character.[^tr15eq]

The fix is **normalization** to one of four forms:[^tr15forms]

| Form | Does |
|---|---|
| NFC | Canonical decomposition, then **compose** — the common choice; "avoids potential interoperability problems"[^nfc] and web standards recommend it |
| NFD | Canonical **decompose** (splits `é` into `e` + accent) |
| NFKC / NFKD | Also fold **compatibility** differences (e.g. a ligature "ﬁ" → "fi", a full-width digit → ASCII) — lossy; use for search/matching, not for storing the original |

Normalize to NFC on input, and normalize both sides before comparing or before using text as a key. Do not store NFKC as if it were the original — it discards distinctions.

<!-- check: run -->
```python
import unicodedata
a = "café"                      # single é, U+00E9
b = "café"                # e + combining acute
print(a == b)                   # look identical, differ in code points
print(unicodedata.normalize("NFC", a) == unicodedata.normalize("NFC", b))
```
<!-- check: output -->
```text
False
True
```

## The byte order mark

A *byte order mark* (BOM) is the code point `U+FEFF` at the start of a stream, signalling byte order and encoding, "primarily of unmarked plain text files".[^bom] For UTF-8 a BOM is unnecessary (UTF-8 has no byte-order ambiguity) and often harmful: it shows up as stray bytes at the start of a file and breaks tools that expect none. Write UTF-8 without a BOM unless a specific consumer demands one.

## Rules that follow

- **Decode on the way in, encode on the way out; UTF-8 everywhere in between.** Declare the encoding explicitly (see [data files and ETL](../../../skills/engineering/data/data_files_and_etl/SKILL.md)); never let it default.
- **Never index or slice encoded bytes as if they were characters.**
- **Normalize to NFC before comparing, sorting as text, or using text as a key.**
- **Treat "length" as ambiguous** — be explicit whether you mean bytes, code points, or graphemes.
- For how text sits inside serialization formats and files, see [serialization formats](serialization_formats.md).

## Footnotes

[^utffaq]: Unicode, Inc., *UTF-8, UTF-16, UTF-32 & BOM* (FAQ), "What is a UTF?". https://www.unicode.org/faq/utf_bom.html (accessed 2026-12-11).
[^rfc]: F. Yergeau, *UTF-8, a transformation format of ISO 10646*, RFC 3629 / STD 63, 2003, §3. https://www.rfc-editor.org/rfc/rfc3629 (accessed 2026-12-11).
[^utf8faq]: Unicode, Inc., *UTF-8, UTF-16, UTF-32 & BOM* (FAQ), on UTF-8. https://www.unicode.org/faq/utf_bom.html (accessed 2026-12-11).
[^tr15eq]: Unicode, Inc., *Unicode Standard Annex #15: Unicode Normalization Forms*, §1.1 Canonical and Compatibility Equivalence. https://www.unicode.org/reports/tr15/ (accessed 2026-12-11).
[^tr15forms]: *Unicode Standard Annex #15*, §1.2 Normalization Forms. https://www.unicode.org/reports/tr15/ (accessed 2026-12-11).
[^nfc]: *Unicode Standard Annex #15*, §1.2 Normalization Forms (on Normalization Form C). https://www.unicode.org/reports/tr15/ (accessed 2026-12-11).
[^bom]: Unicode, Inc., *UTF-8, UTF-16, UTF-32 & BOM* (FAQ), "What is a BOM?". https://www.unicode.org/faq/utf_bom.html (accessed 2026-12-11).
