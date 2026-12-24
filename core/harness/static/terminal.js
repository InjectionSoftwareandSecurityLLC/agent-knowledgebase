/* Self-contained VT100/ANSI PTY WebSocket terminal for KB Harness.
 * Proper cell-grid cursor tracking, 16/256/truecolor SGR, CSI cursor motions
 * (including zsh RPROMPT), single/multi-byte ESC, and OSC handling.
 * Zero external CDN dependencies — works offline over Tailscale on desktop & mobile.
 */
(function (global) {
  "use strict";

  const ANSI_16 = [
    "#1c2438", "#ff5c7c", "#34d399", "#fbbf24", "#60a5fa", "#c084fc", "#38bdf8", "#cbd5e1",
    "#64748b", "#ff7b97", "#6ee7b7", "#fde047", "#93c5fd", "#d8b4fe", "#67e8f9", "#f8fafc",
  ];

  function color256(n) {
    if (n < 0 || n > 255) return "";
    if (n < 16) return ANSI_16[n];
    if (n >= 232) {
      const v = 8 + (n - 232) * 10;
      return `rgb(${v},${v},${v})`;
    }
    const idx = n - 16;
    const r = Math.floor(idx / 36);
    const g = Math.floor((idx % 36) / 6);
    const b = idx % 6;
    const step = (c) => (c === 0 ? 0 : 55 + c * 40);
    return `rgb(${step(r)},${step(g)},${step(b)})`;
  }

  function escHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  class WebPtyTerminal {
    constructor(mountEl, opts = {}) {
      this.mountEl = mountEl;
      this.onStatus = opts.onStatus || (() => {});
      this.ws = null;
      this.workspaceId = "kb";
      this.connected = false;
      this.lines = [[]]; // Array of cell arrays: { ch, style }
      this.curLine = 0;
      this.curCol = 0;
      this.curStyle = { fg: "", bg: "", bold: false, dim: false, ul: false, inv: false };
      this.parseState = "NORMAL"; // NORMAL | ESC | CSI | OSC | CHARSET
      this.escBuf = "";
      this.renderScheduled = false;
      this.news = 0;
      this.dropped = 0;    // lines gone from the top of the buffer since the last clear
      this.from = 0;       // the first line on screen, counted from the last clear

      this._buildDOM();
      this._bindEvents();
      this.view = global.KBReading.view(this.screen, {
        more: () => this.waiting && (this._render(true), true),  // reading on past what was on screen: add what follows it
        followed: () => { if (this.waiting) this._scheduleRender(); },
      });
    }

    _buildDOM() {
      this.mountEl.innerHTML = `
        <div class="term-shell">
          <div class="term-screen" tabindex="0" role="textbox" aria-label="Interactive terminal output"></div>
          <div class="term-mobile-bar">
            <div class="term-keys-row" role="toolbar" aria-label="Terminal shortcut keys">
              <button type="button" class="term-mkey" data-seq="\x1b">ESC</button>
              <button type="button" class="term-mkey" data-seq="\t">TAB</button>
              <button type="button" class="term-mkey term-mkey-ctrl" data-seq="\x03">^C</button>
              <button type="button" class="term-mkey term-mkey-ctrl" data-seq="\x04">^D</button>
              <button type="button" class="term-mkey term-mkey-ctrl" data-seq="\x1a">^Z</button>
              <button type="button" class="term-mkey" data-seq="\x1b[D" aria-label="Left arrow">←</button>
              <button type="button" class="term-mkey" data-seq="\x1b[B" aria-label="Down arrow">↓</button>
              <button type="button" class="term-mkey" data-seq="\x1b[A" aria-label="Up arrow">↑</button>
              <button type="button" class="term-mkey" data-seq="\x1b[C" aria-label="Right arrow">→</button>
              <button type="button" class="term-mkey term-mkey-sym" data-seq="|">|</button>
              <button type="button" class="term-mkey term-mkey-sym" data-seq="/">/</button>
              <button type="button" class="term-mkey term-mkey-sym" data-seq="~">~</button>
              <button type="button" class="term-mkey term-mkey-sym" data-seq="-">-</button>
            </div>
            <div class="term-input-row">
              <span class="term-prompt-sigil" aria-hidden="true">$</span>
              <input type="text" class="term-mobile-input" placeholder="Command…" enterkeyhint="send" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" />
              <button type="button" class="term-send-btn" aria-label="Send command" title="Send (Enter)">↵</button>
            </div>
          </div>
        </div>
      `;
      this.screen = this.mountEl.querySelector(".term-screen");
      this.mobileInput = this.mountEl.querySelector(".term-mobile-input");
      this.sendBtn = this.mountEl.querySelector(".term-send-btn");
    }

    connect(workspaceId) {
      this.workspaceId = workspaceId || "kb";
      this.disconnect();
      this.clear();
      const proto = location.protocol === "https:" ? "wss:" : "ws:";
      const dims = this._measureDims();
      const url = `${proto}//${location.host}/ws/terminal?workspace_id=${encodeURIComponent(this.workspaceId)}&cols=${dims.cols}&rows=${dims.rows}`;
      this.onStatus("connecting");
      const ws = new WebSocket(url);
      this.ws = ws;
      ws.onopen = () => {
        this.connected = true;
        this.onStatus("connected");
        this.focus();
      };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "output" && msg.data) {
            this._feed(msg.data);
          }
        } catch {
          this._feed(String(ev.data || ""));
        }
      };
      ws.onclose = () => {
        this.connected = false;
        this.onStatus("closed");
        this._feed("\r\n\x1b[90m[terminal disconnected]\x1b[0m\r\n");
      };
      ws.onerror = () => {
        this.onStatus("error");
      };
    }

    disconnect() {
      if (this.ws) {
        try { this.ws.close(); } catch {}
        this.ws = null;
      }
      this.connected = false;
    }

    send(data) {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "input", data }));
        this.view.jump();  // typing goes to the prompt, as in any terminal
      }
    }

    resize() {
      if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
      const dims = this._measureDims();
      this.ws.send(JSON.stringify({ type: "resize", cols: dims.cols, rows: dims.rows }));
    }

    clear() {
      this.lines = [[]];
      this.curLine = 0;
      this.curCol = 0;
      this.curStyle = { fg: "", bg: "", bold: false, dim: false, ul: false, inv: false };
      this.parseState = "NORMAL";
      this.escBuf = "";
      this.screen.innerHTML = "";
      this.dropped = this.from = 0;
      this.waiting = false;
      this.view.reset();
    }

    focus() {
      this.screen.focus();
    }

    _measureDims() {
      const rect = this.screen.getBoundingClientRect();
      const cs = getComputedStyle(this.screen);
      const fs = parseFloat(cs.fontSize) || 13;
      const charW = fs * 0.61;
      const lineH = parseFloat(cs.lineHeight) || (fs * 1.45);
      const padX = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
      const padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
      const w = Math.max(240, (rect.width || 720) - padX);
      const h = Math.max(120, (rect.height || 260) - padY);
      const cols = Math.max(36, Math.min(220, Math.floor(w / charW)));
      const rows = Math.max(10, Math.min(80, Math.floor(h / lineH)));
      return { cols, rows };
    }

    _styleKey() {
      const s = this.curStyle;
      if (!s.fg && !s.bg && !s.bold && !s.dim && !s.ul && !s.inv) return "";
      const fg = s.inv ? (s.bg || "#060a13") : s.fg;
      const bg = s.inv ? (s.fg || "#d7e2f2") : s.bg;
      const parts = [];
      if (fg) parts.push(`color:${fg}`);
      if (bg) parts.push(`background:${bg}`);
      if (s.bold) parts.push("font-weight:700");
      if (s.dim) parts.push("opacity:.65");
      if (s.ul) parts.push("text-decoration:underline");
      return parts.join(";");
    }

    _applySgr(params) {
      const raw = params ? params.split(";") : ["0"];
      const codes = raw.map((x) => (x === "" ? 0 : parseInt(x, 10)));
      for (let i = 0; i < codes.length; i++) {
        const c = codes[i];
        if (Number.isNaN(c) || c === 0) {
          this.curStyle = { fg: "", bg: "", bold: false, dim: false, ul: false, inv: false };
        } else if (c === 1) this.curStyle.bold = true;
        else if (c === 2) this.curStyle.dim = true;
        else if (c === 4) this.curStyle.ul = true;
        else if (c === 7) this.curStyle.inv = true;
        else if (c === 22) { this.curStyle.bold = false; this.curStyle.dim = false; }
        else if (c === 24) this.curStyle.ul = false;
        else if (c === 27) this.curStyle.inv = false;
        else if (c >= 30 && c <= 37) this.curStyle.fg = ANSI_16[c - 30];
        else if (c >= 90 && c <= 97) this.curStyle.fg = ANSI_16[c - 90 + 8];
        else if (c === 39) this.curStyle.fg = "";
        else if (c >= 40 && c <= 47) this.curStyle.bg = ANSI_16[c - 40];
        else if (c >= 100 && c <= 107) this.curStyle.bg = ANSI_16[c - 100 + 8];
        else if (c === 49) this.curStyle.bg = "";
        else if (c === 38 || c === 48) {
          const isFg = c === 38;
          const mode = codes[i + 1];
          if (mode === 5 && i + 2 < codes.length) {
            const col = color256(codes[i + 2]);
            if (isFg) this.curStyle.fg = col; else this.curStyle.bg = col;
            i += 2;
          } else if (mode === 2 && i + 4 < codes.length) {
            const col = `rgb(${codes[i + 2]},${codes[i + 3]},${codes[i + 4]})`;
            if (isFg) this.curStyle.fg = col; else this.curStyle.bg = col;
            i += 4;
          }
        }
      }
    }

    _ensureLine(idx) {
      while (this.lines.length <= idx) this.lines.push([]);
      const most = this.view.following ? 1000 : 5000;  // someone reading back keeps what they are reading
      if (this.lines.length > most) {
        const drop = this.lines.length - most;
        this.lines.splice(0, drop);
        this.dropped += drop;
        this.curLine = Math.max(0, this.curLine - drop);
      }
    }

    _putChar(ch) {
      this._ensureLine(this.curLine);
      const row = this.lines[this.curLine];
      while (row.length < this.curCol) row.push({ ch: " ", style: "" });
      row[this.curCol] = { ch, style: this._styleKey() };
      this.curCol += 1;
    }

    _handleCsi(rawParams, finalChar) {
      // Ignore private mode sequences like ?2004h, ?1h, ?25l, >0c
      if (rawParams.startsWith("?") || rawParams.startsWith(">") || rawParams.startsWith("!")) {
        return;
      }
      const p0 = parseInt(rawParams.split(";")[0] || "", 10);
      const n = Number.isNaN(p0) ? 1 : Math.max(1, p0);

      switch (finalChar) {
        case "m":
          this._applySgr(rawParams);
          break;
        case "C": // Cursor forward
          this.curCol += n;
          break;
        case "D": // Cursor backward
          this.curCol = Math.max(0, this.curCol - n);
          break;
        case "G": // Cursor horizontal absolute (1-based)
          this.curCol = Math.max(0, n - 1);
          break;
        case "A": // Cursor up
          this.curLine = Math.max(0, this.curLine - n);
          break;
        case "B": // Cursor down
          this.curLine += n;
          this._ensureLine(this.curLine);
          break;
        case "K": { // Erase in line
          this._ensureLine(this.curLine);
          const row = this.lines[this.curLine];
          const mode = Number.isNaN(p0) ? 0 : p0;
          if (mode === 0) {
            row.length = Math.min(row.length, this.curCol);
          } else if (mode === 1) {
            for (let k = 0; k < Math.min(row.length, this.curCol + 1); k++) row[k] = { ch: " ", style: "" };
          } else if (mode === 2) {
            this.lines[this.curLine] = [];
          }
          break;
        }
        case "J": { // Erase in display
          const mode = Number.isNaN(p0) ? 0 : p0;
          if (mode === 2 || mode === 3) {
            this.lines = [[]];
            this.curLine = 0;
            this.curCol = 0;
            this.from = this.dropped;
          } else if (mode === 0) {
            this._ensureLine(this.curLine);
            this.lines[this.curLine].length = Math.min(this.lines[this.curLine].length, this.curCol);
            this.lines.length = this.curLine + 1;
          }
          break;
        }
        case "P": { // Delete characters
          this._ensureLine(this.curLine);
          this.lines[this.curLine].splice(this.curCol, n);
          break;
        }
        case "@": { // Insert blank characters
          this._ensureLine(this.curLine);
          const blanks = Array.from({ length: n }, () => ({ ch: " ", style: "" }));
          this.lines[this.curLine].splice(this.curCol, 0, ...blanks);
          break;
        }
        case "H":
        case "f": {
          if (!rawParams) {
            this.curLine = 0;
            this.curCol = 0;
          }
          break;
        }
        default:
          break;
      }
    }

    _feed(chunk) {
      for (let i = 0; i < chunk.length; i++) {
        const ch = chunk[i];
        const code = ch.charCodeAt(0);

        if (this.parseState === "ESC") {
          if (ch === "[") {
            this.parseState = "CSI";
            this.escBuf = "";
          } else if (ch === "]" || ch === "P" || ch === "_" || ch === "^") {
            this.parseState = "OSC";
            this.escBuf = "";
          } else if (ch === "(" || ch === ")" || ch === "*" || ch === "+") {
            this.parseState = "CHARSET";
          } else {
            // Single-byte ESC command (e.g. ESC =, ESC >, ESC 7, ESC 8, ESC M)
            this.parseState = "NORMAL";
          }
          continue;
        }

        if (this.parseState === "CHARSET") {
          this.parseState = "NORMAL";
          continue;
        }

        if (this.parseState === "OSC") {
          if (ch === "\x07") {
            this.parseState = "NORMAL";
            this.escBuf = "";
          } else if (ch === "\\" && this.escBuf.endsWith("\x1b")) {
            this.parseState = "NORMAL";
            this.escBuf = "";
          } else {
            this.escBuf = ch === "\x1b" ? "\x1b" : "";
          }
          continue;
        }

        if (this.parseState === "CSI") {
          if (code >= 0x40 && code <= 0x7e) {
            this._handleCsi(this.escBuf, ch);
            this.parseState = "NORMAL";
            this.escBuf = "";
          } else {
            this.escBuf += ch;
          }
          continue;
        }

        // NORMAL state
        if (ch === "\x1b") {
          this.parseState = "ESC";
          this.escBuf = "";
        } else if (ch === "\r") {
          this.curCol = 0;
        } else if (ch === "\n") {
          this.curLine += 1;
          this.curCol = 0;
          this._ensureLine(this.curLine);
        } else if (ch === "\b") {
          this.curCol = Math.max(0, this.curCol - 1);
        } else if (ch === "\t") {
          const nextTab = ((this.curCol >> 3) + 1) << 3;
          while (this.curCol < nextTab) this._putChar(" ");
        } else if (code < 0x20 || code === 0x7f) {
          // Control characters (BEL, etc.) — ignore
        } else {
          this._putChar(ch);
        }
      }
      this.news += 1;
      this._scheduleRender();
    }

    _scheduleRender() {
      if (this.renderScheduled) return;
      this.renderScheduled = true;
      requestAnimationFrame(() => {
        this.renderScheduled = false;
        this._render();
      });
    }

    _renderRow(row, isCursorRow) {
      const len = isCursorRow ? Math.max(row.length, this.curCol + 1) : row.length;
      let html = "";
      let openStyle = null;
      for (let c = 0; c < len; c++) {
        const cell = row[c] || { ch: " ", style: "" };
        if (isCursorRow && c === this.curCol) {
          if (openStyle !== null) { html += "</span>"; openStyle = null; }
          html += `<span class="term-cursor-cell">${escHtml(cell.ch)}</span>`;
          continue;
        }
        if (cell.style !== openStyle) {
          if (openStyle !== null) html += "</span>";
          if (cell.style) {
            html += `<span style="${cell.style}">`;
            openStyle = cell.style;
          } else {
            openStyle = null;
          }
        }
        html += escHtml(cell.ch);
      }
      if (openStyle !== null) html += "</span>";
      return html;
    }

    // While someone reads back, the screen stays as it is and only the button says there is more; `on` adds what came
    // since below it.
    _render(on = false) {
      if (!on && (!this.view.following || this.view.selecting())) {
        this.waiting = true;
        this.view.update(() => {}, this.news);
        return;
      }
      this.waiting = false;
      if (!on) this.from = this.dropped + Math.max(0, this.lines.length - 400);
      const start = Math.max(0, this.from - this.dropped);
      const out = [];
      for (let i = start; i < this.lines.length; i++) {
        out.push(this._renderRow(this.lines[i], i === this.curLine));
      }
      const top = this.screen.scrollTop;
      this.view.update(() => {
        this.screen.innerHTML = out.join("\n");
        if (on) this.screen.scrollTop = top;
      }, this.news);
    }

    _bindEvents() {
      this.screen.addEventListener("keydown", (e) => {
        if (!this.connected) return;
        if (e.key === "PageUp" || e.key === "PageDown") return;  // the browser scrolls
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "c" && window.getSelection().toString()) {
          return;
        }
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "v") {
          return;
        }
        e.preventDefault();
        if (e.ctrlKey && !e.metaKey && !e.altKey && e.key.length === 1) {
          const code = e.key.toUpperCase().charCodeAt(0) - 64;
          if (code >= 1 && code <= 26) {
            this.send(String.fromCharCode(code));
            return;
          }
        }
        const map = {
          Enter: "\r",
          Backspace: "\x7f",
          Tab: "\t",
          Escape: "\x1b",
          ArrowUp: "\x1b[A",
          ArrowDown: "\x1b[B",
          ArrowRight: "\x1b[C",
          ArrowLeft: "\x1b[D",
          Home: "\x1b[H",
          End: "\x1b[F",
          Delete: "\x1b[3~",
        };
        if (map[e.key]) {
          this.send(map[e.key]);
        } else if (e.key.length === 1 && !e.metaKey && !e.ctrlKey) {
          this.send(e.key);
        }
      });

      this.screen.addEventListener("paste", (e) => {
        if (!this.connected) return;
        const text = (e.clipboardData || window.clipboardData).getData("text");
        if (text) {
          e.preventDefault();
          this.send(text);
        }
      });

      const isTouch = () => window.matchMedia("(max-width: 820px)").matches;
      const submitMobileLine = () => {
        const val = this.mobileInput.value;
        this.mobileInput.value = "";
        this.send(val + "\r");
        if (isTouch()) this.mobileInput.focus();
      };

      // Tap anywhere on terminal output on mobile (without selecting text) to focus the input
      this.screen.addEventListener("click", () => {
        if (this.waiting) this._scheduleRender();  // the click may have ended a selection
        if (!isTouch()) return;
        const sel = window.getSelection && window.getSelection().toString();
        if (!sel) this.mobileInput.focus();
      });

      this.mountEl.querySelectorAll(".term-mkey").forEach((btn) => {
        // Prevent losing mobile keyboard focus when tapping accessory keys
        btn.addEventListener("mousedown", (e) => e.preventDefault());
        btn.addEventListener("click", () => {
          const seq = btn.dataset.seq || "";
          // Symbol keys insert into the pending command line if user is typing one
          if (btn.classList.contains("term-mkey-sym") && this.mobileInput.value) {
            const start = this.mobileInput.selectionStart ?? this.mobileInput.value.length;
            const end = this.mobileInput.selectionEnd ?? start;
            const v = this.mobileInput.value;
            this.mobileInput.value = v.slice(0, start) + seq + v.slice(end);
            this.mobileInput.setSelectionRange(start + seq.length, start + seq.length);
            this.mobileInput.focus();
            return;
          }
          // TAB completes what's typed in the phone line: send it to the shell first, then Tab.
          if (seq === "\t" && this.mobileInput.value) {
            this.send(this.mobileInput.value + "\t");
            this.mobileInput.value = "";
            this.mobileInput.focus();
            return;
          }
          this.send(seq);
          if (isTouch()) this.mobileInput.focus();
          else this.focus();
        });
      });

      if (this.sendBtn) {
        this.sendBtn.addEventListener("mousedown", (e) => e.preventDefault());
        this.sendBtn.addEventListener("click", submitMobileLine);
      }

      this.mobileInput.addEventListener("keydown", (e) => {
        if (e.key === "Tab") {
          // Shell completion: hand the typed text to the shell's line editor, then press Tab there.
          e.preventDefault();
          this.send(this.mobileInput.value + "\t");
          this.mobileInput.value = "";
          return;
        }
        if (e.key === "Enter") {
          e.preventDefault();
          submitMobileLine();
        }
      });

      window.addEventListener("resize", () => this.resize());
      if (window.visualViewport) {
        window.visualViewport.addEventListener("resize", () => this.resize());
      }
    }
  }

  global.WebPtyTerminal = WebPtyTerminal;
})(window);
