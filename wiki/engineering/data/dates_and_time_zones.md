---
title: Dates and Time Zones
summary: Why time is one of the hardest things to store correctly, and the rules that keep timestamps unambiguous — UTC, offsets, RFC 3339 and the time-zone database.
sensitivity: public
skills:
  - ../../../skills/engineering/data/design_schema/SKILL.md
external: []
last_verified: 2026-12-11
---

# Dates and Time Zones

> **In short:** Store an instant as UTC and format it to a local zone only for display. Record the format you use: RFC 3339 for text timestamps, with a `Z` or an explicit offset so there is no ambiguity. An offset is not a time zone — only the IANA time-zone database knows the daylight-saving rules a future local time needs. A date with no time (a birthday) is not an instant and should not be forced into one.

Time looks simple and is not: zones shift, daylight saving adds and removes hours, offsets change by political decision, and "midnight" depends on where you stand. Most time bugs come from mixing up three different things — an instant, a local wall-clock time, and a plain date.

## Store instants in UTC

An instant is a single moment, the same everywhere. Store it in Coordinated Universal Time (UTC)[^utc] and convert to a local zone only when you show it to a person. This one rule prevents most bugs: your database, logs and comparisons are all in one frame, and the messy conversion happens once, at the edge, for display. A timestamp written to the database in local time is ambiguous the moment the clocks change.

## Write it unambiguously: RFC 3339

For a timestamp in text, use the RFC 3339 profile of ISO 8601: `2026-12-11T14:30:00Z`. The trailing `Z` means UTC;[^rfc] an explicit offset like `-05:00` is also allowed. The rule is that **every serialized timestamp carries a `Z` or an offset** — a bare `2026-12-11 14:30:00` is unanswerable without knowing whose clock it is. RFC 3339 is what JSON APIs should use for times, since JSON has no native date type.

## An offset is not a time zone

`-05:00` is an offset — the gap from UTC at one instant. `America/New_York` is a time zone — a rule that says the offset is -05:00 in winter and -04:00 in summer, with the exact changeover dates. The difference matters whenever you compute a *future* local time: *9 a.m. next July in New York* cannot be derived from today's offset, only from the zone's rules. Those rules live in the **IANA time-zone database** (tz database), which every operating system and language ships and which updates several times a year as governments change the rules. So:

- Store an instant as UTC; store a future local appointment as a local time *plus its IANA zone name*, and resolve to an instant using the tz database near the time.
- Never hard-code an offset as if it were a zone. Never do time-zone maths by adding hours yourself.
- Keep the tz database updated — an out-of-date one computes the wrong local time after a rule change.

## Not everything is an instant

- **A plain date** — a birthday, a due date, a holiday — has no time or zone. Storing it as a timestamp at midnight UTC makes it shift to the previous day for anyone west of London. Use a `DATE` type, or a plain `YYYY-MM-DD` string.
- **A wall-clock time with no date** (a shop opening at 09:00) is a local concept; store it as such, not as an instant.

## Handling rules

- **Convert at the boundary.** Parse incoming times to UTC instants on entry; format to the user's zone on output. Keep the middle in UTC.
- **Use the platform's date/time library, never string maths.** Go's `time`, Python's `datetime` with `zoneinfo`, and their peers know the tz database and the leap-year and DST rules you will get wrong by hand.
- **Daylight-saving gaps and overlaps are real inputs.** Some local times happen twice a year and some never happen; a good library tells you, and your code should decide what to do rather than crash.
- **Compare and sort instants, not formatted strings** — unless the strings are UTC RFC 3339, which happen to sort correctly as text because the format is big-endian.

## Further reading

- RFC 3339, [*Date and Time on the Internet: Timestamps*](https://www.rfc-editor.org/rfc/rfc3339): short and precise; the format to standardise on.
- The IANA [time-zone database](https://www.iana.org/time-zones): what actually knows the rules, and how often they change.

## References

[^utc]: G. Klyne and C. Newman, *Date and Time on the Internet: Timestamps*, RFC 3339, §4.1 Coordinated Universal Time (UTC), 2002. https://www.rfc-editor.org/rfc/rfc3339 (accessed 2026-12-11).
[^rfc]: G. Klyne and C. Newman, *Date and Time on the Internet: Timestamps*, RFC 3339, §5.6 Internet Date/Time Format, 2002. https://www.rfc-editor.org/rfc/rfc3339 (accessed 2026-12-11).
