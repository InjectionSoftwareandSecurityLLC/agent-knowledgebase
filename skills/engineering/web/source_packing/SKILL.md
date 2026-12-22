---
name: source_packing
description: >
  Pack JavaScript sources into base-encoded text blobs (e.g. base32 applied
  twice) and decode and inject them at runtime with a tiny inline loader.
  Covers the packer, the loader, load order, UTF-8 handling, and build checks.
  Use when a static site's game or puzzle code shouldn't be readable at a glance.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/base_encodings_as_obfuscation.md
external: []
---

# Source Packing

**Use this when:** a static site ships game or puzzle code that players shouldn't read at a glance (view-source, the repo, devtools' Sources tab). Scope: games and ARGs on static sites. **This is obfuscation, not security.** Anyone can decode the blobs; see [client_side_puzzles](../client_side_puzzles/SKILL.md) for what the effort buys.

## Rules
- **Readable sources stay out of git** (`.gitignore`). Commit only the packed blobs, and keep a **private backup** of the sources and the packer.
- **Encoding:** base32 applied twice is the default. Base32's alphabet (`A–Z`, `2–7`) looks nothing like code, and two layers defeat a single paste into an online decoder. Base64 or hex work the same way. More layers add size, not protection.
- **Neutral names:** packed files get a meaningless name and extension (e.g. `glyph0.dat`), not `game.js.b32`.
- **The encoding isn't secret.** It's fine to document it. What it hides is the content.
- **Decode as UTF-8.** Encode the raw bytes in the packer, and in the loader turn the decoded bytes back into text with `new TextDecoder('utf-8', { fatal: true })`, falling back to the raw byte string on error, so non-ASCII text (e.g. Hebrew, symbols) survives.
  - **Why not `decodeURIComponent(escape(s))`:** this older idiom does the same job by a trick. `escape()` percent-encodes each character below 256 as `%XX`, so a string of raw bytes becomes percent-encoded UTF-8, which `decodeURIComponent()` then decodes. It still works, but `escape()` is a legacy function in Annex B of the ECMAScript spec. MDN says to "avoid using this feature in new projects": it "may be a candidate for removal" and "is not required to be implemented by all JavaScript engines".
  - `TextDecoder` "takes an array of bytes as input and returns a JavaScript string", defaults to UTF-8, and has been Baseline in every major browser since January 2020. With `fatal: true` it throws a `TypeError` on malformed bytes (the old idiom threw `URIError`), so the fallback behaves the same. Without it, bad bytes become `U+FFFD` (the replacement character). Both idioms were checked to give identical output on Hebrew, symbols and accented text (Node 26, 2026-12-06).
- **Inject in dependency order.** Fetch and inject one blob after the previous one has been injected (chain the promises). A module that uses another's globals must come after it.
- **Cache-bust the blobs** with a content-hash `?v=` like any other asset ([github_pages_hosting](../github_pages_hosting/SKILL.md)).
- **Never pack plaintext secrets you also hash.** Packed code is decodable, so a plaintext answer beside its hash makes the hash pointless.

## The packer (Python, ~20 lines)
```python
import base64, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = [("js/engine.js", "js/glyph0.dat"), ("js/ui.js", "js/glyph1.dat")]  # in load order
for src, out in FILES:
    data = open(os.path.join(ROOT, src), "rb").read()
    enc = base64.b32encode(base64.b32encode(data))
    open(os.path.join(ROOT, out), "wb").write(enc)
    print(f"packed {src} -> {out} ({len(enc)} bytes)")
```

## The loader (inline, at the end of `<body>`, after anything the modules need)
```html
<script>
(function () {
  var d = function (z) {                       // base32 -> UTF-8 string
    z = ('' + z).toUpperCase().replace(/[^A-Z2-7]/g, '');   // drops '=' padding and newlines
    var T = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567', b = 0, v = 0, o = [], i, c;
    for (i = 0; i < z.length; i++) { c = T.indexOf(z[i]); v = (v << 5) | c; b += 5;
      if (b >= 8) { b -= 8; o.push((v >>> b) & 255); } }
    try { return new TextDecoder('utf-8', { fatal: true }).decode(new Uint8Array(o)); }
    catch (e) { var s = ''; for (i = 0; i < o.length; i++) s += String.fromCharCode(o[i]); return s; }
  };
  function inj(t) { var e = document.createElement('script'); e.textContent = d(d(t)); document.head.appendChild(e); }
  function get(u) { return fetch(u).then(function (r) { return r.text(); }); }
  get('js/glyph0.dat?v=HASH').then(function (a) { inj(a); return get('js/glyph1.dat?v=HASH'); }).then(inj);
})();
</script>
```

## Steps
1. Gitignore the readable sources. Add the packer under `tools/`.
2. Add the loader to the page and remove the old `<script src>` tags for the packed modules.
3. Wire the build ([build_automation](../../build_and_release/build_automation/SKILL.md)):
   - **Parse check** each source before packing (`node -e "new Function(require('fs').readFileSync(f,'utf8'))"`) so a syntax error never ships as an opaque blob.
   - Run the packer, then the cache-buster.
   - A `--check` mode **fails if a blob is older than its source**.
   - If the packer isn't present (a fresh clone), **warn and leave the blobs alone**. Never fail or delete them.
4. Test from a fresh load: both modules present, no console errors, non-ASCII text intact.

## Decisions
- If players are meant to find and decode the code as part of the game → fine; hint the encoding in-game.
- If something must truly stay secret → it can't be in the browser at all. Use a hash check, or a server.
- If the site uses a Content Security Policy → inline-injected scripts need `'unsafe-inline'` or a nonce/hash; prefer a nonce.
- If unsure → grill the maintainer.
