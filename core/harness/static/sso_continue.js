/* KB// Signing in to another app with the harness.
 * `/oidc/authorize` sends someone who isn't signed in here with ?continue=…; once they are, go back to it. */
(function () {
  "use strict";
  const next = new URLSearchParams(location.search).get("continue") || "";
  // Only ever that one page of ours: never another site, never another path.
  if (!next.startsWith("/oidc/authorize?")) return;

  const form = document.getElementById("login-form");
  if (form) {
    const note = document.createElement("p");
    note.className = "muted small";
    note.textContent = "Sign in to continue to the app you came from.";
    form.prepend(note);
  }
  let gone = false;
  const go = () => {
    if (gone) return;
    gone = true;
    location.replace(next);
  };
  document.addEventListener("kb:signed-in", go);
  fetch("/api/auth/status", { cache: "no-store" })
    .then((r) => r.json())
    .then((s) => s.authenticated && go())
    .catch(() => {});
})();
