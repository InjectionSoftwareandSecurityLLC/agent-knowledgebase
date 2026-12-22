---
title: What Music Platforms Expose
summary: Which catalogue, play-count, video and show data Apple, Spotify, YouTube, SoundCloud and Bandsintown make available to developers, on what terms, and where the gaps are.
sensitivity: public
skills:
  - ../../../skills/engineering/integrations/music_platform_data/SKILL.md
external: []
last_verified: 2026-12-06
---

# What Music Platforms Expose

> **In short:** Apple's iTunes lookup is the easy, open source for catalogue data. YouTube's API gives view counts with only a key. Spotify's API has never given play counts, and since 2026 its Development Mode no longer returns even the popularity score. SoundCloud and Bandsintown need registered apps. Reading the numbers from public pages fills the gaps, at the risk of being blocked. For accurate totals, use the distributor's dashboard.

Artist sites and stats tools want the same things: releases, artwork, play counts, videos, and shows. Each platform answers a different subset of those questions, and the answers change. This article records what was true when it was checked.

## Summary

| Platform | Catalogue | Play/view counts | Access | Browser can call it? |
|---|---|---|---|---|
| Apple (iTunes Search/Lookup) | Yes | No | None needed | Yes (`Access-Control-Allow-Origin: *`) |
| Spotify Web API | Yes | No (public pages and Spotify for Artists show them); popularity score removed in Development Mode | App + token | Needs a token, so a server or build step |
| YouTube Data API | Videos | `viewCount` | API key | Yes, with a key |
| SoundCloud API | Yes | `playback_count` field exists | Registered app + OAuth token | Needs a secret, so a server or build step |
| Bandsintown | Shows | n/a | Artist key or approved partner | Yes (with `app_id`) |

## Apple: iTunes Search and Lookup

Two endpoints: `https://itunes.apple.com/search` and `https://itunes.apple.com/lookup`. A lookup by artist id with `entity=song` or `entity=album` returns the artist's catalogue.[^itunes] On 2026-12-06 a lookup returned `trackName`, `collectionName`, `releaseDate`, `trackTimeMillis`, `artworkUrl100` and more, with `Access-Control-Allow-Origin: *`, so a page can call it directly.[^observed]

Limits: "approximately 20 calls per minute (subject to change)". The terms say promotional content such as previews and artwork may be used "only to promote store content and not for entertainment purposes", and must be "proximate to a store badge".[^itunes] For an artist promoting their own releases with links to the store, that fits naturally.

## Spotify: catalogue yes, counts no

The track object never had a play count; its closest field was `popularity`, "between 0 and 100, with 100 being the most popular".[^spotify-track] Spotify then narrowed the API in steps:

- **November 2024:** several endpoints were restricted for new apps; existing extended-mode apps were unaffected.[^spotify-2024]
- **February–March 2026:** Development Mode apps lost `popularity` on tracks, albums and artists ("popularity is no longer available"). New Development Mode apps got the restrictions on 11 February 2026, existing ones on 9 March. Development Mode now also requires the app owner to have Spotify Premium and caps new apps at 5 users. "Apps in extended quota mode are not affected" by these changes.[^spotify-2026]

As of 2026-12-06 no reversal of the popularity removal was found; the only field Spotify restored afterwards was `external_ids`.[^spotify-2026] This matters for stats tools: with popularity gone, a Development Mode app gets no popularity or play numbers from the API at all.

Play counts are public in Spotify's own apps and web player, and an artist sees their streams in the Spotify for Artists dashboard (no public API). Two routes, then:

- **Read the public pages**, e.g. once a day with a headless browser. It works with no credentials. Spotify's User Guidelines prohibit "'crawling' or 'scraping' … by automated means",[^spotify-guidelines] so the risk is being blocked; requests from cloud CI addresses are the likeliest to be refused. Page layouts also change without notice.
- **Copy the numbers by hand** from Spotify for Artists or the distributor into a manual figures file.

## YouTube: counts through the official API

`videos.list` with `part=statistics` returns view counts, and "[p]ublic video queries using `id` … work with an API key"; up to 50 ids per request.[^yt-list] It costs 1 quota unit per call against a default of 10,000 units a day, so even daily refreshes of a large catalogue are cheap.[^yt-quota]

That makes the API the more reliable route for YouTube: a documented response instead of a page layout. Reading the public pages also works without a key; YouTube's Terms exclude "automated means (such as robots, botnets or scrapers)" other than search engines,[^yt-terms] so the trade-off is the same as for Spotify: the risk of being blocked, against needing no key.

## SoundCloud: registered apps only

"All API usage requires a registered application", and every request needs an `Authorization` header. Public data uses the Client Credentials flow, which needs a client secret, so it can't run safely in a browser. Token issuance is rate-limited (50 tokens per 12 hours per app, 30 per hour per IP), so tokens should be reused.[^sc-guide] SoundCloud's published track schema includes `playback_count` and `user_playback_count` as optional integers.[^sc-track] So there is an official route to play counts, at the cost of registering an app and running the token exchange outside the browser; the alternative is reading the public track page, with the usual risk of being blocked or of layout changes.

## Bandsintown: artists and approved partners

Events come from `https://rest.bandsintown.com/artists/{artist}/events/?app_id=…`, filterable to upcoming, past or all.[^bit-docs] "Artists and their teams can get their own API key in Bandsintown for Artists … No request is needed"; companies working with several artists must apply, and Bandsintown does "not accept requests for personal or educational projects".[^bit-access] An artist's own site is exactly the intended use.

## The accurate numbers live elsewhere

Distributors (the services that deliver releases to the platforms) report streams per platform from the platforms' own royalty data. That's the source to trust for totals; public counters are a display, and several platforms show none at all. A stats page can combine API figures where they exist with figures copied by hand from the distributor's dashboard.

## Choosing a route

| Platform | Official route to counts | Public-page route | Notes |
|---|---|---|---|
| Spotify | None by API; Spotify for Artists by hand | Yes | Most likely to block cloud IPs |
| YouTube | `videos.list` with a key (1 unit/call) | Yes | The API is cheap and stable; prefer it when a key is easy to keep |
| SoundCloud | API with a registered app (`playback_count`) | Yes | Token exchange needs a secret, so a build step |

Reading public numbers once a day is light, and the data is public. The practical risks are being blocked and pages changing. Keep the last good value when a fetch fails.

## Further reading

- [Data Freshness on Static Sites](../web/data_freshness_on_static_sites.md): how to bake, refresh and cache this data on a site with no server.

## References

[^itunes]: Apple, *iTunes Search API*. https://performance-partners.apple.com/search-api (accessed 2026-12-06).
[^observed]: Response to `https://itunes.apple.com/lookup?id=909253&entity=song&limit=1` with an `Origin` header, observed with `curl` on 2026-12-06.
[^spotify-track]: Spotify for Developers, *Get Track*. https://developer.spotify.com/documentation/web-api/reference/get-track (accessed 2026-12-06).
[^spotify-2024]: Spotify for Developers, "Introducing some changes to our Web API", 2024-11-27. https://developer.spotify.com/blog/2024-11-27-changes-to-the-web-api (accessed 2026-12-06).
[^spotify-2026]: Spotify for Developers, *February 2026 Web API Dev Mode Changes: Migration Guide*. https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide (accessed 2026-12-06).
[^spotify-guidelines]: Spotify, *Spotify User Guidelines*. https://www.spotify.com/us/legal/user-guidelines/ (accessed 2026-12-06).
[^yt-list]: Google for Developers, *YouTube Data API: Videos: list*. https://developers.google.com/youtube/v3/docs/videos/list (accessed 2026-12-06).
[^yt-quota]: Google for Developers, *YouTube Data API (v3): Quota Calculator*. https://developers.google.com/youtube/v3/determine_quota_cost (accessed 2026-12-06).
[^yt-terms]: YouTube, *Terms of Service*, "Permissions and Restrictions". https://www.youtube.com/t/terms (accessed 2026-12-06).
[^sc-guide]: SoundCloud for Developers, *API Guide*. https://developers.soundcloud.com/docs/api/guide (accessed 2026-12-06).
[^sc-track]: SoundCloud Backstage Blog, "SoundCloud's New API Track Object", 2021-03-16. https://developers.soundcloud.com/blog/soundclouds-new-api-track-object (accessed 2026-12-06).
[^bit-docs]: Bandsintown for Artists, *API documentation*. https://help.artists.bandsintown.com/en/articles/9186477-api-documentation (accessed 2026-12-06).
[^bit-access]: Bandsintown for Artists, *What is the Bandsintown API?* https://help.artists.bandsintown.com/en/articles/7053475-what-is-the-bandsintown-api (accessed 2026-12-06).
