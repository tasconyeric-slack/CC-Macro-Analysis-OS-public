// Progressive enhancement for Track 02 — China Japanification Monitor.
// All core content, tables, charts, drawers (<details>), and evidence remain readable with JS disabled.
(function () {
  "use strict";

  // 1. Chart 1 view switcher (nominal local currency vs % of GDP)
  document.querySelectorAll("[data-credit-chart]").forEach(function (box) {
    var btns = box.querySelectorAll("[data-credit-view]");
    var panels = box.querySelectorAll("[data-credit-panel]");
    function setView(view) {
      btns.forEach(function (b) {
        b.setAttribute("aria-pressed", String(b.getAttribute("data-credit-view") === view));
      });
      panels.forEach(function (p) {
        var match = p.getAttribute("data-credit-panel") === view;
        p.classList.toggle("jp-js-hidden", !match);
        p.hidden = !match;
      });
    }
    setView("nominal");
    btns.forEach(function (b) {
      b.addEventListener("click", function () {
        setView(b.getAttribute("data-credit-view"));
      });
    });
  });

  // 2. Buy-side combinable scenario × industry filter
  var filterBar = document.querySelector("[data-buyside-filters]");
  var themeList = document.querySelector("[data-theme-list]");
  var state = { scenario: "all", industry: "all" };

  function applyFilters() {
    if (!filterBar || !themeList) return;
    var cards = themeList.querySelectorAll(".jp-theme-card");
    var visible = 0;
    cards.forEach(function (card) {
      var scs = (card.getAttribute("data-scenarios") || "").split(",").filter(Boolean);
      var ind = card.getAttribute("data-industry") || "";
      var okSc = state.scenario === "all" || scs.indexOf(state.scenario) !== -1;
      var okInd = state.industry === "all" || ind === state.industry;
      var show = okSc && okInd;
      card.hidden = !show;
      if (show) visible += 1;
    });
    filterBar.querySelectorAll("[data-filter-scenario]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-filter-scenario") === state.scenario));
    });
    filterBar.querySelectorAll("[data-filter-industry]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-filter-industry") === state.industry));
    });
    var emptyEl = document.querySelector("[data-filter-empty]");
    if (emptyEl) emptyEl.hidden = visible > 0;
    var countEl = filterBar.querySelector("[data-filter-count]");
    if (countEl) {
      var isZh = document.documentElement.lang.indexOf("zh") === 0;
      countEl.textContent = isZh
        ? "当前显示 " + visible + " / " + cards.length + " 条主线"
        : "Showing " + visible + " of " + cards.length + " themes";
    }
  }

  if (filterBar) {
    filterBar.querySelectorAll("[data-filter-scenario]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.scenario = b.getAttribute("data-filter-scenario") || "all";
        applyFilters();
      });
    });
    filterBar.querySelectorAll("[data-filter-industry]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.industry = b.getAttribute("data-filter-industry") || "all";
        applyFilters();
      });
    });
  }

  // Scenario card -> jump to Section 04 and pre-filter by scenario
  document.querySelectorAll("[data-jump-scenario]").forEach(function (link) {
    link.addEventListener("click", function () {
      var sc = link.getAttribute("data-jump-scenario");
      if (sc) {
        state.scenario = sc;
        state.industry = "all";
        applyFilters();
      }
    });
  });

  // 3. Auto-open enclosing <details> on hash navigation (evidence library & theme drawers)
  function openForHash(hash) {
    if (!hash || hash.length < 2) return;
    var id = decodeURIComponent(hash.slice(1));
    var el = document.getElementById(id);
    if (!el) return;
    var cur = el;
    while (cur) {
      if (cur.tagName === "DETAILS") cur.open = true;
      cur = cur.parentElement;
    }
    var innerDrawer = el.querySelector && el.querySelector("details.jp-drawer");
    if (innerDrawer && id.indexOf("theme-") === 0) innerDrawer.open = true;
    // Ensure filtered-out theme becomes visible if deep-linked
    if (el.classList && el.classList.contains("jp-theme-card") && el.hidden) {
      state.scenario = "all";
      state.industry = "all";
      applyFilters();
    }
  }

  openForHash(window.location.hash);
  window.addEventListener("hashchange", function () {
    openForHash(window.location.hash);
  });

  // 4. Keyboard Escape closes an open theme drawer when focus is inside it
  document.addEventListener("keydown", function (evt) {
    if (evt.key !== "Escape") return;
    var active = document.activeElement;
    var drawer = active && active.closest && active.closest("details.jp-drawer[open]");
    if (drawer) {
      drawer.open = false;
      var sum = drawer.querySelector("summary");
      if (sum) sum.focus();
    }
  });

  // 5. Copy shareable anchor link
  document.querySelectorAll("[data-copy-hash]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var hash = btn.getAttribute("data-copy-hash") || "";
      var url = window.location.origin + window.location.pathname + hash;
      var orig = btn.textContent;
      var isZh = document.documentElement.lang.indexOf("zh") === 0;
      var doneText = isZh ? "已复制" : "Copied";
      if (history.replaceState) history.replaceState(null, "", hash);
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function () {
          btn.textContent = doneText;
          setTimeout(function () { btn.textContent = orig; }, 1600);
        }).catch(function () {});
      }
    });
  });
})();
