// Interactive Macro Research Workbench & Research Library controller for Track 02.
// Progressive enhancement: core data and charts remain readable without JS;
// when JS runs, hydrates interactive drawers, cycle alignment, and debt simulator from japanification_v2.json.
(function () {
  "use strict";

  var root = document.getElementById("jp-workbench");
  var isZh = document.documentElement.lang.indexOf("zh") === 0;
  var loc = isZh ? "zh" : "en";
  var v2Data = null;

  function pick(val) {
    if (val == null) return "";
    if (typeof val === "object" && !Array.isArray(val)) {
      if (val[loc] != null) return String(val[loc]);
      if (val.en != null) return String(val.en);
      if (val.zh != null) return String(val.zh);
      return "";
    }
    return String(val);
  }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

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

  // 2. Auto-open enclosing <details> on hash navigation (library & drawers)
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
  }
  openForHash(window.location.hash);
  window.addEventListener("hashchange", function () {
    openForHash(window.location.hash);
  });

  // 3. Copy shareable anchor link
  document.querySelectorAll("[data-copy-hash]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var hash = btn.getAttribute("data-copy-hash") || "";
      var url = window.location.origin + window.location.pathname + hash;
      var orig = btn.textContent;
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

  if (!root) return;

  // 4. Global Evidence Drawer
  var drawer = document.getElementById("jp-evidence-drawer");
  var backdrop = document.getElementById("jp-drawer-backdrop");
  var drawerEyebrow = document.getElementById("jp-drawer-eyebrow");
  var drawerTitle = document.getElementById("jp-drawer-title");
  var drawerBody = document.getElementById("jp-drawer-body");
  var drawerFoot = document.getElementById("jp-drawer-foot");
  var drawerClose = document.getElementById("jp-drawer-close");
  var lastTrigger = null;

  function closeDrawer() {
    if (!drawer) return;
    drawer.hidden = true;
    if (backdrop) backdrop.hidden = true;
    document.body.classList.remove("jp-drawer-open");
    if (lastTrigger && typeof lastTrigger.focus === "function") lastTrigger.focus();
  }

  function openDrawer(eyebrow, title, bodyHtml, footHtml, trigger) {
    if (!drawer) return;
    lastTrigger = trigger || document.activeElement;
    drawerEyebrow.textContent = eyebrow || "";
    drawerTitle.textContent = title || "";
    drawerBody.innerHTML = bodyHtml || "";
    drawerFoot.innerHTML = footHtml || "";
    drawer.hidden = false;
    if (backdrop) backdrop.hidden = false;
    document.body.classList.add("jp-drawer-open");
    if (drawerClose) drawerClose.focus();
  }

  if (drawerClose) drawerClose.addEventListener("click", closeDrawer);
  if (backdrop) backdrop.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", function (evt) {
    if (evt.key === "Escape" && drawer && !drawer.hidden) closeDrawer();
  });

  function renderListSection(heading, items) {
    if (!items || !items.length) return "";
    return '<div class="jp-dr-sec"><h4>' + esc(heading) + "</h4><ul>" +
      items.map(function (it) { return "<li>" + esc(pick(it)) + "</li>"; }).join("") +
      "</ul></div>";
  }

  function renderDrawerFor(kind, id, trigger) {
    if (!v2Data) return;
    var libLabel = isZh ? "在 Research Library 中查看原文 ›" : "Open full record in Research Library ›";

    if (kind === "metric") {
      var m = (v2Data.hero_metrics || []).find(function (x) { return x.id === id; });
      if (!m) return;
      var body =
        '<div class="jp-dr-kpi mono">' + esc(m.value) + '</div>' +
        '<p class="small muted">' + esc(pick(m.window)) + " · " + esc(pick(m.source)) + "</p>" +
        '<p>' + esc(pick(m.detail)) + "</p>";
      var foot = m.library_anchor ? '<a class="jp-subtle-link" href="' + esc(m.library_anchor) + '">' + esc(libLabel) + "</a>" : "";
      openDrawer(isZh ? "首屏核心指标" : "Hero Metric", pick(m.label), body, foot, trigger);
    } else if (kind === "hypothesis") {
      var h = (v2Data.hypotheses || []).find(function (x) { return x.id === id; });
      if (!h) return;
      var hBody =
        '<p><span class="jp-badge jp-badge--' + esc(h.status) + '">' + esc(pick(h.status_label)) + '</span> <span class="small muted mono">' + esc(h.updated_at || "") + "</span></p>" +
        "<p>" + esc(pick(h.summary)) + "</p>" +
        renderListSection(isZh ? "支持证据" : "Supporting evidence", h.evidence_for) +
        renderListSection(isZh ? "关键反证" : "Counterevidence", h.evidence_against) +
        '<div class="jp-dr-sec"><h4>' + esc(isZh ? "证伪条件" : "Falsification rule") + "</h4><p class=\"small\">" + esc(pick(h.falsification_rule)) + "</p></div>" +
        '<div class="jp-dr-sec"><h4>' + esc(isZh ? "口径边界" : "Methodological boundary") + "</h4><p class=\"small muted\">" + esc(pick(h.boundary)) + "</p></div>";
      var hFoot = h.library_anchor ? '<a class="jp-subtle-link" href="' + esc(h.library_anchor) + '">' + esc(libLabel) + "</a>" : "";
      openDrawer((isZh ? "核心研究命题 · " : "Hypothesis · ") + h.short_id, pick(h.title), hBody, hFoot, trigger);
    } else if (kind === "node") {
      var n = (v2Data.mechanism_nodes || []).find(function (x) { return x.id === id; });
      if (!n) return;
      var nBody =
        '<p><span class="jp-node-status">' + esc(pick(n.status_label)) + "</span></p>" +
        "<p>" + esc(pick(n.summary)) + "</p>" +
        renderListSection(isZh ? "支持信号" : "Supporting signals", n.evidence_for) +
        renderListSection(isZh ? "反证 / 缓冲" : "Counterevidence / Buffers", n.evidence_against);
      var nFoot = n.library_anchor ? '<a class="jp-subtle-link" href="' + esc(n.library_anchor) + '">' + esc(libLabel) + "</a>" : "";
      openDrawer((isZh ? "传导机制节点 · " : "Mechanism Node · ") + n.layer.toUpperCase(), pick(n.title), nBody, nFoot, trigger);
    } else if (kind === "industry") {
      var row = (v2Data.industry_matrix || []).find(function (x) { return x.id === id; });
      if (!row) return;
      var ch = row.chain || {};
      var chainHtml =
        '<div class="jp-dr-sec"><h4>' + esc(isZh ? "买方四步筛选链" : "Buy-Side 4-Step Chain") + "</h4>" +
        '<dl class="jp-dl">' +
        "<dt>" + esc(isZh ? "1. 需求增长" : "1. Demand") + "</dt><dd>" + esc(pick(ch.demand)) + "</dd>" +
        "<dt>" + esc(isZh ? "2. 价值创造" : "2. Value Creation") + "</dt><dd>" + esc(pick(ch.value_creation)) + "</dd>" +
        "<dt>" + esc(isZh ? "3. 利润捕获" : "3. Profit Capture") + "</dt><dd>" + esc(pick(ch.profit_capture)) + "</dd>" +
        "<dt>" + esc(isZh ? "4. 股东回报" : "4. Shareholder Return") + "</dt><dd>" + esc(pick(ch.shareholder_return)) + "</dd>" +
        "</dl></div>";
      var iBody =
        chainHtml +
        '<div class="jp-dr-sec"><h4>' + esc(isZh ? "日本标杆与反例" : "Japan Benchmarks & Counterexamples") + "</h4>" +
        '<p class="small"><strong>' + esc(isZh ? "标杆：" : "Benchmarks: ") + "</strong>" + esc(pick(row.jp_cases && row.jp_cases.benchmarks)) + "</p>" +
        '<p class="small"><strong>' + esc(isZh ? "反例：" : "Counterexamples: ") + "</strong>" + esc(pick(row.jp_cases && row.jp_cases.counterexamples)) + "</p></div>" +
        '<div class="jp-dr-sec"><h4>' + esc(isZh ? "中国映射观察" : "China Mapping") + "</h4><p class=\"small\">" + esc(pick(row.cn_mapping)) + "</p></div>" +
        '<div class="jp-dr-sec"><h4>' + esc(isZh ? "财务红线" : "Financial Red Flags") + "</h4><p class=\"small\">" + esc(pick(row.financial_red_flags)) + "</p></div>" +
        '<div class="jp-dr-sec"><h4>' + esc(isZh ? "撤回条件" : "Reconsider If") + "</h4><p class=\"small muted\">" + esc(pick(row.reconsider_if)) + "</p></div>";
      var iFoot = row.library_anchor ? '<a class="jp-subtle-link" href="' + esc(row.library_anchor) + '">' + esc(libLabel) + "</a>" : "";
      openDrawer(isZh ? "买方产业机会矩阵" : "Industry Opportunity Matrix", pick(row.sector), iBody, iFoot, trigger);
    }
  }

  root.addEventListener("click", function (evt) {
    var target = evt.target && evt.target.closest && evt.target.closest("[data-drawer-kind]");
    if (!target) return;
    renderDrawerFor(target.getAttribute("data-drawer-kind"), target.getAttribute("data-drawer-id"), target);
  });

  root.addEventListener("keydown", function (evt) {
    if (evt.key !== "Enter" && evt.key !== " ") return;
    var target = evt.target && evt.target.closest && evt.target.closest("tr[data-drawer-kind]");
    if (!target) return;
    evt.preventDefault();
    renderDrawerFor(target.getAttribute("data-drawer-kind"), target.getAttribute("data-drawer-id"), target);
  });

  // 5. Historical Cycle Explorer (tabs + calendar/post_peak alignment)
  var explorerState = { tab: "corporate_credit", align: "calendar" };

  function renderIndexedSvg(cy) {
    if (!cy || !cy.indexed_series) return "";
    var jp = cy.indexed_series.jp || [];
    var cn = cy.indexed_series.cn || [];
    var all = jp.concat(cn);
    if (!all.length) return "";
    var maxQ = Math.max.apply(null, all.map(function (p) { return p.q; }));
    var minY = Math.min.apply(null, all.map(function (p) { return p.y; }).concat([100]));
    var maxY = Math.max.apply(null, all.map(function (p) { return p.y; }).concat([100]));
    var padY = Math.max((maxY - minY) * 0.12, 4);
    minY = Math.floor(minY - padY);
    maxY = Math.ceil(maxY + padY);
    var W = 680, H = 240, L = 46, R = 20, T = 18, B = 32;
    function sx(q) { return L + (q / Math.max(maxQ, 1)) * (W - L - R); }
    function sy(y) { return T + ((maxY - y) / Math.max(maxY - minY, 1)) * (H - T - B); }
    function pathOf(pts) {
      return pts.map(function (p, i) {
        return (i === 0 ? "M" : "L") + sx(p.q).toFixed(1) + "," + sy(p.y).toFixed(1);
      }).join(" ");
    }
    var y100 = sy(100).toFixed(1);
    var jpLast = jp[jp.length - 1];
    var cnLast = cn[cn.length - 1];
    return (
      '<div class="jp-facet">' +
      '<div class="jp-facet-head"><strong>' + esc(pick(cy.tab_label)) + " · " + esc(isZh ? "起点标准化（起点 = 100）" : "Indexed to Window Start (Start = 100)") + "</strong></div>" +
      '<div class="jp-badge-row">' +
      '<span class="jp-legend-pill jp-s2">' + esc(isZh ? "中国" : "China") + ": <strong>" + cnLast.y.toFixed(1) + "</strong> (Q+" + cnLast.q + ")</span>" +
      '<span class="jp-legend-pill jp-s0">' + esc(isZh ? "日本" : "Japan") + ": <strong>" + jpLast.y.toFixed(1) + "</strong> (Q+" + jpLast.q + ")</span>" +
      "</div>" +
      '<svg class="chart jp-svg" viewBox="0 0 ' + W + " " + H + '" role="img">' +
      '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y100 + '" y2="' + y100 + '" stroke="var(--mr-hairline)" stroke-dasharray="4 3" />' +
      '<text x="' + (L - 6) + '" y="' + (Number(y100) + 4) + '" text-anchor="end" font-size="11" fill="var(--ink-3)">100</text>' +
      '<text x="' + (L - 6) + '" y="' + (T + 8) + '" text-anchor="end" font-size="11" fill="var(--ink-3)">' + maxY + "</text>" +
      '<text x="' + (L - 6) + '" y="' + (H - B) + '" text-anchor="end" font-size="11" fill="var(--ink-3)">' + minY + "</text>" +
      '<text x="' + L + '" y="' + (H - 8) + '" font-size="11" fill="var(--ink-3)">Q+0</text>' +
      '<text x="' + (W - R) + '" y="' + (H - 8) + '" text-anchor="end" font-size="11" fill="var(--ink-3)">Q+' + maxQ + "</text>" +
      '<path class="series jp-s0" fill="none" d="' + pathOf(jp) + '"/>' +
      '<path class="series jp-s2" fill="none" d="' + pathOf(cn) + '"/>' +
      '<circle class="end jp-s0" cx="' + sx(jpLast.q).toFixed(1) + '" cy="' + sy(jpLast.y).toFixed(1) + '" r="4"/>' +
      '<circle class="end jp-s2" cx="' + sx(cnLast.q).toFixed(1) + '" cy="' + sy(cnLast.y).toFixed(1) + '" r="4"/>' +
      "</svg>" +
      '<p class="small muted">' + esc(pick(cy.post_peak_note)) + "</p>" +
      "</div>"
    );
  }

  function updateExplorer() {
    var tabs = root.querySelectorAll("[data-cycle-tab]");
    var panels = root.querySelectorAll("[data-cycle-panel]");
    var alignBtns = root.querySelectorAll("[data-cycle-align]");
    var cy = v2Data && (v2Data.historical_cycles || []).find(function (x) { return x.id === explorerState.tab; });

    tabs.forEach(function (t) {
      var active = t.getAttribute("data-cycle-tab") === explorerState.tab;
      t.setAttribute("aria-selected", String(active));
      t.setAttribute("aria-pressed", String(active));
    });

    var supportsPostPeak = !cy || (cy.views_supported || []).indexOf("post_peak") !== -1;
    if (!supportsPostPeak && explorerState.align === "post_peak") {
      explorerState.align = "calendar";
    }
    alignBtns.forEach(function (b) {
      var mode = b.getAttribute("data-cycle-align");
      b.disabled = (mode === "post_peak" && !supportsPostPeak);
      b.setAttribute("aria-pressed", String(mode === explorerState.align));
    });

    panels.forEach(function (p) {
      var match = p.getAttribute("data-cycle-panel") === explorerState.tab;
      p.classList.toggle("jp-js-hidden", !match);
      p.hidden = !match;
      if (match) {
        p.querySelectorAll("[data-align-view]").forEach(function (sub) {
          var subMatch = sub.getAttribute("data-align-view") === explorerState.align;
          sub.classList.toggle("jp-js-hidden", !subMatch);
          sub.hidden = !subMatch;
          if (subMatch && sub.hasAttribute("data-indexed-chart") && cy) {
            sub.innerHTML = renderIndexedSvg(cy);
          }
        });
      }
    });

    if (cy) {
      var cnEl = root.querySelector("[data-cycle-cn]");
      var jpEl = root.querySelector("[data-cycle-jp]");
      var discEl = root.querySelector("[data-cycle-disclaimer]");
      if (cnEl) cnEl.textContent = pick(cy.latest_cn);
      if (jpEl) jpEl.textContent = pick(cy.latest_jp);
      if (discEl) {
        discEl.textContent = (explorerState.align === "post_peak" && cy.post_peak_note)
          ? pick(cy.post_peak_note) + " " + pick(cy.scope_disclaimer)
          : pick(cy.scope_disclaimer);
      }
    }
  }

  root.querySelectorAll("[data-cycle-tab]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      explorerState.tab = btn.getAttribute("data-cycle-tab") || "corporate_credit";
      updateExplorer();
    });
  });

  root.querySelectorAll("[data-cycle-align]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (btn.disabled) return;
      explorerState.align = btn.getAttribute("data-cycle-align") || "calendar";
      updateExplorer();
    });
  });

  // 6. Nominal Growth & Debt Burden Simulator
  var simBox = document.getElementById("wb-debt-simulator");
  function updateSimulator() {
    if (!simBox) return;
    var gReal = parseFloat(simBox.querySelector('[data-sim-input="g_real"]').value) / 100.0;
    var pi = parseFloat(simBox.querySelector('[data-sim-input="pi"]').value) / 100.0;
    var gDebt = parseFloat(simBox.querySelector('[data-sim-input="g_debt"]').value) / 100.0;

    var gNom = (1 + gReal) * (1 + pi) - 1;
    var debtT1 = 100.0 * ((1 + gDebt) / (1 + gNom));
    var delta = debtT1 - 100.0;

    simBox.querySelector('[data-sim-val="g_real"]').textContent = (gReal * 100).toFixed(1) + "%";
    simBox.querySelector('[data-sim-val="pi"]').textContent = (pi * 100).toFixed(1) + "%";
    simBox.querySelector('[data-sim-val="g_debt"]').textContent = (gDebt * 100).toFixed(1) + "%";

    simBox.querySelector('[data-sim-out="g_nom"]').textContent = (gNom >= 0 ? "+" : "") + (gNom * 100).toFixed(2) + "%";
    simBox.querySelector('[data-sim-out="debt_t1"]').textContent = debtT1.toFixed(2) + "%";
    simBox.querySelector('[data-sim-out="debt_delta"]').textContent = (delta >= 0 ? "+" : "") + delta.toFixed(2) + " pp";

    var bar = simBox.querySelector("[data-sim-bar]");
    var barLabel = simBox.querySelector("[data-sim-bar-label]");
    if (bar) bar.style.width = Math.min(Math.max((debtT1 / 150.0) * 100, 8), 100).toFixed(1) + "%";
    if (barLabel) barLabel.textContent = debtT1.toFixed(2) + "%";

    var verdictEl = simBox.querySelector("[data-sim-verdict]");
    if (verdictEl) {
      if (delta > 0.25) {
        verdictEl.textContent = isZh
          ? "名义债务增速高于名义 GDP 增速，引发被动加杠杆（一年后债务/GDP 上升 " + delta.toFixed(2) + " 个百分点）。"
          : "Nominal debt growth exceeds nominal GDP growth, causing passive releveraging (+" + delta.toFixed(2) + " pp in 1 year).";
      } else if (delta < -0.25) {
        verdictEl.textContent = isZh
          ? "名义 GDP 增速高于债务增速，名义增长消化存量杠杆（一年后债务/GDP 下降 " + Math.abs(delta).toFixed(2) + " 个百分点）。"
          : "Nominal GDP growth outpaces debt growth, organically reducing leverage (" + delta.toFixed(2) + " pp in 1 year).";
      } else {
        verdictEl.textContent = isZh
          ? "名义增速与债务增速大致匹配，宏观杠杆率基本走平。"
          : "Nominal GDP growth roughly matches debt growth; the debt-to-GDP ratio stays flat.";
      }
    }
  }

  if (simBox) {
    simBox.querySelectorAll("[data-sim-input]").forEach(function (inp) {
      inp.addEventListener("input", updateSimulator);
    });
    var resetBtn = simBox.querySelector("[data-sim-reset]");
    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        simBox.querySelector('[data-sim-input="g_real"]').value = "4.0";
        simBox.querySelector('[data-sim-input="pi"]').value = "-1.0";
        simBox.querySelector('[data-sim-input="g_debt"]').value = "6.0";
        updateSimulator();
      });
    }
    updateSimulator();
  }

  // 7. Industry Matrix Scenario Filter
  var matrixFilterBox = root.querySelector("[data-matrix-filters]");
  if (matrixFilterBox) {
    matrixFilterBox.querySelectorAll("[data-matrix-scenario]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var sc = btn.getAttribute("data-matrix-scenario") || "all";
        matrixFilterBox.querySelectorAll("[data-matrix-scenario]").forEach(function (b) {
          b.setAttribute("aria-pressed", String(b === btn));
        });
        root.querySelectorAll(".jp-matrix-row").forEach(function (tr) {
          var list = (tr.getAttribute("data-scenarios") || "").split(",");
          tr.hidden = !(sc === "all" || list.indexOf(sc) !== -1);
        });
      });
    });
  }

  // 8. Fetch japanification_v2.json to power Evidence Drawer & Explorer
  var v2Url = root.getAttribute("data-v2-url");
  if (v2Url && window.fetch) {
    window.fetch(v2Url).then(function (r) { return r.json(); }).then(function (data) {
      v2Data = data;
      updateExplorer();
    }).catch(function () {});
  }
})();
