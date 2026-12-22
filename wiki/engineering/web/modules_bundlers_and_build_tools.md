---
title: Modules, Bundlers and Build Tools
summary: How ES modules load in the browser, what a bundler adds, what Vite does in development and in production, and when no build tool is the better answer.
sensitivity: public
skills:
  - ../../../skills/engineering/web/component_app/SKILL.md
  - ../../../skills/engineering/web/vanilla_js_app/SKILL.md
  - ../../../skills/engineering/languages/typescript/project_setup/SKILL.md
external: []
last_verified: 2026-12-11
---

# Modules, Bundlers and Build Tools

> **In short:** Browsers load ES modules natively, so a small site needs no build step at all. A bundler becomes worthwhile when you use npm packages, TypeScript or JSX, or want smaller, split and fingerprinted output. Vite is the usual choice for that. Anything in a `VITE_`-prefixed variable ends up in the shipped code.

## ES modules in the browser

A `<script type="module">` is parsed as a module: strict mode, `import` and `export` allowed, and its own scope rather than the global one.[^modules] Module scripts are deferred by default, so they run after the document has been parsed.[^script] A classic `<script>` blocks the parser unless you add `defer` or `async`.[^script]

```html
<script type="module" src="/js/main.js"></script>
```

```js
// /js/main.js
import { formatPrice } from "./format.js";
import("./chart.js").then(({ draw }) => draw()); // loaded only when this line runs
```

Three practical points:

- **Serve modules with a JavaScript MIME type.** Browsers identify JavaScript by its `Content-Type` header, and modules by the `type="module"` attribute, so the file extension doesn't matter on the web but the header does.[^modules]
- **Use a local server, not `file://`.** MDN's own instruction for module examples is to start a local server and open the page through it.[^modules]
- **Dynamic `import()`** loads a module on demand and returns a promise. It works on the main thread and in dedicated and shared workers, but rejects in service workers and worklets.[^modules]

Browsers can't resolve a bare specifier such as `import "lodash"`. An **import map** is a JSON object, in a `<script type="importmap">`, that controls how specifiers resolve, so you can map names to URLs without a bundler.[^importmap]

## What a bundler adds

| Job | Why you need it |
|---|---|
| Resolve npm packages | Bare imports don't work in the browser; Vite detects them in served source and pre-bundles them[^vitefeatures] |
| Convert CommonJS to ESM | Many packages still ship CommonJS[^vitefeatures] |
| Transform syntax | TypeScript, JSX and newer syntax for older browsers |
| Tree shaking | Removes unused exports; it depends on static `import` and `export`[^treeshake] |
| Code splitting | Dynamic imports become separate chunks loaded when needed[^vitefeatures] |
| Minify and fingerprint | Smaller files, with hashed names for long caching[^vitebuild] |

For why hashed file names matter for caching, see [cache busting strategies](cache_busting_strategies.md).

## Vite

Vite is a build tool made of a dev server and a build command.[^viteguide] It splits the work in two. Dependencies that rarely change are pre-bundled once with fast native tooling. Your source is served on demand over native ESM, and the browser loads only what the current page needs, with hot module replacement when you edit.[^vitewhy]

For production, Vite bundles with Rolldown, a Rust bundler. Earlier Vite versions used esbuild for development and Rollup for production, and Rolldown unifies the two so both behave alike.[^vitewhy] The current line in December 2026 is Vite 8.4, and it requires Node 20.19+ or 22.12+.[^viteguide]

The three commands, from the generated `package.json`:[^viteguide]

```json
{
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  }
}
```

`npm create vite@latest` scaffolds a project.[^viteguide] The production bundle targets browsers that meet Baseline Widely Available as of a date fixed for each major release; for this major that is Chrome 111, Edge 111, Firefox 114 and Safari 16.4. Vite transforms syntax but does not add polyfills.[^vitebuild]

A project served from a sub-path needs `base`. On GitHub Pages, a site at `https://<user>.github.io/<repo>/` sets `base: "/<repo>/"`, while a user site or custom domain uses `/`.[^vitedeploy]

<!-- check: skip: vite.config.js needs the vite package -->
```js
// vite.config.js
import { defineConfig } from "vite";

export default defineConfig({
  base: "/my-repo/", // omit for a custom domain or <user>.github.io
  build: { outDir: "dist" },
});
```

## Environment variables are public

Vite exposes variables prefixed `VITE_` on `import.meta.env`, as strings, and bundles their values into the shipped code. So `VITE_*` variables must not hold secrets such as API keys. For secrets, use a backend or serverless function.[^viteenv] The wider issue is covered in [what client-side secrets can and can't protect](limits_of_client_side_secrets.md).

## When not to build

A site of a few pages and a few scripts, with no npm dependencies, is simpler as plain files: HTML, CSS and ES modules served as they are. There is no toolchain to keep updated, and what you write is what runs. Add a build step when one of the jobs in the table above becomes a real need, not before. The same trade-off shows up for hosting in [GitHub Pages and Jekyll](github_pages_and_jekyll.md): a Vite site needs a build in CI, since Pages can't build it for you.[^vitedeploy]

## Create React App is retired

React deprecated Create React App for new apps in February 2025, recommending a framework, or a build tool such as Vite, Parcel or Rsbuild. It remains in maintenance mode.[^cra] A project still using `react-scripts` should plan a migration. See [React and component frameworks](react_and_component_frameworks.md).

## Traps that bite

- **Opening a built site straight from disk.** Test the build through a server with `vite preview`, as the production paths and `base` only make sense when served.
- **Wrong `base`.** A project site deployed to `/<repo>/` with `base: "/"` loads nothing.[^vitedeploy]
- **Secrets in `VITE_` variables.**[^viteenv]
- **Importing a whole library for one function.** Prefer packages with ES module builds so tree shaking can work.[^treeshake]
- **Dynamic imports after a deploy.** The old HTML may ask for chunk files that no longer exist; Vite documents handling of failed dynamic imports for this case.[^vitebuild]

## References

[^modules]: Mozilla contributors, *JavaScript modules*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Modules (accessed 2026-12-11).
[^script]: Mozilla contributors, *<script>*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/script (accessed 2026-12-11).
[^importmap]: Mozilla contributors, *<script type="importmap">*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/script/type/importmap (accessed 2026-12-11).
[^treeshake]: Mozilla contributors, *Tree shaking*, MDN Web Docs Glossary. https://developer.mozilla.org/en-US/docs/Glossary/Tree_shaking (accessed 2026-12-11).
[^viteguide]: Vite contributors, *Getting Started*, Vite documentation. https://vite.dev/guide/ (accessed 2026-12-11).
[^vitewhy]: Vite contributors, *Why Vite*, Vite documentation. https://vite.dev/guide/why (accessed 2026-12-11).
[^vitefeatures]: Vite contributors, *Features*, Vite documentation. https://vite.dev/guide/features (accessed 2026-12-11).
[^vitebuild]: Vite contributors, *Building for Production*, Vite documentation. https://vite.dev/guide/build (accessed 2026-12-11).
[^vitedeploy]: Vite contributors, *Deploying a Static Site*, Vite documentation. https://vite.dev/guide/static-deploy (accessed 2026-12-11).
[^viteenv]: Vite contributors, *Env Variables and Modes*, Vite documentation. https://vite.dev/guide/env-and-mode (accessed 2026-12-11).
[^cra]: Matt Carroll and Ricky Hanlon, *Sunsetting Create React App*, React blog, 2025. https://react.dev/blog/2025/02/14/sunsetting-create-react-app (accessed 2026-12-11).
