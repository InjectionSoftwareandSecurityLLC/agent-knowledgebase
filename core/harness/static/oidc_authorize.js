/* KB// Signing in to another app: ask for the answer with the page's key, which a plain link can't carry, and follow it. */
fetch(`/oidc/authorize${location.search}`, { method: "POST", cache: "no-store" })
  .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
  .then(({ go }) => location.replace(go + location.hash)) // the hash is the app's own: the place it was at
  .catch(() => { document.getElementById("say").textContent = "The sign-in didn't complete. Go back and try again."; });
