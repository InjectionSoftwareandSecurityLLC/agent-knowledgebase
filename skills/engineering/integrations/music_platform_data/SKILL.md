---
name: music_platform_data
description: >
  Collect an artist's catalogue, play counts, videos, and shows from music
  platforms (Apple/iTunes, Spotify, SoundCloud, YouTube, Bandsintown) and
  embed their players. Use when building artist sites, stats pages, or
  tooling around a music catalogue.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/integrations/music_platform_data_availability.md
external: []
---

# Music Platform Data

**Use this when:** a project needs an artist's releases, statistics, or players. Scope: any project, usually feeding a [baked_data_pipeline](../../web/baked_data_pipeline/SKILL.md).

## Rules
- **Build the catalogue from the open source first.** The iTunes lookup API needs no credentials and the browser can call it directly, so titles, releases, years, durations and artwork come from there.
- **Play counts are best effort.** Treat each platform as its own source with its own tool mode (`--only <source>`, `--dry-run`). For each one, know both routes and pick by use case:
  - **Official:** YouTube `videos.list` (`statistics.viewCount`, API key, 1 quota unit). SoundCloud API (`playback_count`, registered app, token made outside the browser). Spotify has none: its API never had play counts and Development Mode lost `popularity` in 2026.
  - **Public pages:** render them with a real browser (Playwright), e.g. once a day. Needs no keys. The risk is being blocked (cloud CI IPs especially) and layout changes, not legality. Terms are recorded as risks, never verdicts ([sources](../../../../core/conventions/sources.md#terms-of-service-and-public-data)).
  - **Manual:** for accurate totals, a figures file filled from Spotify for Artists or the distributor's dashboard.
- **Credentials are optional.** Tools must work without API keys and add richer data when keys are present (environment variables, never committed). A key that is public by design (e.g. a browser-restricted key) is noted as such in the code.
- **One slug function everywhere**, normalising accents, punctuation and `&`. Titles are matched across platforms by slug, never by raw string.
- **Local master files** of the tracks, where the artist has them, make the visualizer and offline playback possible. Name them by slug so they wire themselves up.
- **Embeds:** Spotify through its iFrame API, YouTube through the IFrame player with the JS API enabled. Both go on the site's [audio bus](../../web/audio_player/SKILL.md).
- **Facts change.** What each platform exposes is recorded in the wiki, not here. Check there before building a new fetcher.

## Steps
1. Find the artist's id on each platform.
2. Catalogue tool: lookup → shape → baked file. Mirror the shaping in the front end for live refresh.
3. Play-count tool: one function per source, each writing separately into the stats file; failures keep the old values.
4. Optional importer: pull master audio files where the platform allows downloads. It refuses low-quality transcodes unless told otherwise.
5. Hook everything into the build and the scheduled CI.

## Decisions
- If a platform blocks scraping from datacenter IPs → expect CI failures for that source. The old value stands.
- If unsure → grill the maintainer.
