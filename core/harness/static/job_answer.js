/* KB// A durable job that waits for you: what it asks, with Approve, Send back (or Decline) and Stop job.
 * app.js calls KBJobs.render(chat id, jobs) when a chat opens, on its live state and on every `jobs` event.
 * The server only takes an answer to the question that is on screen (`key`). */
(function () {
  "use strict";
  const app = () => window.KBApp || {};
  const host = () => document.getElementById("job-answers");
  let shown = "";
  let waiting = 0;

  function el(tag, props, ...children) {
    const e = Object.assign(document.createElement(tag), props);
    e.append(...children);
    return e;
  }

  function button(text, cls, title) {
    return el("button", { type: "button", className: `btn ${cls} sm`, textContent: text, title: title || "" });
  }

  function card(sid, job) {
    const ask = job.ask;
    const approve = button("Approve", "primary");
    const decline = button(ask.needsNote ? "Send back…" : "Decline", "ghost");
    const stop = button("Stop job", "ghost", "End this job without an answer. The agent is told.");
    const note = el("textarea", { className: "job-note", rows: 3, maxLength: 4000, placeholder: ask.needsNote ? "What should change?" : "Add a note (optional)" });
    note.setAttribute("aria-label", note.placeholder);
    if (ask.needsNote) note.classList.add("hidden");
    approve.classList.toggle("hidden", ask.canApprove === false);
    const all = [approve, decline, stop];

    async function send(body) {
      all.forEach((b) => { b.disabled = true; });
      try {
        await app().api(`/api/sessions/${sid}/jobs/${job.id}/answer`, { method: "POST", body: JSON.stringify({ key: ask.key, ...body }) });
        if (app().currentSessionId() === sid) render(sid, []);
      } catch (ex) {
        all.forEach((b) => { b.disabled = false; });
        app().toast(ex.message, "err", 5000);
      }
    }
    approve.onclick = () => send({ approved: true, note: note.classList.contains("hidden") ? "" : note.value });
    decline.onclick = () => {
      if (ask.needsNote && !note.value.trim()) { // first click opens the note, the next one sends it
        note.classList.remove("hidden");
        decline.textContent = "Send back";
        note.focus();
        return;
      }
      send({ approved: false, note: note.value });
    };
    stop.onclick = () => send({ cancel: true });

    const box = el("section", { className: "job-answer" },
      el("strong", { className: "job-title", textContent: ask.title || job.kind }));
    box.setAttribute("aria-label", "Waiting for your answer");
    if (ask.detail) box.append(el("div", { className: "job-detail", textContent: ask.detail, tabIndex: 0 }));
    box.append(note, el("div", { className: "job-actions" }, ...all));
    return box;
  }

  function render(sid, jobs) {
    const box = host();
    if (!box) return;
    const asks = (jobs || []).filter((j) => j.ask);
    waiting = asks.length;
    const now = JSON.stringify([sid, asks]);
    if (now === shown) return; // keep a note that is being written
    shown = now;
    box.replaceChildren(...asks.map((j) => card(sid, j)));
    box.classList.toggle("hidden", !asks.length);
  }

  window.KBJobs = { render, waiting: () => waiting > 0 };
})();
