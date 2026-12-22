/* KB// Categorized Master-Detail Settings UI (Desktop + Mobile)
 * Transforms #tab-settings into a 5-category sidebar layout on desktop and a
 * native iOS/Android grouped list -> push-detail stack on mobile, while
 * preserving all existing IDs, listeners, and dynamically injected cards
 * (wiki_job.js, colab_job.js, combos_costs.js). */
(function () {
  "use strict";

  const CATEGORIES = [
    {
      id: "appearance",
      title: "Appearance",
      sub: "Domain colors, dark surface & custom accent",
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/><circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/><circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/><circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.93 0 1.5-.67 1.5-1.5 0-.39-.15-.74-.39-1.01-.23-.26-.38-.61-.38-.99 0-.83.67-1.5 1.5-1.5H16c3.31 0 6-2.69 6-6 0-4.96-4.49-9-10-9z"/></svg>',
    },
    {
      id: "models",
      title: "Models & Routing",
      sub: "Quotas, auto-select, combos & auto-resume",
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
    },
    {
      id: "agent",
      title: "Agent & Workspaces",
      sub: "Wake-word persona, adapters & folders",
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="14" rx="2"/><path d="M8 21h8M12 18v3"/></svg>',
    },
    {
      id: "services",
      title: "Services & GPU",
      sub: "KB wiki server & Colab GPU workers",
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="7" rx="2"/><rect x="2" y="14" width="20" height="7" rx="2"/><line x1="6" y1="6.5" x2="6.01" y2="6.5"/><line x1="6" y1="17.5" x2="6.01" y2="17.5"/></svg>',
    },
    {
      id: "system",
      title: "System & Security",
      sub: "Tailscale network, restart & 2FA sessions",
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
    },
  ];

  const TITLE_MAP = {
    "APPEARANCE": "Appearance",
    "MODEL QUOTAS & AUTO-ROUTING": "Model Quotas & Auto-Routing",
    "AUTO-RESUME ON QUOTA REFRESH": "Auto-Resume & Parallel Chats",
    "API KEY BILLING": "API Key Billing",
    "AGENT NAME & WAKE-WORD": "Agent Name & Wake-Word",
    "ADAPTER REGISTRY": "Adapter Registry",
    "ALLOWLISTED WORKSPACES": "Allowlisted Workspaces",
    "BACKGROUND JOBS": "Background Jobs",
    "COLAB GPU": "Colab GPU",
    "NETWORK (TAILSCALE) & SERVICE": "Network (Tailscale) & Service",
    "SECURITY & SESSIONS": "Security & Sessions",
  };

  const isPhone = () => window.matchMedia("(max-width: 820px)").matches;

  function classifyCard(el) {
    if (!el || !(el.classList.contains("card") || el.classList.contains("kb-p5-card"))) return null;
    if (el.id === "appearance-card") return "appearance";
    if (el.id === "billing-card") return "models";
    if (el.id === "settings-jobs-card" || el.classList.contains("wiki-job-card")) return "services";
    if (el.id === "settings-colab-card" || el.classList.contains("colab-job-card")) return "services";
    if (el.id === "kb-p5-combos-card" || el.classList.contains("kb-p5-card")) return "models";
    if (el.querySelector("#settings-quota-summary, #settings-auto-resume")) return "models";
    if (el.querySelector("#settings-agent-name, #settings-adapters-list, #workspaces-list")) return "agent";
    if (el.querySelector("#settings-system-cards, #totp-section")) return "system";
    return "system";
  }

  function cleanHeading(el) {
    const h = el.querySelector(":scope > .card-head h2, :scope > .kb-p5-hdr h3");
    if (!h || h.dataset.sCleaned) return;
    const raw = (h.textContent || "").trim().replace(/^\/\/\s*/, "");
    const mapped = TITLE_MAP[raw.toUpperCase()];
    if (mapped) h.textContent = mapped;
    else if (raw !== h.textContent.trim()) h.textContent = raw;
    h.dataset.sCleaned = "1";
  }

  function init() {
    const tab = document.getElementById("tab-settings");
    if (!tab || tab.classList.contains("s-enhanced")) return;
    const grid = tab.querySelector(".panel-grid");
    if (!grid) return;

    let activeCat = "appearance";
    let searchQuery = "";

    // Build master-detail shell around the existing .panel-grid (keeping all IDs intact)
    const shell = document.createElement("div");
    shell.className = "s-shell";

    const sidebar = document.createElement("aside");
    sidebar.className = "s-sidebar";
    sidebar.setAttribute("aria-label", "Settings categories");
    sidebar.innerHTML = `
      <div class="s-sidebar-head">
        <h1 class="s-sidebar-title">Settings</h1>
      </div>
      <div class="s-search-wrap">
        <svg class="s-search-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
        <input id="settings-filter-input" class="s-search" type="search" placeholder="Filter settings…" aria-label="Filter settings" autocomplete="off" />
      </div>
      <nav class="s-nav" role="tablist" aria-label="Settings sections">
        ${CATEGORIES.map(
          (c) => `
          <button type="button" class="s-nav-item" data-s-cat="${c.id}" role="tab" aria-selected="false">
            <span class="s-nav-ico" aria-hidden="true">${c.icon}</span>
            <span class="s-nav-text"><strong>${c.title}</strong><small>${c.sub}</small></span>
            <span class="s-nav-chev" aria-hidden="true">›</span>
          </button>`
        ).join("")}
      </nav>
      <div class="s-sidebar-foot">
        <button id="s-mobile-signout-btn" type="button" class="s-mobile-signout">Sign Out</button>
      </div>
    `;

    // Place the existing active-theme badge in the sidebar header (compact on both desktop & mobile)
    const themeBadge = tab.querySelector(".settings-active-theme");
    const sideHead = sidebar.querySelector(".s-sidebar-head");
    if (themeBadge && sideHead) sideHead.appendChild(themeBadge);

    const content = document.createElement("div");
    content.className = "s-content";

    const inner = document.createElement("div");
    inner.className = "s-content-inner";

    const catHead = document.createElement("div");
    catHead.className = "s-cat-head";
    catHead.innerHTML = `
      <button id="s-cat-back-btn" type="button" class="m-nav-back s-cat-back" aria-label="Back to Settings">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>
        <span>Settings</span>
      </button>
      <div>
        <h2 id="s-cat-title">Appearance</h2>
        <p id="s-cat-sub">Domain colors, dark surface &amp; custom accent</p>
      </div>
    `;

    const emptyNotice = document.createElement("div");
    emptyNotice.className = "s-empty-search hidden";
    emptyNotice.textContent = "No settings match that filter.";

    inner.appendChild(catHead);
    inner.appendChild(grid);
    inner.appendChild(emptyNotice);
    content.appendChild(inner);

    shell.appendChild(sidebar);
    shell.appendChild(content);
    tab.appendChild(shell);
    tab.classList.add("s-enhanced");

    const navBtns = [...sidebar.querySelectorAll(".s-nav-item")];
    const searchInput = sidebar.querySelector("#settings-filter-input");
    const backBtn = catHead.querySelector("#s-cat-back-btn");
    const titleEl = catHead.querySelector("#s-cat-title");
    const subEl = catHead.querySelector("#s-cat-sub");
    const signoutBtn = sidebar.querySelector("#s-mobile-signout-btn");

    if (signoutBtn) {
      signoutBtn.addEventListener("click", () => {
        const orig = document.getElementById("mobile-logout-btn") || document.getElementById("logout-btn");
        if (orig) orig.click();
      });
    }

    function allCards() {
      return [...grid.children].filter(
        (el) => el.classList.contains("card") || el.classList.contains("kb-p5-card")
      );
    }

    function classifyAll() {
      // Pull in any dynamic cards accidentally appended directly to #tab-settings
      [...tab.children].forEach((ch) => {
        if (ch !== shell && (ch.classList.contains("card") || ch.classList.contains("kb-p5-card"))) {
          grid.appendChild(ch);
        }
      });
      allCards().forEach((card) => {
        if (!card.dataset.settingsCat) {
          card.dataset.settingsCat = classifyCard(card) || "system";
        }
        cleanHeading(card);
      });
    }

    function syncDetailState() {
      if (window.KBMobileNav && typeof window.KBMobileNav.syncDetail === "function") {
        window.KBMobileNav.syncDetail();
      }
    }

    function render() {
      classifyAll();
      const q = searchQuery.trim().toLowerCase();
      const catMeta = CATEGORIES.find((c) => c.id === activeCat) || CATEGORIES[0];

      navBtns.forEach((b) => {
        const on = !q && b.dataset.sCat === activeCat;
        b.classList.toggle("active", on);
        b.setAttribute("aria-selected", on ? "true" : "false");
      });

      if (q) {
        titleEl.textContent = `Search: “${searchQuery.trim()}”`;
        subEl.textContent = "Showing matching settings across all categories";
      } else {
        titleEl.textContent = catMeta.title;
        subEl.textContent = catMeta.sub;
      }

      let shown = 0;
      allCards().forEach((card) => {
        const match = q
          ? (card.textContent || "").toLowerCase().includes(q)
          : card.dataset.settingsCat === activeCat;
        card.classList.toggle("s-cat-hidden", !match);
        if (match && !card.classList.contains("hidden")) shown += 1;
      });
      emptyNotice.classList.toggle("hidden", !q || shown > 0);
    }

    function selectCategory(id, pushMobile) {
      if (!CATEGORIES.some((c) => c.id === id)) id = "appearance";
      activeCat = id;
      searchQuery = "";
      if (searchInput) searchInput.value = "";
      render();
      if (pushMobile && isPhone()) {
        tab.classList.add("m-settings-detail");
        grid.scrollTop = 0;
        syncDetailState();
      } else {
        content.scrollTop = 0;
      }
    }

    function back() {
      tab.classList.remove("m-settings-detail");
      if (searchQuery) {
        searchQuery = "";
        if (searchInput) searchInput.value = "";
        render();
      }
      syncDetailState();
    }

    navBtns.forEach((b) => {
      b.addEventListener("click", () => selectCategory(b.dataset.sCat, true));
    });

    if (backBtn) backBtn.addEventListener("click", back);

    if (searchInput) {
      searchInput.addEventListener("input", () => {
        searchQuery = searchInput.value || "";
        render();
        if (isPhone() && searchQuery.trim()) {
          tab.classList.add("m-settings-detail");
          syncDetailState();
        }
      });
      searchInput.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
          searchQuery = "";
          searchInput.value = "";
          render();
          if (isPhone()) back();
        }
      });
    }

    // Edge-swipe right from the left edge inside pushed Settings detail to pop back
    let sx = null, sy = null;
    content.addEventListener(
      "touchstart",
      (e) => {
        if (!isPhone() || !tab.classList.contains("m-settings-detail")) return;
        const t = e.touches[0];
        if (t.clientX <= 28) {
          sx = t.clientX;
          sy = t.clientY;
        }
      },
      { passive: true }
    );
    content.addEventListener(
      "touchend",
      (e) => {
        if (sx == null) return;
        const t = e.changedTouches[0];
        const dx = t.clientX - sx;
        const dy = Math.abs(t.clientY - sy);
        sx = null;
        sy = null;
        if (dx > 64 && dy < 70) back();
      },
      { passive: true }
    );

    // Observe dynamic cards injected later by wiki_job.js, colab_job.js, combos_costs.js
    const mo = new MutationObserver(() => {
      let dirty = false;
      allCards().forEach((c) => {
        if (!c.dataset.settingsCat) dirty = true;
      });
      [...tab.children].forEach((ch) => {
        if (ch !== shell && (ch.classList.contains("card") || ch.classList.contains("kb-p5-card"))) {
          dirty = true;
        }
      });
      if (dirty) render();
    });
    mo.observe(tab, { childList: true, subtree: true });

    render();

    window.KBSettingsUI = {
      selectCategory,
      back,
      isDetailOpen: () => tab.classList.contains("m-settings-detail"),
      classifyAll: render,
    };
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
