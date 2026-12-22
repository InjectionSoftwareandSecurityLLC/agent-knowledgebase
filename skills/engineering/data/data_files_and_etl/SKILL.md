---
name: data_files_and_etl
description: >
  Read, write and convert data files (JSON, CSV, Protobuf, CBOR, Parquet)
  safely: real parsers, declared encodings, streaming, and validation. Use when
  moving data between formats or systems.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/data/serialization_formats.md
  - ../../../../wiki/engineering/data/dates_and_time_zones.md
  - ../../../../wiki/engineering/data/unicode_and_text.md
external: []
---

# Data Files and ETL

**Use this when:** reading, writing or converting data files, or moving data between systems.

## Rules
- **Use a real parser for the format, never string splitting** — especially CSV, where quoting and embedded newlines break `split(',')`.
- **Declare the encoding on write; decode as UTF-8** on read. Most mojibake is a missing encoding.
- **Stream large inputs;** never load a multi-gigabyte file wholly into memory.
- **Validate after parsing:** required fields present, values in range, before trusting the data.
- **Pick the format for the job:** JSON for human/web interchange, CSV for spreadsheets, Protobuf for typed service traffic, CBOR for compact self-describing binary, Parquet for columnar analytics.
- **Serialize timestamps as RFC 3339 with `Z` or an offset;** large 64-bit IDs as strings in JSON (JS loses precision).
- **Evolve a format like an API:** add fields, never reuse or repurpose a field's identity.

## Steps
1. Choose the format from the need (reader, text vs binary, schema, row vs column).
2. Read with a streaming parser; validate each record; convert dates to UTC instants at the boundary.
3. Write with the encoding declared and timestamps in RFC 3339.
4. For a repeatable conversion, make it a script with a `--dry-run`, and check a sample of the output against the input.

## Decisions
- If the consumer is an unknown third party → JSON or CSV; if both ends are yours and volume is high → Protobuf.
- If a CSV has a nonstandard dialect → configure the parser's dialect; don't hand-roll it.
- If unsure → grill the maintainer.
