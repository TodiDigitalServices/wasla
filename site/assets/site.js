/* Wasla website: theme, language, menu, tabs, copy buttons, table of contents, reveal animations. */
(function () {
  "use strict";
  var html = document.documentElement;
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  html.classList.add("reveal-ok");

  function store(key, value) { try { localStorage.setItem(key, value); } catch (e) {} }
  function read(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  /* ---------- Theme ---------- */
  var themeBtn = document.getElementById("theme");
  function setTheme(t, animate) {
    if (animate && !reduce) {
      html.classList.add("theme-anim");
      clearTimeout(setTheme.timer);
      setTheme.timer = setTimeout(function () { html.classList.remove("theme-anim"); }, 600);
    }
    html.dataset.theme = t;
    if (themeBtn) {
      themeBtn.textContent = t === "dark" ? "☀" : "☾";
      themeBtn.setAttribute("aria-label", t === "dark" ? "Switch to light mode" : "Switch to dark mode");
    }
    store("wasla-theme", t);
  }
  setTheme(read("wasla-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  if (themeBtn) themeBtn.addEventListener("click", function () { setTheme(html.dataset.theme === "dark" ? "light" : "dark", true); });

  /* ---------- Language ---------- */
  var langBtn = document.getElementById("lang");
  function setLang(l) {
    html.lang = l;
    html.dir = l === "ar" ? "rtl" : "ltr";
    var t = html.getAttribute(l === "ar" ? "data-title-ar" : "data-title-en");
    if (t) document.title = t;
    if (langBtn) langBtn.textContent = l === "ar" ? "English" : "العربية";
    store("wasla-lang", l);
    document.dispatchEvent(new CustomEvent("wasla:lang"));
  }
  setLang(read("wasla-lang") || ((navigator.language || "").indexOf("ar") === 0 ? "ar" : "en"));
  if (langBtn) langBtn.addEventListener("click", function () { setLang(html.lang === "ar" ? "en" : "ar"); });

  /* ---------- Header shadow on scroll ---------- */
  var top = document.querySelector("header.top");
  function onScroll() { if (top) top.classList.toggle("scrolled", window.scrollY > 8); }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* ---------- Mobile menu ---------- */
  var menuBtn = document.getElementById("menu"), scrim = document.getElementById("scrim");
  function setMenu(open) {
    document.body.classList.toggle("menu-open", open);
    if (menuBtn) menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (scrim) scrim.hidden = !open;
  }
  if (menuBtn) menuBtn.addEventListener("click", function () { setMenu(!document.body.classList.contains("menu-open")); });
  if (scrim) scrim.addEventListener("click", function () { setMenu(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") setMenu(false); });
  $$(".sidebar a").forEach(function (a) { a.addEventListener("click", function () { setMenu(false); }); });

  /* ---------- Active link (backup for the build-time marks) ---------- */
  var path = location.pathname.replace(/index\.html$/, "");
  $$(".sb-nav a").forEach(function (a) {
    if (a.getAttribute("href") === path) { a.classList.add("on"); a.setAttribute("aria-current", "page"); }
  });
  var activeSide = document.querySelector(".sb-nav a.on");
  if (activeSide && activeSide.scrollIntoView && window.innerWidth > 1060) {
    var sb = document.querySelector(".sidebar");
    if (sb) sb.scrollTop = Math.max(0, activeSide.offsetTop - sb.clientHeight / 2);
  }

  /* ---------- Sliding tab indicator ---------- */
  function moveInd(bar) {
    var ind = bar.querySelector(".ind"), on = bar.querySelector('[aria-selected="true"]');
    if (!ind || !on) return;
    ind.style.width = on.offsetWidth + "px";
    ind.style.height = on.offsetHeight + "px";
    ind.style.top = on.offsetTop + "px";
    ind.style.transform = "translateX(" + on.offsetLeft + "px)";
  }
  function indAll() { $$(".tabs, .ctabs").forEach(moveInd); }

  /* Home page tabs (.tabs + .panel) */
  $$(".tabs").forEach(function (tabs) {
    if (!tabs.querySelector(".ind")) {
      var ind = document.createElement("span"); ind.className = "ind"; ind.setAttribute("aria-hidden", "true");
      tabs.appendChild(ind);
    }
    tabs.classList.add("has-ind");
    tabs.addEventListener("click", function (e) {
      var t = e.target.closest(".tab"); if (!t) return;
      $$(".tab", tabs).forEach(function (x) { x.setAttribute("aria-selected", x === t ? "true" : "false"); });
      var scope = tabs.parentElement;
      $$(".panel", scope).forEach(function (p) {
        var on = p.dataset.panel === t.dataset.tab;
        p.classList.toggle("on", on);
        if (on) replayLines(p);
      });
      moveInd(tabs);
    });
  });

  /* Code tabs: tabs with the same key stay in sync on the page and across visits */
  function prefs() { try { return JSON.parse(read("wasla-code-pref") || "[]"); } catch (e) { return []; } }
  function selectCode(block, key) {
    var found = false;
    $$(".ctab", block).forEach(function (b) { if (b.dataset.key === key) found = true; });
    if (!found) return false;
    $$(".ctab", block).forEach(function (b) { b.setAttribute("aria-selected", b.dataset.key === key ? "true" : "false"); });
    $$(".ctpanel", block).forEach(function (p) { p.classList.toggle("on", p.dataset.key === key); });
    moveInd(block.querySelector(".ctabs"));
    return true;
  }
  $$(".codetabs").forEach(function (block) {
    var pref = prefs();
    for (var i = 0; i < pref.length; i++) { if (selectCode(block, pref[i])) break; }
    block.querySelector(".ctabs").addEventListener("click", function (e) {
      var t = e.target.closest(".ctab"); if (!t) return;
      var key = t.dataset.key, y = block.getBoundingClientRect().top;
      $$(".codetabs").forEach(function (b) { selectCode(b, key); });
      var p = prefs().filter(function (k) { return k !== key; }); p.unshift(key);
      store("wasla-code-pref", JSON.stringify(p.slice(0, 8)));
      window.scrollBy(0, block.getBoundingClientRect().top - y); /* keep the clicked block in place */
    });
  });
  indAll();
  window.addEventListener("resize", indAll);
  document.addEventListener("wasla:lang", function () { setTimeout(indAll, 30); buildToc(); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(indAll);

  /* ---------- Copy buttons ---------- */
  function codeText(scope) {
    var pre = scope.querySelector(".ctpanel.on pre") || scope.querySelector("pre");
    if (!pre) return "";
    var lines = $$(".ln", pre);
    return lines.length ? lines.map(function (l) { return l.textContent; }).join("\n") : pre.textContent;
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest(".copy"); if (!b) return;
    var box = b.closest(".install"), text;
    if (box) text = box.querySelector("code").textContent;
    else text = codeText(b.closest(".code"));
    var done = function () {
      var old = b.dataset.label || b.textContent; b.dataset.label = old;
      b.textContent = "✓ Copied"; b.classList.add("done");
      setTimeout(function () { b.textContent = old; b.classList.remove("done"); }, 1400);
    };
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done, fallback);
    else fallback();
    function fallback() {
      var ta = document.createElement("textarea"); ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); done(); } catch (err) {}
      document.body.removeChild(ta);
    }
  });

  /* ---------- Table of contents with scroll spy ---------- */
  var tocList = document.getElementById("toc"), spy;
  function buildToc() {
    if (!tocList) return;
    var heads = $$(".doc-content h2[id], .doc-content h3[id]");
    tocList.innerHTML = "";
    heads.forEach(function (h) {
      var li = document.createElement("li"), a = document.createElement("a"), clone = h.cloneNode(true);
      $$(".anchor", clone).forEach(function (x) { x.remove(); });
      li.className = h.tagName.toLowerCase();
      a.href = "#" + h.id;
      a.innerHTML = clone.innerHTML;
      li.appendChild(a); tocList.appendChild(li);
    });
    var toc = tocList.closest(".toc");
    if (toc) toc.classList.toggle("empty", heads.length < 2);
    if (spy) spy.disconnect();
    if (!("IntersectionObserver" in window) || !heads.length) return;
    var links = $$("a", tocList);
    var visible = {};
    spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { visible[en.target.id] = en.isIntersecting; });
      var current = null;
      for (var i = 0; i < heads.length; i++) {
        if (visible[heads[i].id]) { current = heads[i].id; break; }
        if (heads[i].getBoundingClientRect().top < 120) current = heads[i].id;
      }
      links.forEach(function (l) { l.classList.toggle("on", l.getAttribute("href") === "#" + current); });
    }, { rootMargin: "-90px 0px -60% 0px" });
    heads.forEach(function (h) { spy.observe(h); });
  }
  buildToc();

  /* ---------- Scroll reveal with stagger ---------- */
  var auto = ".doc-content > p, .doc-content > ul, .doc-content > ol, .doc-content > .callout, .doc-content > .tablewrap, " +
    ".doc-content > h2, .doc-content > .grid, .doc-content > .flow, .doc-content > .flow-steps, .doc-content > details, " +
    ".doc-content > .release, .card, .stat, .route > div, section h2, section .sub, .panel, .tablewrap, .faq details, .todi-band";
  $$(auto).forEach(function (el) { if (!el.closest(".hero")) el.classList.add("reveal"); });
  /* stagger siblings in grids */
  $$(".grid, .stats, .route, .flow-steps").forEach(function (g) {
    Array.prototype.forEach.call(g.children, function (c, i) { c.style.setProperty("--d", Math.min(i, 8)); });
  });
  function replayLines(scope) {
    if (reduce) return;
    $$(".code.reveal.in", scope).forEach(function (c) {
      c.classList.remove("in"); void c.offsetWidth; c.classList.add("in");
    });
  }
  var reveals = $$(".reveal");
  if (reduce || !("IntersectionObserver" in window)) {
    reveals.forEach(function (el) { el.classList.add("in"); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    reveals.forEach(function (el) { io.observe(el); });
  }

  /* ---------- Animated counters ---------- */
  var counters = $$("[data-count]");
  function runCounter(el) {
    var end = parseFloat(el.dataset.count), start = null, dur = 1400;
    if (reduce) { el.textContent = el.dataset.count + (el.dataset.suffix || ""); return; }
    function step(ts) {
      if (start === null) start = ts;
      var p = Math.min(1, (ts - start) / dur), eased = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(end * eased) + (el.dataset.suffix || "");
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }
  if (counters.length) {
    if (!("IntersectionObserver" in window)) counters.forEach(runCounter);
    else {
      var co = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) { if (en.isIntersecting) { runCounter(en.target); co.unobserve(en.target); } });
      }, { threshold: 0.5 });
      counters.forEach(function (c) { c.textContent = "0" + (c.dataset.suffix || ""); co.observe(c); });
    }
  }

  /* ---------- Card glow follows the pointer ---------- */
  if (!reduce && matchMedia("(hover: hover)").matches) {
    document.addEventListener("pointermove", function (e) {
      var card = e.target.closest && e.target.closest(".card");
      if (!card) return;
      var r = card.getBoundingClientRect();
      card.style.setProperty("--mx", (e.clientX - r.left) + "px");
      card.style.setProperty("--my", (e.clientY - r.top) + "px");
    }, { passive: true });
  }
})();
