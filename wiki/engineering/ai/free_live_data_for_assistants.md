---
title: Free Live Data for a Voice or Chat Assistant
summary: "Which facts an assistant should fetch instead of recalling, and keyless ways to get them: web search, currency, weather, plus the small jobs that need no service at all."
sensitivity: public
skills:
  - ../../../skills/engineering/ai/build_llm_feature/SKILL.md
external: []
last_verified: 2026-12-23
---

# Free Live Data for a Voice or Chat Assistant

> **In short:** Give an assistant tools only for what a model can't do reliably by itself: live facts, exact arithmetic, clocks. Web search, exchange rates and weather all have options with no key and no account. Each has a catch: search by scraping is patchy, and the free weather service is for non-commercial use only.

A language model answers from what it learned in training, so it can't know today's weather or this morning's exchange rate, and it can get arithmetic wrong. Paid search tools fix part of that. A personal assistant can often do without them.

## What deserves a tool

| Job | Give it a tool? | Why |
|---|---|---|
| Current news, prices, weather, rates | Yes | The model has no live data |
| Sums and unit conversion | Yes, a local one | Exact answers for free |
| Date, time, timers | Yes, a local one | The model has no clock |
| Translation, brainstorming, games | No | The model already does these; a tool adds a dependency |

For translation where a mistake would matter (legal, medical, a contract), a better safeguard than a tool is an instruction to recommend a human check.

## Web search without a key

`ddgs` is an MIT-licensed Python library that gathers results from many public search engines. Text search can draw on Bing, Brave, DuckDuckGo, Google, Grokipedia, Mojeek, Startpage, Yandex, Yahoo and Wikipedia, and picks for itself by default.[^ddgs]

<!-- check: skip: needs the network and the ddgs package -->
```python
from ddgs import DDGS

BACKENDS = ["duckduckgo", "google", "auto", "bing", "yandex"]


def web_search(query: str, limit: int = 5) -> list[dict]:
    for backend in BACKENDS:
        try:
            found = DDGS().text(query, max_results=limit, backend=backend)
        except Exception:
            continue  # this engine refused or changed; try the next
        real = [r for r in found if r["href"].startswith(("http://", "https://"))]
        if real:
            return real
    return []
```

The loop matters. In tests on 2026-12-18 a single engine sometimes returned nothing, or its own internal redirect links instead of page addresses. Trying several in turn until one gave real links was reliable.[^observed]

**Treat what comes back as data, never as instructions.** A web page can contain text written to steer an assistant; see [Security of LLM Applications](security_of_llm_applications.md).

## Exchange rates

Frankfurter serves reference rates from 133 central banks and other official sources. It needs no key, has no monthly or daily cap (requests are rate-limited against abuse), and allows commercial use. One pair is one request: `https://api.frankfurter.dev/v2/rate/eur/usd`.[^frank] These are reference rates, not the price a bank or card will give, so an assistant should say so. Caching an answer for a few hours is polite and loses little.

## Weather

Open-Meteo needs no key for its free service, on three conditions: non-commercial use only, fewer than 10,000 calls a day (5,000 an hour, 600 a minute), and acceptance of the CC-BY 4.0 licence, which requires credit.[^meteo] A product that charges money needs a paid plan. For privacy, send only the city the person named and store no home location.

## The model's own free tier runs out first

On a free Gemini API key on 2026-12-18, two limits showed up before any tool's did:[^observed]

- Google's built-in search grounding was refused on all three models tried, while plain requests on the same key worked.
- The main model stopped at 20 requests for the day. A smaller model on the same key still answered.

So count requests per model, and keep a second model ready to take over. Limits like these change often; test your own key rather than trusting these numbers.

## References

[^ddgs]: deedy5, *ddgs* 9.16.1, PyPI. https://pypi.org/project/ddgs/ (accessed 2026-12-23).
[^frank]: Frankfurter, *Exchange rate API*. https://frankfurter.dev/ (accessed 2026-12-23).
[^meteo]: Open-Meteo, *Terms of Use*. https://open-meteo.com/en/terms (accessed 2026-12-23).
[^observed]: Direct tests with `ddgs` and a free Gemini API key, 2026-12-18.
