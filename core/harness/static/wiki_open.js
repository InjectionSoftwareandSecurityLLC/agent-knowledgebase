/* KB// A plain /wiki-site/ address, or the private one of an earlier session: get this session's private one and go to the same page there. */
fetch("/api/system/wiki/address", { cache: "no-store" })
  .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
  .then(({ address }) => location.replace(address + location.pathname.replace(/^\/wiki-site\/?(~[^/]*\/?)?/, "") + location.search + location.hash))
  .catch(() => { document.getElementById("say").textContent = "Sign in to the harness first, then open this page again."; });
