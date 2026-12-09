/* Track 02 v3 — Interactive Research Chart Engine, Living Cohort Tracker & Evidence Drawer
   Zero external dependencies; progressive enhancement over server-rendered Masonry Red SVGs. */
(function () {
  "use strict";

  var app = document.getElementById("jp-app");
  if (!app) return;

  var LOC = app.getAttribute("data-locale") || "zh";
  var BUNDLE_URL = app.getAttribute("data-bundle-url");
  var BUNDLE = null;
  var CHARTS_BY_ID = {};
  var ACTIVE_VIEWS = {};
  var HIDDEN_SERIES = {};

  var STYLE_MAP = {
    "cn-primary": "jp-s-cn1",
    "cn-secondary": "jp-s-cn2",
    "jp-primary": "jp-s-jp1",
    "jp-secondary": "jp-s-jp2",
    "accent-warn": "jp-s-warn"
  };

  function pick(v) {
    if (v == null) return "";
    if (typeof v === "object" && !Array.isArray(v)) {
      return v[LOC] != null ? String(v[LOC]) : String(v.zh != null ? v.zh : (v.en || ""));
    }
    return String(v);
  }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function niceTicks(lo, hi, count) {
    if (lo === hi) { lo -= 1; hi += 1; }
    var span = hi - lo;
    var step = Math.pow(10, Math.floor(Math.log10(span / Math.max(count - 1, 1))));
    var err = (span / Math.max(count - 1, 1)) / step;
    if (err >= 7.5) step *= 10;
    else if (err >= 3.5) step *= 5;
    else if (err >= 1.5) step *= 2;
    var y0 = Math.floor(lo / step) * step;
    var y1 = Math.ceil(hi / step) * step;
    var ticks = [];
    for (var v = y0; v <= y1 + step * 0.25; v += step) {
      ticks.push(Math.round(v * 1e6) / 1e6);
    }
    return { lo: y0, hi: y1, ticks: ticks };
  }

  function fmtVal(v, unit) {
    if (v == null || isNaN(v)) return "—";
    var s = Math.abs(v) >= 1000 ? Math.round(v).toLocaleString("en-US")
      : (Math.abs(v) >= 100 ? v.toFixed(1) : Number(v.toFixed(2)).toString());
    if (unit === "%") return s + "%";
    if (unit === "x") return s + "x";
    return s;
  }

  /* ================= SVG RENDERER (6 CHART TYPES) ================= */
  function renderViewSvg(view, chartId, width, height) {
    var hidden = HIDDEN_SERIES[chartId + ":" + view.id] || {};
    var ctype = view.chart_type || "line";
    if (ctype === "hbar") return renderHBar(view, width, Math.max(height, 290));
    if (ctype === "scatter") return renderScatter(view, width, Math.max(height, 340));
    if (ctype === "bar_line" || ctype === "grouped_bar") return renderBarLine(view, hidden, width, height);
    if (ctype === "dual_line") return renderDualLine(view, hidden, width, height);
    return renderLine(view, hidden, width, height);
  }

  function renderLine(view, hidden, width, height) {
    var padL = 56, padR = 22, padT = 22, padB = 42;
    var pw = width - padL - padR, ph = height - padT - padB;
    var series = (view.series || []).filter(function (s) { return !hidden[s.id]; });
    var yUnit = pick(view.y_unit || "");
    var xMode = view.x_mode || "numeric";
    var allY = [];
    series.forEach(function (s) { (s.points || []).forEach(function (p) { if (p.y != null) allY.push(p.y); }); });
    (view.ref_lines || []).forEach(function (r) { allY.push(r.y); });
    if (!allY.length) return { html: "", meta: null };

    var yt = niceTicks(Math.min.apply(null, allY), Math.max.apply(null, allY), 5);
    function sy(v) { return padT + ph - (v - yt.lo) / Math.max(yt.hi - yt.lo, 1e-6) * ph; }

    var sx, xTicks = [], cats = [];
    if (xMode === "numeric") {
      var allX = [];
      (view.series || []).forEach(function (s) { (s.points || []).forEach(function (p) { allX.push(Number(p.x)); }); });
      var xlo = Math.min.apply(null, allX), xhi = Math.max.apply(null, allX);
      if (xhi === xlo) xhi = xlo + 1;
      sx = function (v) { return padL + (Number(v) - xlo) / (xhi - xlo) * pw; };
      var xt = niceTicks(xlo, xhi, 7);
      xt.ticks.forEach(function (t) {
        if (t >= xlo - 0.01 && t <= xhi + 0.01) {
          var lbl = (xlo < 0 && xhi < 100) ? (t === 0 ? "T=0" : ("T" + (t > 0 ? "+" : "") + Math.round(t))) : String(Math.round(t));
          xTicks.push([sx(t), lbl]);
        }
      });
    } else {
      (view.series || []).forEach(function (s) {
        (s.points || []).forEach(function (p) {
          var k = (LOC === "en" && p.x_en) ? p.x_en : String(p.x);
          if (cats.indexOf(k) === -1) cats.push(k);
        });
      });
      var n = Math.max(cats.length - 1, 1);
      sx = function (v) { return padL + (Math.max(cats.indexOf(String(v)), 0) / n) * pw; };
      var step = Math.max(1, Math.floor(cats.length / 7));
      for (var i = 0; i < cats.length; i += step) xTicks.push([sx(cats[i]), cats[i]]);
      if (cats.length && (cats.length - 1) % step !== 0) xTicks.push([sx(cats[cats.length - 1]), cats[cats.length - 1]]);
    }

    var p = ['<svg class="chart jp-svg" viewBox="0 0 ' + width + " " + height + '" role="img">'];
    yt.ticks.forEach(function (v) {
      var yy = sy(v);
      p.push('<line class="jp-grid" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt" x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end">' + esc(fmtVal(v, (yUnit === "%" || yUnit === "x") ? yUnit : "")) + "</text>");
    });
    if (view.gap_band && xMode === "numeric") {
      var gx1 = sx(view.gap_band.x1), gx2 = sx(view.gap_band.x2);
      p.push('<rect class="jp-gap-band" x="' + gx1.toFixed(1) + '" y="' + padT + '" width="' + Math.max(gx2 - gx1, 4).toFixed(1) + '" height="' + ph.toFixed(1) + '"/>');
      p.push('<text class="jp-anno-txt" x="' + ((gx1 + gx2) / 2).toFixed(1) + '" y="' + (padT + 14) + '" text-anchor="middle">' + esc(pick(view.gap_band.label)) + "</text>");
    }
    (view.ref_lines || []).forEach(function (r) {
      var ry = sy(r.y);
      p.push('<line class="jp-ref-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + ry.toFixed(1) + '" y2="' + ry.toFixed(1) + '"/>');
      if (r.label) p.push('<text class="jp-anno-txt" x="' + (width - padR - 4) + '" y="' + (ry - 5).toFixed(1) + '" text-anchor="end">' + esc(pick(r.label)) + "</text>");
    });
    (view.v_lines || []).forEach(function (vl) {
      if (xMode === "numeric") {
        var vx = sx(vl.x);
        if (vx >= padL && vx <= width - padR) {
          p.push('<line class="jp-v-line" x1="' + vx.toFixed(1) + '" x2="' + vx.toFixed(1) + '" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '"/>');
          p.push('<text class="jp-anno-txt" x="' + vx.toFixed(1) + '" y="' + (padT - 7) + '" text-anchor="middle">' + esc(pick(vl.label)) + "</text>");
        }
      }
    });
    p.push('<line class="jp-axis-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + (padT + ph).toFixed(1) + '" y2="' + (padT + ph).toFixed(1) + '"/>');
    xTicks.forEach(function (t) {
      p.push('<text class="jp-axis-txt" x="' + t[0].toFixed(1) + '" y="' + (padT + ph + 18).toFixed(1) + '" text-anchor="middle">' + esc(t[1]) + "</text>");
    });

    var hoverCols = {};
    series.forEach(function (s) {
      var cls = STYLE_MAP[s.style] || "jp-s-cn1";
      var pts = s.points || [];
      if (!pts.length) return;
      var d = pts.map(function (pt, idx) {
        var xk = (LOC === "en" && pt.x_en) ? pt.x_en : pt.x;
        var cx = sx(xk), cy = sy(pt.y);
        var key = String(xk);
        if (!hoverCols[key]) hoverCols[key] = { cx: cx, xLabel: key, rows: [] };
        hoverCols[key].rows.push({ name: pick(s.name), val: fmtVal(pt.y, yUnit === "%" ? "%" : ""), cal: pt.cal || "" });
        return (idx === 0 ? "M" : "L") + cx.toFixed(1) + "," + cy.toFixed(1);
      }).join(" ");
      var last = pts[pts.length - 1];
      var lx = sx((LOC === "en" && last.x_en) ? last.x_en : last.x), ly = sy(last.y);
      p.push('<path class="jp-line ' + cls + '" d="' + d + '"/>');
      p.push('<circle class="jp-dot ' + cls + '" cx="' + lx.toFixed(1) + '" cy="' + ly.toFixed(1) + '" r="3.5"/>');
    });

    if (yUnit && yUnit !== "%" && yUnit !== "x") {
      p.push('<text class="jp-unit-txt" x="' + padL + '" y="' + (padT - 7) + '">' + esc(yUnit) + "</text>");
    }
    p.push('<line class="jp-cross" x1="0" x2="0" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '" visibility="hidden"/>');
    p.push("</svg>");

    var cols = Object.keys(hoverCols).map(function (k) { return hoverCols[k]; }).sort(function (a, b) { return a.cx - b.cx; });
    return { html: p.join(""), meta: { cols: cols, xMode: xMode } };
  }

  function renderDualLine(view, hidden, width, height) {
    var padL = 54, padR = 54, padT = 24, padB = 42;
    var pw = width - padL - padR, ph = height - padT - padB;
    var series = (view.series || []).filter(function (s) { return !hidden[s.id]; });
    var y1Unit = pick(view.y_unit || ""), y2Unit = pick(view.y2_unit || "");
    var xMode = view.x_mode || "numeric";

    var y1v = [], y2v = [];
    series.forEach(function (s) {
      (s.points || []).forEach(function (pt) {
        if (s.axis === "right") y2v.push(pt.y); else y1v.push(pt.y);
      });
    });
    if (!y1v.length) y1v = [0, 1];
    if (!y2v.length) y2v = [0, 1];
    var yt1 = niceTicks(Math.min.apply(null, y1v), Math.max.apply(null, y1v), 5);
    var yt2 = niceTicks(Math.min.apply(null, y2v), Math.max.apply(null, y2v), 5);
    function sy1(v) { return padT + ph - (v - yt1.lo) / Math.max(yt1.hi - yt1.lo, 1e-6) * ph; }
    function sy2(v) { return padT + ph - (v - yt2.lo) / Math.max(yt2.hi - yt2.lo, 1e-6) * ph; }

    var sx, xTicks = [], cats = [];
    if (xMode === "numeric") {
      var allX = [];
      (view.series || []).forEach(function (s) { (s.points || []).forEach(function (pt) { allX.push(Number(pt.x)); }); });
      var xlo = Math.min.apply(null, allX), xhi = Math.max.apply(null, allX);
      sx = function (v) { return padL + (Number(v) - xlo) / Math.max(xhi - xlo, 1e-6) * pw; };
      niceTicks(xlo, xhi, 7).ticks.forEach(function (t) {
        if (t >= xlo - 0.01 && t <= xhi + 0.01) xTicks.push([sx(t), t === 0 ? "T=0" : ("T" + (t > 0 ? "+" : "") + Math.round(t))]);
      });
    } else {
      (view.series || []).forEach(function (s) { (s.points || []).forEach(function (pt) { if (cats.indexOf(String(pt.x)) === -1) cats.push(String(pt.x)); }); });
      var n = Math.max(cats.length - 1, 1);
      sx = function (v) { return padL + (Math.max(cats.indexOf(String(v)), 0) / n) * pw; };
      var step = Math.max(1, Math.floor(cats.length / 7));
      for (var i = 0; i < cats.length; i += step) xTicks.push([sx(cats[i]), cats[i]]);
    }

    var p = ['<svg class="chart jp-svg" viewBox="0 0 ' + width + " " + height + '" role="img">'];
    yt1.ticks.forEach(function (v) {
      var yy = sy1(v);
      p.push('<line class="jp-grid" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt" x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end">' + esc(fmtVal(v)) + "</text>");
    });
    yt2.ticks.forEach(function (v) {
      var yy = sy2(v);
      p.push('<text class="jp-axis-txt jp-axis-r" x="' + (width - padR + 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="start">' + esc(fmtVal(v)) + "</text>");
    });
    (view.v_lines || []).forEach(function (vl) {
      if (xMode === "numeric") {
        var vx = sx(vl.x);
        p.push('<line class="jp-v-line" x1="' + vx.toFixed(1) + '" x2="' + vx.toFixed(1) + '" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '"/>');
        p.push('<text class="jp-anno-txt" x="' + vx.toFixed(1) + '" y="' + (padT - 7) + '" text-anchor="middle">' + esc(pick(vl.label)) + "</text>");
      }
    });
    p.push('<line class="jp-axis-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + (padT + ph).toFixed(1) + '" y2="' + (padT + ph).toFixed(1) + '"/>');
    xTicks.forEach(function (t) { p.push('<text class="jp-axis-txt" x="' + t[0].toFixed(1) + '" y="' + (padT + ph + 18).toFixed(1) + '" text-anchor="middle">' + esc(t[1]) + "</text>"); });

    var hoverCols = {};
    series.forEach(function (s) {
      var cls = STYLE_MAP[s.style] || "jp-s-cn1";
      var fy = s.axis === "right" ? sy2 : sy1;
      var pts = s.points || [];
      if (!pts.length) return;
      var d = pts.map(function (pt, idx) {
        var cx = sx(pt.x), cy = fy(pt.y), key = String(pt.x);
        if (!hoverCols[key]) hoverCols[key] = { cx: cx, xLabel: key, rows: [] };
        hoverCols[key].rows.push({ name: pick(s.name), val: fmtVal(pt.y), cal: pt.cal || "" });
        return (idx === 0 ? "M" : "L") + cx.toFixed(1) + "," + cy.toFixed(1);
      }).join(" ");
      var last = pts[pts.length - 1];
      p.push('<path class="jp-line ' + cls + '" d="' + d + '"/>');
      p.push('<circle class="jp-dot ' + cls + '" cx="' + sx(last.x).toFixed(1) + '" cy="' + fy(last.y).toFixed(1) + '" r="3.5"/>');
    });

    p.push('<text class="jp-unit-txt" x="' + padL + '" y="' + (padT - 7) + '">' + esc(y1Unit) + "</text>");
    p.push('<text class="jp-unit-txt jp-axis-r" x="' + (width - padR) + '" y="' + (padT - 7) + '" text-anchor="end">' + esc(y2Unit) + "</text>");
    p.push('<line class="jp-cross" x1="0" x2="0" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '" visibility="hidden"/>');
    p.push("</svg>");
    var cols = Object.keys(hoverCols).map(function (k) { return hoverCols[k]; }).sort(function (a, b) { return a.cx - b.cx; });
    return { html: p.join(""), meta: { cols: cols, xMode: xMode } };
  }

  function renderBarLine(view, hidden, width, height) {
    var padL = 56, padR = 22, padT = 24, padB = 52;
    var pw = width - padL - padR, ph = height - padT - padB;
    var series = (view.series || []).filter(function (s) { return !hidden[s.id]; });
    var yUnit = pick(view.y_unit || "");
    var cats = [];
    (view.series || []).forEach(function (s) {
      (s.points || []).forEach(function (pt) {
        var lbl = (LOC === "en" && pt.x_en) ? pt.x_en : String(pt.x);
        if (cats.indexOf(lbl) === -1) cats.push(lbl);
      });
    });
    if (!cats.length) return { html: "", meta: null };
    var allY = [0];
    series.forEach(function (s) { (s.points || []).forEach(function (pt) { allY.push(pt.y); }); });
    var yt = niceTicks(Math.min.apply(null, allY), Math.max.apply(null, allY), 5);
    function sy(v) { return padT + ph - (v - yt.lo) / Math.max(yt.hi - yt.lo, 1e-6) * ph; }
    var y0 = sy(0), slotW = pw / cats.length;
    var bars = series.filter(function (s) { return (s.kind || "bar") === "bar"; });
    var lines = series.filter(function (s) { return s.kind === "line"; });
    var bw = Math.min(22, (slotW * 0.72) / Math.max(bars.length, 1));

    var p = ['<svg class="chart jp-svg" viewBox="0 0 ' + width + " " + height + '" role="img">'];
    yt.ticks.forEach(function (v) {
      var yy = sy(v);
      p.push('<line class="jp-grid" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt" x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end">' + esc(fmtVal(v, yUnit === "%" ? "%" : "")) + "</text>");
    });
    p.push('<line class="jp-ref-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + y0.toFixed(1) + '" y2="' + y0.toFixed(1) + '"/>');

    var hoverCols = cats.map(function (c, ci) { return { cx: padL + (ci + 0.5) * slotW, xLabel: c, rows: [] }; });
    bars.forEach(function (s, bi) {
      var cls = STYLE_MAP[s.style] || "jp-s-cn1";
      var map = {};
      (s.points || []).forEach(function (pt) { map[(LOC === "en" && pt.x_en) ? pt.x_en : String(pt.x)] = pt.y; });
      var off = (bi - (bars.length - 1) / 2) * (bw + 2);
      cats.forEach(function (c, ci) {
        if (map[c] == null) return;
        var v = map[c], cx = padL + (ci + 0.5) * slotW + off - bw / 2, yv = sy(v);
        var top = v >= 0 ? yv : y0, bh = Math.max(Math.abs(y0 - yv), 1.5);
        p.push('<rect class="jp-bar ' + cls + '" x="' + cx.toFixed(1) + '" y="' + top.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="3"/>');
        hoverCols[ci].rows.push({ name: pick(s.name), val: fmtVal(v, yUnit === "%" ? "%" : ""), cal: "" });
      });
    });
    lines.forEach(function (s) {
      var cls = STYLE_MAP[s.style] || "jp-s-cn1";
      var map = {};
      (s.points || []).forEach(function (pt) { map[(LOC === "en" && pt.x_en) ? pt.x_en : String(pt.x)] = pt.y; });
      var coords = [];
      cats.forEach(function (c, ci) {
        if (map[c] == null) return;
        coords.push([padL + (ci + 0.5) * slotW, sy(map[c])]);
        hoverCols[ci].rows.push({ name: pick(s.name), val: fmtVal(map[c], yUnit === "%" ? "%" : ""), cal: "" });
      });
      if (coords.length) {
        var d = coords.map(function (xy, i) { return (i === 0 ? "M" : "L") + xy[0].toFixed(1) + "," + xy[1].toFixed(1); }).join(" ");
        p.push('<path class="jp-line ' + cls + '" d="' + d + '"/>');
        coords.forEach(function (xy) { p.push('<circle class="jp-dot ' + cls + '" cx="' + xy[0].toFixed(1) + '" cy="' + xy[1].toFixed(1) + '" r="3"/>'); });
      }
    });

    var step = Math.max(1, Math.floor(cats.length / 8));
    cats.forEach(function (c, ci) {
      if (ci % step === 0 || ci === cats.length - 1) {
        var lbl = c.length > 13 ? c.slice(0, 12) + "…" : c;
        p.push('<text class="jp-axis-txt" x="' + (padL + (ci + 0.5) * slotW).toFixed(1) + '" y="' + (padT + ph + 18).toFixed(1) + '" text-anchor="middle">' + esc(lbl) + "</text>");
      }
    });
    if (yUnit && yUnit !== "%") p.push('<text class="jp-unit-txt" x="' + padL + '" y="' + (padT - 7) + '">' + esc(yUnit) + "</text>");
    p.push('<line class="jp-cross" x1="0" x2="0" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '" visibility="hidden"/>');
    p.push("</svg>");
    return { html: p.join(""), meta: { cols: hoverCols, xMode: "category" } };
  }

  function renderHBar(view, width, height) {
    var s = (view.series || [])[0] || {};
    var pts = (LOC === "en" && s.points_en) ? s.points_en : (s.points || []);
    if (!pts.length) return { html: "", meta: null };
    var padL = 185, padR = 64, padT = 18, padB = 28;
    var rowH = Math.max(24, Math.min(32, Math.floor((height - padT - padB) / Math.max(pts.length, 1))));
    var realH = padT + padB + rowH * pts.length, pw = width - padL - padR;
    var yUnit = pick(view.y_unit || "");
    var vmax = Math.max(Math.max.apply(null, pts.map(function (pt) { return pt.y; })), 1) * 1.08;
    var p = ['<svg class="chart jp-svg" viewBox="0 0 ' + width + " " + realH + '" role="img">'];
    (view.ref_lines || []).forEach(function (r) {
      var rx = padL + (r.y / vmax) * pw;
      p.push('<line class="jp-v-line" x1="' + rx.toFixed(1) + '" x2="' + rx.toFixed(1) + '" y1="' + padT + '" y2="' + (realH - padB) + '"/>');
    });
    pts.forEach(function (pt, i) {
      var cy = padT + i * rowH + rowH * 0.5, bw = Math.max((pt.y / vmax) * pw, 2.5);
      var lbl = String(pt.x);
      if (lbl.length > 22) lbl = lbl.slice(0, 21) + "…";
      var cls = (lbl.indexOf("中国") >= 0 || lbl.indexOf("CN") >= 0 || lbl.indexOf("China") >= 0 || i === 0) ? "jp-s-cn1" : "jp-s-jp1";
      p.push('<text class="jp-axis-txt" x="' + (padL - 10) + '" y="' + (cy + 4).toFixed(1) + '" text-anchor="end">' + esc(lbl) + "</text>");
      p.push('<rect class="jp-bar ' + cls + '" x="' + padL + '" y="' + (cy - 8).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="16" rx="4"/>');
      p.push('<text class="jp-val-txt" x="' + (padL + bw + 7).toFixed(1) + '" y="' + (cy + 4).toFixed(1) + '">' + esc(fmtVal(pt.y, (yUnit === "%" || yUnit === "x") ? yUnit : "")) + "</text>");
    });
    p.push("</svg>");
    return { html: p.join(""), meta: null };
  }

  function renderScatter(view, width, height) {
    var padL = 58, padR = 36, padT = 28, padB = 44;
    var pw = width - padL - padR, ph = height - padT - padB;
    var s = (view.series || [])[0] || {}, pts = s.points || [];
    if (!pts.length) return { html: "", meta: null };
    var xt = niceTicks(Math.min(Math.min.apply(null, pts.map(function (p) { return p.x; })), -5), Math.max.apply(null, pts.map(function (p) { return p.x; })) * 1.08, 6);
    var yt = niceTicks(Math.min(Math.min.apply(null, pts.map(function (p) { return p.y; })), -10), Math.max.apply(null, pts.map(function (p) { return p.y; })) * 1.1, 6);
    function sx(v) { return padL + (v - xt.lo) / Math.max(xt.hi - xt.lo, 1e-6) * pw; }
    function sy(v) { return padT + ph - (v - yt.lo) / Math.max(yt.hi - yt.lo, 1e-6) * ph; }

    var p = ['<svg class="chart jp-svg" viewBox="0 0 ' + width + " " + height + '" role="img">'];
    yt.ticks.forEach(function (v) {
      var yy = sy(v);
      p.push('<line class="jp-grid" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt" x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end">' + esc(fmtVal(v, "%")) + "</text>");
    });
    xt.ticks.forEach(function (v) {
      var xx = sx(v);
      p.push('<line class="jp-grid" x1="' + xx.toFixed(1) + '" x2="' + xx.toFixed(1) + '" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt" x="' + xx.toFixed(1) + '" y="' + (padT + ph + 18).toFixed(1) + '" text-anchor="middle">' + esc(fmtVal(v, "%")) + "</text>");
    });
    p.push('<line class="jp-ref-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + sy(0).toFixed(1) + '" y2="' + sy(0).toFixed(1) + '"/>');
    p.push('<line class="jp-v-line" x1="' + sx(0).toFixed(1) + '" x2="' + sx(0).toFixed(1) + '" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '"/>');
    p.push('<text class="jp-quad-tag" x="' + (width - padR - 6) + '" y="' + (padT + 14) + '" text-anchor="end">' + (LOC === "zh" ? "A · 产出↑ 就业↑" : "A · Output↑ Jobs↑") + "</text>");
    p.push('<text class="jp-quad-tag" x="' + (width - padR - 6) + '" y="' + (padT + ph - 8) + '" text-anchor="end">' + (LOC === "zh" ? "B · 产出↑ 就业↓" : "B · Output↑ Jobs↓") + "</text>");

    var cols = [];
    pts.forEach(function (pt) {
      var cx = sx(pt.x), cy = sy(pt.y);
      var lbl = (LOC === "en" && pt.label_en) ? pt.label_en : (pt.label || "");
      var shortLbl = (LOC === "zh" && lbl.length > 10) ? lbl.slice(0, 8) + "…" : lbl;
      var cls = pt.quad === "A" ? "jp-s-cn1" : "jp-s-warn";
      var anchor = cx > width - 130 ? "end" : "start";
      var dx = anchor === "end" ? -8 : 8;
      p.push('<circle class="jp-dot ' + cls + '" cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="5.5"/>');
      p.push('<text class="jp-scatter-lbl" x="' + (cx + dx).toFixed(1) + '" y="' + (cy + 4).toFixed(1) + '" text-anchor="' + anchor + '">' + esc(shortLbl) + "</text>");
      cols.push({ cx: cx, xLabel: lbl + " (" + pt.quad + ")", rows: [{ name: LOC === "zh" ? "实际产出" : "Real VA", val: fmtVal(pt.x, "%"), cal: "" }, { name: LOC === "zh" ? "就业变化" : "Employment", val: fmtVal(pt.y, "%"), cal: "" }] });
    });
    p.push('<line class="jp-cross" x1="0" x2="0" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '" visibility="hidden"/>');
    p.push("</svg>");
    cols.sort(function (a, b) { return a.cx - b.cx; });
    return { html: p.join(""), meta: { cols: cols, xMode: "scatter" } };
  }

  function attachHover(stage, meta) {
    if (!meta || !meta.cols || !meta.cols.length) return;
    var svg = stage.querySelector("svg.jp-svg");
    var tip = stage.querySelector("[data-jp-tip]");
    if (!svg || !tip) return;
    var cross = svg.querySelector(".jp-cross");

    svg.addEventListener("pointermove", function (evt) {
      var rect = svg.getBoundingClientRect();
      var vb = svg.viewBox.baseVal;
      var vx = (evt.clientX - rect.left) / Math.max(rect.width, 1) * vb.width;
      var best = meta.cols[0], bestD = Math.abs(best.cx - vx);
      for (var i = 1; i < meta.cols.length; i++) {
        var d = Math.abs(meta.cols[i].cx - vx);
        if (d < bestD) { best = meta.cols[i]; bestD = d; }
      }
      if (cross) {
        cross.setAttribute("x1", best.cx.toFixed(1));
        cross.setAttribute("x2", best.cx.toFixed(1));
        cross.setAttribute("visibility", "visible");
      }
      var headLbl = best.xLabel;
      if (meta.xMode === "numeric" && !isNaN(Number(headLbl)) && Number(headLbl) < 100) {
        var n = Number(headLbl);
        headLbl = n === 0 ? "T = 0" : ("T " + (n > 0 ? "+" : "") + n);
      }
      var rowsHtml = best.rows.map(function (r) {
        return '<div class="jp-tip-row"><span>' + esc(r.name) + (r.cal ? ' <span class="jp-tip-cal">(' + esc(r.cal) + ")</span>" : "") + "</span><strong>" + esc(r.val) + "</strong></div>";
      }).join("");
      tip.innerHTML = '<div class="jp-tip-head">' + esc(headLbl) + "</div>" + rowsHtml;
      tip.hidden = false;
      var stageRect = stage.getBoundingClientRect();
      var left = evt.clientX - stageRect.left + 14;
      if (left + 260 > stageRect.width) left = Math.max(8, evt.clientX - stageRect.left - 270);
      tip.style.left = left + "px";
      tip.style.top = Math.max(8, evt.clientY - stageRect.top - 24) + "px";
    });

    svg.addEventListener("pointerleave", function () {
      tip.hidden = true;
      if (cross) cross.setAttribute("visibility", "hidden");
    });
  }

  function updateChartCard(card, viewId) {
    var cid = card.getAttribute("data-jp-chart");
    var ch = CHARTS_BY_ID[cid];
    if (!ch) return;
    var view = ch.views.filter(function (v) { return v.id === viewId; })[0] || ch.views[0];
    ACTIVE_VIEWS[cid] = view.id;

    card.querySelectorAll("[data-view-id]").forEach(function (btn) {
      btn.setAttribute("aria-pressed", btn.getAttribute("data-view-id") === view.id ? "true" : "false");
    });

    var legend = card.querySelector("[data-jp-legend]");
    var hid = HIDDEN_SERIES[cid + ":" + view.id] || {};
    if (legend) {
      legend.innerHTML = (view.series || []).map(function (s) {
        var cls = STYLE_MAP[s.style] || "jp-s-cn1";
        var on = !hid[s.id];
        return '<button type="button" class="jp-legend-pill ' + cls + '" data-series-toggle="' + esc(s.id) + '" aria-pressed="' + (on ? "true" : "false") + '">' + esc(pick(s.name)) + "</button>";
      }).join("");
      legend.querySelectorAll("[data-series-toggle]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var sid = btn.getAttribute("data-series-toggle");
          var k = cid + ":" + view.id;
          HIDDEN_SERIES[k] = HIDDEN_SERIES[k] || {};
          HIDDEN_SERIES[k][sid] = !HIDDEN_SERIES[k][sid];
          updateChartCard(card, view.id);
        });
      });
    }

    var stage = card.querySelector("[data-jp-stage]");
    var cap = card.querySelector("[data-jp-xcaption]");
    if (cap) cap.textContent = pick(view.x_label || "");
    if (stage) {
      var res = renderViewSvg(view, cid, 760, 310);
      stage.innerHTML = res.html + '<div class="jp-tooltip" data-jp-tip hidden></div>';
      attachHover(stage, res.meta);
    }
  }

  function downloadCsvForChart(cid) {
    var ch = CHARTS_BY_ID[cid];
    if (!ch) return;
    var vid = ACTIVE_VIEWS[cid] || ch.default_view;
    var view = ch.views.filter(function (v) { return v.id === vid; })[0] || ch.views[0];
    var rows = [["series_id", "series_name", "x", "calendar_period", "value"]];
    (view.series || []).forEach(function (s) {
      var pts = (LOC === "en" && s.points_en) ? s.points_en : (s.points || []);
      pts.forEach(function (pt) {
        rows.push([s.id, pick(s.name), pt.label || pt.x, pt.cal || "", pt.y]);
      });
    });
    var csv = "\uFEFF" + rows.map(function (r) {
      return r.map(function (c) { return '"' + String(c == null ? "" : c).replace(/"/g, '""') + '"'; }).join(",");
    }).join("\n");
    var blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = cid + "-" + view.id + ".csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  /* ================= MODAL EXPAND & EVIDENCE DRAWER ================= */
  var backdrop = document.getElementById("jp-backdrop");
  var drawer = document.getElementById("jp-drawer");
  var modal = document.getElementById("jp-chart-modal");

  function closeOverlays() {
    if (backdrop) backdrop.hidden = true;
    if (drawer) drawer.hidden = true;
    if (modal) modal.hidden = true;
  }

  function openDrawer(evId) {
    if (!BUNDLE || !drawer) return;
    var cards = (BUNDLE.library && BUNDLE.library.evidence_cards) || {};
    var item = cards[evId];
    if (!item) return;
    document.getElementById("jp-drawer-title").textContent = pick(item.title);
    var links = (item.sources || []).map(function (s) {
      return '<a class="jp-ref-chip" href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.name) + " ↗</a>";
    }).join("");
    document.getElementById("jp-drawer-body").innerHTML =
      '<div class="jp-drawer-stat">' + esc(item.value) + ' <span class="muted">· ' + esc(item.period) + "</span></div>" +
      "<p>" + esc(pick(item.definition)) + "</p>" +
      '<div class="jp-drawer-links">' + links + "</div>";
    backdrop.hidden = false;
    drawer.hidden = false;
  }

  function openModal(cid) {
    var ch = CHARTS_BY_ID[cid];
    if (!ch || !modal) return;
    var vid = ACTIVE_VIEWS[cid] || ch.default_view;
    document.getElementById("jp-modal-code").textContent = ch.code + " · " + pick(ch.question);
    document.getElementById("jp-modal-title").textContent = pick(ch.title);

    var ctrl = document.getElementById("jp-modal-controls");
    function renderInModal(targetVid) {
      var view = ch.views.filter(function (v) { return v.id === targetVid; })[0] || ch.views[0];
      ctrl.innerHTML = ch.views.map(function (v) {
        return '<button type="button" class="mr-chip" aria-pressed="' + (v.id === view.id ? "true" : "false") + '" data-m-vid="' + esc(v.id) + '">' + esc(pick(v.label)) + "</button>";
      }).join("");
      ctrl.querySelectorAll("[data-m-vid]").forEach(function (b) {
        b.addEventListener("click", function () { renderInModal(b.getAttribute("data-m-vid")); });
      });
      var stage = document.getElementById("jp-modal-stage");
      var res = renderViewSvg(view, cid, 980, 420);
      stage.innerHTML = res.html + '<div class="jp-tooltip" data-jp-tip hidden></div>';
      attachHover(stage, res.meta);
      document.getElementById("jp-modal-caption").textContent = pick(view.x_label || "");
    }
    renderInModal(vid);
    backdrop.hidden = false;
    modal.hidden = false;
  }

  if (backdrop) backdrop.addEventListener("click", closeOverlays);
  var dClose = document.getElementById("jp-drawer-close");
  if (dClose) dClose.addEventListener("click", closeOverlays);
  var mClose = document.getElementById("jp-modal-close");
  if (mClose) mClose.addEventListener("click", closeOverlays);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeOverlays(); });

  /* ================= MONITOR EXPLORER TABS ================= */
  var expTabs = document.querySelector("[data-explorer-tabs]");
  if (expTabs) {
    expTabs.querySelectorAll("[data-explorer-target]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var target = btn.getAttribute("data-explorer-target");
        expTabs.querySelectorAll("[data-explorer-target]").forEach(function (b) {
          b.setAttribute("aria-pressed", b === btn ? "true" : "false");
        });
        document.querySelectorAll("[data-explorer-pane]").forEach(function (pane) {
          pane.classList.toggle("is-hidden", pane.getAttribute("data-explorer-pane") !== target);
        });
      });
    });
  }

  /* ================= LIVING COHORT TRACKER ================= */
  function initCohortTracker() {
    var eduSel = document.getElementById("ct-edu");
    var metSel = document.getElementById("ct-metric");
    var baseChk = document.getElementById("ct-show-baseline");
    var tbody = document.getElementById("ct-tbody");
    if (!eduSel || !metSel || !tbody || !BUNDLE || !BUNDLE.cohort_tracker) return;

    var ct = BUNDLE.cohort_tracker;
    function renderTable() {
      var edu = eduSel.value, met = metSel.value, showBase = baseChk && baseChk.checked;
      var rows = (ct.matrices[edu] && ct.matrices[edu][met]) || [];
      tbody.innerHTML = rows.map(function (row) {
        var hide = !row.is_core && !showBase;
        var focus = (row.cohort === "2022" || row.cohort === "2023") ? " jp-ct-focus" : "";
        var tds = ct.windows.map(function (w) {
          var cell = row.cells[w.id] || { status: "pending" };
          if (cell.status === "observed") {
            return '<td><span class="jp-ct-val mono" title="' + esc(cell.note || "") + '">' + esc(pick(cell.display)) + "</span></td>";
          }
          if (cell.status === "not_mature") {
            var lbl = LOC === "zh" ? ("未到期 (" + cell.due_year + ")") : ("Due " + cell.due_year);
            return '<td><span class="jp-ct-future">' + esc(lbl) + "</span></td>";
          }
          return '<td><span class="jp-ct-gap">' + (LOC === "zh" ? "待采集" : "Data gap") + "</span></td>";
        }).join("");
        return '<tr class="' + (hide ? "is-hidden" : "") + focus + '"><td class="mono"><strong>' + esc(row.cohort) + '</strong></td><td class="small muted">' + esc(pick(row.role)) + "</td>" + tds + "</tr>";
      }).join("");
    }
    eduSel.addEventListener("change", renderTable);
    metSel.addEventListener("change", renderTable);
    if (baseChk) baseChk.addEventListener("change", renderTable);
  }

  /* ================= STATIC TABLE & LIBRARY FILTERS ================= */
  function wireFilter(groupAttr, btnAttr, rowSelector, rowAttr) {
    var grp = document.querySelector("[" + groupAttr + "]");
    if (!grp) return;
    grp.querySelectorAll("[" + btnAttr + "]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var val = btn.getAttribute(btnAttr);
        grp.querySelectorAll("[" + btnAttr + "]").forEach(function (b) {
          b.setAttribute("aria-pressed", b === btn ? "true" : "false");
        });
        document.querySelectorAll(rowSelector).forEach(function (row) {
          var rv = row.getAttribute(rowAttr);
          var match = val === "all" || rv === val || (val === "consumer" && (rv === "consumer" || rv === "global"));
          row.classList.toggle("is-hidden", !match);
        });
      });
    });
  }
  wireFilter("data-occ-filter", "data-occ-risk", "#occ-tbody tr", "data-risk");
  wireFilter("data-sector-filter", "data-sector-cat", "#sector-tbody tr", "data-cat");
  wireFilter("data-lib-filter", "data-lib-series", "#lib-grid article", "data-series");

  /* ================= BOOTSTRAP WITH v3_bundle.json ================= */
  function bindInteractiveCharts() {
    document.querySelectorAll("[data-jp-chart]").forEach(function (card) {
      var cid = card.getAttribute("data-jp-chart");
      var defV = card.getAttribute("data-default-view");
      updateChartCard(card, defV);
      card.querySelectorAll("[data-view-id]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          updateChartCard(card, btn.getAttribute("data-view-id"));
        });
      });
      var expBtn = card.querySelector("[data-chart-expand]");
      if (expBtn) expBtn.addEventListener("click", function () { openModal(cid); });
      var csvBtn = card.querySelector("[data-chart-csv]");
      if (csvBtn) csvBtn.addEventListener("click", function () { downloadCsvForChart(cid); });
    });

    document.querySelectorAll("[data-drawer-id]").forEach(function (el) {
      el.addEventListener("click", function () { openDrawer(el.getAttribute("data-drawer-id")); });
    });
  }

  if (BUNDLE_URL && window.fetch) {
    fetch(BUNDLE_URL)
      .then(function (r) { return r.json(); })
      .then(function (data) {
        BUNDLE = data;
        (data.charts || []).forEach(function (c) { CHARTS_BY_ID[c.id] = c; });
        bindInteractiveCharts();
        initCohortTracker();
      })
      .catch(function () { /* server-rendered SVGs remain intact */ });
  }
})();
