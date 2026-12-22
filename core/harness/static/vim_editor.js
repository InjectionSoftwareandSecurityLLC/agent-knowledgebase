/* Lightweight, self-contained Vim-like text editor for KB Harness.
 * Zero external dependencies — works offline over Tailscale on desktop & mobile.
 */
(function (global) {
  "use strict";

  /* ------------------------------------------------------------------ *
   * Syntax highlighting: a tiny hand-rolled, regex-driven tokenizer.
   * Output is an HTML string of <span class="hl-X"> tokens (all text escaped).
   * ------------------------------------------------------------------ */
  const HL_MAX_CHARS = 200000;
  const HL_MAX_LINES = 5000;

  const W = (s) => new Set(String(s || "").split(/\s+/).filter(Boolean));
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const R = (re, cls, o) => Object.assign({ re: new RegExp(re.source, re.flags.replace(/[gy]/g, "") + "y"), cls }, o || {});
  const lineBlankBefore = (ctx) => {
    const t = ctx.text;
    for (let j = ctx.i - 1; j >= 0; j--) {
      const c = t.charCodeAt(j);
      if (c === 10) return true;
      if (c !== 32 && c !== 9) return false;
    }
    return true;
  };
  const followedBy = (re, ctx, m) => { re.lastIndex = ctx.i + m[0].length; return re.test(ctx.text); };
  const COLON_AHEAD = /[ \t]*:(?!:)/y;
  const EQ_AHEAD = /[ \t]*=/y;

  function identCls(o) {
    const kw = W(o.kw), bi = W(o.bi), co = W(o.co);
    return (m, ctx) => {
      const w = m[0];
      if (o.def && ctx.word && o.def[ctx.word]) return o.def[ctx.word];
      if (kw.has(w)) return "k";
      if (co.has(w)) return "n";
      if (bi.has(w)) return "b";
      const next = ctx.text.charCodeAt(ctx.i + w.length);
      if (next === 40) return "f";
      if (o.assign && next === 61 && ctx.text.charCodeAt(ctx.i + w.length + 1) !== 61) return "v";
      if (/^[A-Z][a-z0-9]/.test(w)) return "t";
      return null;
    };
  }

  function tokenize(rules, text) {
    let out = "", plain = "", i = 0;
    const n = text.length;
    const ctx = { text, i: 0, prev: "", word: "", depth: 0, paren: 0 };
    const emit = (cls, s) => {
      if (plain) { out += esc(plain); plain = ""; }
      out += cls ? '<span class="hl-' + cls + '">' + esc(s) + "</span>" : esc(s);
    };
    while (i < n) {
      const ch = text.charCodeAt(i);
      if (ch === 32 || ch === 9 || ch === 10 || ch === 13) { plain += text[i++]; continue; }
      ctx.i = i;
      let hit = false;
      for (let k = 0; k < rules.length; k++) {
        const r = rules[k];
        if (r.when && !r.when(ctx)) continue;
        r.re.lastIndex = i;
        const m = r.re.exec(text);
        if (!m || !m[0]) continue;
        const s = m[0];
        let cls = null;
        if (r.parts) {
          for (const [c, t] of r.parts(m, ctx)) emit(c, t);
        } else {
          cls = typeof r.cls === "function" ? r.cls(m, ctx) : r.cls;
          emit(cls, s);
        }
        i += s.length;
        if (cls !== "c") {
          ctx.prev = s[s.length - 1];
          ctx.word = r.ident ? s : "";
        }
        hit = true;
        break;
      }
      if (!hit) { plain += text[i]; ctx.prev = text[i]; ctx.word = ""; i++; }
    }
    if (plain) out += esc(plain);
    return out;
  }

  const q = (c) => new RegExp(c + "(?:\\\\[\\s\\S]|[^" + c + "\\\\\\n])*" + c + "?");
  const NUM_C = /(?:0[xX][\da-fA-F_']+|0[bB][01_]+|(?:\d[\d_']*\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[uUlLfFnN]*)/;

  function jsRules(o) {
    const id = identCls(o);
    const rules = [
      R(/\/\/[^\n]*/, "c"),
      R(/\/\*[\s\S]*?(?:\*\/|$)/, "c"),
    ];
    if (o.template) rules.push(R(/`(?:\\[\s\S]|[^`\\])*(?:`|$)/, "s"));
    rules.push(R(q('"'), "s"), R(q("'"), "s"));
    if (o.regex) {
      rules.push(R(/\/(?![\/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^\/\\\n\[])+\/[a-z]*/, "s", {
        when: (ctx) => !ctx.prev || /[(,=:[!&|?{};+\-*%<>~^]/.test(ctx.prev) || ctx.word === "return" || ctx.word === "typeof",
      }));
    }
    rules.push(R(NUM_C, "n"), R(/[A-Za-z_$][\w$]*/, id, { ident: true }));
    return rules;
  }

  const LANGS = {};
  LANGS.js = {
    rules: jsRules({
      template: true, regex: true, def: { function: "f", class: "t" },
      kw: "as async await break case catch class const continue debugger default delete do else enum export extends finally for from function if implements import in instanceof interface let new of package private protected public readonly return static super switch throw try typeof var void while with yield declare namespace abstract keyof satisfies",
      co: "true false null undefined NaN Infinity this",
      bi: "console window document Math JSON Object Array String Number Boolean Promise Map Set Date RegExp Error Symbol parseInt parseFloat setTimeout setInterval clearTimeout clearInterval require module exports process fetch globalThis localStorage Intl BigInt WeakMap WeakSet Reflect Proxy any unknown never string number boolean object",
    }),
  };
  LANGS.go = {
    rules: jsRules({
      template: true, def: { func: "f", type: "t" },
      kw: "break default func interface select case defer go map struct chan else goto package switch const fallthrough if range type continue for import return var",
      co: "true false nil iota",
      bi: "append cap close complex copy delete imag len make new panic print println real recover string int int8 int16 int32 int64 uint uint8 uint16 uint32 uint64 uintptr float32 float64 bool byte rune error any fmt",
    }),
  };
  LANGS.c = {
    rules: [
      R(/\/\/[^\n]*/, "c"),
      R(/\/\*[\s\S]*?(?:\*\/|$)/, "c"),
      R(/(#[ \t]*[a-z_]+)([ \t]*<[^>\n]*>)?/, null, { when: lineBlankBefore, parts: (m) => [["m", m[1]]].concat(m[2] ? [["s", m[2]]] : []) }),
      R(q('"'), "s"), R(q("'"), "s"),
      R(NUM_C, "n"),
      R(/[A-Za-z_]\w*/, identCls({
        def: { struct: "t", class: "t", enum: "t", union: "t", namespace: "t" },
        kw: "auto break case const continue default do else enum extern for goto if inline register restrict return sizeof static struct switch typedef union volatile while class namespace template typename public private protected virtual override final new delete try catch throw using operator this constexpr noexcept explicit friend mutable nullptr_t",
        co: "NULL true false nullptr EOF",
        bi: "void char short int long float double signed unsigned bool size_t ssize_t uint8_t uint16_t uint32_t uint64_t int8_t int16_t int32_t int64_t printf scanf malloc calloc realloc free memcpy memset strlen strcmp std string vector map cout cin endl main",
      }), { ident: true }),
    ],
  };
  LANGS.py = {
    rules: [
      R(/#[^\n]*/, "c"),
      R(/[rRbBuUfF]{0,2}("""|''')[\s\S]*?(?:\1|$)/, "s"),
      R(/[rRbBuUfF]{0,2}(?:"(?:\\[\s\S]|[^"\\\n])*"?|'(?:\\[\s\S]|[^'\\\n])*'?)/, "s"),
      R(/@[A-Za-z_][\w.]*/, "m", { when: lineBlankBefore }),
      R(/(?:0[xX][\da-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|(?:\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:[eE][+-]?\d+)?[jJ]?)/, "n"),
      R(/[A-Za-z_]\w*/, identCls({
        def: { def: "f", class: "t" },
        kw: "and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield",
        co: "True False None",
        bi: "print len range int str float bool list dict set tuple open isinstance enumerate zip map filter sorted reversed sum min max abs any all type super self cls object Exception ValueError TypeError KeyError RuntimeError OSError __name__ __init__ __main__ repr id input iter next getattr setattr hasattr callable format bytes bytearray property staticmethod classmethod round pow divmod hash dir vars",
      }), { ident: true }),
    ],
  };
  LANGS.sh = {
    rules: [
      R(/#[^\n]*/, "c", { when: (ctx) => ctx.i === 0 || /[\s;&|(]/.test(ctx.text[ctx.i - 1]) }),
      R(/"(?:\\[\s\S]|[^"\\])*"?/, "s"),
      R(/'[^']*'?/, "s"),
      R(/\$(?:\{[^}\n]*\}?|[A-Za-z_]\w*|[0-9@#?$!*-])/, "v"),
      R(/--?[A-Za-z][\w-]*/, "p", { when: (ctx) => /\s/.test(ctx.text[ctx.i - 1] || " ") }),
      R(/\d+/, "n"),
      R(/[A-Za-z_]\w*/, identCls({
        assign: true, def: { function: "f" },
        kw: "if then else elif fi for while until do done case esac in function select return exit break continue local export readonly declare unset shift trap source alias",
        bi: "echo printf cd pwd ls cat grep sed awk find git curl wget rm cp mv mkdir touch chmod chown sudo test read eval exec set kill sleep tar sort uniq head tail xargs tee wc cut tr env docker npm python python3 pip make which ssh scp",
      }), { ident: true }),
    ],
  };
  LANGS.json = {
    rules: [
      R(/\/\/[^\n]*/, "c"),
      R(/\/\*[\s\S]*?(?:\*\/|$)/, "c"),
      R(/"(?:\\.|[^"\\\n])*"?/, (m, ctx) => (followedBy(/\s*:/y, ctx, m) ? "p" : "s")),
      R(/-?\d+\.?\d*(?:[eE][+-]?\d+)?/, "n"),
      R(/[A-Za-z_]\w*/, identCls({ co: "true false null" }), { ident: true }),
    ],
  };
  LANGS.css = {
    rules: [
      R(/\/\*[\s\S]*?(?:\*\/|$)/, "c"),
      R(q('"'), "s"), R(q("'"), "s"),
      R(/@[\w-]+/, "k"),
      R(/!\s*important/, "k"),
      R(/#[0-9a-fA-F]{3,8}(?![\w-])/, "n", { when: (ctx) => ctx.depth > 0 }),
      R(/[{}()]/, (m, ctx) => {
        const c = m[0];
        if (c === "{") ctx.depth++; else if (c === "}") ctx.depth = Math.max(0, ctx.depth - 1);
        else if (c === "(") ctx.paren++; else ctx.paren = Math.max(0, ctx.paren - 1);
        return null;
      }),
      R(/-?(?:\d+\.?\d*|\.\d+)(?:%|[a-zA-Z]+)?/, "n"),
      R(/--[\w-]+/, "v"),
      R(/[.#][A-Za-z_-][\w-]*/, "t", { when: (ctx) => ctx.depth === 0 }),
      R(/::?[a-z-]+/, "b", { when: (ctx) => ctx.depth === 0 && ctx.paren === 0 }),
      R(/-?[A-Za-z_][\w-]*/, (m, ctx) => {
        const next = ctx.text.charCodeAt(ctx.i + m[0].length);
        if ((ctx.depth > 0 || ctx.paren > 0) && followedBy(COLON_AHEAD, ctx, m)) return "p";
        if (next === 40) return "f";
        return ctx.depth === 0 && ctx.paren === 0 ? "t" : null;
      }, { ident: true }),
    ],
  };
  const xmlTagParts = (m) => {
    const s = m[0], out = [];
    const head = /^<\/?[^\s>\/]*/.exec(s)[0];
    out.push(["t", head]);
    const re = /("[^"]*"?|'[^']*'?)|([^\s=<>"'\/]+)|([\s\S])/g;
    re.lastIndex = head.length;
    let t;
    while ((t = re.exec(s))) {
      if (t[1]) out.push(["s", t[1]]);
      else if (t[2]) out.push(["p", t[2]]);
      else out.push([t[3] === ">" || t[3] === "/" ? "t" : null, t[3]]);
    }
    return out;
  };
  LANGS.xml = {
    rules: [
      R(/<!--[\s\S]*?(?:-->|$)/, "c"),
      R(/<!\[CDATA\[[\s\S]*?(?:\]\]>|$)/, "s"),
      R(/<[!?][^>]*>?/, "m"),
      R(/<\/?[A-Za-z_][^\s>\/]*(?:"[^"]*"|'[^']*'|[^>"'])*>?/, null, { parts: xmlTagParts }),
      R(/&#?\w+;/, "n"),
    ],
  };
  LANGS.yaml = {
    rules: [
      R(/#[^\n]*/, "c", { when: (ctx) => ctx.i === 0 || /\s/.test(ctx.text[ctx.i - 1]) }),
      R(/-(?=[ \t])/, "m", { when: (ctx) => /^[ \t-]*$/.test(ctx.text.slice(ctx.text.lastIndexOf("\n", ctx.i - 1) + 1, ctx.i)) }),
      R(/(?:[\w][\w.\/ -]*?|"[^"\n]*"|'[^'\n]*')(?=[ \t]*:(?:[ \t]|$))/m, "p", { when: (ctx) => /^[ \t-]*$/.test(ctx.text.slice(ctx.text.lastIndexOf("\n", ctx.i - 1) + 1, ctx.i)) }),
      R(/"(?:\\.|[^"\\\n])*"?/, "s"), R(/'[^'\n]*'?/, "s"),
      R(/[&*][\w-]+|!{1,2}[\w!]+/, "m"),
      R(/-?\d+\.?\d*(?:[eE][+-]?\d+)?(?![\w.])/, "n"),
      R(/[A-Za-z_]\w*/, identCls({ co: "true false null yes no on off True False Null", caps: false }), { ident: true }),
    ],
  };
  LANGS.toml = {
    rules: [
      R(/[#;][^\n]*/, "c", { when: (ctx) => ctx.text[ctx.i] === "#" ? true : lineBlankBefore(ctx) }),
      R(/"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)/, "s"),
      R(/"(?:\\.|[^"\\\n])*"?/, "s"), R(/'[^'\n]*'?/, "s"),
      R(/\[\[?[^\]\n]*\]\]?/, "t", { when: lineBlankBefore }),
      R(/\d{4}-\d\d-\d\d(?:[Tt ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:[Zz]|[+-]\d\d:\d\d)?)?/, "n"),
      R(/[+-]?\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?/, "n"),
      R(/[A-Za-z_][\w.-]*/, (m, ctx) => (lineBlankBefore(ctx) && followedBy(EQ_AHEAD, ctx, m) ? "p" : /^(?:true|false)$/.test(m[0]) ? "n" : null), { ident: true }),
    ],
  };
  const mdInline = [
    R(/\\[\\`*_{}\[\]()#+\-.!|<>]/, null),
    R(/``[^\n]*?``|`[^`\n]+`/, "s"),
    R(/<!--[^\n]*?-->/, "c"),
    R(/!?\[[^\]\n]*\]\([^)\n]*\)/, null, { parts: (m) => { const t = /^(!?\[[^\]]*\])(\([^)]*\))$/.exec(m[0]); return t ? [["f", t[1]], ["u", t[2]]] : [["f", m[0]]]; } }),
    R(/\[[^\]\n]+\]\[[^\]\n]*\]/, "f"),
    R(/<https?:\/\/[^>\s]+>|https?:\/\/[^\s)>\]]+/, "u"),
    R(/<\/?[A-Za-z][^>\n]*>/, "t"),
    R(/\*\*(?=\S)[^*\n]+?\*\*|__(?=\S)[^_\n]+?__/, "bd"),
    R(/\*(?=[^\s*])[^*\n]+?\*/, "it"),
    R(/_(?=[^\s_])[^_\n]+?_(?!\w)/, "it", { when: (ctx) => !/\w/.test(ctx.text[ctx.i - 1] || "") }),
    R(/~~[^~\n]+~~/, "c"),
  ];
  const FENCE_LANGS = { py: "py", python: "py", js: "js", javascript: "js", ts: "js", typescript: "js", jsx: "js", tsx: "js", json: "json", sh: "sh", bash: "sh", shell: "sh", zsh: "sh", css: "css", html: "xml", xml: "xml", svg: "xml", yaml: "yaml", yml: "yaml", toml: "toml", go: "go", c: "c", cpp: "c", "c++": "c", h: "c" };
  function mdLine(line) {
    if (/^\s{0,3}#{1,6}(?:\s|$)/.test(line)) return '<span class="hl-h">' + esc(line) + "</span>";
    if (/^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(line) || /^=+\s*$/.test(line)) return '<span class="hl-m">' + esc(line) + "</span>";
    let head = "", rest = line, mm;
    if ((mm = /^\s*(?:>\s?)+/.exec(rest))) { head += '<span class="hl-m">' + esc(mm[0]) + "</span>"; rest = rest.slice(mm[0].length); }
    if ((mm = /^(\s*)([-*+]|\d{1,9}[.)])(\s+)(\[[ xX]\]\s)?/.exec(rest))) {
      head += esc(mm[1]) + '<span class="hl-m">' + esc(mm[2]) + "</span>" + esc(mm[3]) + (mm[4] ? '<span class="hl-k">' + esc(mm[4]) + "</span>" : "");
      rest = rest.slice(mm[0].length);
    }
    return head + tokenize(mdInline, rest);
  }
  function highlightMarkdown(text) {
    const lines = text.split("\n"), out = [];
    let i = 0, fence = null, buf = [];
    const flush = () => {
      if (!buf.length) return;
      const code = buf.join("\n");
      out.push(fence && fence.lang ? highlight(fence.lang, code) : '<span class="hl-cb">' + esc(code) + "</span>");
      buf = [];
    };
    if (lines[0] === "---") {
      const end = lines.indexOf("---", 1);
      if (end > 0) { out.push('<span class="hl-m">---</span>', highlight("yaml", lines.slice(1, end).join("\n")), '<span class="hl-m">---</span>'); i = end + 1; }
    }
    for (; i < lines.length; i++) {
      const line = lines[i];
      if (fence) {
        const close = /^\s*(`{3,}|~{3,})\s*$/.exec(line);
        if (close && close[1][0] === fence.ch && close[1].length >= fence.len) {
          flush(); fence = null;
          out.push('<span class="hl-m">' + esc(line) + "</span>");
        } else buf.push(line);
        continue;
      }
      const fm = /^\s*(`{3,}|~{3,})\s*([\w+#.-]*)/.exec(line);
      if (fm) {
        fence = { ch: fm[1][0], len: fm[1].length, lang: FENCE_LANGS[fm[2].toLowerCase()] || "" };
        buf = [];
        out.push('<span class="hl-m">' + esc(line) + "</span>");
        continue;
      }
      out.push(mdLine(line));
    }
    flush();
    return out.join("\n");
  }
  function highlight(lang, text) {
    if (lang === "md") return highlightMarkdown(text);
    const spec = LANGS[lang];
    return spec ? tokenize(spec.rules, text) : esc(text);
  }

  const EXT_LANG = {
    md: "md", markdown: "md", mdx: "md", py: "py", pyw: "py", js: "js", mjs: "js", cjs: "js", jsx: "js", ts: "js", tsx: "js", mts: "js", cts: "js",
    json: "json", jsonc: "json", json5: "json", sh: "sh", bash: "sh", zsh: "sh", env: "sh", css: "css", scss: "css", less: "css",
    html: "xml", htm: "xml", xml: "xml", svg: "xml", xhtml: "xml", plist: "xml", yml: "yaml", yaml: "yaml", toml: "toml", ini: "toml", cfg: "toml", conf: "toml",
    go: "go", c: "c", h: "c", cc: "c", cpp: "c", cxx: "c", hpp: "c", hh: "c", hxx: "c", ino: "c",
  };
  const BASE_LANG = { dockerfile: "sh", makefile: "sh", ".bashrc": "sh", ".zshrc": "sh", ".profile": "sh", ".bash_profile": "sh", ".gitignore": "sh" };
  function detectLang(path) {
    const base = String(path || "").split("/").pop().toLowerCase();
    if (BASE_LANG[base]) return BASE_LANG[base];
    if (base.startsWith(".env")) return "sh";
    const dot = base.lastIndexOf(".");
    return (dot >= 0 && EXT_LANG[base.slice(dot + 1)]) || "plain";
  }

  // Completion vocabulary per language: keywords and builtins.
  const LANG_WORDS = {};
  function langWords(lang) {
    if (LANG_WORDS[lang]) return LANG_WORDS[lang];
    const set = new Set();
    const add = (s) => String(s || "").split(/\s+/).forEach((w) => { if (w.length >= 2) set.add(w); });
    const src = {
      js: "async await break case catch class const continue default delete else export extends finally function if import instanceof interface let new return static super switch throw try typeof undefined var void while yield console document window Promise JSON Object Array String Number Boolean Math Date Error Map Set require module exports process fetch setTimeout setInterval addEventListener querySelector getElementById localStorage constructor prototype length forEach filter reduce includes indexOf push splice slice substring toString parseInt parseFloat null true false this",
      py: "and assert async await break class continue def del elif else except finally for from global if import lambda nonlocal pass raise return try while with yield print len range isinstance enumerate sorted reversed super self object Exception ValueError TypeError KeyError None True False dict list tuple str int float bool open format append extend items keys values join split strip replace lower upper startswith endswith __init__ __name__ __main__",
      sh: "if then else elif fi for while until do done case esac function return exit break continue local export readonly declare unset shift trap source alias echo printf grep sed awk find curl chmod mkdir test read eval exec sleep head tail sort xargs docker git",
      json: "true false null",
      yaml: "true false null",
      css: "color background border margin padding display flex grid position width height font-size font-family font-weight overflow opacity transition transform content z-index top left right bottom align-items justify-content gap text-align line-height cursor box-shadow border-radius var calc url rgba none auto inherit solid absolute relative fixed sticky block inline-block hidden important",
      go: "break default func interface select case defer go map struct chan else goto package switch const fallthrough if range type continue for import return var append cap close copy delete len make new panic print println recover string int bool byte rune error nil true false fmt Println Printf Sprintf Errorf context",
      c: "auto break case const continue default do else enum extern for goto if inline register return sizeof static struct switch typedef union volatile while class namespace template typename public private protected virtual override new delete try catch throw using nullptr void char short int long float double unsigned bool size_t printf scanf malloc free memcpy memset strlen NULL include define ifdef ifndef endif std string vector cout cin endl main",
      xml: "div span href src class style script html head body title meta link table button input form label section header footer",
      toml: "true false",
      md: "",
    };
    add(src[lang]);
    return (LANG_WORDS[lang] = Array.from(set));
  }

  /* ------------------------------------------------------------------ *
   * Styles (injected once; uses the app's CSS variables)
   * ------------------------------------------------------------------ */
  const EXTRA_CSS = `
.vim-editwrap { position: relative; flex: 1; min-width: 0; min-height: 0; display: flex; }
.vim-editwrap > .vim-textarea { position: relative; z-index: 1; min-width: 0; }
.vim-hl { display: none; position: absolute; inset: 0; z-index: 0; margin: 0; border: 0; overflow: hidden; pointer-events: none;
  box-sizing: border-box; background: transparent; color: var(--text, #e2eaf6); }
.vim-shell { --hl-k: #cf8bea; --hl-b: #5fc7d9; --hl-c: #71839f; --hl-s: #8fd3a0; --hl-n: #f0b46a; --hl-f: var(--accent-text, #6ef0ff);
  --hl-t: #8ab4f8; --hl-p: #d7a0c0; --hl-v: #e6c07a; --hl-m: #d985c8; --hl-u: #7aa2f7; --hl-h: var(--accent-text, #6ef0ff);
  --hl-bd: #f5c26b; --hl-it: #b6e3ee; --hl-cb: #a6c4b0; }
.vim-shell.vim-hl-on .vim-hl { display: block; }
.vim-shell.vim-hl-on .vim-textarea { color: transparent; -webkit-text-fill-color: transparent; }
.vim-shell.vim-hl-on .vim-textarea::selection { background: rgba(0, 229, 255, 0.28); color: transparent; -webkit-text-fill-color: transparent; }
.vim-hl .hl-k { color: var(--hl-k); } .vim-hl .hl-b { color: var(--hl-b); } .vim-hl .hl-c { color: var(--hl-c); }
.vim-hl .hl-s { color: var(--hl-s); } .vim-hl .hl-n { color: var(--hl-n); } .vim-hl .hl-f { color: var(--hl-f); }
.vim-hl .hl-t { color: var(--hl-t); } .vim-hl .hl-p { color: var(--hl-p); } .vim-hl .hl-v { color: var(--hl-v); }
.vim-hl .hl-m { color: var(--hl-m); } .vim-hl .hl-u { color: var(--hl-u); text-decoration: underline; }
.vim-hl .hl-h { color: var(--hl-h); } .vim-hl .hl-bd { color: var(--hl-bd); } .vim-hl .hl-it { color: var(--hl-it); }
.vim-hl .hl-cb { color: var(--hl-cb); }
.vim-mirror { position: absolute; left: 0; top: 0; visibility: hidden; pointer-events: none; z-index: -1; box-sizing: border-box; margin: 0; border: 0; overflow: hidden; }
.vim-ac { display: none; position: absolute; z-index: 5; min-width: 150px; max-width: min(340px, calc(100% - 8px)); max-height: 330px; overflow-y: auto;
  background: var(--surface-2, #131c30); border: 1px solid var(--border-strong, rgba(0, 229, 255, 0.36)); border-radius: 8px;
  box-shadow: 0 8px 26px rgba(0, 0, 0, 0.6); font: 12.5px var(--font-mono, monospace); color: var(--text, #e2eaf6); }
.vim-ac.open { display: block; }
.vim-ac-item { display: flex; align-items: center; gap: 10px; min-height: 34px; padding: 4px 10px; cursor: pointer;
  touch-action: manipulation; -webkit-tap-highlight-color: transparent; user-select: none; }
.vim-ac-item + .vim-ac-item { border-top: 1px solid var(--border, rgba(148, 178, 220, 0.15)); }
.vim-ac-item:hover { background: var(--surface-3, #1a2640); }
.vim-ac-item.sel { background: var(--accent-dim, rgba(0, 229, 255, 0.12)); color: var(--accent-text, #6ef0ff); box-shadow: inset 2px 0 0 var(--accent, #00e5ff); }
.vim-ac-label { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.vim-ac-label b { font-weight: 700; color: var(--accent, #00e5ff); }
.vim-ac-kind { flex: none; font-size: 10px; letter-spacing: 0.04em; color: var(--muted, #8496b2); }
`;
  function ensureStyles() {
    if (typeof document === "undefined" || document.getElementById("vim-editor-extra")) return;
    const st = document.createElement("style");
    st.id = "vim-editor-extra";
    st.textContent = EXTRA_CSS;
    document.head.appendChild(st);
  }

  class VimEditor {
    constructor(mountEl, opts = {}) {
      this.mountEl = mountEl;
      this.onSave = opts.onSave || (async () => {});
      this.onClose = opts.onClose || (() => {});
      this.onDirtyChange = opts.onDirtyChange || (() => {});
      this.onVimToggle = opts.onVimToggle || (() => {});

      const savedVim = global.localStorage ? global.localStorage.getItem("kb_harness_vim_mode") : null;
      this.vimEnabled = savedVim === null ? true : savedVim === "true";
      this.mode = this.vimEnabled ? "NORMAL" : "INSERT"; // NORMAL | INSERT | VISUAL | COMMAND | SEARCH
      this.pendingOp = "";
      this.yankRegister = "";
      this.yankIsLine = false;
      this.visualAnchor = null;
      this.lastSearch = "";
      this.filePath = "";
      this.savedContent = "";
      this.dirty = false;
      this.undoStack = [];
      this.redoStack = [];
      this.statusMsg = "";
      this.lang = "plain";
      this._hlRaf = 0;
      this._hlVal = null;
      this._hlLang = null;
      this._lastEditTs = 0;
      this.ac = { open: false, items: [], sel: 0, nav: false, start: 0, end: 0 };

      ensureStyles();
      this._buildDOM();
      this._bindEvents();
    }

    _buildDOM() {
      this.mountEl.innerHTML = `
        <div class="vim-shell">
          <div class="vim-body">
            <div class="vim-gutter" aria-hidden="true"></div>
            <div class="vim-editwrap">
              <pre class="vim-hl" aria-hidden="true"></pre>
              <textarea class="vim-textarea" spellcheck="false" autocomplete="off" autocapitalize="off" autocorrect="off" aria-label="File editor"></textarea>
              <div class="vim-mirror" aria-hidden="true"></div>
              <div class="vim-ac" role="listbox" aria-label="Completions"></div>
            </div>
          </div>
          <div class="vim-mobile-keys">
            <button type="button" class="vim-mkey" data-act="esc">ESC</button>
            <button type="button" class="vim-mkey" data-act="ins">i</button>
            <button type="button" class="vim-mkey" data-act="save">:w</button>
            <button type="button" class="vim-mkey" data-act="undo">u</button>
            <button type="button" class="vim-mkey" data-act="dd">dd</button>
            <button type="button" class="vim-mkey" data-act="yy">yy</button>
            <button type="button" class="vim-mkey" data-act="paste">p</button>
            <button type="button" class="vim-mkey" data-act="search">/</button>
            <button type="button" class="vim-mkey" data-act="toggle-vim">VIM: ON</button>
          </div>
          <div class="vim-cmdline hidden">
            <span class="vim-cmd-prefix">:</span>
            <input type="text" class="vim-cmd-input" spellcheck="false" autocomplete="off" />
          </div>
          <div class="vim-statusline">
            <span class="vim-mode-badge mode-normal">NORMAL</span>
            <span class="vim-file-label"></span>
            <span class="vim-status-msg"></span>
            <span class="vim-cursor-pos">Ln 1, Col 1</span>
          </div>
        </div>
      `;
      this.shell = this.mountEl.querySelector(".vim-shell");
      this.gutter = this.mountEl.querySelector(".vim-gutter");
      this.ta = this.mountEl.querySelector(".vim-textarea");
      this.wrap = this.mountEl.querySelector(".vim-editwrap");
      this.hl = this.mountEl.querySelector(".vim-hl");
      this.mirror = this.mountEl.querySelector(".vim-mirror");
      this.acEl = this.mountEl.querySelector(".vim-ac");
      this.cmdBar = this.mountEl.querySelector(".vim-cmdline");
      this.cmdPrefix = this.mountEl.querySelector(".vim-cmd-prefix");
      this.cmdInput = this.mountEl.querySelector(".vim-cmd-input");
      this.modeBadge = this.mountEl.querySelector(".vim-mode-badge");
      this.fileLabel = this.mountEl.querySelector(".vim-file-label");
      this.msgEl = this.mountEl.querySelector(".vim-status-msg");
      this.posEl = this.mountEl.querySelector(".vim-cursor-pos");
      this.vimToggleBtn = this.mountEl.querySelector('[data-act="toggle-vim"]');
    }

    load(filePath, content) {
      this.filePath = filePath || "";
      this.lang = detectLang(this.filePath);
      this.savedContent = content || "";
      this.ta.value = this.savedContent;
      this.undoStack = [this.savedContent];
      this.redoStack = [];
      this.dirty = false;
      this.pendingOp = "";
      this.visualAnchor = null;
      this.setMode(this.vimEnabled ? "NORMAL" : "INSERT");
      this.ta.setSelectionRange(0, 0);
      this._updateGutter();
      this._renderHL();
      this._updateStatus();
      this.onDirtyChange(false);
    }

    setVimEnabled(enabled) {
      this.vimEnabled = Boolean(enabled);
      try { global.localStorage.setItem("kb_harness_vim_mode", String(this.vimEnabled)); } catch {}
      if (this.vimToggleBtn) {
        this.vimToggleBtn.textContent = this.vimEnabled ? "VIM: ON" : "VIM: OFF";
      }
      this.setMode(this.vimEnabled ? "NORMAL" : "INSERT");
      this.onVimToggle(this.vimEnabled);
    }

    discardChanges() {
      this.ta.value = this.savedContent;
      this.undoStack = [this.savedContent];
      this.redoStack = [];
      this.dirty = false;
      this.onDirtyChange(false);
      this._updateGutter();
      this._updateStatus();
      this.setStatus("Reverted to saved version");
    }

    getValue() {
      return this.ta.value;
    }

    focus() {
      this.ta.focus();
    }

    setMode(m) {
      this.mode = m;
      this._acClose();
      this.pendingOp = "";
      if (m !== "VISUAL") this.visualAnchor = null;
      this.modeBadge.textContent = this.vimEnabled ? m : "STD";
      this.modeBadge.className = "vim-mode-badge mode-" + (this.vimEnabled ? m.toLowerCase() : "insert");
      this.ta.classList.toggle("vim-normal-caret", this.vimEnabled && m === "NORMAL");
      if (m === "COMMAND" || m === "SEARCH") {
        this.cmdBar.classList.remove("hidden");
        this.cmdPrefix.textContent = m === "COMMAND" ? ":" : "/";
        this.cmdInput.value = "";
        this.cmdInput.focus();
      } else {
        this.cmdBar.classList.add("hidden");
      }
      this._updateStatus();
    }

    setStatus(msg) {
      this.statusMsg = msg || "";
      this.msgEl.textContent = this.statusMsg;
    }

    _pushUndo() {
      const val = this.ta.value;
      if (this.undoStack[this.undoStack.length - 1] !== val) {
        this.undoStack.push(val);
        if (this.undoStack.length > 200) this.undoStack.shift();
        this.redoStack = [];
      }
      const isDirty = val !== this.savedContent;
      if (isDirty !== this.dirty) {
        this.dirty = isDirty;
        this.onDirtyChange(isDirty);
      }
      this._updateGutter();
      this._updateStatus();
    }

    async save() {
      this.setStatus("Saving...");
      try {
        await this.onSave(this.filePath, this.ta.value);
        this.savedContent = this.ta.value;
        this.dirty = false;
        this.onDirtyChange(false);
        const lines = this.ta.value.split("\n").length;
        this.setStatus(`"${this.filePath}" ${lines}L written`);
        this._updateStatus();
        return true;
      } catch (err) {
        this.setStatus("Save error: " + (err.message || err));
        return false;
      }
    }

    _updateGutter() {
      const count = Math.max(1, this.ta.value.split("\n").length);
      let out = "";
      for (let i = 1; i <= count; i++) out += i + "\n";
      this.gutter.textContent = out;
      this.gutter.scrollTop = this.ta.scrollTop;
      this._scheduleHL();
    }

    /* ---------------- syntax highlighting overlay ---------------- */

    _scheduleHL() {
      if (this._hlRaf) return;
      this._hlRaf = requestAnimationFrame(() => { this._hlRaf = 0; this._renderHL(); });
    }

    _renderHL() {
      if (this._hlRaf) { cancelAnimationFrame(this._hlRaf); this._hlRaf = 0; }
      const v = this.ta.value;
      let ok = this.lang !== "plain" && v.length <= HL_MAX_CHARS;
      if (ok) {
        let lines = 1, p = -1;
        while ((p = v.indexOf("\n", p + 1)) !== -1) { if (++lines > HL_MAX_LINES) { ok = false; break; } }
      }
      if (ok && !(this._hlVal === v && this._hlLang === this.lang)) {
        let html;
        try { html = highlight(this.lang, v); } catch (err) { ok = false; }
        if (ok) {
          this.hl.innerHTML = html + (v.endsWith("\n") ? " " : "");
          this._hlVal = v;
          this._hlLang = this.lang;
        }
      }
      if (!ok) {
        if (this._hlVal !== null) this.hl.textContent = "";
        this._hlVal = null;
        this._hlLang = null;
      }
      this.shell.classList.toggle("vim-hl-on", ok);
      if (ok) this._syncHL();
    }

    _syncHL() {
      const ta = this.ta, hl = this.hl;
      const cs = global.getComputedStyle(ta);
      const px = (v) => parseFloat(v) || 0;
      hl.style.fontFamily = cs.fontFamily;
      hl.style.fontSize = cs.fontSize;
      hl.style.fontWeight = cs.fontWeight;
      hl.style.fontStyle = cs.fontStyle;
      hl.style.lineHeight = cs.lineHeight;
      hl.style.letterSpacing = cs.letterSpacing;
      hl.style.wordSpacing = cs.wordSpacing;
      hl.style.tabSize = cs.tabSize;
      hl.style.whiteSpace = cs.whiteSpace;
      hl.style.wordBreak = cs.wordBreak;
      hl.style.overflowWrap = cs.overflowWrap;
      hl.style.textIndent = cs.textIndent;
      hl.style.fontKerning = cs.fontKerning;
      hl.style.fontVariantLigatures = cs.fontVariantLigatures;
      hl.style.textRendering = cs.textRendering;
      hl.style.webkitTextSizeAdjust = "100%";
      hl.style.paddingTop = cs.paddingTop;
      hl.style.paddingLeft = cs.paddingLeft;
      // The textarea's own scrollbars take room from its text area; reserve the same in the overlay.
      const sbw = Math.max(0, ta.offsetWidth - ta.clientWidth - px(cs.borderLeftWidth) - px(cs.borderRightWidth));
      const sbh = Math.max(0, ta.offsetHeight - ta.clientHeight - px(cs.borderTopWidth) - px(cs.borderBottomWidth));
      hl.style.paddingRight = px(cs.paddingRight) + sbw + "px";
      hl.style.paddingBottom = px(cs.paddingBottom) + sbh + "px";
      hl.scrollTop = ta.scrollTop;
      hl.scrollLeft = ta.scrollLeft;
    }

    /* ---------------- autocomplete ---------------- */

    _acAllowed() {
      return this.mode === "INSERT" || !this.vimEnabled;
    }

    _acClose() {
      if (!this.ac) return;
      this.ac.open = false;
      this.ac.items = [];
      this.ac.nav = false;
      if (this.acEl) this.acEl.classList.remove("open");
    }

    _acContext() {
      const ta = this.ta, val = ta.value, pos = ta.selectionStart;
      if (ta.selectionEnd !== pos) return null;
      const isW = (c) => (c >= 48 && c <= 57) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c === 95 || c === 36 || c > 127;
      let s = pos;
      while (s > 0 && isW(val.charCodeAt(s - 1))) s--;
      let e = pos;
      while (e < val.length && isW(val.charCodeAt(e))) e++;
      const prefix = val.slice(s, pos);
      if (!prefix || /^\d/.test(prefix)) return null;
      return { start: s, end: pos, prefix, full: val.slice(s, e) };
    }

    _acCandidates(c) {
      const cands = new Map();
      for (const w of langWords(this.lang)) cands.set(w, { text: w, freq: 0, kw: true });
      const val = this.ta.value.length > 400000 ? this.ta.value.slice(0, 400000) : this.ta.value;
      const re = /[A-Za-z_$][\w$]{2,}/g;
      let m;
      while ((m = re.exec(val))) {
        const e = cands.get(m[0]);
        if (e) e.freq++; else cands.set(m[0], { text: m[0], freq: 1, kw: false });
      }
      const own = cands.get(c.full);
      if (own && !own.kw && c.full.length >= 3) own.freq--;
      const low = c.prefix.toLowerCase();
      const ranked = [];
      for (const e of cands.values()) {
        if (e.text === c.full || e.text === c.prefix) continue;
        if (!e.kw && e.freq <= 0) continue;
        let tier = -1;
        if (e.text.startsWith(c.prefix)) tier = 0;
        else if (e.text.toLowerCase().startsWith(low)) tier = 1;
        else if (low.length >= 3 && e.text.toLowerCase().includes(low)) tier = 2;
        if (tier < 0) continue;
        ranked.push({ e, tier });
      }
      ranked.sort((a, b) => a.tier - b.tier || b.e.freq - a.e.freq || a.e.text.length - b.e.text.length || (a.e.text < b.e.text ? -1 : 1));
      return ranked.slice(0, 8).map((r) => r.e);
    }

    _acUpdate(force, typing) {
      if (!this._acAllowed()) { this._acClose(); return; }
      const c = this._acContext();
      if (!c) { this._acClose(); return; }
      if (!force && !this.ac.open && !(typing && c.prefix.length >= 2)) { this._acClose(); return; }
      const items = this._acCandidates(c);
      if (!items.length) { this._acClose(); return; }
      this.ac.items = items;
      this.ac.sel = 0;
      this.ac.nav = false;
      this.ac.start = c.start;
      this.ac.end = c.end;
      this.ac.prefixLen = c.prefix.length;
      this.ac.open = true;
      this._acRender();
    }

    _acRender() {
      const ac = this.ac, el = this.acEl;
      el.textContent = "";
      ac.items.forEach((it, i) => {
        const row = document.createElement("div");
        row.className = "vim-ac-item" + (i === ac.sel ? " sel" : "");
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", i === ac.sel ? "true" : "false");
        row.dataset.i = String(i);
        const lab = document.createElement("span");
        lab.className = "vim-ac-label";
        const pre = it.text.slice(0, ac.prefixLen);
        if (pre.toLowerCase() === this.ta.value.slice(ac.start, ac.end).toLowerCase()) {
          const b = document.createElement("b");
          b.textContent = pre;
          lab.appendChild(b);
          lab.appendChild(document.createTextNode(it.text.slice(ac.prefixLen)));
        } else lab.textContent = it.text;
        const kind = document.createElement("span");
        kind.className = "vim-ac-kind";
        kind.textContent = it.kw ? "kw" : "word";
        row.appendChild(lab);
        row.appendChild(kind);
        el.appendChild(row);
      });
      el.classList.add("open");
      this._acPlace();
      const selEl = el.children[ac.sel];
      if (selEl && selEl.scrollIntoView) selEl.scrollIntoView({ block: "nearest" });
    }

    _caretXY() {
      const ta = this.ta, mi = this.mirror;
      const cs = global.getComputedStyle(ta);
      mi.style.font = cs.font;
      mi.style.fontFamily = cs.fontFamily;
      mi.style.lineHeight = cs.lineHeight;
      mi.style.letterSpacing = cs.letterSpacing;
      mi.style.tabSize = cs.tabSize;
      mi.style.whiteSpace = cs.whiteSpace;
      mi.style.wordBreak = cs.wordBreak;
      mi.style.overflowWrap = cs.overflowWrap;
      mi.style.padding = cs.padding;
      mi.style.width = ta.clientWidth + "px";
      mi.textContent = ta.value.slice(0, ta.selectionStart);
      const mark = document.createElement("span");
      mark.textContent = "\u200b";
      mi.appendChild(mark);
      const lh = parseFloat(cs.lineHeight) || (parseFloat(cs.fontSize) || 13) * 1.55;
      const x = mark.offsetLeft - ta.scrollLeft + ta.offsetLeft;
      const y = mark.offsetTop - ta.scrollTop + ta.offsetTop;
      mi.textContent = "";
      return { x, y, lh };
    }

    _acPlace() {
      const el = this.acEl, wrap = this.wrap;
      const { x, y, lh } = this._caretXY();
      const ww = wrap.clientWidth, wh = wrap.clientHeight;
      const w = el.offsetWidth, h = el.offsetHeight;
      let left = Math.max(4, Math.min(x, ww - w - 4));
      let top = y + lh + 2;
      if (top + h > wh && y - h - 2 >= 0) top = y - h - 2;
      el.style.left = left + "px";
      el.style.top = Math.max(0, top) + "px";
    }

    _acMove(delta) {
      const ac = this.ac;
      ac.sel = (ac.sel + delta + ac.items.length) % ac.items.length;
      ac.nav = true;
      Array.from(this.acEl.children).forEach((row, i) => {
        row.classList.toggle("sel", i === ac.sel);
        row.setAttribute("aria-selected", i === ac.sel ? "true" : "false");
      });
      const selEl = this.acEl.children[ac.sel];
      if (selEl && selEl.scrollIntoView) selEl.scrollIntoView({ block: "nearest" });
    }

    _acAccept(i) {
      const ac = this.ac, it = ac.items[i];
      const ta = this.ta;
      if (!ac.open || !it || ta.selectionStart !== ac.end) { this._acClose(); return; }
      const v = ta.value;
      ta.value = v.slice(0, ac.start) + it.text + v.slice(ac.end);
      const caret = ac.start + it.text.length;
      ta.setSelectionRange(caret, caret);
      this._acClose();
      this._pushUndo();
      ta.focus();
    }

    // Returns true when the key was consumed by the completion popup.
    _acKey(e) {
      if (!this._acAllowed()) return false;
      if (e.ctrlKey && !e.metaKey && !e.altKey && (e.key === " " || e.code === "Space")) {
        e.preventDefault();
        this._acUpdate(true, false);
        return true;
      }
      if (!this.ac.open) return false;
      switch (e.key) {
        case "ArrowDown": e.preventDefault(); this._acMove(1); return true;
        case "ArrowUp": e.preventDefault(); this._acMove(-1); return true;
        case "Tab":
          if (e.shiftKey || e.ctrlKey || e.metaKey || e.altKey) { this._acClose(); return false; }
          e.preventDefault(); this._acAccept(this.ac.sel); return true;
        case "Enter":
          if (this.ac.nav && !e.shiftKey) { e.preventDefault(); this._acAccept(this.ac.sel); return true; }
          this._acClose();
          return false;
        case "Escape": e.preventDefault(); this._acClose(); return true;
        case "ArrowLeft": case "ArrowRight": case "Home": case "End": case "PageUp": case "PageDown":
          this._acClose();
          return false;
        default: return false;
      }
    }

    _getLineCol(pos) {
      const val = this.ta.value;
      const before = val.slice(0, pos);
      const lines = before.split("\n");
      return { line: lines.length, col: lines[lines.length - 1].length + 1 };
    }

    _getLineBounds(pos) {
      const val = this.ta.value;
      const start = val.lastIndexOf("\n", Math.max(0, pos - 1)) + 1;
      let end = val.indexOf("\n", pos);
      if (end === -1) end = val.length;
      return { start, end };
    }

    _setCursor(pos) {
      const max = this.ta.value.length;
      const p = Math.max(0, Math.min(max, pos));
      if (this.mode === "VISUAL" && this.visualAnchor !== null) {
        const a = Math.min(this.visualAnchor, p);
        const b = Math.max(this.visualAnchor, p) + 1;
        this.ta.setSelectionRange(a, Math.min(max, b));
      } else {
        this.ta.setSelectionRange(p, p);
      }
      this._updateStatus();
    }

    _moveVertical(delta) {
      const val = this.ta.value;
      const pos = this.ta.selectionStart;
      const { line, col } = this._getLineCol(pos);
      const lines = val.split("\n");
      const targetLine = Math.max(1, Math.min(lines.length, line + delta));
      let offset = 0;
      for (let i = 0; i < targetLine - 1; i++) offset += lines[i].length + 1;
      const targetCol = Math.min(col - 1, Math.max(0, lines[targetLine - 1].length - (this.mode === "NORMAL" ? 1 : 0)));
      this._setCursor(offset + Math.max(0, targetCol));
    }

    _updateStatus() {
      const { line, col } = this._getLineCol(this.ta.selectionStart);
      this.fileLabel.textContent = (this.filePath || "[No Name]") + (this.dirty ? " [+]" : "");
      this.posEl.textContent = `Ln ${line}, Col ${col}`;
      if (this.pendingOp) {
        this.msgEl.textContent = this.pendingOp;
      }
    }

    _undo() {
      if (this.undoStack.length <= 1) {
        this.setStatus("Already at oldest change");
        return;
      }
      const cur = this.undoStack.pop();
      this.redoStack.push(cur);
      this.ta.value = this.undoStack[this.undoStack.length - 1];
      this.dirty = this.ta.value !== this.savedContent;
      this.onDirtyChange(this.dirty);
      this._updateGutter();
      this._updateStatus();
      this.setStatus("Undo");
    }

    _redo() {
      if (!this.redoStack.length) {
        this.setStatus("Already at newest change");
        return;
      }
      const next = this.redoStack.pop();
      this.undoStack.push(next);
      this.ta.value = next;
      this.dirty = this.ta.value !== this.savedContent;
      this.onDirtyChange(this.dirty);
      this._updateGutter();
      this._updateStatus();
      this.setStatus("Redo");
    }

    _deleteCurrentLine() {
      const val = this.ta.value;
      const pos = this.ta.selectionStart;
      const { start, end } = this._getLineBounds(pos);
      const hasNewlineAfter = end < val.length;
      this.yankRegister = val.slice(start, end);
      this.yankIsLine = true;
      let delStart = start;
      let delEnd = hasNewlineAfter ? end + 1 : end;
      if (!hasNewlineAfter && start > 0) delStart = start - 1;
      this.ta.value = val.slice(0, delStart) + val.slice(delEnd);
      this._setCursor(Math.min(start, this.ta.value.length));
      this._pushUndo();
      this.setStatus("1 line deleted");
    }

    _yankCurrentLine() {
      const val = this.ta.value;
      const { start, end } = this._getLineBounds(this.ta.selectionStart);
      this.yankRegister = val.slice(start, end);
      this.yankIsLine = true;
      this.setStatus("1 line yanked");
    }

    _paste(before = false) {
      if (!this.yankRegister && !this.yankIsLine) return;
      const val = this.ta.value;
      const pos = this.ta.selectionStart;
      if (this.yankIsLine) {
        const { start, end } = this._getLineBounds(pos);
        if (before) {
          this.ta.value = val.slice(0, start) + this.yankRegister + "\n" + val.slice(start);
          this._setCursor(start);
        } else {
          this.ta.value = val.slice(0, end) + "\n" + this.yankRegister + val.slice(end);
          this._setCursor(end + 1);
        }
      } else {
        const insAt = before ? pos : Math.min(val.length, pos + 1);
        this.ta.value = val.slice(0, insAt) + this.yankRegister + val.slice(insAt);
        this._setCursor(insAt + this.yankRegister.length);
      }
      this._pushUndo();
    }

    _searchNext(reverse = false) {
      if (!this.lastSearch) return;
      const val = this.ta.value.toLowerCase();
      const needle = this.lastSearch.toLowerCase();
      const cur = this.ta.selectionStart;
      let idx = -1;
      if (!reverse) {
        idx = val.indexOf(needle, cur + 1);
        if (idx === -1) idx = val.indexOf(needle, 0);
      } else {
        idx = val.lastIndexOf(needle, Math.max(0, cur - 1));
        if (idx === -1) idx = val.lastIndexOf(needle);
      }
      if (idx >= 0) {
        this._setCursor(idx);
        this.ta.setSelectionRange(idx, idx + needle.length);
        this.setStatus(`/${this.lastSearch}`);
      } else {
        this.setStatus(`Pattern not found: ${this.lastSearch}`);
      }
    }

    async _execCommand(raw) {
      const cmd = (raw || "").trim();
      this.setMode("NORMAL");
      this.ta.focus();
      if (!cmd) return;
      if (/^\d+$/.test(cmd)) {
        const target = Math.max(1, parseInt(cmd, 10));
        const lines = this.ta.value.split("\n");
        let off = 0;
        for (let i = 0; i < Math.min(target - 1, lines.length - 1); i++) off += lines[i].length + 1;
        this._setCursor(off);
        return;
      }
      if (cmd === "w") {
        await this.save();
        return;
      }
      if (cmd === "q" || cmd === "q!") {
        if (this.dirty && cmd === "q") {
          if (!window.confirm(`Discard unsaved changes to "${this.filePath}" and close?`)) {
            this.setStatus("Kept open — use :w to save or :q! to discard");
            return;
          }
        }
        this.dirty = false;
        this.onDirtyChange(false);
        this.onClose();
        return;
      }
      if (cmd === "wq" || cmd === "x") {
        const ok = await this.save();
        if (ok) this.onClose();
        return;
      }
      if (cmd === "set wrap") {
        this.ta.style.whiteSpace = "pre-wrap";
        this.setStatus("wrap enabled");
        return;
      }
      if (cmd === "set nowrap") {
        this.ta.style.whiteSpace = "pre";
        this.setStatus("wrap disabled");
        return;
      }
      this.setStatus(`Not an editor command: ${cmd}`);
    }

    _handleNormalKey(e) {
      if (e.metaKey && e.key.toLowerCase() === "s") {
        e.preventDefault();
        this.save();
        return;
      }
      if (e.ctrlKey && e.key.toLowerCase() === "r") {
        e.preventDefault();
        this._redo();
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;

      const k = e.key;
      if (["Shift", "Control", "Alt", "Meta", "CapsLock"].includes(k)) return;

      e.preventDefault();
      this.setStatus("");
      const val = this.ta.value;
      const pos = this.ta.selectionStart;

      // Multi-key sequences
      if (this.pendingOp) {
        const seq = this.pendingOp + k;
        this.pendingOp = "";
        if (seq === "dd") { this._deleteCurrentLine(); return; }
        if (seq === "yy") { this._yankCurrentLine(); return; }
        if (seq === "gg") { this._setCursor(0); return; }
        this._updateStatus();
        return;
      }

      if (this.mode === "VISUAL" && (k === "d" || k === "x" || k === "y")) {
        const a = this.ta.selectionStart;
        const b = this.ta.selectionEnd;
        this.yankRegister = val.slice(a, b);
        this.yankIsLine = false;
        if (k !== "y") {
          this.ta.value = val.slice(0, a) + val.slice(b);
          this._setCursor(a);
          this._pushUndo();
        } else {
          this.setStatus(`${b - a} chars yanked`);
        }
        this.setMode("NORMAL");
        return;
      }

      switch (k) {
        case "Escape":
          this.setMode("NORMAL");
          break;
        case "h":
        case "ArrowLeft":
          this._setCursor(pos - 1);
          break;
        case "l":
        case "ArrowRight":
          this._setCursor(pos + 1);
          break;
        case "j":
        case "ArrowDown":
          this._moveVertical(1);
          break;
        case "k":
        case "ArrowUp":
          this._moveVertical(-1);
          break;
        case "0": {
          const { start } = this._getLineBounds(pos);
          this._setCursor(start);
          break;
        }
        case "^": {
          const { start, end } = this._getLineBounds(pos);
          const line = val.slice(start, end);
          const firstNonWs = line.search(/\S/);
          this._setCursor(start + (firstNonWs >= 0 ? firstNonWs : 0));
          break;
        }
        case "$": {
          const { end } = this._getLineBounds(pos);
          this._setCursor(Math.max(0, end - 1));
          break;
        }
        case "w": {
          const rest = val.slice(pos);
          const m = rest.match(/^\w+\s*|^\W+\s*/);
          this._setCursor(pos + (m ? m[0].length : 1));
          break;
        }
        case "b": {
          const prev = val.slice(0, pos);
          const m = prev.match(/(\w+|\S+)\s*$/);
          this._setCursor(m ? pos - m[0].length : 0);
          break;
        }
        case "G":
          this._setCursor(val.length);
          break;
        case "g":
        case "d":
        case "y":
          this.pendingOp = k;
          this._updateStatus();
          break;
        case "i":
          this.setMode("INSERT");
          break;
        case "a":
          this._setCursor(Math.min(val.length, pos + 1));
          this.setMode("INSERT");
          break;
        case "I": {
          const { start, end } = this._getLineBounds(pos);
          const first = val.slice(start, end).search(/\S/);
          this._setCursor(start + (first >= 0 ? first : 0));
          this.setMode("INSERT");
          break;
        }
        case "A": {
          const { end } = this._getLineBounds(pos);
          this._setCursor(end);
          this.setMode("INSERT");
          break;
        }
        case "o": {
          const { end } = this._getLineBounds(pos);
          this.ta.value = val.slice(0, end) + "\n" + val.slice(end);
          this._setCursor(end + 1);
          this._pushUndo();
          this.setMode("INSERT");
          break;
        }
        case "O": {
          const { start } = this._getLineBounds(pos);
          this.ta.value = val.slice(0, start) + "\n" + val.slice(start);
          this._setCursor(start);
          this._pushUndo();
          this.setMode("INSERT");
          break;
        }
        case "x": {
          if (pos < val.length && val[pos] !== "\n") {
            this.yankRegister = val[pos];
            this.yankIsLine = false;
            this.ta.value = val.slice(0, pos) + val.slice(pos + 1);
            this._setCursor(pos);
            this._pushUndo();
          }
          break;
        }
        case "p":
          this._paste(false);
          break;
        case "P":
          this._paste(true);
          break;
        case "u":
          this._undo();
          break;
        case "v":
          this.visualAnchor = pos;
          this.setMode("VISUAL");
          this._setCursor(pos);
          break;
        case ":":
          this.setMode("COMMAND");
          break;
        case "/":
          this.setMode("SEARCH");
          break;
        case "n":
          this._searchNext(false);
          break;
        case "N":
          this._searchNext(true);
          break;
        default:
          break;
      }
    }

    _bindEvents() {
      this.ta.addEventListener("scroll", () => {
        this.gutter.scrollTop = this.ta.scrollTop;
        this.hl.scrollTop = this.ta.scrollTop;
        this.hl.scrollLeft = this.ta.scrollLeft;
        if (this.ac.open) {
          // Scrolling caused by typing keeps the popup (repositioned); any other scroll hides it.
          if (performance.now() - this._lastEditTs < 200) this._acPlace(); else this._acClose();
        }
      });
      this.hl.addEventListener("scroll", () => {
        if (this.ta.scrollTop !== this.hl.scrollTop) this.ta.scrollTop = this.hl.scrollTop;
        if (this.ta.scrollLeft !== this.hl.scrollLeft) this.ta.scrollLeft = this.hl.scrollLeft;
      });
      this.ta.addEventListener("blur", () => this._acClose());
      this.acEl.addEventListener("mousedown", (e) => e.preventDefault());
      this.acEl.addEventListener("click", (e) => {
        const row = e.target.closest(".vim-ac-item");
        if (row) this._acAccept(Number(row.dataset.i));
      });
      if (global.ResizeObserver) {
        new global.ResizeObserver(() => { if (this.shell.classList.contains("vim-hl-on")) this._syncHL(); if (this.ac.open) this._acPlace(); }).observe(this.ta);
      }
      if (global.MutationObserver) {
        new global.MutationObserver(() => { if (this.shell.classList.contains("vim-hl-on")) this._syncHL(); }).observe(this.ta, { attributes: true, attributeFilter: ["style"] });
      }
      this.ta.addEventListener("click", () => this._updateStatus());
      this.ta.addEventListener("keyup", () => this._updateStatus());
      this.ta.addEventListener("input", (e) => {
        this._lastEditTs = performance.now();
        this._pushUndo();
        if (e.isComposing) return;
        this._acUpdate(false, /^insert(Text|CompositionText)$/.test(e.inputType || ""));
      });

      this.ta.addEventListener("keydown", (e) => {
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
          e.preventDefault();
          this.save();
          return;
        }
        this._lastEditTs = performance.now();
        if (this._acKey(e)) return;
        if (!this.vimEnabled) {
          if (e.key === "Tab") {
            e.preventDefault();
            const s = this.ta.selectionStart;
            const end = this.ta.selectionEnd;
            this.ta.value = this.ta.value.slice(0, s) + "  " + this.ta.value.slice(end);
            this.ta.setSelectionRange(s + 2, s + 2);
            this._pushUndo();
          }
          return;
        }
        if (this.mode === "INSERT") {
          if (e.key === "Escape") {
            e.preventDefault();
            this.setMode("NORMAL");
            return;
          }
          if (e.key === "Tab") {
            e.preventDefault();
            const s = this.ta.selectionStart;
            const end = this.ta.selectionEnd;
            this.ta.value = this.ta.value.slice(0, s) + "  " + this.ta.value.slice(end);
            this.ta.setSelectionRange(s + 2, s + 2);
            this._pushUndo();
          }
          return;
        }
        this._handleNormalKey(e);
      });

      this.cmdInput.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          this.setMode("NORMAL");
          this.ta.focus();
        } else if (e.key === "Enter") {
          e.preventDefault();
          const val = this.cmdInput.value;
          if (this.mode === "COMMAND") {
            this._execCommand(val);
          } else if (this.mode === "SEARCH") {
            this.lastSearch = val;
            this.setMode("NORMAL");
            this.ta.focus();
            this._searchNext(false);
          }
        }
      });

      // Tab completes `:` commands (complete.js), only on the command line, not in / search.
      if (window.KBComplete) {
        const VIM_CMDS = [
          ["w", "save"], ["wq", "save and close"], ["x", "save and close"], ["q", "close"],
          ["q!", "close, discard changes"], ["set wrap", "wrap long lines"], ["set nowrap", "don't wrap"],
        ];
        new window.KBComplete.Completer(this.cmdInput, {
          suffix: "",
          context: (v, caret) => (this.mode === "COMMAND" && v && !/^\d/.test(v) ? { kind: "vim", start: 0, end: v.length, query: v.slice(0, caret) } : null),
          items: async (ctx) => VIM_CMDS.filter(([c]) => c.startsWith(ctx.query) && c !== ctx.query).map(([c, d]) => ({ value: c, label: ":" + c, desc: d, noSpace: true })),
        });
      }

      this.mountEl.querySelectorAll(".vim-mkey").forEach((btn) => {
        btn.addEventListener("click", () => {
          const act = btn.dataset.act;
          if (act === "esc") { this.setMode("NORMAL"); this.ta.focus(); }
          else if (act === "ins") { this.setMode("INSERT"); this.ta.focus(); }
          else if (act === "save") { this.save(); }
          else if (act === "undo") { this._undo(); this.ta.focus(); }
          else if (act === "dd") { this._deleteCurrentLine(); this.ta.focus(); }
          else if (act === "yy") { this._yankCurrentLine(); this.ta.focus(); }
          else if (act === "paste") { this._paste(false); this.ta.focus(); }
          else if (act === "search") { this.setMode("SEARCH"); }
          else if (act === "toggle-vim") {
            this.setVimEnabled(!this.vimEnabled);
            this.ta.focus();
          }
        });
      });
    }
  }

  global.VimEditor = VimEditor;
})(window);
