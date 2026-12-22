---
title: GitHub Pages and Jekyll
summary: How GitHub Pages builds and serves a static site, what Jekyll does to your files along the way, and how to preview locally.
sensitivity: public
skills:
  - ../../../skills/engineering/web/github_pages_hosting/SKILL.md
external: []
last_verified: 2026-12-06
---

# GitHub Pages and Jekyll

> **In short:** GitHub Pages serves a repository as a website, by default after running it through the Jekyll site generator. Jekyll skips files starting with `_` or `.` unless told otherwise, and `exclude` keeps build-only files off the site. Pages sets its own caching (`max-age=600`) and you can't change headers, so cache busting happens in URLs. Preview with a local HTTP server, not by opening files directly.

GitHub Pages is free, simple hosting for static sites. It hides a build step and some fixed server behaviour, and knowing both prevents most surprises.

## Two ways to publish

GitHub recommends **publishing from a branch** when you don't need control over the build: "we recommend that you publish your site when changes are pushed to a specific branch". If you want a build process other than Jekyll, or no branch of compiled files, it recommends **a custom GitHub Actions workflow** that builds, uploads and deploys the site.[^source]

When publishing from a branch, Jekyll runs on the files. Build output committed by external tools "typically include[s] a `.nojekyll` file", which tells Pages no Jekyll build is needed.[^source]

## What Jekyll does to your files

Jekyll is "a static site generator with built-in support for GitHub Pages".[^jekyll-gh] Even on a hand-written site it matters:

- **Files and folders starting with `_`, `.` or `#` aren't published** by default. Use `include` in `_config.yml` to force them in.[^jekyll-gh] In Jekyll 4, `include` entries override `exclude`.[^jekyll-config]
- **`exclude`** removes "directories and/or files from the conversion": the standard way to keep build tools, data and docs in the repository but off the site.[^jekyll-config]
- Markdown and HTML files can carry YAML front matter, which Jekyll processes.[^jekyll-gh]

## Custom domains

When publishing from a branch, saving a custom domain commits a `CNAME` file to the root of the source branch; with a custom Actions workflow, "no `CNAME` file is created, and any existing `CNAME` file is ignored".[^domain] DNS then points at GitHub:

| Domain | Record |
|---|---|
| Apex (`example.com`) | `A` records to 185.199.108.153, .109.153, .110.153, .111.153 |
| `www` subdomain | `CNAME` to `<user>.github.io` (no repository name) |

"Enforce HTTPS" may take up to 24 hours to become available.[^domain]

## Limits

Published sites "may be no larger than 1 GB", have "a soft bandwidth limit of 100 GB per month", and deployments time out after 10 minutes; heavy traffic can be rate-limited with HTTP 429.[^limits]

## Caching you can't configure

Pages doesn't let a site set its own response headers. Responses observed on 2026-12-06 carried `Cache-Control: max-age=600` with an `ETag` and `Last-Modified`.[^observed] So browsers may reuse a file for ten minutes without asking, then revalidate. A changed script can therefore lag behind a changed page unless its URL changes too; see [Cache Busting Strategies](cache_busting_strategies.md).

## Previewing locally

Opening `index.html` from disk isn't a faithful preview. Browsers usually treat `file:///` pages as "opaque origins", so loading other files "may trigger CORS errors", and behaviour varies between browsers.[^sop] Serve the folder over HTTP instead. Python's built-in server does it in one line:

```bash
python3 -m http.server 8000
```

It's "not recommended for production" and by default listens on all network interfaces.[^httpserver] That's useful for opening the preview on a phone on the same network (`http://<computer's-ip>:8000`). Add `--bind 127.0.0.1` when the preview should stay on your own machine.

## Further reading

- GitHub Docs, *Configuring a publishing source*: branch versus Actions publishing.
- Jekyll, *Configuration Options*: everything `_config.yml` can do.

## References

[^source]: GitHub Docs, *Configuring a publishing source for your GitHub Pages site*. https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site (accessed 2026-12-06).
[^jekyll-gh]: GitHub Docs, *About GitHub Pages and Jekyll*. https://docs.github.com/en/pages/setting-up-a-github-pages-site-with-jekyll/about-github-pages-and-jekyll (accessed 2026-12-06).
[^jekyll-config]: Jekyll, *Configuration Options*. https://jekyllrb.com/docs/configuration/options/ (accessed 2026-12-06).
[^domain]: GitHub Docs, *Managing a custom domain for your GitHub Pages site*. https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site (accessed 2026-12-06).
[^limits]: GitHub Docs, *GitHub Pages limits*. https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits (accessed 2026-12-06).
[^observed]: Response headers from `https://pages.github.com/` and a custom-domain Pages site, observed with `curl -I` on 2026-12-06. GitHub doesn't document the value, so it may change.
[^sop]: MDN Web Docs, *Same-origin policy*, "File origins". https://developer.mozilla.org/en-US/docs/Web/Security/Same-origin_policy (accessed 2026-12-06).
[^httpserver]: Python documentation, *http.server — HTTP servers*. https://docs.python.org/3/library/http.server.html (accessed 2026-12-06).
