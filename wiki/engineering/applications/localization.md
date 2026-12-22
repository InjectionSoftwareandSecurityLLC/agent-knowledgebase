---
title: Localization and Internationalization
summary: "Building software that adapts to language and region: internationalization (i18n) as the engineering to externalize text and make formatting locale-aware, localization (l10n) as the per-locale translation, and the traps — concatenation, plurals, dates, sorting — that Unicode and the ICU/CLDR data exist to solve."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Localization and Internationalization

> **In short:** **Internationalization (i18n)** is the up-front engineering that lets one codebase serve many languages and regions: pull every user-facing string out of the code into resource files, and route all formatting of dates, numbers, currency and sorting through locale-aware libraries. **Localization (l10n)** is then supplying the translations and locale data for each target. Do i18n early — retrofitting it into a shipped product is painful — and never build sentences by concatenating translated fragments, because word order, plural rules and formatting differ per language. The heavy lifting (plural rules, date/number formats, collation) comes from the Unicode **CLDR/ICU** data, not from you.

This builds directly on [Unicode and text](../data/unicode_and_text.md) — correct text handling is the precondition for localization.

## i18n vs l10n

- **Internationalization (i18n)** — the code change, done once: externalise strings, make formatting locale-driven, support the writing systems you'll need (including right-to-left and wide scripts). It is engineering, done by developers.
- **Localization (l10n)** — the content, done per locale: translate the externalised strings, adapt formats, images and conventions. It is largely done by translators, not in code.

The number `18` is the count of letters between the *i* and *n* in "internationalization" (and `10` for "localization") — a mnemonic, not a technical fact.

## Externalise every string

The foundational move: **no user-facing text lives in the code.** Each string gets a key and lives in a per-locale resource file (`.po`/gettext, `.properties`, `.strings`, JSON, Fluent). Code references the key; a lookup resolves it for the active locale, falling back to a default when a translation is missing. This is what makes adding a language a data task, not a code change.

## The trap: don't concatenate

The single biggest i18n bug is assembling sentences from pieces:

<!-- check: run -->
```python
# WRONG: word order and grammar are not universal
parts = ["You have", 3, "new messages"]
wrong = " ".join(str(p) for p in parts)
# RIGHT: one whole template per language, with named placeholders
templates = {"en": "You have {n} new messages", "ja": "新しいメッセージが{n}件あります"}
right_en = templates["en"].format(n=3)
print(wrong); print(right_en); print(templates["ja"].format(n=3))
```
<!-- check: output -->
```text
You have 3 new messages
You have 3 new messages
新しいメッセージが3件あります
```

Translators must be able to reorder the whole sentence, so the unit of translation is a **complete phrase with named placeholders**, never fragments you glue together. The example's two English outputs match by luck; in Japanese the number sits in the middle — concatenation in English order would be wrong.

## Plurals, dates, numbers, sorting

Each of these varies by locale and must go through locale data, not hand-rolled rules:

- **Plurals:** languages have different plural *categories* (English has 2; some have 1, others up to 6). Use a plural-aware message format (ICU MessageFormat) that selects the right form by locale, never `if n == 1`.
- **Dates, numbers, currency:** order, separators and symbols all differ (`1,000.5` vs `1.000,5`; `MM/DD` vs `DD.MM`). Format through a locale-aware API, store in a neutral canonical form (ISO 8601 dates, minor-unit integers for money).
- **Sorting (collation):** alphabetical order is locale-specific; sort with a locale collator, not by code-point ([Unicode and text](../data/unicode_and_text.md)).

The rules and data behind all of this are the Unicode Common Locale Data Repository (CLDR), exposed through ICU and the standard-library wrappers that build on it (e.g. ECMAScript's `Intl`, Python's `babel`/`locale`). Use that data; do not encode locale rules yourself.

## Beyond text

Layout must handle **text expansion** (German/Finnish run long; translations are often 30%+ longer than English) and **right-to-left** scripts (Arabic, Hebrew) that mirror the whole UI — a [CSS cascade and layout](../web/css_cascade_and_layout.md) concern. Images with embedded text, icons and colours carry culture too. Designing for this from the start is far cheaper than retrofitting.
