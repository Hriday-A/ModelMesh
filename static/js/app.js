/* ModelMesh UI behaviour.
   Motion (https://motion.dev, formerly Framer Motion) drives the animations through its
   vanilla-JS API: animate, inView, scroll and stagger. Pages work without this file:
   everything that animates is visible by default, and nothing animates when the visitor
   prefers reduced motion. */
(function () {
  "use strict";

  var root = document.documentElement;
  var M = window.Motion;
  var motionOn = root.classList.contains("motion") && !!M;
  if (motionOn) { window.__mmMotion = true; } else { root.classList.remove("motion"); }
  var EASE = [0.16, 1, 0.3, 1];

  function $all(selector, scope) { return Array.prototype.slice.call((scope || document).querySelectorAll(selector)); }

  /* ---------- Sidebar drawer (small screens) ---------- */
  var sidebar = document.getElementById("sidebar");
  var openBtn = document.querySelector("[data-nav-open]");
  var backdrop = document.querySelector(".sidebar-backdrop");
  function setNav(open) {
    if (!sidebar || !openBtn) return;
    openBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      sidebar.setAttribute("data-open", "");
      if (backdrop) backdrop.hidden = false;
      var first = sidebar.querySelector("a, button");
      if (first) first.focus();
    } else {
      sidebar.removeAttribute("data-open");
      if (backdrop) backdrop.hidden = true;
    }
  }
  if (openBtn) openBtn.addEventListener("click", function () { setNav(true); });
  $all("[data-nav-close]").forEach(function (el) {
    el.addEventListener("click", function () { setNav(false); if (openBtn) openBtn.focus(); });
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && sidebar && sidebar.hasAttribute("data-open")) { setNav(false); openBtn.focus(); }
  });

  /* ---------- Public nav gets a glass background once the page scrolls ---------- */
  var publicNav = document.querySelector("[data-public-nav]");
  if (publicNav) {
    var onScroll = function () { publicNav.classList.toggle("scrolled", window.scrollY > 8); };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* ---------- Copy buttons: data-copy="<id of the element to copy>" ---------- */
  var live = document.createElement("div");
  live.className = "visually-hidden";
  live.setAttribute("role", "status");
  document.body.appendChild(live);
  $all("[data-copy]").forEach(function (button) {
    var label = button.querySelector("[data-copy-label]") || button;
    var original = label.textContent;
    button.addEventListener("click", function () {
      var source = document.getElementById(button.getAttribute("data-copy"));
      if (!source || !navigator.clipboard) return;
      navigator.clipboard.writeText(source.textContent.trim()).then(function () {
        button.classList.add("copied");
        label.textContent = "Copied";
        live.textContent = "Copied to the clipboard.";
        setTimeout(function () { button.classList.remove("copied"); label.textContent = original; }, 2000);
      });
    });
  });

  /* ---------- Forms that ask before submitting: data-confirm="question" ---------- */
  $all("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) event.preventDefault();
    });
  });

  /* ---------- Sliders show their value ---------- */
  $all('input[type="range"]').forEach(function (input) {
    var out = document.createElement("output");
    out.className = "range-value";
    out.setAttribute("for", input.id);
    out.textContent = input.value;
    input.insertAdjacentElement("afterend", out);
    input.addEventListener("input", function () { out.textContent = input.value; });
  });

  /* ---------- Playground: busy state, no double submits, Ctrl/Cmd+Enter to send ---------- */
  var pgForm = document.getElementById("playground-form");
  if (pgForm) {
    var sendBtn = document.getElementById("send-button");
    pgForm.addEventListener("submit", function () {
      if (sendBtn) {
        sendBtn.disabled = true;
        var text = sendBtn.querySelector("[data-send-label]");
        if (text) text.textContent = "Routing…";
      }
      pgForm.classList.add("is-routing");
      pgForm.setAttribute("aria-busy", "true");
      live.textContent = "Routing your prompt…";
    });
    var area = pgForm.querySelector("textarea");
    if (area) {
      area.addEventListener("keydown", function (event) {
        if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
          event.preventDefault();
          if (pgForm.requestSubmit) { pgForm.requestSubmit(); } else { pgForm.submit(); }
        }
      });
    }
  }

  if (!motionOn) return;

  /* ================= Motion ================= */
  var animate = M.animate, inView = M.inView, scroll = M.scroll, stagger = M.stagger;

  // Page entrance: header and first blocks rise in, one after another.
  var enter = $all("[data-enter]");
  if (enter.length) animate(enter, { opacity: [0, 1], y: [16, 0] }, { duration: 0.6, delay: stagger(0.07), ease: EASE });

  // Single elements fade up as they scroll into view.
  $all("[data-reveal]").forEach(function (el) {
    inView(el, function () {
      animate(el, { opacity: [0, 1], y: [28, 0] }, { duration: 0.75, ease: EASE });
    }, { amount: 0.15 });
  });

  // Groups: children follow each other in a short stagger.
  $all("[data-stagger]").forEach(function (group) {
    inView(group, function () {
      animate(Array.prototype.slice.call(group.children), { opacity: [0, 1], y: [20, 0], scale: [0.98, 1] }, { duration: 0.6, delay: stagger(0.08), ease: EASE });
    }, { amount: 0.12 });
  });

  // Bars grow from zero to their value (style="--v: 0-100"); data-bar="y" grows upwards.
  // Bars inside the same [data-bar-group] start together, one after another.
  $all("[data-bar]").forEach(function (bar) {
    var group = bar.closest("[data-bar-group]") || bar.parentElement;
    var index = Math.max(0, $all("[data-bar]", group).indexOf(bar));
    var v = parseFloat(getComputedStyle(bar).getPropertyValue("--v"));
    if (isNaN(v)) v = 100;
    var keyframes = bar.getAttribute("data-bar") === "y" ? { scaleY: [0, 1] } : { scaleX: [0, v / 100] };
    inView(group, function () {
      animate(bar, keyframes, { duration: 0.9, delay: 0.1 + index * 0.04, ease: EASE });
    }, { amount: 0.2 });
  });

  // Numbers count up once visible. The real value stays in a visually hidden twin for screen readers.
  $all("[data-count]").forEach(function (el) {
    var target = parseFloat(el.getAttribute("data-count"));
    if (isNaN(target)) return;
    var decimals = (el.getAttribute("data-count").split(".")[1] || "").length;
    var prefix = el.getAttribute("data-prefix") || "";
    var suffix = el.getAttribute("data-suffix") || "";
    var finalText = el.textContent;
    el.textContent = prefix + (0).toFixed(decimals) + suffix;
    inView(el, function () {
      animate(0, target, {
        duration: 1.4, ease: EASE,
        onUpdate: function (v) { el.textContent = prefix + v.toFixed(decimals) + suffix; },
        onComplete: function () { el.textContent = finalText; }
      });
    }, { amount: 0.6 });
  });

  // Landing: a thin reading-progress line, and a slow parallax on the hero as it scrolls away.
  var progress = document.querySelector(".scroll-progress");
  if (progress) scroll(animate(progress, { scaleX: [0, 1] }, { ease: "linear" }));
  var hero = document.querySelector(".hero");
  if (hero) {
    var glow = hero.querySelector(".hero-glow");
    var visual = hero.querySelector(".hero-visual");
    var heroScroll = { target: hero, offset: ["start start", "end start"] };
    if (glow) scroll(animate(glow, { y: [0, 160], opacity: [1, 0.3] }, { ease: "linear" }), heroScroll);
    if (visual) scroll(animate(visual, { y: [0, -36] }, { ease: "linear" }), heroScroll);
  }

  /* ---------- Hero demo: one prompt routed to three models (about 4 s, plays once) ---------- */
  var demo = document.querySelector("[data-demo]");
  if (demo) {
    var q = function (sel) { return demo.querySelector(sel); };
    var typedLines = $all("[data-typed]", demo);
    var lineTexts = typedLines.map(function (line) { return line.textContent; });
    var totalChars = lineTexts.join("").length;
    var typeTo = function (n) {
      typedLines.forEach(function (line, i) {
        var len = lineTexts[i].length;
        line.textContent = lineTexts[i].slice(0, Math.max(0, Math.min(len, n)));
        n -= len;
      });
    };
    var replay = document.querySelector("[data-demo-replay]");

    var play = function () {
      var bars = $all("[data-demo-bar]", demo);
      var pcts = $all("[data-demo-pct]", demo);
      // Reset to the starting state.
      animate($all(".wire-hot, .glow-ring, [data-demo-answer], [data-demo-chosen], .packet", demo), { opacity: 0 }, { duration: 0 });
      bars.forEach(function (bar) { animate(bar, { scaleX: 0 }, { duration: 0 }); });
      pcts.forEach(function (p) { p.textContent = "0%"; });
      typeTo(0);

      var t = 0;
      // 1. The prompt types itself.
      animate(0, totalChars, { duration: 1.0, ease: "linear", onUpdate: function (v) { typeTo(Math.round(v)); } });
      t += 1.05;
      // 2. A packet travels to the router.
      var pIn = q("[data-packet-in]");
      if (pIn) {
        animate(pIn, { opacity: [0, 1, 1, 0] }, { duration: 0.6, delay: t, times: [0, 0.1, 0.85, 1] });
        animate(pIn, { cx: [182, 246] }, { duration: 0.6, delay: t, ease: "easeInOut" });
      }
      animate(q(".wire-in-hot"), { opacity: [0, 1] }, { duration: 0.4, delay: t });
      t += 0.6;
      // 3. The router predicts each model's chance of a good answer.
      animate(q(".router-ring"), { opacity: [0, 1, 0.6] }, { duration: 0.8, delay: t });
      bars.forEach(function (bar, i) {
        var target = parseFloat(bar.getAttribute("data-demo-bar")) / 100;
        animate(bar, { scaleX: [0, target] }, { duration: 0.8, delay: t + 0.1 + i * 0.12, ease: EASE });
      });
      pcts.forEach(function (p, i) {
        var target = parseFloat(p.getAttribute("data-demo-pct"));
        animate(0, target, { duration: 0.8, delay: t + 0.1 + i * 0.12, ease: EASE, onUpdate: function (v) { p.textContent = Math.round(v) + "%"; } });
      });
      t += 1.15;
      // 4. The best balance wins: the packet goes to the chosen model.
      animate(q(".wire-out-hot"), { opacity: [0, 1] }, { duration: 0.4, delay: t });
      var pOut = q("[data-packet-out]");
      if (pOut) {
        animate(pOut, { opacity: [0, 1, 1, 0] }, { duration: 0.6, delay: t, times: [0, 0.1, 0.85, 1] });
        animate(pOut, { cx: [394, 458] }, { duration: 0.6, delay: t, ease: "easeInOut" });
      }
      animate($all("[data-demo-chosen], .chosen-ring", demo), { opacity: [0, 1] }, { duration: 0.5, delay: t + 0.45 });
      // 5. The answer arrives.
      animate(q("[data-demo-answer]"), { opacity: [0, 1], y: [10, 0] }, { duration: 0.6, delay: t + 0.8, ease: EASE });
    };

    inView(demo, function () { play(); }, { amount: 0.4 });
    if (replay) {
      replay.hidden = false;
      replay.addEventListener("click", play);
    }
  }
})();
