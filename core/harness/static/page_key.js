/* KB// The second half of being signed in. Loaded before every other script.
 *
 * A browser sends the session cookie to every server on this host name, whatever its port, so the cookie
 * alone opens nothing. The server also wants this key (auth.py, `session_of`). It comes back once, with the sign-in,
 * and lives in this page's own storage, which is separate for each port. It is added here, in one place, to
 * every request and live connection to our own server, and to nothing else. */
(function () {
  "use strict";
  const HEADER = "X-KB-Page-Key";
  const NAME = "kb.page_key";
  let memory = ""; // when the browser allows no storage: good until the page is closed
  const get = () => { try { return localStorage.getItem(NAME) || memory; } catch { return memory; } };
  const set = (key) => {
    memory = key;
    try {
      if (key) localStorage.setItem(NAME, key);
      else localStorage.removeItem(NAME);
    } catch {
      if (key) alert("This browser doesn't let the harness store anything, so you'll have to sign in on every page. Allow site data for this address.");
    }
  };

  const plainFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const isRequest = input instanceof Request;
    if (new URL(isRequest ? input.url : input, location.href).origin !== location.origin) return plainFetch(input, init);
    const headers = new Headers((init && init.headers) || (isRequest ? input.headers : undefined));
    const key = get();
    if (key) headers.set(HEADER, key);
    const res = await plainFetch(input, Object.assign({}, init, { headers }));
    if (res.headers.has(HEADER)) set(res.headers.get(HEADER)); // signed in; empty: signed out
    return res;
  };

  const PlainWebSocket = window.WebSocket;
  window.WebSocket = class extends PlainWebSocket {
    constructor(url, protocols) {
      const key = get();
      // A page can't add headers to a WebSocket; the protocol list is the one thing it can send.
      const ours = key && new URL(url, location.href).host === location.host;
      if (ours) super(url, ["kb", `kb-key.${key}`]);
      else if (protocols === undefined) super(url);
      else super(url, protocols);
    }
  };
})();
