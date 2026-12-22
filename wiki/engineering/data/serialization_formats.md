---
title: Serialization Formats
summary: How to choose a format for data on the wire or on disk — JSON, CSV, Protocol Buffers, CBOR, Parquet — by schema, size, speed and who reads it.
sensitivity: public
skills:
  - ../../../skills/engineering/data/data_files_and_etl/SKILL.md
external: []
last_verified: 2026-12-11
---

# Serialization Formats

> **In short:** Serialization turns in-memory data into bytes to send or store, and back. Choose by four questions: is it read by people or only machines, is it text or binary, does it carry its own schema or need one agreed in advance, and is it row-shaped or column-shaped. JSON for human-readable interchange, CSV for tabular exchange, Protocol Buffers for fast typed machine-to-machine, CBOR for compact self-describing binary, Parquet for analytics over big columnar data.

Every format is a trade between being easy for people to read and being small and fast for machines. Pick for the job, not by habit.

## The formats

**JSON** is "a lightweight, text-based, language-independent data interchange format".[^json] It is the default for web APIs and config because people can read it and every language parses it. The costs: it is verbose, has no native date or binary type (dates become strings, bytes become base64), and numbers are doubles — large 64-bit integer IDs lose precision in a JavaScript consumer, so send them as strings.

**CSV** is the lowest common denominator for tables, defined loosely by RFC 4180: records separated by line breaks, fields by commas, and a field containing a comma, quote or line break wrapped in double quotes.[^csv] It is universal for spreadsheet exchange and terrible as a contract — no types (everything is text), no standard for encoding or nulls, and endless dialect differences. Use a real parser, never a `split(',')`.

**Protocol Buffers** is a binary format with a schema defined in a `.proto` file and compiled into typed code. It is compact and fast, and designed for compatibility: give each field a number, and old and new code interoperate if you follow the rules. Protobuf is the payload for gRPC and a good fit for high-volume service-to-service traffic where both ends share the schema.

**CBOR** is a binary format modeled on JSON's data model but compact and self-describing — it needs no pre-shared schema, carries real binary and more number types, and suits constrained and embedded settings.

**Parquet** is columnar: it stores a table column-by-column rather than row-by-row, so an analytics query reading three of fifty columns touches only those, and each column compresses well because its values are alike. It is the format for data lakes and large analytical datasets, not for transactional record-at-a-time access.

## Choosing

| Need | Reach for |
|---|---|
| A web API or config a person reads | JSON |
| A table exchanged with spreadsheets | CSV (with a real parser) |
| Fast typed traffic between services that share a schema | Protocol Buffers |
| Compact self-describing binary, embedded or constrained | CBOR |
| Analytics scanning few columns of huge tables | Parquet |

## Schema evolution is the real decision

Formats split on whether the reader must know the shape in advance. JSON, CSV and CBOR are self-describing: the reader discovers fields as it parses. Protobuf and Parquet carry or require a schema. The important property either way is **evolving the schema without breaking old readers**. Protobuf's rules make this explicit and are worth copying as a discipline for any format:

- **Never reuse or change a field's identity** (its number in Protobuf, its name in JSON). Reserve a removed field so it is never recycled.
- **Add, don't mutate.** New fields are optional with a sensible default; a reader that doesn't know a field ignores it.
- **Don't change a field's type or meaning.** Add a new field instead and migrate.

A payload is part of your API the moment another system reads it; treat a format change like any other breaking API change.

## Rules that prevent corruption

- **Always write and declare the encoding; always decode as UTF-8** for text formats ([dates and time zones](dates_and_time_zones.md) and the Unicode notes). Mojibake is almost always a missing or wrong encoding.
- **Validate on the way in.** A parser accepting bytes is not the same as the data being valid; check required fields and ranges after parsing.
- **Stream large data.** Don't load a gigabyte CSV or JSON array into memory; use a streaming reader.

## Further reading

- Protocol Buffers, [*Language Guide (proto 3)*](https://protobuf.dev/programming-guides/proto3/): the schema language and the compatibility rules in full.
- RFC 8259 (JSON) and RFC 4180 (CSV): short, and the actual specifications behind two formats everyone assumes they know.

## References

[^json]: T. Bray, Ed., *The JavaScript Object Notation (JSON) Data Interchange Format*, RFC 8259, 2017. https://www.rfc-editor.org/rfc/rfc8259 (accessed 2026-12-11).
[^csv]: Y. Shafranovich, *Common Format and MIME Type for Comma-Separated Values (CSV) Files*, RFC 4180, 2005. https://www.rfc-editor.org/rfc/rfc4180 (accessed 2026-12-11).
