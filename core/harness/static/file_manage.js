/* KB// Native File Management (Rename, Move, Delete, New Folder)
 * Enhances #tab-kb on both desktop and mobile without modifying app.js:
 * - Adds per-row "⋯" action trigger (plus right-click & mobile long-press) on #kb-tree entries
 * - Adds "+ Folder" button next to "+ File" in .files-ws-bar
 * - Adds "⋯" manage button in the file reader action bar
 * - Opens a native bottom sheet (mobile) / modal dialog (desktop) for Rename, Move, Copy Path, Delete */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function csrfToken() {
    if (window.KBApp && typeof window.KBApp.csrf === "function") {
      const t = window.KBApp.csrf();
      if (t) return t;
    }
    const m = document.cookie.match(/(?:^|;\s*)kb_csrf=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  async function api(path, opts) {
    const o = opts || {};
    const headers = Object.assign({ "Content-Type": "application/json" }, o.headers || {});
    if (o.method && o.method !== "GET") {
      const tok = csrfToken();
      if (tok) headers["X-CSRF-Token"] = tok;
    }
    const res = await fetch(path, Object.assign({}, o, { headers, credentials: "same-origin" }));
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || data.error || `HTTP ${res.status}`);
    return data;
  }

  function toast(msg, kind) {
    const stack = $("toast-stack");
    if (!stack) return;
    const el = document.createElement("div");
    el.className = "toast" + (kind ? " " + kind : "");
    el.textContent = msg;
    stack.appendChild(el);
    setTimeout(() => el.remove(), 3200);
  }

  function currentWorkspaceId() {
    const sel = $("files-ws-select");
    return (sel && sel.value) || "kb";
  }

  function currentDir() {
    const crumbs = document.querySelectorAll("#files-breadcrumbs .crumb-btn");
    if (!crumbs.length) return "";
    return crumbs[crumbs.length - 1].dataset.dir || "";
  }

  function refreshCurrentDir() {
    const crumbs = document.querySelectorAll("#files-breadcrumbs .crumb-btn");
    if (crumbs.length) {
      crumbs[crumbs.length - 1].click();
      return;
    }
    const sel = $("files-ws-select");
    if (sel) sel.dispatchEvent(new Event("change"));
  }

  function currentOpenFilePath() {
    const pills = document.querySelectorAll("#kb-page-meta .pill.mono");
    if (pills.length) return (pills[0].textContent || "").trim();
    return "";
  }

  function parentOf(relPath) {
    const idx = relPath.lastIndexOf("/");
    return idx === -1 ? "" : relPath.slice(0, idx);
  }

  function baseOf(relPath) {
    const idx = relPath.lastIndexOf("/");
    return idx === -1 ? relPath : relPath.slice(idx + 1);
  }

  function init() {
    const tree = $("kb-tree");
    const wsBar = document.querySelector("#tab-kb .files-ws-bar");
    if (!tree || !wsBar) return;

    // 1. Create reusable native action sheet / modal
    let backdrop = $("fm-sheet-backdrop");
    let sheet = $("fm-sheet");
    if (!backdrop) {
      backdrop = document.createElement("div");
      backdrop.id = "fm-sheet-backdrop";
      backdrop.className = "fm-backdrop hidden";
      sheet = document.createElement("section");
      sheet.id = "fm-sheet";
      sheet.className = "fm-sheet hidden";
      sheet.setAttribute("role", "dialog");
      sheet.setAttribute("aria-modal", "true");
      sheet.setAttribute("aria-label", "File actions");
      document.body.appendChild(backdrop);
      document.body.appendChild(sheet);
    }

    function closeSheet() {
      sheet.classList.remove("open");
      sheet.classList.add("hidden");
      backdrop.classList.add("hidden");
    }

    function openSheetHtml(html) {
      sheet.innerHTML = `<div class="fm-grip mobile-only" aria-hidden="true"></div>${html}`;
      backdrop.classList.remove("hidden");
      sheet.classList.remove("hidden");
      requestAnimationFrame(() => sheet.classList.add("open"));
      const closeBtn = sheet.querySelector(".fm-close-btn");
      if (closeBtn) closeBtn.addEventListener("click", closeSheet);
    }

    backdrop.addEventListener("click", closeSheet);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !sheet.classList.contains("hidden")) closeSheet();
    });

    // Swipe down on mobile sheet to dismiss
    let sy0 = null;
    sheet.addEventListener("touchstart", (e) => {
      if (e.target.closest("input, textarea, button")) return;
      sy0 = e.touches[0].clientY;
    }, { passive: true });
    sheet.addEventListener("touchmove", (e) => {
      if (sy0 == null) return;
      const dy = e.touches[0].clientY - sy0;
      if (dy > 0) sheet.style.transform = `translateY(${dy}px)`;
    }, { passive: true });
    sheet.addEventListener("touchend", (e) => {
      const dy = sy0 == null ? 0 : e.changedTouches[0].clientY - sy0;
      sheet.style.transform = "";
      sy0 = null;
      if (dy > 70) closeSheet();
    });

    // 2. Add "+ Folder" button next to "+ File"
    if (!$("files-new-folder-btn")) {
      const folderBtn = document.createElement("button");
      folderBtn.id = "files-new-folder-btn";
      folderBtn.type = "button";
      folderBtn.className = "btn ghost sm fm-folder-btn";
      folderBtn.title = "New folder";
      folderBtn.setAttribute("aria-label", "New folder");
      folderBtn.innerHTML =
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/><line x1="12" y1="11" x2="12" y2="17"/><line x1="9" y1="14" x2="15" y2="14"/></svg>';
      folderBtn.addEventListener("click", openNewFolderSheet);
      const newFileBtn = $("files-new-btn");
      if (newFileBtn && newFileBtn.parentElement === wsBar) {
        wsBar.insertBefore(folderBtn, newFileBtn);
      } else {
        wsBar.appendChild(folderBtn);
      }
    }

    // 3. Add "⋯" Manage button in the file reader action bar
    const pageActions = document.querySelector("#kb-page-head .page-head-actions");
    if (pageActions && !$("file-manage-btn")) {
      const mBtn = document.createElement("button");
      mBtn.id = "file-manage-btn";
      mBtn.type = "button";
      mBtn.className = "btn ghost sm";
      mBtn.title = "Rename, move, or delete this file";
      mBtn.textContent = "⋯";
      mBtn.addEventListener("click", () => {
        const p = currentOpenFilePath();
        if (!p) return;
        openManageSheet({ path: p, name: baseOf(p), isDir: false, fromReader: true });
      });
      const closeBtn = $("file-close-btn");
      if (closeBtn && closeBtn.parentElement === pageActions) {
        pageActions.insertBefore(mBtn, closeBtn);
      } else {
        pageActions.appendChild(mBtn);
      }
    }

    // ---- Sheet flows ----

    function openNewFolderSheet() {
      const wsId = currentWorkspaceId();
      const dir = currentDir();
      openSheetHtml(`
        <div class="fm-head">
          <div>
            <div class="fm-title">New Folder</div>
            <div class="fm-sub">In ${esc(dir ? "/" + dir : "/")} (${esc(wsId)})</div>
          </div>
          <button type="button" class="icon-btn fm-close-btn" aria-label="Close">✕</button>
        </div>
        <form id="fm-mkdir-form" class="fm-form">
          <input id="fm-mkdir-input" class="fm-input" type="text" placeholder="folder-name" autocomplete="off" autocapitalize="off" spellcheck="false" required />
          <div id="fm-err" class="fm-err hidden"></div>
          <div class="fm-form-acts">
            <button type="button" class="btn ghost sm fm-cancel-btn">Cancel</button>
            <button type="submit" class="btn primary sm">Create Folder</button>
          </div>
        </form>
      `);
      const inp = $("fm-mkdir-input");
      const err = $("fm-err");
      sheet.querySelector(".fm-cancel-btn").addEventListener("click", closeSheet);
      if (inp) inp.focus();
      $("fm-mkdir-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const name = (inp.value || "").trim().replace(/^\/+|\/+$/g, "");
        if (!name) return;
        const full = dir ? `${dir}/${name}` : name;
        try {
          await api("/api/files/create", {
            method: "POST",
            body: JSON.stringify({ workspace_id: wsId, path: full, is_dir: true }),
          });
          closeSheet();
          toast(`Created folder ${name}`, "ok");
          refreshCurrentDir();
        } catch (ex) {
          err.textContent = ex.message;
          err.classList.remove("hidden");
        }
      });
    }

    function openManageSheet(item) {
      const wsId = currentWorkspaceId();
      openSheetHtml(`
        <div class="fm-head">
          <div class="fm-head-text">
            <div class="fm-title">${esc(item.name)}</div>
            <div class="fm-sub">${item.isDir ? "Folder" : "File"} · ${esc(item.path)}</div>
          </div>
          <button type="button" class="icon-btn fm-close-btn" aria-label="Close">✕</button>
        </div>
        <div class="fm-actions">
          <button type="button" class="fm-act" data-fm="rename">
            <span class="fm-act-ico">✎</span>
            <span class="fm-act-text"><strong>Rename</strong><small>Change ${item.isDir ? "folder" : "file"} name</small></span>
          </button>
          <button type="button" class="fm-act" data-fm="move">
            <span class="fm-act-ico">⇢</span>
            <span class="fm-act-text"><strong>Move to…</strong><small>Relocate to another folder</small></span>
          </button>
          <button type="button" class="fm-act" data-fm="copy">
            <span class="fm-act-ico">⧉</span>
            <span class="fm-act-text"><strong>Copy path</strong><small>${esc(item.path)}</small></span>
          </button>
          <button type="button" class="fm-act fm-act-danger" data-fm="delete">
            <span class="fm-act-ico">✕</span>
            <span class="fm-act-text"><strong>Delete</strong><small>Permanently remove ${item.isDir ? "folder" : "file"}</small></span>
          </button>
        </div>
      `);

      sheet.querySelector('[data-fm="rename"]').addEventListener("click", () => openRenameForm(item, wsId));
      sheet.querySelector('[data-fm="move"]').addEventListener("click", () => openMoveForm(item, wsId));
      sheet.querySelector('[data-fm="copy"]').addEventListener("click", async () => {
        try {
          if (navigator.clipboard) await navigator.clipboard.writeText(item.path);
          toast(`Copied ${item.path}`, "ok");
        } catch {
          toast(item.path);
        }
        closeSheet();
      });
      sheet.querySelector('[data-fm="delete"]').addEventListener("click", () => openDeleteConfirm(item, wsId));
    }

    function openRenameForm(item, wsId) {
      const parent = parentOf(item.path);
      openSheetHtml(`
        <div class="fm-head">
          <div class="fm-head-text">
            <div class="fm-title">Rename ${item.isDir ? "Folder" : "File"}</div>
            <div class="fm-sub">${esc(parent ? "/" + parent + "/" : "/")}</div>
          </div>
          <button type="button" class="icon-btn fm-close-btn" aria-label="Close">✕</button>
        </div>
        <form id="fm-rename-form" class="fm-form">
          <input id="fm-rename-input" class="fm-input" type="text" value="${esc(item.name)}" autocomplete="off" autocapitalize="off" spellcheck="false" required />
          <div id="fm-err" class="fm-err hidden"></div>
          <div class="fm-form-acts">
            <button type="button" class="btn ghost sm fm-back-btn">Back</button>
            <button type="submit" class="btn primary sm">Rename</button>
          </div>
        </form>
      `);
      const inp = $("fm-rename-input");
      const err = $("fm-err");
      sheet.querySelector(".fm-back-btn").addEventListener("click", () => openManageSheet(item));
      if (inp) {
        inp.focus();
        const dot = item.isDir ? -1 : item.name.lastIndexOf(".");
        inp.setSelectionRange(0, dot > 0 ? dot : item.name.length);
      }
      $("fm-rename-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const newName = (inp.value || "").trim().replace(/^\/+|\/+$/g, "");
        if (!newName || newName.includes("/")) {
          err.textContent = "Use Move to change folders; enter a name without /.";
          err.classList.remove("hidden");
          return;
        }
        const newPath = parent ? `${parent}/${newName}` : newName;
        try {
          await api("/api/files/rename", {
            method: "POST",
            body: JSON.stringify({ workspace_id: wsId, path: item.path, new_path: newPath }),
          });
          closeSheet();
          toast(`Renamed to ${newName}`, "ok");
          if (item.fromReader || currentOpenFilePath() === item.path) {
            const title = $("kb-page-title");
            if (title) title.textContent = newName;
            const monoPill = document.querySelector("#kb-page-meta .pill.mono");
            if (monoPill) monoPill.textContent = newPath;
          }
          refreshCurrentDir();
        } catch (ex) {
          err.textContent = ex.message;
          err.classList.remove("hidden");
        }
      });
    }

    async function openMoveForm(item, wsId) {
      const parent = parentOf(item.path);
      openSheetHtml(`
        <div class="fm-head">
          <div class="fm-head-text">
            <div class="fm-title">Move ${esc(item.name)}</div>
            <div class="fm-sub">Choose destination folder or enter a new path</div>
          </div>
          <button type="button" class="icon-btn fm-close-btn" aria-label="Close">✕</button>
        </div>
        <form id="fm-move-form" class="fm-form">
          <input id="fm-move-input" class="fm-input" type="text" value="${esc(item.path)}" autocomplete="off" autocapitalize="off" spellcheck="false" required />
          <div id="fm-dir-chips" class="fm-dir-chips"><span class="muted small">Loading folders…</span></div>
          <div id="fm-err" class="fm-err hidden"></div>
          <div class="fm-form-acts">
            <button type="button" class="btn ghost sm fm-back-btn">Back</button>
            <button type="submit" class="btn primary sm">Move</button>
          </div>
        </form>
      `);
      const inp = $("fm-move-input");
      const err = $("fm-err");
      const chips = $("fm-dir-chips");
      sheet.querySelector(".fm-back-btn").addEventListener("click", () => openManageSheet(item));
      if (inp) inp.focus();

      // Populate quick-pick folder chips from current folder + root
      try {
        const dirs = new Set([""]);
        if (parent) dirs.add(parentOf(parent));
        const [curRes, rootRes] = await Promise.all([
          api(`/api/files/list?workspace_id=${encodeURIComponent(wsId)}&path=${encodeURIComponent(parent)}`),
          parent ? api(`/api/files/list?workspace_id=${encodeURIComponent(wsId)}&path=`) : Promise.resolve({ entries: [] }),
        ]);
        for (const e of [...(curRes.entries || []), ...(rootRes.entries || [])]) {
          if (e.is_dir && e.path !== item.path && !e.path.startsWith(item.path + "/")) {
            dirs.add(e.path);
          }
        }
        chips.innerHTML = [...dirs]
          .slice(0, 14)
          .map(
            (d) =>
              `<button type="button" class="fm-chip" data-dir="${esc(d)}">${d ? esc(d + "/") : "/ (root)"}</button>`
          )
          .join("");
        chips.querySelectorAll(".fm-chip").forEach((c) => {
          c.addEventListener("click", () => {
            const d = c.dataset.dir || "";
            inp.value = d ? `${d}/${item.name}` : item.name;
            inp.focus();
          });
        });
      } catch {
        chips.innerHTML = "";
      }

      $("fm-move-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const newPath = (inp.value || "").trim().replace(/^\/+|\/+$/g, "");
        if (!newPath) return;
        try {
          await api("/api/files/rename", {
            method: "POST",
            body: JSON.stringify({ workspace_id: wsId, path: item.path, new_path: newPath }),
          });
          closeSheet();
          toast(`Moved to ${newPath}`, "ok");
          if (item.fromReader || currentOpenFilePath() === item.path) {
            const monoPill = document.querySelector("#kb-page-meta .pill.mono");
            if (monoPill) monoPill.textContent = newPath;
          }
          refreshCurrentDir();
        } catch (ex) {
          err.textContent = ex.message;
          err.classList.remove("hidden");
        }
      });
    }

    function openDeleteConfirm(item, wsId) {
      openSheetHtml(`
        <div class="fm-head">
          <div class="fm-head-text">
            <div class="fm-title">Delete ${item.isDir ? "Folder" : "File"}?</div>
            <div class="fm-sub">${esc(item.path)}</div>
          </div>
          <button type="button" class="icon-btn fm-close-btn" aria-label="Close">✕</button>
        </div>
        <div class="fm-form">
          <p class="fm-warn">This permanently removes <strong>${esc(item.name)}</strong>${item.isDir ? " and all files inside it" : ""} from disk.</p>
          <div id="fm-err" class="fm-err hidden"></div>
          <div class="fm-form-acts">
            <button type="button" class="btn ghost sm fm-back-btn">Cancel</button>
            <button type="button" id="fm-delete-confirm-btn" class="btn danger sm">Delete</button>
          </div>
        </div>
      `);
      const err = $("fm-err");
      sheet.querySelector(".fm-back-btn").addEventListener("click", () => openManageSheet(item));
      $("fm-delete-confirm-btn").addEventListener("click", async () => {
        try {
          await api("/api/files/delete", {
            method: "POST",
            body: JSON.stringify({ workspace_id: wsId, path: item.path, recursive: !!item.isDir }),
          });
          closeSheet();
          toast(`Deleted ${item.name}`, "ok");
          if (item.fromReader || currentOpenFilePath() === item.path) {
            const back = $("kb-back-btn") || $("file-close-btn");
            if (back) back.click();
          }
          refreshCurrentDir();
        } catch (ex) {
          err.textContent = ex.message;
          err.classList.remove("hidden");
        }
      });
    }

    // 4. Decorate every file/folder row rendered into #kb-tree
    function decorateRows() {
      const links = [...tree.querySelectorAll(":scope > button.tree-link[title]")];
      for (const btn of links) {
        const relPath = btn.getAttribute("title") || "";
        if (!relPath) continue;
        const nameEl = btn.querySelector(".file-name");
        const name = (nameEl ? nameEl.textContent : baseOf(relPath)).trim();
        const isDir = btn.classList.contains("is-dir");
        const item = { path: relPath, name, isDir, fromReader: false };

        const row = document.createElement("div");
        row.className = "fm-row";
        row.dataset.fmPath = relPath;

        const more = document.createElement("button");
        more.type = "button";
        more.className = "fm-more-btn";
        more.setAttribute("aria-label", `Manage ${name}`);
        more.title = `Rename, move, or delete ${name}`;
        more.textContent = "⋯";
        more.addEventListener("click", (e) => {
          e.stopPropagation();
          openManageSheet(item);
        });

        // Desktop right-click context menu
        btn.addEventListener("contextmenu", (e) => {
          e.preventDefault();
          openManageSheet(item);
        });

        // Mobile long-press
        let lpTimer = 0;
        btn.addEventListener("touchstart", () => {
          lpTimer = setTimeout(() => {
            lpTimer = 0;
            openManageSheet(item);
          }, 520);
        }, { passive: true });
        ["touchend", "touchmove", "touchcancel"].forEach((ev) => {
          btn.addEventListener(ev, () => {
            if (lpTimer) { clearTimeout(lpTimer); lpTimer = 0; }
          }, { passive: true });
        });

        btn.parentElement.insertBefore(row, btn);
        row.appendChild(btn);
        row.appendChild(more);
      }
    }

    const mo = new MutationObserver(() => {
      if (tree.querySelector(":scope > button.tree-link[title]")) decorateRows();
    });
    mo.observe(tree, { childList: true });
    decorateRows();

    window.KBFileManage = {
      openManageSheet,
      openNewFolderSheet,
      closeSheet,
      refreshCurrentDir,
    };
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
