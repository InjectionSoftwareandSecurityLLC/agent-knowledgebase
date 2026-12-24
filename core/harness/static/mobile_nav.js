/* Native 1:1 mobile navigation shell:
 * - Four main tabs + a "More" bottom sheet (swipe-to-dismiss, with Sign Out)
 * - Per-screen native navigation headers (replaces the website-style global topbar & hamburger)
 * - Chat tab is a native 2-level push stack: full-screen Chats list <-> pushed Conversation
 *   (opens on the last active chat by default if one exists; "< Chats" or edge-swipe pops back)
 * - Revertible detail-screen tab-bar hide via body.mobile-hide-tabs-detail + body.mobile-detail-open
 *   (KBMobileNav.setHideTabsInDetail(false) restores the tab bar inside detail screens in one call) */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const phone = () => window.matchMedia("(max-width: 820px)").matches;
  const standaloneMql = window.matchMedia ? window.matchMedia("(display-mode: standalone)") : null;
  const isStandalone = () => Boolean((standaloneMql && standaloneMql.matches) || window.navigator.standalone === true);

  function measureCssSafeTop() {
    const host = document.body || document.documentElement;
    if (!host) return 0;
    const probe = document.createElement("div");
    probe.style.cssText = "position:fixed;top:0;left:0;height:env(safe-area-inset-top,0px);visibility:hidden;pointer-events:none;";
    host.appendChild(probe);
    const h = probe.getBoundingClientRect().height || 0;
    probe.remove();
    return Math.round(h);
  }

  function syncStandaloneHeight() {
    const root = document.documentElement;
    if (!isStandalone()) {
      root.style.removeProperty("--pwa-h");
      root.style.removeProperty("--pwa-safe-top");
      return;
    }
    // iOS standalone (black-translucent + viewport-fit=cover) has two WebKit quirks:
    // 1) 100% / 100dvh / innerHeight can stop short of the bottom by the status-bar height (~47-59px).
    // 2) env(safe-area-inset-top) can report 0px (or views without .m-nav lack top inset), clipping the top.
    // Measure both so .app-shell spans the full physical height AND clears the status bar / Dynamic Island.
    const cssTop = measureCssSafeTop();
    if (window.navigator.standalone === true && window.screen) {
      const sw = window.screen.width || 0;
      const sh = window.screen.height || 0;
      const landscape = window.matchMedia && window.matchMedia("(orientation: landscape)").matches;
      const physH = landscape ? Math.min(sw, sh) : Math.max(sw, sh);
      const gap = Math.round(physH - window.innerHeight);
      if (gap > 0 && gap <= 110) {
        root.style.setProperty("--pwa-h", `${Math.round(physH)}px`);
        const safeTop = Math.max(cssTop, Math.min(gap, 68));
        root.style.setProperty("--pwa-safe-top", `${safeTop}px`);
        return;
      }
      root.style.setProperty("--pwa-safe-top", `${cssTop}px`);
    } else {
      root.style.setProperty("--pwa-safe-top", `${cssTop}px`);
    }
    root.style.setProperty("--pwa-h", "100dvh");
  }

  function syncStandaloneMode() {
    const on = isStandalone();
    document.documentElement.classList.toggle("pwa-standalone", on);
    if (document.body) document.body.classList.toggle("pwa-standalone", on);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta && on) meta.setAttribute("content", "#080c16");
    syncStandaloneHeight();
  }
  syncStandaloneMode();
  window.addEventListener("resize", syncStandaloneHeight);
  window.addEventListener("orientationchange", () => setTimeout(syncStandaloneHeight, 250));
  if (standaloneMql && standaloneMql.addEventListener) {
    standaloneMql.addEventListener("change", syncStandaloneMode);
  }

  // Revertible flag: hide bottom tab bar while pushed into a detail view (Chat, File, Settings sub-page).
  const HIDE_TABS_KEY = "kb.mobileHideTabsDetail";
  let hideTabsInDetail = true;
  try {
    const saved = localStorage.getItem(HIDE_TABS_KEY);
    if (saved === "0") hideTabsInDetail = false;
  } catch { /* storage disabled */ }

  function applyHideFlag() {
    document.body.classList.toggle("mobile-hide-tabs-detail", !!hideTabsInDetail);
  }

  function makeNativeHeader(title, opts) {
    const o = opts || {};
    const bar = document.createElement("div");
    bar.className = "m-nav" + (o.cls ? " " + o.cls : "");
    bar.innerHTML = `
      <div class="m-nav-left">${o.left || ""}</div>
      <div class="m-nav-title${o.large ? " m-nav-title-lg" : ""}">${title}</div>
      <div class="m-nav-right">${o.right || ""}</div>
    `;
    return bar;
  }

  function bindEdgeSwipeBack(el, canPop, onPop) {
    if (!el) return;
    let sx = null, sy = null;
    el.addEventListener("touchstart", (e) => {
      if (!phone() || !canPop()) return;
      const t = e.touches[0];
      if (t.clientX <= 28) { sx = t.clientX; sy = t.clientY; }
    }, { passive: true });
    el.addEventListener("touchend", (e) => {
      if (sx == null) return;
      const t = e.changedTouches[0];
      const dx = t.clientX - sx;
      const dy = Math.abs(t.clientY - sy);
      sx = null; sy = null;
      if (dx > 64 && dy < 70) onPop();
    }, { passive: true });
  }

  function init() {
    const btn = $("mobile-more-btn");
    const sheet = $("mobile-more-sheet");
    const backdrop = $("mobile-more-backdrop");
    if (!btn || !sheet || !backdrop) return;
    const items = [...sheet.querySelectorAll(".tab[data-tab]")];

    applyHideFlag();

    // ---- More sheet polish: clean title + standalone reload + native Sign Out row (keeps .more-item count at 4) ----
    const moreList = sheet.querySelector(".more-list");
    if (moreList && !sheet.querySelector(".more-sheet-head")) {
      const head = document.createElement("div");
      head.className = "more-sheet-head";
      head.innerHTML = `<span class="more-sheet-title">More</span><button type="button" id="more-reload-btn" class="more-reload-btn" title="Reload app" aria-label="Reload app">↻ Reload</button>`;
      moreList.parentElement.insertBefore(head, moreList);
      const reloadBtn = head.querySelector("#more-reload-btn");
      if (reloadBtn) reloadBtn.addEventListener("click", () => window.location.reload());

      const sep = document.createElement("div");
      sep.className = "more-action-sep";
      const signout = document.createElement("button");
      signout.type = "button";
      signout.id = "more-signout-btn";
      signout.className = "more-action-item";
      signout.textContent = "Sign Out";
      signout.addEventListener("click", () => {
        setOpen(false);
        const orig = $("mobile-logout-btn") || $("logout-btn");
        if (orig) orig.click();
      });
      moreList.parentElement.appendChild(sep);
      moreList.parentElement.appendChild(signout);
    }

    function setOpen(open) {
      sheet.classList.toggle("hidden", !open);
      backdrop.classList.toggle("hidden", !open);
      requestAnimationFrame(() => sheet.classList.toggle("open", open));
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      document.body.classList.toggle("more-open", open);
      if (open) {
        const first = sheet.querySelector(".tab.active") || items[0];
        if (first) first.focus({ preventScroll: true });
      }
    }
    const isOpen = () => !sheet.classList.contains("hidden");

    btn.addEventListener("click", () => setOpen(!isOpen()));
    backdrop.addEventListener("click", () => setOpen(false));
    items.forEach((it) => it.addEventListener("click", () => setOpen(false)));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && isOpen()) { setOpen(false); btn.focus(); }
    });

    // Swipe down on the More sheet to dismiss
    let y0 = null;
    sheet.addEventListener("touchstart", (e) => { y0 = e.touches[0].clientY; }, { passive: true });
    sheet.addEventListener("touchmove", (e) => {
      if (y0 == null) return;
      const dy = e.touches[0].clientY - y0;
      if (dy > 0) sheet.style.transform = `translateY(${dy}px)`;
    }, { passive: true });
    sheet.addEventListener("touchend", (e) => {
      const dy = y0 == null ? 0 : e.changedTouches[0].clientY - y0;
      sheet.style.transform = "";
      y0 = null;
      if (dy > 70) setOpen(false);
    });

    const syncMoreActive = () => btn.classList.toggle("active", items.some((it) => it.classList.contains("active")));
    new MutationObserver(syncMoreActive).observe(sheet, { subtree: true, attributes: true, attributeFilter: ["class"] });
    syncMoreActive();

    // ---- Native Chat 2-level push stack (Chats list <-> Conversation) ----
    const chatTab = $("tab-chat");
    const chatPane = chatTab ? chatTab.querySelector(".chat-pane") : null;
    const sessionList = $("session-list");
    const drawerLabel = chatTab ? chatTab.querySelector("#session-drawer .drawer-head .label") : null;
    let chatAutoOpened = false;

    function syncDrawerLabel() {
      if (!drawerLabel) return;
      if (phone()) {
        if (!drawerLabel.dataset.desktopText) drawerLabel.dataset.desktopText = drawerLabel.textContent;
        drawerLabel.textContent = "Chats";
      } else if (drawerLabel.dataset.desktopText) {
        drawerLabel.textContent = drawerLabel.dataset.desktopText;
      }
    }
    syncDrawerLabel();
    window.addEventListener("resize", syncDrawerLabel);

    let chatTitleEl = null;
    let chatSubTextEl = null;
    let chatSubDotEl = null;

    if (chatPane && !chatPane.querySelector(".m-chat-nav")) {
      const nav = document.createElement("div");
      nav.className = "m-nav m-chat-nav";
      nav.innerHTML = `
        <div class="m-nav-left">
          <button id="m-chat-back-btn" type="button" class="m-nav-back" aria-label="Back to Chats">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>
            <span>Chats</span>
          </button>
        </div>
        <button id="m-chat-title-btn" type="button" class="m-nav-center" title="Model &amp; live usage windows">
          <span class="m-nav-center-title">New Chat</span>
          <span class="m-nav-center-sub"><span class="q-dot ok"></span><span class="m-chat-model-text">Auto</span></span>
        </button>
        <div class="m-nav-right">
          <button id="m-chat-new-btn" type="button" class="m-nav-icon" aria-label="New chat" title="New chat">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>
          </button>
        </div>
      `;
      chatPane.insertBefore(nav, chatPane.firstChild);
      chatTitleEl = nav.querySelector(".m-nav-center-title");
      chatSubTextEl = nav.querySelector(".m-chat-model-text");
      chatSubDotEl = nav.querySelector(".m-nav-center-sub .q-dot");

      nav.querySelector("#m-chat-back-btn").addEventListener("click", () => setChatOpen(false));
      nav.querySelector("#m-chat-title-btn").addEventListener("click", () => {
        const q = $("topbar-quota-btn") || $("composer-model-btn");
        if (q) q.click();
      });
      nav.querySelector("#m-chat-new-btn").addEventListener("click", () => {
        const nb = $("new-chat-btn");
        if (nb) nb.click();
      });
    }

    function syncChatHeaderMeta() {
      if (chatTitleEl) {
        const activeRow = sessionList && (
          sessionList.querySelector(".sess-item.active .sess-title-text") ||
          sessionList.querySelector(".sess-item.active .sess-title")
        );
        const txt = activeRow ? (activeRow.textContent || "").trim() : "";
        chatTitleEl.textContent = txt || "New Chat";
      }
      const ml = $("composer-model-label") || $("topbar-quota-label");
      if (chatSubTextEl && ml) chatSubTextEl.innerHTML = ml.innerHTML || "Auto";  // app.js escapes it
      const qd = $("composer-q-dot") || $("topbar-quota-dot");
      if (chatSubDotEl && qd) chatSubDotEl.className = qd.className;
    }

    function setChatOpen(open) {
      if (!chatTab) return;
      chatTab.classList.toggle("m-chat-open", !!open);
      if (open) syncChatHeaderMeta();
      syncDetail();
    }

    // Open conversation when tapping a chat row or creating a new chat
    if (sessionList) {
      sessionList.addEventListener("click", (e) => {
        if (!phone()) return;
        const item = e.target.closest(".sess-item");
        if (item && !e.target.closest(".sess-del, .sess-theme-reset, .sess-rename")) {
          setChatOpen(true);
        }
      });
      new MutationObserver(() => {
        syncChatHeaderMeta();
        if (!chatAutoOpened && phone()) {
          const active = sessionList.querySelector(".sess-item.active");
          if (active) {
            chatAutoOpened = true;
            setChatOpen(true);
          }
        }
      }).observe(sessionList, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    }

    ["new-chat-btn", "mobile-new-chat-btn"].forEach((id) => {
      const el = $(id);
      if (el) el.addEventListener("click", () => { if (phone()) setChatOpen(true); });
    });

    const modelLabelEl = $("composer-model-label");
    if (modelLabelEl) {
      new MutationObserver(syncChatHeaderMeta).observe(modelLabelEl, { childList: true, characterData: true, subtree: true });
    }
    const qDotEl = $("composer-q-dot");
    if (qDotEl) {
      new MutationObserver(syncChatHeaderMeta).observe(qDotEl, { attributes: true, attributeFilter: ["class"] });
    }

    bindEdgeSwipeBack(chatPane, () => !!(chatTab && chatTab.classList.contains("m-chat-open")), () => setChatOpen(false));

    // Tapping the already-active Chat tab pops back to Chats root (standard native iOS pattern)
    const chatTabBtn = document.querySelector('.mobile-tabs .tab[data-tab="chat"]');
    if (chatTabBtn) {
      chatTabBtn.addEventListener("click", () => {
        if (phone() && chatTab && chatTab.classList.contains("active") && chatTab.classList.contains("m-chat-open")) {
          setChatOpen(false);
        }
      });
    }

    // ---- Native mobile headers for Files & non-Chat root views ----
    // Files root uses .files-ws-bar directly as its compact native header (no extra title bar).
    // Files reader promotes .kb-mobile-bar into a single native "< Files | filename" bar.
    const kbSplit = $("kb-split");
    const kbReader = document.querySelector("#tab-kb .kb-reader");
    const kbMobileBar = document.querySelector("#tab-kb .kb-mobile-bar");
    const kbBackBtn = $("kb-back-btn");
    const kbPageTitle = $("kb-page-title");
    if (kbMobileBar && !kbMobileBar.querySelector("#m-kb-title")) {
      if (kbBackBtn) {
        kbBackBtn.className = "m-nav-back";
        kbBackBtn.innerHTML =
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg><span>Files</span>';
      }
      const titleSpan = document.createElement("span");
      titleSpan.id = "m-kb-title";
      titleSpan.className = "m-kb-title";
      titleSpan.textContent = (kbPageTitle && kbPageTitle.textContent) || "File";
      kbMobileBar.appendChild(titleSpan);
      if (kbPageTitle) {
        const syncKbTitle = () => {
          const full = (kbPageTitle.textContent || "").trim();
          titleSpan.textContent = full ? full.split("/").pop() : "File";
          titleSpan.title = full;
        };
        new MutationObserver(syncKbTitle).observe(kbPageTitle, { childList: true, characterData: true, subtree: true });
        syncKbTitle();
      }
    }
    if (kbSplit) {
      new MutationObserver(() => syncDetail()).observe(kbSplit, { attributes: true, attributeFilter: ["class"] });
      bindEdgeSwipeBack(kbReader, () => kbSplit.classList.contains("reading"), () => {
        const back = $("kb-back-btn");
        if (back) back.click();
        else kbSplit.classList.remove("reading");
      });
    }

    const simpleHeaders = [
      ["tab-tasks", "Tasks", { large: true }],
      ["tab-health", "Health & Git", { large: true }],
    ];
    simpleHeaders.forEach(([id, title, opts]) => {
      const sec = $(id);
      if (sec && !sec.querySelector(":scope > .m-nav")) {
        sec.insertBefore(makeNativeHeader(title, opts), sec.firstChild);
      }
    });

    // ---- Health & Git mobile segmented switcher (Health | Git) & clean card titles ----
    const healthTab = $("tab-health");
    if (healthTab && !healthTab.querySelector(".m-health-seg")) {
      const cards = [...healthTab.querySelectorAll(".panel-grid > .card")];
      if (cards.length >= 2) {
        cards[0].dataset.hgPane = "health";
        cards[1].dataset.hgPane = "git";
        const h0 = cards[0].querySelector(".card-head h2");
        if (h0 && h0.textContent.includes("//")) h0.textContent = "KB Health Audit";
        const h1 = cards[1].querySelector(".card-head h2");
        if (h1 && h1.textContent.includes("//")) h1.textContent = "Git & Sync";

        const segWrap = document.createElement("div");
        segWrap.className = "m-health-seg";
        segWrap.setAttribute("role", "tablist");
        segWrap.setAttribute("aria-label", "Health and Git sections");
        segWrap.innerHTML = `
          <button type="button" role="tab" class="m-seg-btn active" data-hg="health" aria-selected="true">Health</button>
          <button type="button" role="tab" class="m-seg-btn" data-hg="git" aria-selected="false">Git &amp; Sync</button>
        `;
        const navEl = healthTab.querySelector(":scope > .m-nav");
        if (navEl && navEl.nextSibling) healthTab.insertBefore(segWrap, navEl.nextSibling);
        else healthTab.insertBefore(segWrap, healthTab.firstChild);

        const setPane = (pane) => {
          healthTab.dataset.hgActive = pane;
          segWrap.querySelectorAll(".m-seg-btn").forEach((b) => {
            const on = b.dataset.hg === pane;
            b.classList.toggle("active", on);
            b.setAttribute("aria-selected", String(on));
          });
        };
        segWrap.addEventListener("click", (e) => {
          const btn = e.target.closest(".m-seg-btn");
          if (btn) setPane(btn.dataset.hg);
        });
        setPane("health");
      }
    }

    // ---- Detail-screen bottom-tab-bar sync (revertible via setHideTabsInDetail) ----
    function focusedView() {
      if (window.KBDock && typeof KBDock.focused === "function") return KBDock.focused();
      const act = document.querySelector(".view.active");
      return act ? act.id.replace(/^tab-/, "") : "chat";
    }

    function isDetailActive() {
      if (!phone()) return false;
      const v = focusedView();
      if (v === "chat") return !!(chatTab && chatTab.classList.contains("m-chat-open"));
      if (v === "kb") return !!(kbSplit && kbSplit.classList.contains("reading"));
      if (v === "settings") {
        const st = $("tab-settings");
        return !!(st && st.classList.contains("m-settings-detail"));
      }
      return false;
    }

    function syncDetail() {
      document.body.classList.toggle("mobile-detail-open", isDetailActive());
    }

    // Re-sync whenever active view changes in dock or tabs
    document.addEventListener("click", () => requestAnimationFrame(syncDetail), { capture: true });
    window.addEventListener("resize", syncDetail);
    const mainArea = $("main-area");
    if (mainArea) {
      new MutationObserver(syncDetail).observe(mainArea, { subtree: true, attributes: true, attributeFilter: ["class"] });
    }

    // ---- Assistant first (Voice home when voice is set up) ----
    const VF_KEY = "kb.voiceFirst";
    let t0 = Date.now();
    let touched = false, decided = false;
    const touch = () => { touched = true; };
    ["pointerdown", "keydown", "touchstart"].forEach((ev) => document.addEventListener(ev, touch, { capture: true, passive: true }));

    function openHome(on) {
      if (touched || !phone() || Date.now() - t0 > 20000) return;
      const go = () => {
        if (touched) return;
        const v = on ? "voice" : "chat";
        if (KBDock.focused() !== v || !KBDock.isVisible(v)) KBDock.show(v);
        syncDetail();
      };
      if (window.KBDock && KBDock.ready) { go(); return; }
      const wait = setInterval(() => {
        if (window.KBDock && KBDock.ready) { clearInterval(wait); go(); }
        else if (Date.now() - t0 > 5000) clearInterval(wait);
      }, 50);
    }

    function setVoiceFirst(on) {
      document.body.classList.toggle("voice-first", !!on);
      try { localStorage.setItem(VF_KEY, on ? "1" : "0"); } catch { /* storage disabled */ }
    }

    let cached = null;
    try { cached = localStorage.getItem(VF_KEY); } catch { /* storage disabled */ }
    if (cached === "1") { document.body.classList.add("voice-first"); openHome(true); }

    window.addEventListener("kb-live-status", (e) => {
      const s = e.detail || {};
      const on = Object.values(s.engines || {}).some((e) => e && (e.ready || !(e.problems || []).length));
      setVoiceFirst(on);
      if (!decided || on !== (cached === "1")) openHome(on);
      decided = true; cached = on ? "1" : "0";
    });

    const nameTab = () => {
      const n = window.KBApp && KBApp.agentName ? KBApp.agentName() : "";
      const el = document.querySelector(".mobile-tabs .voice-first-tab span");
      if (el && n) el.textContent = n.length > 9 ? "Assistant" : n;
      const vh = document.querySelector("#tab-voice .m-voice-nav .m-nav-title");
      if (vh && n) vh.textContent = n;
      syncChatHeaderMeta();
    };
    document.addEventListener("kb:sessions", nameTab);

    syncStandaloneMode();
    syncDetail();

    window.KBMobileNav = {
      open: () => setOpen(true),
      close: () => setOpen(false),
      isOpen,
      isStandalone,
      voiceFirst: () => document.body.classList.contains("voice-first"),
      setChatOpen,
      isChatOpen: () => !!(chatTab && chatTab.classList.contains("m-chat-open")),
      syncDetail,
      setHideTabsInDetail: (on) => {
        hideTabsInDetail = !!on;
        try { localStorage.setItem(HIDE_TABS_KEY, hideTabsInDetail ? "1" : "0"); } catch { /* storage disabled */ }
        applyHideFlag();
        syncDetail();
      },
      hideTabsInDetail: () => hideTabsInDetail,
      _rearm: () => {
        decided = false; touched = false; t0 = Date.now();
        setChatOpen(false);
      },
      _home: openHome,
    };
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
