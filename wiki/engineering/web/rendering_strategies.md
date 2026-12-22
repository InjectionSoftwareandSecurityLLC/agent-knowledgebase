---
title: "Rendering Strategies: Static, Server, Client and Islands"
summary: Where and when a page's HTML is produced, what each choice costs and buys, and how to pick one for a given site.
sensitivity: public
skills:
  - ../../../skills/engineering/web/component_app/SKILL.md
  - ../../../skills/engineering/web/front_end_performance/SKILL.md
external: []
last_verified: 2026-12-11
---

# Rendering Strategies: Static, Server, Client and Islands

> **In short:** "Rendering" here means producing the HTML for a page. It can happen once at build time (static), on the server for each request (server), in the visitor's browser (client), or mostly ahead of time with small interactive pieces added in the browser (islands). The more you do ahead of time, the less the visitor's device has to do; the more you do in the browser, the less the server has to. Most real sites mix them.

## The four, side by side

| Strategy | HTML is made | Needs a server | Good for | Cost |
|---|---|---|---|---|
| Static (SSG) | At build time | No, only a file host or CDN | Blogs, docs, portfolios and marketing sites | Content changes need a rebuild |
| Server (SSR) | On each request | Yes | Personalised or frequently changing pages, SEO-sensitive apps | Server load and latency; harder to host |
| Client (CSR) | In the browser, by JavaScript | No | Dashboards and tools behind a login | Blank page until script runs; more JavaScript |
| Islands | Static HTML, with interactive components hydrated individually | Optional | Content sites with a few interactive widgets | A framework that supports it |

MDN's definitions: **server-side rendering** generates the HTML on the server and sends it to the client, and **client-side rendering** generates it in the browser with JavaScript. They aren't exclusive and can be used together in one application.[^ssr][^csr] A **static site** is generated at build time rather than request time, so it often needs no server at all and can be served from a CDN. Every user gets the same content for a given URL.[^ssr][^ssg]

## Static

An SSG compiles content (Markdown, templates, data) into HTML, CSS and JavaScript files.[^ssg] This is the strategy of the [GitHub Pages and Jekyll](github_pages_and_jekyll.md) site, and it is the cheapest to host and the simplest to secure. The limit is freshness: content is as old as the last build. [Data freshness on static sites](data_freshness_on_static_sites.md) covers the ways around that.

The core of a generator is small. This script builds pages from data, and escapes every value it puts in markup, which is the step that stops a title like `<Set>` from becoming HTML:

<!-- check: run -->
```js
// A static site generator in miniature: data in, HTML strings out, at build time.
const escapeHtml = (text) =>
  String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const shows = [
  { slug: "spring-tour", title: "Spring Tour", city: "Austin" },
  { slug: "late-set", title: "Late <Set> & Jam", city: "Denver" },
];

const page = (title, body) =>
  `<!doctype html><html lang="en"><title>${escapeHtml(title)}</title><body>${body}</body></html>`;

const pages = new Map();
pages.set(
  "index.html",
  page("Shows", `<ul>${shows.map((s) => `<li><a href="${s.slug}.html">${escapeHtml(s.title)}</a></li>`).join("")}</ul>`),
);
for (const s of shows) {
  pages.set(`${s.slug}.html`, page(s.title, `<h1>${escapeHtml(s.title)}</h1><p>${escapeHtml(s.city)}</p>`));
}

for (const [name, html] of pages) console.log(name.padEnd(18), html.length, "bytes");
console.log(pages.get("late-set.html"));
```

<!-- check: output -->
```text
index.html         194 bytes
spring-tour.html   110 bytes
late-set.html      140 bytes
<!doctype html><html lang="en"><title>Late &lt;Set&gt; &amp; Jam</title><body><h1>Late &lt;Set&gt; &amp; Jam</h1><p>Denver</p></body></html>
```

## Server

SSR makes the HTML per request, so it can use cookies, the current data and the user's identity. MDN lists its benefits as usefulness without JavaScript (though interactivity won't work), friendliness to crawlers (major search engines can run JavaScript, but social media crawlers usually can't), and performance, since the server can fetch all the data at once rather than the client discovering dependencies in a waterfall of requests.[^ssr] web.dev adds that sending less JavaScript can lower Total Blocking Time and therefore help INP.[^rendering] The price is a running server and a time-to-first-byte that now includes your rendering work.

## Client

A pure client-rendered app returns an almost empty HTML file with a script tag, and the script builds the page with DOM manipulation.[^csr] MDN lists its benefits as interactivity (route transitions don't reload the page) and a lighter server, since later updates come from an API.[^csr] The costs are the blank first paint, the JavaScript payload, and search and social previews, unless the content is also available some other way. A client-only app still suits a tool where users are signed in and SEO doesn't matter.

## Hydration, and why it costs

Server-rendered HTML isn't interactive until JavaScript attaches to it. That step is **hydration**: React's `hydrateRoot` attaches React to HTML already rendered on the server and takes over managing the DOM inside it.[^hydrate] Hydration assumes the DOM doesn't change, so the client's first render is expected to produce the same markup the server sent, and React says to treat mismatches as bugs and fix them.[^rendering][^hydrate] And the browser downloads and runs the whole component tree's code, even for parts that never change. web.dev warns that full rehydration has had cost on large sites and encourages server or static rendering over it.[^rendering]

A related idea, **prerendering**, runs a client application at build time to capture its initial state as static HTML.[^rendering]

## Islands

Islands architecture renders most of a page to fast, static HTML and adds small "islands" of JavaScript only where interactivity is needed, such as an image carousel.[^islands] In Astro, which popularised the pattern, you mark a component with a directive such as `client:load`, and only those components ship client-side JavaScript; `client:idle` loads one when the browser is idle, and `client:visible` once it scrolls into view.[^islands] The rest of the page stays plain HTML.

This fits a site that is mostly content with a few interactive parts, which is much of the web. For an app where almost everything is interactive, islands add nothing.

## React Server Components

Server Components render ahead of time in an environment separate from the client app, either once at build time or per request.[^rsc] They are a React feature layered on a framework, and are neither plain SSR nor islands, though they share a goal: send less JavaScript. See [React and component frameworks](react_and_component_frameworks.md).

## Choosing

1. **Is the content the same for everyone and changes rarely?** Static. Add a scheduled rebuild if it changes daily.
2. **Is it per user, or must it be fresh on every request?** Server, or static plus client-side fetches for the dynamic part.
3. **Is it an application behind a login?** Client rendering is fine, and the simplest.
4. **Is it a content site with a few interactive widgets?** Static with islands, or plain JavaScript on static HTML.

Hybrids are normal: frameworks such as Next.js and Astro let you choose per route. Astro, for example, prerenders pages by default and lets you switch routes to on-demand rendering.[^astroondemand]

## Traps that bite

- **Choosing a client-rendered framework for a brochure site.** It adds a blank first paint and a bundle for no gain.
- **Server-rendering without caching.** Every request pays the render cost.
- **Hydration mismatches** from code that reads the time, a random number or `window` during render.[^hydrate]
- **Unescaped values in generated HTML.** Escape on output, in every strategy.

## References

[^ssr]: Mozilla contributors, *Server-side rendering (SSR)*, MDN Web Docs Glossary. https://developer.mozilla.org/en-US/docs/Glossary/SSR (accessed 2026-12-11).
[^csr]: Mozilla contributors, *Client-side rendering (CSR)*, MDN Web Docs Glossary. https://developer.mozilla.org/en-US/docs/Glossary/CSR (accessed 2026-12-11).
[^ssg]: Mozilla contributors, *Static site generator (SSG)*, MDN Web Docs Glossary. https://developer.mozilla.org/en-US/docs/Glossary/SSG (accessed 2026-12-11).
[^rendering]: web.dev, *Rendering on the web*. https://web.dev/articles/rendering-on-the-web (accessed 2026-12-11).
[^hydrate]: Meta Open Source, *hydrateRoot*, React reference. https://react.dev/reference/react-dom/client/hydrateRoot (accessed 2026-12-11).
[^islands]: Astro contributors, *Islands architecture*, Astro documentation. https://docs.astro.build/en/concepts/islands/ (accessed 2026-12-11).
[^rsc]: Meta Open Source, *Server Components*, React reference. https://react.dev/reference/rsc/server-components (accessed 2026-12-11).
[^astroondemand]: Astro contributors, *On-demand rendering*, Astro documentation. https://docs.astro.build/en/guides/on-demand-rendering/ (accessed 2026-12-11).
