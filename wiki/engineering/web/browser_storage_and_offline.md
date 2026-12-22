---
title: Browser Storage and Offline
summary: The places a page can keep data (cookies, Web Storage, IndexedDB, the Cache API), their limits and risks, and how service workers make a site work offline.
sensitivity: public
skills:
  - ../../../skills/engineering/web/vanilla_js_app/SKILL.md
external: []
last_verified: 2026-12-11
---

# Browser Storage and Offline

> **In short:** Pick the store by what the data is: a session cookie for a login, `localStorage` for a small preference, IndexedDB for real data, the Cache API for responses. All of it is per origin, can be cleared by the user or the browser, and is readable by any script on the page. Treat it as a cache that may be empty at any moment, not as a database you own.

## The options

| Store | Holds | API | Notes |
|---|---|---|---|
| Cookies | Small strings, sent with requests | Header or `document.cookie` | The only one the server sees automatically |
| `localStorage` | Strings, kept until cleared | Synchronous | Per origin, shared by all tabs |
| `sessionStorage` | Strings, cleared when the tab closes | Synchronous | Per tab and origin |
| IndexedDB | Structured objects, with indexes and transactions | Asynchronous | For larger or queryable data |
| Cache API | Request and response pairs | Asynchronous | Used with service workers |

**Web Storage.** `localStorage` and `sessionStorage` are synchronous, so reading or writing blocks the main thread while it happens.[^webstorage] Keys and values are UTF-16 strings, so objects need `JSON.stringify`.[^localstorage] `localStorage` is partitioned by origin only; `sessionStorage` is partitioned by tab and origin.[^webstorage] An `http` page and an `https` page of the same site see different `localStorage`.[^localstorage] Browsers allow up to 5 MiB per origin and throw `QuotaExceededError` beyond that, so writes belong in `try`/`catch`.[^quota]

**IndexedDB** is a transactional database in the browser that stores any object the structured clone algorithm supports, indexed by key.[^idb] It is asynchronous, which suits larger data; its API is verbose, which is why many projects wrap it.

**Cookies.** A cookie is set with `Set-Cookie` and sent back on matching requests. The attributes matter more than the value: `HttpOnly` forbids JavaScript from reading the cookie through `document.cookie` (it is still sent on requests that script makes), `Secure` restricts it to HTTPS, and `SameSite` limits when it goes along with cross-site requests.[^setcookie] Session handling is covered in [sessions, tokens and OAuth](../backend/sessions_tokens_and_oauth.md).

## Don't keep secrets or sessions in script-readable storage

Anything in `localStorage`, `sessionStorage` or a non-`HttpOnly` cookie can be read by any script that runs on your page, including a script injected by a cross-site scripting bug or a compromised dependency. The platform provides one storage form that script cannot read, the `HttpOnly` cookie.[^setcookie] That is why session identifiers belong there, not in `localStorage`. The same holds for anything shipped to the client: see [what client-side secrets can and can't protect](limits_of_client_side_secrets.md).

## Storage is not guaranteed

By default data is *best-effort*: it persists while the origin is under quota, the device has room, and the user doesn't delete it.[^quotas] Under storage pressure browsers delete the data of the least recently used origin first.[^quotas] A site can ask for persistent storage with `navigator.storage.persist()`, which resolves to `true` only if granted. Browsers decide differently: Firefox asks the user, while Safari and Chromium-based browsers decide from the user's history with the site.[^quotas][^persist]

So design for emptiness. Version what you store, tolerate old or corrupt records, and have a sensible default:

<!-- check: run -->
```js
// A versioned, defensive wrapper around anything with the Storage interface.
const VERSION = 2;

function save(storage, key, value) {
  try {
    storage.setItem(key, JSON.stringify({ v: VERSION, value }));
    return true;
  } catch (err) {
    // QuotaExceededError, or storage disabled
    console.log("save failed:", err.name);
    return false;
  }
}

function load(storage, key, fallback) {
  const text = storage.getItem(key);
  if (text === null) return fallback;
  try {
    const record = JSON.parse(text);
    if (record?.v !== VERSION) return fallback; // written by another version of the app
    return record.value;
  } catch {
    return fallback; // corrupted or hand-edited
  }
}

// A stand-in for localStorage so this runs outside a browser.
const fake = new Map();
const storage = {
  getItem: (k) => (fake.has(k) ? fake.get(k) : null),
  setItem: (k, v) => {
    if (v.length > 60) throw new DOMException("quota", "QuotaExceededError");
    fake.set(k, String(v));
  },
};

save(storage, "prefs", { theme: "dark" });
console.log(load(storage, "prefs", {}));
storage.setItem("old", JSON.stringify({ v: 1, value: "legacy" }));
console.log(load(storage, "old", "default"));
storage.setItem("broken", "{not json");
console.log(load(storage, "broken", "default"));
console.log(save(storage, "big", { text: "x".repeat(100) }));
```

<!-- check: output -->
```text
{ theme: 'dark' }
default
default
save failed: QuotaExceededError
false
```

Data read back from storage is outside data: validate its shape as [validating data at runtime](../languages/typescript/validating_data_at_runtime.md) describes.

## Offline with service workers

A service worker is a script that acts as a proxy between the page, the browser and the network. It can intercept requests and answer them from a cache when the network is down.[^sw] It runs only in secure contexts: HTTPS, or `localhost` for development.[^sw] Its life cycle is: register, install (usually where you fill a cache), then activate. A new version waits until pages controlled by the old one close, then activates, and the activate step is the place to delete old caches. A page is controlled only after a reload following first activation.[^usingsw]

The standard strategies, chosen per kind of request:

| Strategy | Behaviour | Good for |
|---|---|---|
| Cache first | Answer from cache, else the network | Fingerprinted static assets |
| Network first | Try the network, fall back to cache | Pages and API data where freshness matters |
| Stale while revalidate | Answer from cache now, refresh in the background | Content where a slightly old copy is fine |

MDN's PWA caching guide describes these three as common strategies, not an exhaustive list, and a single app will often use all of them for different resources.[^pwacache] They are patterns, not an API: the platform gives you `fetch` events and the Cache API, and the strategy is your code. The main risk is serving stale files forever: a cached page that refers to old scripts. Version your caches, delete old ones on activate, and see [cache busting strategies](cache_busting_strategies.md). Making a site installable as a progressive web app is a separate topic with its own MDN guides.[^pwa]

`navigator.onLine` can't tell you whether the internet is reachable: browsers and operating systems use different heuristics, a LAN connection can count as online, and MDN calls the property inherently unreliable. Don't use it to disable features. Attempt the request and handle failure.[^online]

## Traps that bite

- **Unhandled `QuotaExceededError`.** Wrap writes.[^quota]
- **Reading `localStorage` in a hot loop.** It's synchronous and blocks.[^webstorage]
- **Assuming a value is there, or is the right shape.** Users clear data; old app versions write old formats.
- **Tokens in `localStorage`.** Readable by every script on the page.[^setcookie]
- **A service worker that caches the HTML forever.** Users never get the next deploy.
- **Testing offline behaviour only once.** The first visit, the repeat visit and the update are three different cases.

## References

[^webstorage]: Mozilla contributors, *Web Storage API*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Web_Storage_API (accessed 2026-12-11).
[^localstorage]: Mozilla contributors, *Window: localStorage property*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Window/localStorage (accessed 2026-12-11).
[^quota]: Mozilla contributors, *Storage quotas and eviction criteria*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria (accessed 2026-12-11).
[^idb]: Mozilla contributors, *IndexedDB API*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/IndexedDB_API (accessed 2026-12-11).
[^setcookie]: Mozilla contributors, *Set-Cookie header*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie (accessed 2026-12-11).
[^quotas]: Mozilla contributors, *Storage quotas and eviction criteria*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria (accessed 2026-12-11).
[^persist]: Mozilla contributors, *StorageManager: persist() method*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/StorageManager/persist (accessed 2026-12-11).
[^sw]: Mozilla contributors, *Service Worker API*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Service_Worker_API (accessed 2026-12-11).
[^usingsw]: Mozilla contributors, *Using Service Workers*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Service_Worker_API/Using_Service_Workers (accessed 2026-12-11).
[^pwacache]: Mozilla contributors, *Caching*, Progressive web apps, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Caching (accessed 2026-12-11).
[^pwa]: Mozilla contributors, *Progressive web apps*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps (accessed 2026-12-11).
[^online]: Mozilla contributors, *Navigator: onLine property*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Navigator/onLine (accessed 2026-12-11).
