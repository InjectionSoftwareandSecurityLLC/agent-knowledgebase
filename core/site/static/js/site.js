/* KB// site behaviour. Plain JS, no dependencies (Mermaid is loaded on demand).
   Every effect checks REDUCED first. */
(function () {
  'use strict';
  var body = document.body;
  var ROOT = body.getAttribute('data-root') || './';
  var REDUCED = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var $ = function (s, el) { return (el || document).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };

  /* ------------------------------------------------------------ mobile nav */
  var toggle = $('[data-nav-toggle]');
  if (toggle) toggle.addEventListener('click', function () {
    var open = body.classList.toggle('nav-open');
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
  });

  /* ------------------------------------------------------------ search palette */
  var palette = $('.palette'), input = palette && $('input', palette), list = palette && $('.palette-results', palette);
  var index = null, sel = 0, results = [];

  function loadIndex() {
    if (index) return Promise.resolve(index);
    return fetch(ROOT + 'search.json').then(function (r) { return r.json(); }).then(function (d) {
      index = d.map(function (p) {
        p.tl = p.t.toLowerCase(); p.sl = (p.s || '').toLowerCase(); p.xl = (p.x || '').toLowerCase(); return p;
      });
      return index;
    });
  }
  function escHtml(s) { return s.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function mark(text, terms) {
    var out = escHtml(text);
    terms.forEach(function (t) {
      if (t.length < 2) return;
      out = out.replace(new RegExp('(' + t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'ig'), '<mark>$1</mark>');
    });
    return out;
  }
  function snippet(p, terms) {
    var i = -1;
    for (var k = 0; k < terms.length && i < 0; k++) i = p.xl.indexOf(terms[k]);
    if (i < 0) return p.s || p.x.slice(0, 140);
    var start = Math.max(0, i - 60);
    return (start ? '…' : '') + p.x.slice(start, start + 170) + '…';
  }
  function search(q) {
    var terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) return [];
    var out = [];
    index.forEach(function (p) {
      var score = 0;
      for (var k = 0; k < terms.length; k++) {
        var t = terms[k], s = 0;
        if (p.tl.indexOf(t) >= 0) s += 10 + (p.tl.indexOf(t) === 0 ? 5 : 0);
        if (p.sl.indexOf(t) >= 0) s += 4;
        var c = p.xl.split(t).length - 1;
        if (c) s += Math.min(c, 8);
        if (!s) return; // every term must match somewhere
        score += s;
      }
      if (p.k === 'article') score *= 1.6; // the wiki is the primary source
      if (p.k === 'skill') score *= 0.8;
      out.push({ p: p, score: score });
    });
    out.sort(function (a, b) { return b.score - a.score; });
    return out.slice(0, 30).map(function (r) { return r.p; });
  }
  var KIND = { article: 'article', skill: 'agent resource', draft: 'draft', grill: 'grill', workbench: 'state', index: 'index', core: 'system' };
  function render() {
    var q = input.value.trim();
    if (!q) { list.innerHTML = '<li class="empty">type to search titles, summaries and full text</li>'; results = []; return; }
    results = search(q);
    var terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!results.length) { list.innerHTML = '<li class="empty">grep: no matches for "' + escHtml(q) + '"</li>'; return; }
    sel = Math.min(sel, results.length - 1);
    list.innerHTML = results.map(function (p, i) {
      return '<li><a role="option" href="' + ROOT + p.u + '" aria-selected="' + (i === sel) + '">' +
        '<span class="r-title">' + mark(p.t, terms) + '</span>' +
        '<span class="r-meta">' + escHtml(p.d) + ' · ' + (KIND[p.k] || p.k) + (p.l && p.l !== 'public' ? ' · ' + escHtml(p.l) : '') + '</span>' +
        '<span class="r-snip">' + mark(snippet(p, terms), terms) + '</span></a></li>';
    }).join('');
  }
  function move(d) {
    if (!results.length) return;
    sel = (sel + d + results.length) % results.length;
    $$('a', list).forEach(function (a, i) { a.setAttribute('aria-selected', i === sel ? 'true' : 'false'); });
    var cur = $$('a', list)[sel]; if (cur) cur.scrollIntoView({ block: 'nearest' });
  }
  var lastFocus = null;
  function openPalette() {
    if (!palette) return;
    lastFocus = document.activeElement;
    palette.hidden = false; input.value = ''; sel = 0; render();
    input.focus();
    loadIndex().then(render);
  }
  function closePalette() { palette.hidden = true; if (lastFocus) lastFocus.focus(); }
  if (palette) {
    $$('[data-search]').forEach(function (b) { b.addEventListener('click', openPalette); });
    input.addEventListener('input', function () { sel = 0; if (index) render(); });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown') { e.preventDefault(); move(1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); move(-1); }
      else if (e.key === 'Enter' && results[sel]) { location.href = ROOT + results[sel].u; }
      else if (e.key === 'Escape') { closePalette(); }
    });
    palette.addEventListener('click', function (e) { if (e.target === palette) closePalette(); });
    document.addEventListener('keydown', function (e) {
      var typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) || document.activeElement.isContentEditable;
      if ((e.key === '/' && !typing) || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k')) {
        e.preventDefault(); openPalette();
      } else if (e.key === 'Escape' && !palette.hidden) { closePalette(); }
    });
  }

  /* ------------------------------------------------------------ sortable tables */
  $$('table.sortable').forEach(function (table) {
    var heads = $$('thead th', table), tbody = $('tbody', table);
    if (!tbody || tbody.rows.length < 3) return; // sorting tiny tables isn't useful
    heads.forEach(function (th, col) {
      th.setAttribute('data-sort', ''); th.tabIndex = 0; th.setAttribute('role', 'button');
      th.title = 'Sort by this column';
      function sort() {
        var dir = th.getAttribute('data-sort') === 'asc' ? 'desc' : 'asc';
        heads.forEach(function (h) { h.setAttribute('data-sort', ''); });
        th.setAttribute('data-sort', dir);
        var rows = Array.prototype.slice.call(tbody.rows);
        rows.sort(function (a, b) {
          var x = (a.cells[col] || {}).textContent || '', y = (b.cells[col] || {}).textContent || '';
          var r = x.trim().localeCompare(y.trim(), undefined, { numeric: true, sensitivity: 'base' });
          return dir === 'asc' ? r : -r;
        });
        rows.forEach(function (r) { tbody.appendChild(r); });
      }
      th.addEventListener('click', sort);
      th.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); sort(); } });
    });
  });

  /* ------------------------------------------------------------ footnote popups */
  var pop = null;
  function hidePop() { if (pop) { pop.remove(); pop = null; } }
  $$('.footnote-ref a').forEach(function (a) {
    var id = (a.getAttribute('href') || '').slice(1);
    var li = id && document.getElementById(id);
    if (!li) return;
    function show() {
      hidePop();
      pop = document.createElement('div');
      pop.className = 'fn-pop'; pop.setAttribute('role', 'tooltip');
      pop.innerHTML = li.innerHTML;
      document.body.appendChild(pop);
      var r = a.getBoundingClientRect(), w = pop.offsetWidth;
      var left = Math.min(Math.max(8, r.left + window.scrollX - w / 2), window.scrollX + document.documentElement.clientWidth - w - 8);
      pop.style.left = left + 'px';
      pop.style.top = (r.bottom + window.scrollY + 8) + 'px';
    }
    a.addEventListener('mouseenter', show);
    a.addEventListener('focus', show);
    a.addEventListener('mouseleave', function () { setTimeout(function () { if (pop && !pop.matches(':hover')) hidePop(); }, 150); });
    a.addEventListener('blur', hidePop);
    a.addEventListener('click', function (e) {
      if (window.matchMedia('(hover: none)').matches) { e.preventDefault(); pop ? hidePop() : show(); }
    });
  });
  document.addEventListener('mouseover', function (e) {
    if (pop && !pop.contains(e.target) && !e.target.closest('.footnote-ref')) hidePop();
  });
  window.addEventListener('scroll', hidePop, { passive: true });

  /* ------------------------------------------------------------ decrypting headings */
  var GLYPHS = '01<>/\\|[]{}#$%&*+=?!;:ABCDEFXZ';
  function decrypt(el) {
    if (REDUCED || el.dataset.decrypted) return;
    el.dataset.decrypted = '1';
    var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), nodes = [], n;
    while ((n = walker.nextNode())) if (n.nodeValue.trim()) nodes.push({ node: n, text: n.nodeValue });
    var total = nodes.reduce(function (s, x) { return s + x.text.length; }, 0);
    var frames = Math.min(22, 8 + Math.round(total / 6)), f = 0;
    el.setAttribute('aria-label', el.textContent);
    (function step() {
      f++;
      var reveal = Math.floor(total * f / frames), seen = 0;
      nodes.forEach(function (x) {
        var out = '';
        for (var i = 0; i < x.text.length; i++, seen++) {
          var ch = x.text[i];
          out += (seen < reveal || ch === ' ') ? ch : GLYPHS[(Math.random() * GLYPHS.length) | 0];
        }
        x.node.nodeValue = out;
      });
      if (f < frames) requestAnimationFrame(function () { setTimeout(step, 28); });
      else { nodes.forEach(function (x) { x.node.nodeValue = x.text; }); el.removeAttribute('aria-label'); }
    })();
  }
  var heads = $$('.content h1, .content h2, .hero h1.decrypt');
  if ('IntersectionObserver' in window && !REDUCED) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { decrypt(e.target); io.unobserve(e.target); } });
    }, { threshold: 0.6 });
    heads.forEach(function (h) { io.observe(h); });
  }

  /* ------------------------------------------------------------ TOC highlight */
  var tocLinks = $$('.toc a');
  if (tocLinks.length && 'IntersectionObserver' in window) {
    var byId = {};
    tocLinks.forEach(function (a) { byId[decodeURIComponent(a.getAttribute('href').slice(1))] = a; });
    var tio = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting && byId[e.target.id]) {
          tocLinks.forEach(function (a) { a.classList.remove('active'); });
          byId[e.target.id].classList.add('active');
        }
      });
    }, { rootMargin: '0px 0px -70% 0px' });
    Object.keys(byId).forEach(function (id) { var h = document.getElementById(id); if (h) tio.observe(h); });
  }

  /* ------------------------------------------------------------ copy buttons */
  $$('.content pre:not(.mermaid)').forEach(function (pre) {
    if (!navigator.clipboard) return;
    var b = document.createElement('button');
    b.className = 'copy-btn'; b.type = 'button'; b.textContent = 'copy';
    b.addEventListener('click', function () {
      navigator.clipboard.writeText(pre.innerText.replace(/\ncopy$/, '')).then(function () {
        b.textContent = 'copied'; setTimeout(function () { b.textContent = 'copy'; }, 1200);
      });
    });
    pre.appendChild(b);
  });

  /* ------------------------------------------------------------ image zoom */
  var zoom = $('.zoom');
  $$('.content figure.image img').forEach(function (img) {
    img.addEventListener('click', function () { $('img', zoom).src = img.src; $('img', zoom).alt = img.alt; zoom.hidden = false; });
  });
  if (zoom) {
    zoom.addEventListener('click', function () { zoom.hidden = true; });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') zoom.hidden = true; });
  }

  /* ------------------------------------------------------------ audio visualizer */
  $$('figure.audio').forEach(function (fig) {
    var audio = $('audio', fig), canvas = $('canvas', fig);
    if (!audio || !canvas || !window.AudioContext && !window.webkitAudioContext) return;
    var ctx2d = canvas.getContext('2d'), actx, analyser, data, raf;
    var accent = getComputedStyle(fig).getPropertyValue('--accent').trim() || '#00e5ff';
    function size() { canvas.width = canvas.clientWidth * devicePixelRatio; canvas.height = canvas.clientHeight * devicePixelRatio; }
    function idle() {
      size(); ctx2d.clearRect(0, 0, canvas.width, canvas.height);
      ctx2d.strokeStyle = accent; ctx2d.globalAlpha = .5; ctx2d.lineWidth = devicePixelRatio;
      ctx2d.beginPath(); ctx2d.moveTo(0, canvas.height / 2); ctx2d.lineTo(canvas.width, canvas.height / 2); ctx2d.stroke();
    }
    function draw() {
      raf = requestAnimationFrame(draw);
      analyser.getByteFrequencyData(data);
      var w = canvas.width, h = canvas.height, bars = 48, bw = w / bars;
      ctx2d.clearRect(0, 0, w, h); ctx2d.globalAlpha = 1; ctx2d.fillStyle = accent;
      ctx2d.shadowColor = accent; ctx2d.shadowBlur = 8 * devicePixelRatio;
      for (var i = 0; i < bars; i++) {
        // spread bars over the lower ~2/3 of the spectrum, where music lives
        var v = data[Math.floor(Math.pow(i / bars, 1.6) * data.length * 0.66)] / 255;
        var bh = Math.max(2, v * h);
        ctx2d.fillRect(i * bw + 1, h - bh, bw - 2, bh);
      }
    }
    idle();
    audio.addEventListener('play', function () {
      if (REDUCED) return;
      try {
        if (!actx) {
          actx = new (window.AudioContext || window.webkitAudioContext)();
          analyser = actx.createAnalyser(); analyser.fftSize = 256;
          data = new Uint8Array(analyser.frequencyBinCount);
          actx.createMediaElementSource(audio).connect(analyser);
          analyser.connect(actx.destination);
        }
        if (actx.state === 'suspended') actx.resume();
        size(); draw();
      } catch (e) { /* cross-origin audio can't be analysed; the player still works */ }
    });
    audio.addEventListener('pause', function () { cancelAnimationFrame(raf); idle(); });
    audio.addEventListener('ended', function () { cancelAnimationFrame(raf); idle(); });
  });

  /* ------------------------------------------------------------ mermaid (on demand) */
  if (body.getAttribute('data-mermaid') === '1') {
    var s = document.createElement('script');
    s.src = ROOT + 'static/vendor/mermaid.min.js';
    s.onload = function () {
      var cs = getComputedStyle(body), v = function (n) { return cs.getPropertyValue(n).trim(); };
      window.mermaid.initialize({
        startOnLoad: false, theme: 'base', securityLevel: 'strict',
        themeVariables: {
          darkMode: true, background: v('--surface'), primaryColor: v('--surface-2'),
          primaryTextColor: v('--text'), primaryBorderColor: v('--accent'), lineColor: v('--accent'),
          secondaryColor: v('--surface'), tertiaryColor: v('--bg'), fontFamily: v('--font-head'),
          edgeLabelBackground: v('--surface'), clusterBkg: v('--surface'), clusterBorder: v('--border')
        }
      });
      window.mermaid.run({ querySelector: 'pre.mermaid' });
    };
    document.head.appendChild(s);
  }
})();
