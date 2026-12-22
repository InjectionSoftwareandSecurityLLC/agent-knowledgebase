/* Dynamic harness accent themes.
 * Resolves the effective theme from appearance settings + session theme, applies
 * CSS variables to :root, and caches the last effective colors to avoid a flash. */
(() => {
  "use strict";

  const CACHE_KEY = "kb.harness.theme.v1";
  const DEFAULT_ACCENT = "#00e5ff";
  const TEXT_BG = "#131c30";
  const CHROME_BG = "#060911";
  let catalog = [];
  let defaultId = "core";
  let appearance = { dynamic_themes: true, custom_color: "" };
  let sessionTheme = "core";
  let effective = "core";
  let effectiveTokens = null;
  const listeners = [];

  const hexToRgb = (hex) => {
    let h = String(hex || "").trim().toLowerCase();
    if (/^#[0-9a-f]{3}$/.test(h)) h = "#" + [...h.slice(1)].map((c) => c + c).join("");
    if (!/^#[0-9a-f]{6}$/.test(h)) return [0, 229, 255];
    return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  };
  const rgbToHex = (rgb) => "#" + rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("");
  const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
  const lum = (rgb) => {
    const c = rgb.map((v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  };
  const contrast = (a, b) => {
    const la = lum(a);
    const lb = lum(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  };
  const readable = (rgb, min) => {
    const bg = hexToRgb(TEXT_BG);
    let out = rgb;
    for (let t = 0; t <= 1.0001; t += 0.04) {
      out = mix(rgb, [255, 255, 255], t);
      if (contrast(out, bg) >= min) return rgbToHex(out);
    }
    return "#ffffff";
  };
  const safeAccent = (value) => (/^#[0-9a-f]{6}$/i.test(String(value || "")) ? String(value).toLowerCase() : DEFAULT_ACCENT);

  function findEntry(id) {
    return catalog.find((e) => e.id === id) || null;
  }

  function customEntry(hex) {
    const accent = safeAccent(hex);
    return {
      id: "custom",
      label: "Custom accent",
      accent,
      accent_text: readable(hexToRgb(accent), 4.5),
      link: readable(hexToRgb(accent), 5.2),
    };
  }

  function tokensFor(entry) {
    const accent = safeAccent(entry && entry.accent);
    const rgb = hexToRgb(accent);
    const accentText = /^#[0-9a-f]{6}$/i.test(entry && entry.accent_text ? entry.accent_text : "")
      ? entry.accent_text.toLowerCase() : readable(rgb, 4.5);
    const link = /^#[0-9a-f]{6}$/i.test(entry && entry.link ? entry.link : "")
      ? entry.link.toLowerCase() : readable(rgb, 5.2);
    return {
      accent,
      accent_rgb: `${rgb[0]}, ${rgb[1]}, ${rgb[2]}`,
      accent_text: accentText,
      accent_dim: `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, 0.12)`,
      link,
      link_hover: readable(mix(rgb, [255, 255, 255], 0.35), 6.5),
      border_strong: `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, 0.36)`,
      glow: `0 0 6px rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, 0.42), 0 0 18px rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, 0.16)`,
      // Text drawn ON an accent fill (send, Talk, Go live): dark or white, whichever reads better.
      on_accent: contrast(rgb, [4, 19, 26]) >= contrast(rgb, [255, 255, 255]) ? "#04131a" : "#ffffff",
    };
  }

  function applyTokens(tokens, id) {
    const root = document.documentElement;
    root.style.setProperty("--accent", tokens.accent);
    root.style.setProperty("--accent-rgb", tokens.accent_rgb);
    root.style.setProperty("--accent-text", tokens.accent_text);
    root.style.setProperty("--accent-dim", tokens.accent_dim);
    root.style.setProperty("--link", tokens.link);
    root.style.setProperty("--link-hover", tokens.link_hover);
    root.style.setProperty("--border-strong", tokens.border_strong);
    root.style.setProperty("--glow", tokens.glow);
    root.style.setProperty("--on-accent", tokens.on_accent || "#04131a");
    root.dataset.agentTheme = id;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      const chrome = rgbToHex(mix(hexToRgb(CHROME_BG), hexToRgb(tokens.accent), 0.1));
      meta.setAttribute("content", chrome);
    }
  }

  function cache(tokens, id) {
    try {
      localStorage.setItem(CACHE_KEY, JSON.stringify({ id, accent: tokens.accent, accent_text: tokens.accent_text, link: tokens.link }));
    } catch { /* storage disabled */ }
  }

  function restoreCache() {
    try {
      const raw = JSON.parse(localStorage.getItem(CACHE_KEY) || "null");
      if (!raw || !/^#[0-9a-f]{6}$/i.test(raw.accent || "")) return;
      if (raw.accent_text && !/^#[0-9a-f]{6}$/i.test(raw.accent_text)) raw.accent_text = "";
      if (raw.link && !/^#[0-9a-f]{6}$/i.test(raw.link)) raw.link = "";
      const tokens = tokensFor(raw);
      applyTokens(tokens, /^[a-z0-9_]+$/.test(raw.id || "") ? raw.id : "core");
    } catch { /* ignore corrupt cache */ }
  }

  function refresh() {
    const custom = appearance && /^#[0-9a-f]{6}$/i.test(appearance.custom_color || "") ? appearance.custom_color : "";
    let entry;
    if (custom) {
      entry = customEntry(custom);
      effective = "custom";
    } else if (appearance && appearance.dynamic_themes === false) {
      entry = findEntry(defaultId) || { id: "core", label: "Core", accent: DEFAULT_ACCENT };
      effective = defaultId;
    } else {
      const wanted = findEntry(sessionTheme);
      entry = wanted || findEntry(defaultId) || { id: "core", label: "Core", accent: DEFAULT_ACCENT };
      effective = entry.id;
    }
    effectiveTokens = tokensFor(entry);
    applyTokens(effectiveTokens, effective);
    cache(effectiveTokens, effective);
    const info = current();
    listeners.forEach((fn) => { try { fn(info); } catch (err) { console.error(err); } });
    return info;
  }

  function current() {
    const custom = appearance && /^#[0-9a-f]{6}$/i.test(appearance.custom_color || "") ? appearance.custom_color : "";
    const entry = effective === "custom"
      ? customEntry(custom || DEFAULT_ACCENT)
      : (findEntry(effective) || { id: effective, label: effective, accent: DEFAULT_ACCENT });
    return {
      effective,
      session: sessionTheme,
      custom: Boolean(custom),
      dynamic: !(appearance && appearance.dynamic_themes === false),
      label: entry.label,
      accent: (effectiveTokens && effectiveTokens.accent) || safeAccent(entry.accent),
    };
  }

  const api = {
    init(data) {
      catalog = Array.isArray(data && data.themes) ? data.themes.filter((e) => e && /^[a-z0-9_]+$/.test(e.id || "")) : [];
      defaultId = "core";
      if (findEntry(defaultId) == null) {
        catalog.unshift({ id: "core", label: "Core", accent: DEFAULT_ACCENT });
      }
      if (data && data.appearance) {
        const custom = String(data.appearance.custom_color || "").toLowerCase();
        appearance = {
          dynamic_themes: data.appearance.dynamic_themes !== false,
          custom_color: /^#[0-9a-f]{6}$/.test(custom) ? custom : "",
        };
      }
      return refresh();
    },
    catalog() { return catalog.slice(); },
    entry(id) {
      return findEntry(id) || null;
    },
    defaultAccent() {
      const core = findEntry(defaultId);
      return safeAccent(core ? core.accent : DEFAULT_ACCENT);
    },
    setSessionTheme(id) {
      const entry = findEntry(id);
      sessionTheme = entry ? entry.id : defaultId;
      return refresh();
    },
    setAppearance(next) {
      if (next) {
        appearance = {
          dynamic_themes: next.dynamic_themes !== false,
          custom_color: /^#[0-9a-f]{6}$/i.test(next.custom_color || "") ? String(next.custom_color).toLowerCase() : "",
        };
      }
      return refresh();
    },
    current,
    customHex(hex) {
      const accent = safeAccent(hex);
      return { id: "custom", label: "Custom accent", accent, accent_text: readable(hexToRgb(accent), 4.5), link: readable(hexToRgb(accent), 5.2) };
    },
    onChange(fn) {
      if (typeof fn === "function") listeners.push(fn);
    },
  };

  window.KBTheme = api;
  restoreCache();
})();
