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

  var RE_YYYY = /^(\d{4})$/;
  var RE_YQ = /^(\d{4})[-_]?Q([1-4])$/i;
  var RE_YQQ = /^(\d{4})[-_]?Q([1-4])[-_]Q([1-4])$/i;
  var RE_Y_MQ = /^(\d{4})_(\d{1,2})M_Q([1-4])$/i;
  var RE_Y_M = /^(\d{4})_(\d{1,2})M$/i;
  var RE_Y_MM = /^(\d{4})M(\d{1,2})[-_]M(\d{1,2})$/i;
  var RE_Y_LATEST = /^(\d{4})_latest$/i;
  var RE_YM = /^(\d{4})[-./](0?[1-9]|1[0-2])$/;
  var RE_FY = /^FY(\d{4})$/i;
  var RE_FY_SPAN = /^(\d{4})[-–](\d{4})\s*FY$/i;
  var RE_YTD = /(Q1[-_]Q3|_10M|_latest|M1[-_]M\d{1,2})/i;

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

  function normalizeC07(node) {
    if (typeof node === "string") {
      return node
        .replace(/越低越紧/g, "越低越难就业")
        .replace(/lower=tighter/g, "lower=harder to find jobs");
    }
    if (Array.isArray(node)) {
      for (var i = 0; i < node.length; i++) node[i] = normalizeC07(node[i]);
      return node;
    }
    if (node && typeof node === "object") {
      Object.keys(node).forEach(function (k) { node[k] = normalizeC07(node[k]); });
      return node;
    }
    return node;
  }

  function isFiniteNum(v) {
    if (v == null || typeof v === "boolean" || v === "") return false;
    return isFinite(Number(v));
  }

  function parsePeriodSortKey(k) {
    if (k == null) return null;
    var s = String(k).trim();
    if (!s) return null;
    var m = RE_YYYY.exec(s);
    if (m) return Number(m[1]);
    m = RE_YQ.exec(s);
    if (m) return Number(m[1]) + (Number(m[2]) - 1) * 0.25;
    m = RE_YQQ.exec(s);
    if (m) {
      var q2 = Number(m[3]);
      return Number(m[1]) + (q2 === 3 ? 0.70 : Math.min(0.90, q2 * 0.23));
    }
    m = RE_Y_MQ.exec(s);
    if (m) {
      var mo = Number(m[2]), q = Number(m[3]);
      return Number(m[1]) + (mo === 10 && q === 3 ? 0.82 : Math.min(0.92, mo / 12 - 0.01));
    }
    m = RE_Y_M.exec(s);
    if (m) {
      var mo1 = Number(m[2]);
      return Number(m[1]) + (mo1 === 10 ? 0.83 : Math.min(0.94, mo1 / 12));
    }
    m = RE_Y_MM.exec(s);
    if (m) {
      var mo2 = Number(m[3]);
      return Number(m[1]) + (mo2 === 10 ? 0.83 : Math.min(0.94, mo2 / 12));
    }
    m = RE_Y_LATEST.exec(s);
    if (m) return Number(m[1]) + 0.95;
    m = RE_YM.exec(s);
    if (m) return Number(m[1]) + (Number(m[2]) - 1) / 12;
    m = RE_FY.exec(s);
    if (m) return Number(m[1]);
    m = RE_FY_SPAN.exec(s);
    if (m) return Number(m[1]);
    return null;
  }

  function formatPeriodLabel(raw, view, pt, loc) {
    var curLoc = loc || LOC;
    var s = raw == null ? "" : String(raw);
    if (pt && pt.label) return pick(pt.label);
    var catLabels = (view && view.category_labels) || {};
    if (catLabels[s] != null) return pick(catLabels[s]);
    if (curLoc === "en" && pt && pt.x_en) return String(pt.x_en);
    var m = RE_Y_MQ.exec(s);
    if (m && Number(m[2]) === 10 && Number(m[3]) === 3) {
      return curLoc === "zh" ? (m[1] + " 前三季/10月") : (m[1] + " YTD");
    }
    m = RE_Y_M.exec(s);
    if (m && Number(m[2]) === 10) {
      return curLoc === "zh" ? (m[1] + " 前 10 月") : ("1–10M " + m[1]);
    }
    m = RE_Y_MM.exec(s);
    if (m && Number(m[2]) === 1 && Number(m[3]) === 10) {
      return curLoc === "zh" ? (m[1] + " 前 10 月") : ("1–10M " + m[1]);
    }
    m = RE_YQQ.exec(s);
    if (m) return m[1] + "Q" + m[2] + "–Q" + m[3];
    m = RE_Y_LATEST.exec(s);
    if (m) return curLoc === "zh" ? (m[1] + " 最新") : (m[1] + " Latest");
    return s;
  }

  function formatAxisTick(raw, view, pt) {
    var s = raw == null ? "" : String(raw);
    var m = RE_FY_SPAN.exec(s);
    if (m) return m[1].slice(2) + "–" + m[2].slice(2);
    return formatPeriodLabel(raw, view, pt, LOC);
  }

  function isYtdPoint(pt, rawX) {
    if (pt && pt.is_ytd === true) return true;
    var cal = (pt && pt.cal) ? String(pt.cal) : "";
    var rx = rawX == null ? "" : String(rawX);
    return RE_YTD.test(cal) || RE_YTD.test(rx);
  }

  function niceTicks(lo, hi, count) {
    if (lo === hi) { lo -= 1; hi += 1; }
    var span = Math.max(hi - lo, 1e-6);
    var raw = span / Math.max((count || 5) - 1, 1);
    var mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var candidates = [1, 2, 2.5, 5, 10];
    var step = raw;
    for (var c = 0; c < candidates.length; c++) {
      if (candidates[c] * mag >= raw - 1e-12) { step = candidates[c] * mag; break; }
    }
    var start = Math.floor(lo / step) * step;
    var ticks = [];
    for (var i = 0; i < 64; i++) {
      var v = Math.round((start + i * step) * 1e9) / 1e9;
      ticks.push(v);
      if (v >= hi - step * 1e-9) break;
    }
    return { lo: ticks[0], hi: ticks[ticks.length - 1], ticks: ticks };
  }

  function paddedRange(lo, hi, count) {
    var origLo = Number(lo), origHi = Number(hi);
    var span = Math.max(origHi - origLo, 1e-6);
    var hiPad = origHi + Math.max(span * 0.08, Math.abs(origHi) * 0.05);
    var loPad = origLo < 0 ? (origLo - span * 0.05) : (origLo === 0 ? 0 : Math.max(0, origLo - span * 0.05));
    var res = niceTicks(loPad, hiPad, count || 5);
    var step = res.ticks.length > 1 ? Math.abs(res.ticks[1] - res.ticks[0]) : 1;
    while (res.ticks[res.ticks.length - 1] < origHi - 1e-9) {
      res.ticks.push(Math.round((res.ticks[res.ticks.length - 1] + step) * 1e9) / 1e9);
    }
    while (res.ticks[0] > origLo + 1e-9) {
      res.ticks.unshift(Math.round((res.ticks[0] - step) * 1e9) / 1e9);
    }
    res.lo = res.ticks[0];
    res.hi = res.ticks[res.ticks.length - 1];
    return res;
  }

  function fmtVal(v, unit) {
    if (v == null || isNaN(v)) return "—";
    if (Math.abs(v) < 1e-9) v = 0;
    var s;
    if (Math.abs(v) >= 1000) {
      s = Math.round(v).toLocaleString("en-US");
    } else if (Math.abs(v) >= 100) {
      s = Number(v.toFixed(1)).toString();
    } else {
      s = Number(v.toFixed(2)).toString();
    }
    if (s === "-0" || s === "-0.0" || s === "") s = "0";
    if (unit === "%") return s + "%";
    if (unit === "x") return s + "x";
    return s;
  }

  function unitSuffix(unitText) {
    var u = String(unitText || "").trim();
    if (u === "%") return "%";
    if (u === "x" || /\(x\)\s*$/.test(u)) return "x";
    return "";
  }

  function resolveCategories(view) {
    var rawCats = [];
    var ptByCat = {};
    var tByCat = {};
    (view.series || []).forEach(function (s) {
      (s.points || []).forEach(function (pt) {
        var raw = String(pt.x);
        if (!ptByCat[raw]) {
          ptByCat[raw] = pt;
          rawCats.push(raw);
        }
        if (tByCat[raw] == null && isFiniteNum(pt.t)) {
          tByCat[raw] = Number(pt.t);
        }
      });
    });

    var cats;
    var timeOrdered;
    if (Array.isArray(view.categories) && view.categories.length > 0) {
      cats = view.categories.map(function (c) { return String(c); });
      timeOrdered = cats.every(function (c) { return tByCat[c] != null || parsePeriodSortKey(c) != null; });
    } else {
      timeOrdered = rawCats.length > 0 && rawCats.every(function (c) {
        return tByCat[c] != null || parsePeriodSortKey(c) != null;
      });
      cats = rawCats.slice();
      if (timeOrdered) {
        cats.sort(function (a, b) {
          var ka = tByCat[a] != null ? tByCat[a] : parsePeriodSortKey(a);
          var kb = tByCat[b] != null ? tByCat[b] : parsePeriodSortKey(b);
          return (ka || 0) - (kb || 0);
        });
      }
    }
    var catIdx = {};
    cats.forEach(function (c, i) { catIdx[c] = i; });
    return { cats: cats, catIdx: catIdx, ptByCat: ptByCat, timeOrdered: timeOrdered };
  }

  function prepareSeriesPoints(s, xMode, catIdx, timeOrdered) {
    var items = [];
    var lastPos = -1;
    (s.points || []).forEach(function (pt, origI) {
      var rawX = String(pt.x);
      var yOk = isFiniteNum(pt.y);
      var yVal = yOk ? Number(pt.y) : null;
      if (xMode === "category") {
        var idx = catIdx[rawX] != null ? catIdx[rawX] : -1;
        if (idx === -1 && pt.x_en != null && catIdx[String(pt.x_en)] != null) {
          idx = catIdx[String(pt.x_en)];
        }
        var valid = idx >= 0 && yOk;
        var sortPos = idx >= 0 ? idx : (lastPos + 0.5);
        if (idx >= 0) lastPos = idx;
        items.push({ sortPos: sortPos, origI: origI, valid: valid, xKey: rawX, yVal: yVal, pt: pt, rawX: rawX });
      } else {
        var xOk = isFiniteNum(pt.x);
        var xVal = xOk ? Number(pt.x) : null;
        var nValid = xOk && yOk;
        var nSort = xVal != null ? xVal : (lastPos + 0.5);
        if (xVal != null) lastPos = xVal;
        items.push({ sortPos: nSort, origI: origI, valid: nValid, xKey: xVal, yVal: yVal, pt: pt, rawX: rawX });
      }
    });
    if (xMode === "numeric" || timeOrdered || Object.keys(catIdx).length > 0) {
      items.sort(function (a, b) {
        return a.sortPos !== b.sortPos ? a.sortPos - b.sortPos : a.origI - b.origI;
      });
    }
    return items;
  }

  function svgOpen(view, width, height) {
    var titleTxt = pick(view.label) || view.id || "";
    var xLbl = pick(view.x_label || "");
    var sNames = (view.series || []).map(function (s) { return pick(s.name); }).filter(Boolean).join(", ");
    var descTxt = [xLbl, sNames].filter(Boolean).join(" — ") || titleTxt;
    return [
      '<svg class="chart jp-svg" viewBox="0 0 ' + width + " " + height + '" role="img" aria-label="' + esc(titleTxt) + '">',
      "<title>" + esc(titleTxt) + "</title>",
      "<desc>" + esc(descTxt) + "</desc>"
    ];
  }

  function renderVLines(p, vLines, sx, padL, padR, padT, yTop, yBot, width, hasRightUnit) {
    (vLines || []).forEach(function (vl) {
      if (!isFiniteNum(vl.x)) return;
      var vx = sx(Number(vl.x));
      if (vx >= padL && vx <= width - padR) {
        p.push('<line class="jp-v-line" x1="' + vx.toFixed(1) + '" x2="' + vx.toFixed(1) + '" y1="' + yTop.toFixed(1) + '" y2="' + yBot.toFixed(1) + '"/>');
        var lbl = pick(vl.label);
        if (lbl) {
          var lx = vx, ly = padT - 7, anchor = "middle";
          if (vx - padL < 70) {
            lx = vx + 6; ly = padT + 14; anchor = "start";
          } else if ((hasRightUnit && width - padR - vx < 70) || (width - padR - vx < 45)) {
            lx = vx - 6; ly = padT + 14; anchor = "end";
          }
          p.push('<text class="jp-anno-txt" x="' + lx.toFixed(1) + '" y="' + ly + '" text-anchor="' + anchor + '">' + esc(lbl) + "</text>");
        }
      }
    });
  }

  function renderSeriesPathAndDots(p, cls, orderedPts, sx, sy) {
    var segments = [];
    var cur = [];
    orderedPts.forEach(function (it) {
      if (!it.valid || it.yVal == null) {
        if (cur.length) { segments.push(cur); cur = []; }
        return;
      }
      cur.push({ cx: sx(it.xKey), cy: sy(it.yVal), yVal: it.yVal, pt: it.pt, rawX: it.rawX });
    });
    if (cur.length) segments.push(cur);
    if (!segments.length) return null;

    var lastSeg = segments[segments.length - 1];
    var lastPt = lastSeg[lastSeg.length - 1];
    var ytd = isYtdPoint(lastPt.pt, lastPt.rawX);

    var solidSegs = segments.slice(0, -1);
    var ytdSeg = null;
    if (ytd) {
      if (lastSeg.length >= 2) {
        solidSegs.push(lastSeg.slice(0, -1));
        ytdSeg = [lastSeg[lastSeg.length - 2], lastSeg[lastSeg.length - 1]];
      }
    } else {
      solidSegs.push(lastSeg);
    }

    var dParts = [];
    solidSegs.forEach(function (seg) {
      if (seg.length >= 2) {
        dParts.push(seg.map(function (pt, idx) {
          return (idx === 0 ? "M" : "L") + pt.cx.toFixed(1) + "," + pt.cy.toFixed(1);
        }).join(" "));
      } else if (seg.length === 1 && seg !== lastSeg) {
        p.push('<circle class="jp-dot ' + cls + '" cx="' + seg[0].cx.toFixed(1) + '" cy="' + seg[0].cy.toFixed(1) + '" r="3"/>');
      }
    });
    if (dParts.length) {
      p.push('<path class="jp-line ' + cls + '" d="' + dParts.join(" ") + '"/>');
    }
    if (ytdSeg) {
      p.push('<path class="jp-line jp-line-ytd ' + cls + '" stroke-dasharray="4 3" d="M' +
        ytdSeg[0].cx.toFixed(1) + "," + ytdSeg[0].cy.toFixed(1) + " L" +
        ytdSeg[1].cx.toFixed(1) + "," + ytdSeg[1].cy.toFixed(1) + '"/>');
    }
    var dotCls = ytd ? ("jp-dot jp-dot-ytd " + cls) : ("jp-dot " + cls);
    p.push('<circle class="' + dotCls + '" cx="' + lastPt.cx.toFixed(1) + '" cy="' + lastPt.cy.toFixed(1) + '" r="3.5"/>');
    return lastPt;
  }

  function renderEndAnnotations(p, endpoints, panelTop, panelBot) {
    if (!endpoints.length) return;
    var ordered = endpoints.slice().sort(function (a, b) { return a.y - b.y; });
    for (var i = 1; i < ordered.length; i++) {
      if (ordered[i].y < ordered[i - 1].y + 14) {
        ordered[i].y = ordered[i - 1].y + 14;
      }
    }
    var maxY = panelBot - 4, minY = panelTop + 10;
    if (ordered[ordered.length - 1].y > maxY) {
      ordered[ordered.length - 1].y = maxY;
      for (var j = ordered.length - 2; j >= 0; j--) {
        if (ordered[j].y > ordered[j + 1].y - 14) {
          ordered[j].y = ordered[j + 1].y - 14;
        }
      }
      if (ordered[0].y < minY) ordered[0].y = minY;
    }
    ordered.forEach(function (ep) {
      p.push('<text class="jp-end-lbl ' + ep.cls + '" x="' + (ep.x + 7).toFixed(1) + '" y="' + (ep.y + 3.5).toFixed(1) + '" text-anchor="start">' + esc(ep.text) + "</text>");
    });
  }

  /* ================= SVG RENDERER (6+ CHART TYPES) ================= */
  function renderViewSvg(view, chartId, width, height) {
    var hidden = HIDDEN_SERIES[chartId + ":" + view.id] || {};
    var ctype = view.chart_type || "line";
    if (ctype === "hbar") return renderHBar(view, width, Math.max(height, 290));
    if (ctype === "scatter") return renderScatter(view, width, Math.max(height, width < 560 ? 290 : 340));
    if (ctype === "bar_line" || ctype === "grouped_bar") return renderBarLine(view, hidden, width, height);
    if (ctype === "stacked_dual" || view.id === "event_time_dual") {
      return renderStackedDual(view, hidden, width, Math.max(height, width < 560 ? 360 : 380));
    }
    if (ctype === "dual_line") return renderDualLine(view, hidden, width, height);
    return renderLine(view, hidden, width, height);
  }

  function renderLine(view, hidden, width, height) {
    var isMob = width < 480;
    var series = (view.series || []).filter(function (s) { return !hidden[s.id]; });
    var showEndLabels = width >= 520 && series.length <= 4 && view.end_annotations !== false;
    var padL = isMob ? 42 : 56;
    var padR = showEndLabels ? 68 : (isMob ? 14 : 22);
    var padT = 32, padB = isMob ? 38 : 42;
    var pw = width - padL - padR, ph = height - padT - padB;
    var yUnit = pick(view.y_unit || "");
    var unitSfx = unitSuffix(yUnit);
    var xMode = view.x_mode || "numeric";

    var allY = [];
    series.forEach(function (s) { (s.points || []).forEach(function (p) { if (isFiniteNum(p.y)) allY.push(Number(p.y)); }); });
    (view.ref_lines || []).forEach(function (r) { if (isFiniteNum(r.y)) allY.push(Number(r.y)); });
    if (!allY.length) return { html: "", meta: null };

    var yt = paddedRange(Math.min.apply(null, allY), Math.max.apply(null, allY), 5);
    function sy(v) { return padT + ph - (v - yt.lo) / Math.max(yt.hi - yt.lo, 1e-6) * ph; }

    var sx, xTicks = [], catInfo = { cats: [], catIdx: {}, ptByCat: {}, timeOrdered: false };
    var maxXTicks = isMob ? 4 : 7;
    if (xMode === "numeric") {
      var allX = [];
      (view.series || []).forEach(function (s) { (s.points || []).forEach(function (p) { if (isFiniteNum(p.x)) allX.push(Number(p.x)); }); });
      if (!allX.length) return { html: "", meta: null };
      var xlo = Math.min.apply(null, allX), xhi = Math.max.apply(null, allX);
      if (xhi === xlo) xhi = xlo + 1;
      sx = function (v) { return padL + (Number(v) - xlo) / (xhi - xlo) * pw; };
      var xt = niceTicks(xlo, xhi, maxXTicks);
      xt.ticks.forEach(function (t) {
        if (t >= xlo - 0.01 && t <= xhi + 0.01) {
          var lbl = (xlo < 0 && xhi < 100) ? (t === 0 ? "T=0" : ("T" + (t > 0 ? "+" : "") + Math.round(t))) : String(Math.round(t));
          xTicks.push([sx(t), lbl]);
        }
      });
    } else {
      catInfo = resolveCategories(view);
      var cats = catInfo.cats;
      if (!cats.length) return { html: "", meta: null };
      var n = Math.max(cats.length - 1, 1);
      sx = function (v) { return padL + (catInfo.catIdx[String(v)] / n) * pw; };
      var step = Math.max(1, Math.floor(cats.length / maxXTicks));
      for (var i = 0; i < cats.length; i += step) {
        xTicks.push([sx(cats[i]), formatAxisTick(cats[i], view, catInfo.ptByCat[cats[i]])]);
      }
      if (cats.length && (cats.length - 1) % step !== 0) {
        var lastC = cats[cats.length - 1];
        xTicks.push([sx(lastC), formatAxisTick(lastC, view, catInfo.ptByCat[lastC])]);
      }
    }

    var p = svgOpen(view, width, height);
    yt.ticks.forEach(function (v) {
      var yy = sy(v);
      p.push('<line class="jp-grid" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt" x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end">' + esc(fmtVal(v, unitSfx)) + "</text>");
    });
    if (view.gap_band && xMode === "numeric" && isFiniteNum(view.gap_band.x1) && isFiniteNum(view.gap_band.x2)) {
      var gx1 = sx(view.gap_band.x1), gx2 = sx(view.gap_band.x2);
      p.push('<rect class="jp-gap-band" x="' + gx1.toFixed(1) + '" y="' + padT + '" width="' + Math.max(gx2 - gx1, 4).toFixed(1) + '" height="' + ph.toFixed(1) + '"/>');
      p.push('<text class="jp-anno-txt" x="' + ((gx1 + gx2) / 2).toFixed(1) + '" y="' + (padT + 14) + '" text-anchor="middle">' + esc(pick(view.gap_band.label)) + "</text>");
    }
    (view.ref_lines || []).forEach(function (r) {
      if (!isFiniteNum(r.y)) return;
      var ry = sy(Number(r.y));
      p.push('<line class="jp-ref-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + ry.toFixed(1) + '" y2="' + ry.toFixed(1) + '"/>');
      if (r.label) p.push('<text class="jp-anno-txt" x="' + (width - padR - 4) + '" y="' + (ry - 5).toFixed(1) + '" text-anchor="end">' + esc(pick(r.label)) + "</text>");
    });
    if (xMode === "numeric") {
      renderVLines(p, view.v_lines, sx, padL, padR, padT, padT, padT + ph, width, false);
    }
    p.push('<line class="jp-axis-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + (padT + ph).toFixed(1) + '" y2="' + (padT + ph).toFixed(1) + '"/>');
    xTicks.forEach(function (t) {
      p.push('<text class="jp-axis-txt" x="' + t[0].toFixed(1) + '" y="' + (padT + ph + 18).toFixed(1) + '" text-anchor="middle">' + esc(t[1]) + "</text>");
    });

    var hoverCols = {};
    var endpoints = [];
    series.forEach(function (s) {
      var cls = STYLE_MAP[s.style] || "jp-s-cn1";
      var ordered = prepareSeriesPoints(s, xMode, catInfo.catIdx, catInfo.timeOrdered);
      ordered.forEach(function (it) {
        if (!it.valid || it.yVal == null) return;
        var cx = sx(it.xKey);
        var key = String(it.xKey);
        var xLbl = xMode === "category" ? formatPeriodLabel(it.rawX, view, it.pt, LOC) : key;
        if (!hoverCols[key]) hoverCols[key] = { cx: cx, xLabel: xLbl, rows: [] };
        hoverCols[key].rows.push({
          name: pick(s.name),
          val: fmtVal(it.yVal, unitSfx),
          cal: it.pt.cal || "",
          ytd: isYtdPoint(it.pt, it.rawX)
        });
      });
      var ep = renderSeriesPathAndDots(p, cls, ordered, sx, sy);
      if (ep && showEndLabels) {
        endpoints.push({ cls: cls, x: ep.cx, y: ep.cy, text: fmtVal(ep.yVal, unitSfx) });
      }
    });

    if (showEndLabels) renderEndAnnotations(p, endpoints, padT, padT + ph);

    if (yUnit && yUnit !== "%" && yUnit !== "x") {
      p.push('<text class="jp-unit-txt" x="' + padL + '" y="16">' + esc(yUnit) + "</text>");
    }
    p.push('<line class="jp-cross" x1="0" x2="0" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '" visibility="hidden"/>');
    p.push("</svg>");

    var cols = Object.keys(hoverCols).map(function (k) { return hoverCols[k]; }).sort(function (a, b) { return a.cx - b.cx; });
    return { html: p.join(""), meta: { cols: cols, xMode: xMode } };
  }

  function renderDualLine(view, hidden, width, height) {
    var isMob = width < 480;
    var padL = isMob ? 42 : 54, padR = isMob ? 42 : 54, padT = 32, padB = isMob ? 38 : 42;
    var pw = width - padL - padR, ph = height - padT - padB;
    var series = (view.series || []).filter(function (s) { return !hidden[s.id]; });
    var y1Unit = pick(view.y_unit || ""), y2Unit = pick(view.y2_unit || "");
    var xMode = view.x_mode || "numeric";

    var y1v = [], y2v = [];
    series.forEach(function (s) {
      (s.points || []).forEach(function (pt) {
        if (!isFiniteNum(pt.y)) return;
        if (s.axis === "right") y2v.push(Number(pt.y)); else y1v.push(Number(pt.y));
      });
    });
    if (!y1v.length) y1v = [0, 1];
    if (!y2v.length) y2v = [0, 1];
    var yt1 = paddedRange(Math.min.apply(null, y1v), Math.max.apply(null, y1v), 5);
    var yt2 = paddedRange(Math.min.apply(null, y2v), Math.max.apply(null, y2v), 5);
    function sy1(v) { return padT + ph - (v - yt1.lo) / Math.max(yt1.hi - yt1.lo, 1e-6) * ph; }
    function sy2(v) { return padT + ph - (v - yt2.lo) / Math.max(yt2.hi - yt2.lo, 1e-6) * ph; }

    var sx, xTicks = [], catInfo = { cats: [], catIdx: {}, ptByCat: {}, timeOrdered: false };
    var maxXTicks = isMob ? 4 : 7;
    if (xMode === "numeric") {
      var allX = [];
      (view.series || []).forEach(function (s) { (s.points || []).forEach(function (pt) { if (isFiniteNum(pt.x)) allX.push(Number(pt.x)); }); });
      if (!allX.length) return { html: "", meta: null };
      var xlo = Math.min.apply(null, allX), xhi = Math.max.apply(null, allX);
      if (xhi === xlo) xhi = xlo + 1;
      sx = function (v) { return padL + (Number(v) - xlo) / Math.max(xhi - xlo, 1e-6) * pw; };
      niceTicks(xlo, xhi, maxXTicks).ticks.forEach(function (t) {
        if (t >= xlo - 0.01 && t <= xhi + 0.01) {
          var lbl = (xlo < 0 && xhi < 100) ? (t === 0 ? "T=0" : ("T" + (t > 0 ? "+" : "") + Math.round(t))) : String(Math.round(t));
          xTicks.push([sx(t), lbl]);
        }
      });
    } else {
      catInfo = resolveCategories(view);
      var cats = catInfo.cats;
      if (!cats.length) return { html: "", meta: null };
      var n = Math.max(cats.length - 1, 1);
      sx = function (v) { return padL + (catInfo.catIdx[String(v)] / n) * pw; };
      var step = Math.max(1, Math.floor(cats.length / maxXTicks));
      for (var i = 0; i < cats.length; i += step) {
        xTicks.push([sx(cats[i]), formatAxisTick(cats[i], view, catInfo.ptByCat[cats[i]])]);
      }
      if (cats.length && (cats.length - 1) % step !== 0) {
        var lastC = cats[cats.length - 1];
        xTicks.push([sx(lastC), formatAxisTick(lastC, view, catInfo.ptByCat[lastC])]);
      }
    }

    var p = svgOpen(view, width, height);
    yt1.ticks.forEach(function (v) {
      var yy = sy1(v);
      p.push('<line class="jp-grid" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt" x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end">' + esc(fmtVal(v)) + "</text>");
    });
    yt2.ticks.forEach(function (v) {
      var yy = sy2(v);
      p.push('<text class="jp-axis-txt jp-axis-r" x="' + (width - padR + 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="start">' + esc(fmtVal(v)) + "</text>");
    });
    if (xMode === "numeric") {
      renderVLines(p, view.v_lines, sx, padL, padR, padT, padT, padT + ph, width, Boolean(y2Unit));
    }
    p.push('<line class="jp-axis-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + (padT + ph).toFixed(1) + '" y2="' + (padT + ph).toFixed(1) + '"/>');
    xTicks.forEach(function (t) { p.push('<text class="jp-axis-txt" x="' + t[0].toFixed(1) + '" y="' + (padT + ph + 18).toFixed(1) + '" text-anchor="middle">' + esc(t[1]) + "</text>"); });

    var hoverCols = {};
    series.forEach(function (s) {
      var cls = STYLE_MAP[s.style] || "jp-s-cn1";
      var isRight = s.axis === "right";
      var fy = isRight ? sy2 : sy1;
      var uSfx = unitSuffix(isRight ? y2Unit : y1Unit);
      var ordered = prepareSeriesPoints(s, xMode, catInfo.catIdx, catInfo.timeOrdered);
      ordered.forEach(function (it) {
        if (!it.valid || it.yVal == null) return;
        var cx = sx(it.xKey);
        var key = String(it.xKey);
        var xLbl = xMode === "category" ? formatPeriodLabel(it.rawX, view, it.pt, LOC) : key;
        if (!hoverCols[key]) hoverCols[key] = { cx: cx, xLabel: xLbl, rows: [] };
        hoverCols[key].rows.push({
          name: pick(s.name),
          val: fmtVal(it.yVal, uSfx),
          cal: it.pt.cal || "",
          ytd: isYtdPoint(it.pt, it.rawX)
        });
      });
      renderSeriesPathAndDots(p, cls, ordered, sx, fy);
    });

    p.push('<text class="jp-unit-txt" x="' + padL + '" y="16">' + esc(y1Unit) + "</text>");
    p.push('<text class="jp-unit-txt jp-axis-r" x="' + (width - padR) + '" y="16" text-anchor="end">' + esc(y2Unit) + "</text>");
    p.push('<line class="jp-cross" x1="0" x2="0" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '" visibility="hidden"/>');
    p.push("</svg>");
    var cols = Object.keys(hoverCols).map(function (k) { return hoverCols[k]; }).sort(function (a, b) { return a.cx - b.cx; });
    return { html: p.join(""), meta: { cols: cols, xMode: xMode } };
  }

  function renderStackedDual(view, hidden, width, height) {
    var isMob = width < 480;
    var series = (view.series || []).filter(function (s) { return !hidden[s.id]; });
    var showEndLabels = width >= 520 && series.length <= 4 && view.end_annotations !== false;
    var padL = isMob ? 42 : 56;
    var padR = showEndLabels ? 68 : (isMob ? 16 : 24);
    var padT = 32, padB = isMob ? 36 : 42, gapH = 38;
    var pw = width - padL - padR;
    var availH = Math.max(height - padT - padB - gapH, 160);
    var ph1 = Math.round(availH * 0.5), ph2 = availH - ph1;
    var top1 = padT, bot1 = padT + ph1;
    var top2 = bot1 + gapH, bot2 = top2 + ph2;

    var y1Unit = pick(view.y_unit || ""), y2Unit = pick(view.y2_unit || "");
    var u1Sfx = unitSuffix(y1Unit), u2Sfx = unitSuffix(y2Unit);
    var xMode = view.x_mode || "numeric";

    var y1v = [], y2v = [];
    series.forEach(function (s) {
      (s.points || []).forEach(function (pt) {
        if (!isFiniteNum(pt.y)) return;
        if (s.axis === "right") y2v.push(Number(pt.y)); else y1v.push(Number(pt.y));
      });
    });
    if (!y1v.length) y1v = [0, 1];
    if (!y2v.length) y2v = [0, 1];
    var yt1 = paddedRange(Math.min.apply(null, y1v), Math.max.apply(null, y1v), 4);
    var yt2 = paddedRange(Math.min.apply(null, y2v), Math.max.apply(null, y2v), 4);
    function sy1(v) { return top1 + ph1 - (v - yt1.lo) / Math.max(yt1.hi - yt1.lo, 1e-6) * ph1; }
    function sy2(v) { return top2 + ph2 - (v - yt2.lo) / Math.max(yt2.hi - yt2.lo, 1e-6) * ph2; }

    var sx, xTicks = [], catInfo = { cats: [], catIdx: {}, ptByCat: {}, timeOrdered: false };
    var maxXTicks = isMob ? 4 : 7;
    if (xMode === "numeric") {
      var allX = [];
      (view.series || []).forEach(function (s) { (s.points || []).forEach(function (pt) { if (isFiniteNum(pt.x)) allX.push(Number(pt.x)); }); });
      if (!allX.length) return { html: "", meta: null };
      var xlo = Math.min.apply(null, allX), xhi = Math.max.apply(null, allX);
      if (xhi === xlo) xhi = xlo + 1;
      sx = function (v) { return padL + (Number(v) - xlo) / Math.max(xhi - xlo, 1e-6) * pw; };
      niceTicks(xlo, xhi, maxXTicks).ticks.forEach(function (t) {
        if (t >= xlo - 0.01 && t <= xhi + 0.01) {
          var lbl = (xlo < 0 && xhi < 100) ? (t === 0 ? "T=0" : ("T" + (t > 0 ? "+" : "") + Math.round(t))) : String(Math.round(t));
          xTicks.push([sx(t), lbl]);
        }
      });
    } else {
      catInfo = resolveCategories(view);
      var cats = catInfo.cats;
      if (!cats.length) return { html: "", meta: null };
      var n = Math.max(cats.length - 1, 1);
      sx = function (v) { return padL + (catInfo.catIdx[String(v)] / n) * pw; };
      var step = Math.max(1, Math.floor(cats.length / maxXTicks));
      for (var i = 0; i < cats.length; i += step) {
        xTicks.push([sx(cats[i]), formatAxisTick(cats[i], view, catInfo.ptByCat[cats[i]])]);
      }
      if (cats.length && (cats.length - 1) % step !== 0) {
        var lastC = cats[cats.length - 1];
        xTicks.push([sx(lastC), formatAxisTick(lastC, view, catInfo.ptByCat[lastC])]);
      }
    }

    var p = svgOpen(view, width, height);
    yt1.ticks.forEach(function (v) {
      var yy = sy1(v);
      p.push('<line class="jp-grid" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt" x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end">' + esc(fmtVal(v, u1Sfx)) + "</text>");
    });
    p.push('<line class="jp-axis-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + bot1.toFixed(1) + '" y2="' + bot1.toFixed(1) + '"/>');

    yt2.ticks.forEach(function (v) {
      var yy = sy2(v);
      p.push('<line class="jp-grid" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt jp-axis-r" x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end">' + esc(fmtVal(v, u2Sfx)) + "</text>");
    });
    p.push('<line class="jp-axis-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + bot2.toFixed(1) + '" y2="' + bot2.toFixed(1) + '"/>');

    if (xMode === "numeric") {
      renderVLines(p, view.v_lines, sx, padL, padR, padT, top1, bot2, width, false);
    }
    xTicks.forEach(function (t) {
      p.push('<text class="jp-axis-txt" x="' + t[0].toFixed(1) + '" y="' + (bot2 + 18).toFixed(1) + '" text-anchor="middle">' + esc(t[1]) + "</text>");
    });

    var topTitle = pick(view.top_title) || y1Unit;
    var botTitle = pick(view.bottom_title) || y2Unit;
    if (topTitle) p.push('<text class="jp-unit-txt" x="' + padL + '" y="16">' + esc(topTitle) + "</text>");
    if (botTitle) p.push('<text class="jp-unit-txt jp-axis-r" x="' + padL + '" y="' + (top2 - 10).toFixed(1) + '">' + esc(botTitle) + "</text>");

    var hoverCols = {};
    var epTop = [], epBot = [];
    series.forEach(function (s) {
      var cls = STYLE_MAP[s.style] || "jp-s-cn1";
      var isRight = s.axis === "right";
      var fy = isRight ? sy2 : sy1;
      var uSfx = isRight ? u2Sfx : u1Sfx;
      var ordered = prepareSeriesPoints(s, xMode, catInfo.catIdx, catInfo.timeOrdered);
      ordered.forEach(function (it) {
        if (!it.valid || it.yVal == null) return;
        var cx = sx(it.xKey);
        var key = String(it.xKey);
        var xLbl = xMode === "category" ? formatPeriodLabel(it.rawX, view, it.pt, LOC) : key;
        if (!hoverCols[key]) hoverCols[key] = { cx: cx, xLabel: xLbl, rows: [] };
        hoverCols[key].rows.push({
          name: pick(s.name),
          val: fmtVal(it.yVal, uSfx),
          cal: it.pt.cal || "",
          ytd: isYtdPoint(it.pt, it.rawX)
        });
      });
      var ep = renderSeriesPathAndDots(p, cls, ordered, sx, fy);
      if (ep && showEndLabels) {
        (isRight ? epBot : epTop).push({ cls: cls, x: ep.cx, y: ep.cy, text: fmtVal(ep.yVal, uSfx) });
      }
    });

    if (showEndLabels) {
      renderEndAnnotations(p, epTop, top1, bot1);
      renderEndAnnotations(p, epBot, top2, bot2);
    }

    p.push('<line class="jp-cross" x1="0" x2="0" y1="' + top1.toFixed(1) + '" y2="' + bot2.toFixed(1) + '" visibility="hidden"/>');
    p.push("</svg>");
    var cols = Object.keys(hoverCols).map(function (k) { return hoverCols[k]; }).sort(function (a, b) { return a.cx - b.cx; });
    return { html: p.join(""), meta: { cols: cols, xMode: xMode } };
  }

  function renderBarLine(view, hidden, width, height) {
    var isMob = width < 480;
    var padL = isMob ? 42 : 56, padR = isMob ? 14 : 22, padT = 32, padB = isMob ? 48 : 56;
    var pw = width - padL - padR, ph = height - padT - padB;
    var series = (view.series || []).filter(function (s) { return !hidden[s.id]; });
    var yUnit = pick(view.y_unit || "");
    var unitSfx = unitSuffix(yUnit);
    var catInfo = resolveCategories(view);
    var cats = catInfo.cats, catIdx = catInfo.catIdx;
    if (!cats.length) return { html: "", meta: null };

    var allY = [0];
    series.forEach(function (s) {
      (s.points || []).forEach(function (pt) { if (isFiniteNum(pt.y)) allY.push(Number(pt.y)); });
    });
    var yt = paddedRange(Math.min.apply(null, allY), Math.max.apply(null, allY), 5);
    function sy(v) { return padT + ph - (v - yt.lo) / Math.max(yt.hi - yt.lo, 1e-6) * ph; }
    var y0 = sy(0), slotW = pw / cats.length;
    var bars = series.filter(function (s) { return (s.kind || "bar") === "bar"; });
    var lines = series.filter(function (s) { return s.kind === "line"; });
    var bw = Math.min(22, (slotW * 0.72) / Math.max(bars.length, 1));

    var p = svgOpen(view, width, height);
    yt.ticks.forEach(function (v) {
      var yy = sy(v);
      p.push('<line class="jp-grid" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + yy.toFixed(1) + '" y2="' + yy.toFixed(1) + '"/>');
      p.push('<text class="jp-axis-txt" x="' + (padL - 8) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end">' + esc(fmtVal(v, unitSfx)) + "</text>");
    });

    var gb = view.gap_band;
    if (!gb && view.id === "jp_fof") {
      gb = {
        x1_cat: "1997-1999 FY",
        x2_cat: "2002-2005 FY",
        label: { zh: "1997–2005 主动缩表期", en: "1997–2005 Deleveraging" }
      };
    }
    if (gb && gb.x1_cat && gb.x2_cat) {
      var i1 = catIdx[String(gb.x1_cat)] != null ? catIdx[String(gb.x1_cat)] : -1;
      var i2 = catIdx[String(gb.x2_cat)] != null ? catIdx[String(gb.x2_cat)] : -1;
      if (i1 >= 0 && i2 >= 0) {
        var loI = Math.min(i1, i2), hiI = Math.max(i1, i2);
        var gx1 = padL + loI * slotW, gx2 = padL + (hiI + 1) * slotW;
        p.push('<rect class="jp-gap-band" x="' + gx1.toFixed(1) + '" y="' + padT + '" width="' + Math.max(gx2 - gx1, 4).toFixed(1) + '" height="' + ph.toFixed(1) + '"/>');
        var gbLbl = pick(gb.label);
        if (gbLbl) {
          p.push('<text class="jp-anno-txt" x="' + ((gx1 + gx2) / 2).toFixed(1) + '" y="' + (padT + 14) + '" text-anchor="middle">' + esc(gbLbl) + "</text>");
        }
      }
    }

    p.push('<line class="jp-ref-line" x1="' + padL + '" x2="' + (width - padR) + '" y1="' + y0.toFixed(1) + '" y2="' + y0.toFixed(1) + '"/>');

    var hoverCols = cats.map(function (c, ci) {
      return { cx: padL + (ci + 0.5) * slotW, xLabel: formatPeriodLabel(c, view, catInfo.ptByCat[c], LOC), rows: [] };
    });

    bars.forEach(function (s, bi) {
      var cls = STYLE_MAP[s.style] || "jp-s-cn1";
      var map = {};
      (s.points || []).forEach(function (pt) {
        if (isFiniteNum(pt.y)) map[String(pt.x)] = pt;
      });
      var off = (bi - (bars.length - 1) / 2) * (bw + 2);
      cats.forEach(function (c, ci) {
        var pt = map[c];
        if (!pt) return;
        var v = Number(pt.y), cx = padL + (ci + 0.5) * slotW + off - bw / 2, yv = sy(v);
        var top = v >= 0 ? yv : y0, bh = Math.max(Math.abs(y0 - yv), 1.5);
        p.push('<rect class="jp-bar ' + cls + '" x="' + cx.toFixed(1) + '" y="' + top.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="3"/>');
        hoverCols[ci].rows.push({
          name: pick(s.name),
          val: fmtVal(v, unitSfx),
          cal: pt.cal || "",
          ytd: isYtdPoint(pt, c)
        });
      });
    });

    lines.forEach(function (s) {
      var cls = STYLE_MAP[s.style] || "jp-s-cn1";
      var map = {};
      (s.points || []).forEach(function (pt) {
        if (isFiniteNum(pt.y)) map[String(pt.x)] = pt;
      });
      var segs = [], cur = [];
      cats.forEach(function (c, ci) {
        var pt = map[c];
        if (!pt) {
          if (cur.length) { segs.push(cur); cur = []; }
          return;
        }
        var v = Number(pt.y);
        cur.push({ cx: padL + (ci + 0.5) * slotW, cy: sy(v), pt: pt, rawX: c });
        hoverCols[ci].rows.push({
          name: pick(s.name),
          val: fmtVal(v, unitSfx),
          cal: pt.cal || "",
          ytd: isYtdPoint(pt, c)
        });
      });
      if (cur.length) segs.push(cur);
      if (segs.length) {
        var dParts = segs.filter(function (seg) { return seg.length >= 2; }).map(function (seg) {
          return seg.map(function (pt, idx) { return (idx === 0 ? "M" : "L") + pt.cx.toFixed(1) + "," + pt.cy.toFixed(1); }).join(" ");
        });
        if (dParts.length) p.push('<path class="jp-line ' + cls + '" d="' + dParts.join(" ") + '"/>');
        segs.forEach(function (seg) {
          seg.forEach(function (pt) {
            var dCls = isYtdPoint(pt.pt, pt.rawX) ? ("jp-dot jp-dot-ytd " + cls) : ("jp-dot " + cls);
            p.push('<circle class="' + dCls + '" cx="' + pt.cx.toFixed(1) + '" cy="' + pt.cy.toFixed(1) + '" r="3"/>');
          });
        });
      }
    });

    var maxXTicks = isMob ? 4 : 8;
    var step = Math.max(1, Math.floor(cats.length / maxXTicks));
    var maxLblLen = isMob ? 9 : 13;
    cats.forEach(function (c, ci) {
      if (ci % step === 0 || ci === cats.length - 1) {
        var lbl = formatAxisTick(c, view, catInfo.ptByCat[c]);
        if (lbl.length > maxLblLen) lbl = lbl.slice(0, maxLblLen - 1) + "…";
        p.push('<text class="jp-axis-txt" x="' + (padL + (ci + 0.5) * slotW).toFixed(1) + '" y="' + (padT + ph + 18).toFixed(1) + '" text-anchor="middle">' + esc(lbl) + "</text>");
      }
    });
    if (yUnit && yUnit !== "%" && yUnit !== "x") {
      p.push('<text class="jp-unit-txt" x="' + padL + '" y="16">' + esc(yUnit) + "</text>");
    }
    p.push('<line class="jp-cross" x1="0" x2="0" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '" visibility="hidden"/>');
    p.push("</svg>");
    return { html: p.join(""), meta: { cols: hoverCols, xMode: "category" } };
  }

  function renderHBar(view, width, height) {
    var isMob = width < 480;
    var s = (view.series || [])[0] || {};
    var pts = ((LOC === "en" && s.points_en) ? s.points_en : (s.points || [])).filter(function (pt) {
      return isFiniteNum(pt.y);
    });
    if (!pts.length) return { html: "", meta: null };
    var padL = isMob ? 128 : 185, padR = isMob ? 48 : 64, padT = 18, padB = 28;
    var rowH = Math.max(24, Math.min(32, Math.floor((height - padT - padB) / Math.max(pts.length, 1))));
    var realH = padT + padB + rowH * pts.length, pw = width - padL - padR;
    var yUnit = pick(view.y_unit || "");
    var unitSfx = unitSuffix(yUnit);
    var vmax = Math.max(Math.max.apply(null, pts.map(function (pt) { return Number(pt.y); })), 1) * 1.10;
    var maxLblLen = isMob ? (LOC === "zh" ? 10 : 16) : 22;

    var p = svgOpen(view, width, realH);
    (view.ref_lines || []).forEach(function (r) {
      if (!isFiniteNum(r.y)) return;
      var rx = padL + (Number(r.y) / vmax) * pw;
      p.push('<line class="jp-v-line" x1="' + rx.toFixed(1) + '" x2="' + rx.toFixed(1) + '" y1="' + padT + '" y2="' + (realH - padB) + '"/>');
    });

    var rows = [];
    pts.forEach(function (pt, i) {
      var val = Number(pt.y);
      var cy = padT + i * rowH + rowH * 0.5;
      var bw = Math.max((val / vmax) * pw, 2.5);
      var fullLbl = String(pt.x);
      var lbl = fullLbl.length > maxLblLen ? (fullLbl.slice(0, maxLblLen - 1) + "…") : fullLbl;
      var cls = (fullLbl.indexOf("中国") >= 0 || fullLbl.indexOf("CN") >= 0 || fullLbl.indexOf("China") >= 0 || i === 0) ? "jp-s-cn1" : "jp-s-jp1";
      var valTxt = fmtVal(val, unitSfx);
      p.push('<g class="jp-hbar-row">');
      p.push('<text class="jp-axis-txt" x="' + (padL - 10) + '" y="' + (cy + 4).toFixed(1) + '" text-anchor="end">' + esc(lbl) + "</text>");
      p.push('<rect class="jp-bar ' + cls + '" x="' + padL + '" y="' + (cy - 8).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="16" rx="4"/>');
      p.push('<text class="jp-val-txt" x="' + (padL + bw + 7).toFixed(1) + '" y="' + (cy + 4).toFixed(1) + '">' + esc(valTxt) + "</text>");
      p.push("</g>");
      rows.push({ cy: cy, label: fullLbl, val: valTxt, note: pick(pt.note || "") });
    });
    p.push("</svg>");
    return { html: p.join(""), meta: { xMode: "hbar", seriesName: pick(s.name), rows: rows } };
  }

  function renderScatter(view, width, height) {
    var isMob = width < 480;
    var padL = isMob ? 44 : 58, padR = isMob ? 18 : 36, padT = 32, padB = isMob ? 38 : 44;
    var pw = width - padL - padR, ph = height - padT - padB;
    var s = (view.series || [])[0] || {};
    var pts = (s.points || []).filter(function (pt) { return isFiniteNum(pt.x) && isFiniteNum(pt.y); });
    if (!pts.length) return { html: "", meta: null };
    var xt = paddedRange(Math.min(Math.min.apply(null, pts.map(function (p) { return Number(p.x); })), -5), Math.max.apply(null, pts.map(function (p) { return Number(p.x); })), 6);
    var yt = paddedRange(Math.min(Math.min.apply(null, pts.map(function (p) { return Number(p.y); })), -10), Math.max.apply(null, pts.map(function (p) { return Number(p.y); })), 6);
    function sx(v) { return padL + (v - xt.lo) / Math.max(xt.hi - xt.lo, 1e-6) * pw; }
    function sy(v) { return padT + ph - (v - yt.lo) / Math.max(yt.hi - yt.lo, 1e-6) * ph; }

    var p = svgOpen(view, width, height);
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
    var flipX = width - (isMob ? 95 : 130);
    pts.forEach(function (pt) {
      var px = Number(pt.x), py = Number(pt.y);
      var cx = sx(px), cy = sy(py);
      var lbl = (LOC === "en" && pt.label_en) ? pt.label_en : (pt.label || "");
      var shortLbl = (LOC === "zh" && lbl.length > (isMob ? 6 : 10)) ? lbl.slice(0, isMob ? 5 : 8) + "…" : lbl;
      var cls = pt.quad === "A" ? "jp-s-cn1" : "jp-s-warn";
      var anchor = cx > flipX ? "end" : "start";
      var dx = anchor === "end" ? -8 : 8;
      p.push('<circle class="jp-dot ' + cls + '" cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="5.5"/>');
      p.push('<text class="jp-scatter-lbl" x="' + (cx + dx).toFixed(1) + '" y="' + (cy + 4).toFixed(1) + '" text-anchor="' + anchor + '">' + esc(shortLbl) + "</text>");
      cols.push({ cx: cx, xLabel: lbl + " (" + pt.quad + ")", rows: [{ name: LOC === "zh" ? "实际产出" : "Real VA", val: fmtVal(px, "%"), cal: "" }, { name: LOC === "zh" ? "就业变化" : "Employment", val: fmtVal(py, "%"), cal: "" }] });
    });
    p.push('<line class="jp-cross" x1="0" x2="0" y1="' + padT + '" y2="' + (padT + ph).toFixed(1) + '" visibility="hidden"/>');
    p.push("</svg>");
    cols.sort(function (a, b) { return a.cx - b.cx; });
    return { html: p.join(""), meta: { cols: cols, xMode: "scatter" } };
  }

  /* ================= HOVER & TAP-TO-PIN TOOLTIP ================= */
  var outsideClickBound = false;
  function ensureOutsideTapHide() {
    if (outsideClickBound) return;
    outsideClickBound = true;
    document.addEventListener("pointerdown", function (evt) {
      document.querySelectorAll("[data-jp-stage], #jp-modal-stage").forEach(function (st) {
        if (!st.contains(evt.target)) {
          var tip = st.querySelector("[data-jp-tip]");
          var cross = st.querySelector(".jp-cross");
          if (tip) tip.hidden = true;
          if (cross) cross.setAttribute("visibility", "hidden");
        }
      });
    });
  }

  function attachHover(stage, meta) {
    if (!meta) return;
    var isHbar = meta.xMode === "hbar" && meta.rows && meta.rows.length;
    var hasCols = meta.cols && meta.cols.length;
    if (!isHbar && !hasCols) return;
    var svg = stage.querySelector("svg.jp-svg");
    var tip = stage.querySelector("[data-jp-tip]");
    if (!svg || !tip) return;
    var cross = svg.querySelector(".jp-cross");
    ensureOutsideTapHide();

    function positionTip(evt) {
      var stageRect = stage.getBoundingClientRect();
      var left = evt.clientX - stageRect.left + 14;
      var tipW = Math.min(260, Math.max(180, stageRect.width - 16));
      if (left + tipW > stageRect.width) left = Math.max(8, evt.clientX - stageRect.left - tipW - 10);
      tip.style.left = left + "px";
      tip.style.top = Math.max(8, evt.clientY - stageRect.top - 24) + "px";
    }

    function showTipAt(evt) {
      var rect = svg.getBoundingClientRect();
      var vb = svg.viewBox.baseVal;
      if (isHbar) {
        var vy = (evt.clientY - rect.top) / Math.max(rect.height, 1) * vb.height;
        var bestR = meta.rows[0], bestRD = Math.abs(bestR.cy - vy);
        for (var j = 1; j < meta.rows.length; j++) {
          var rd = Math.abs(meta.rows[j].cy - vy);
          if (rd < bestRD) { bestR = meta.rows[j]; bestRD = rd; }
        }
        var rowLabel = meta.seriesName || (LOC === "zh" ? "数值" : "Value");
        var noteHtml = bestR.note ? ('<div class="jp-tip-cal">' + esc(bestR.note) + "</div>") : "";
        tip.innerHTML = '<div class="jp-tip-head">' + esc(bestR.label) + "</div>" +
          '<div class="jp-tip-row"><span>' + esc(rowLabel) + "</span><strong>" + esc(bestR.val) + "</strong></div>" + noteHtml;
        tip.hidden = false;
        positionTip(evt);
        return;
      }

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
      var ytdLabel = LOC === "zh" ? " (年内累计)" : " (YTD)";
      var rowsHtml = best.rows.map(function (r) {
        var calHtml = r.cal ? (' <span class="jp-tip-cal">(' + esc(r.cal) + ")</span>") : "";
        var ytdHtml = r.ytd ? ytdLabel : "";
        return '<div class="jp-tip-row"><span>' + esc(r.name) + calHtml + "</span><strong>" + esc(r.val + ytdHtml) + "</strong></div>";
      }).join("");
      tip.innerHTML = '<div class="jp-tip-head">' + esc(headLbl) + "</div>" + rowsHtml;
      tip.hidden = false;
      positionTip(evt);
    }

    svg.addEventListener("pointermove", showTipAt);
    svg.addEventListener("pointerdown", showTipAt);
    svg.addEventListener("pointerleave", function () {
      tip.hidden = true;
      if (cross) cross.setAttribute("visibility", "hidden");
    });
  }

  function updateTabState(tablist, activeBtn) {
    if (!tablist) return;
    tablist.querySelectorAll('[role="tab"]').forEach(function (btn) {
      var on = btn === activeBtn;
      btn.setAttribute("aria-selected", on ? "true" : "false");
      btn.setAttribute("tabindex", on ? "0" : "-1");
      btn.removeAttribute("aria-pressed");
    });
  }

  function wireTablistKeyboard(tablist) {
    if (!tablist || tablist.getAttribute("data-kb-wired") === "1") return;
    tablist.setAttribute("data-kb-wired", "1");
    tablist.addEventListener("keydown", function (e) {
      var tabs = Array.prototype.slice.call(tablist.querySelectorAll('[role="tab"]'));
      if (!tabs.length) return;
      var curIdx = tabs.indexOf(document.activeElement);
      if (curIdx === -1) return;
      var nextIdx = -1;
      if (e.key === "ArrowRight") nextIdx = (curIdx + 1) % tabs.length;
      else if (e.key === "ArrowLeft") nextIdx = (curIdx - 1 + tabs.length) % tabs.length;
      else if (e.key === "Home") nextIdx = 0;
      else if (e.key === "End") nextIdx = tabs.length - 1;
      if (nextIdx >= 0) {
        e.preventDefault();
        tabs[nextIdx].focus();
        tabs[nextIdx].click();
      }
    });
  }

  function computeStageDims(stage, view) {
    var availW = stage.clientWidth;
    if (!availW || availW <= 0) {
      var refW = app.clientWidth || window.innerWidth || 0;
      availW = refW > 0 && refW < 600 ? Math.max(320, refW - 32) : 0;
    }
    var isMob = availW > 0 && availW < 560;
    var w = isMob ? Math.max(320, Math.round(availW - 16)) : 760;
    var ctype = view.chart_type || "line";
    var isStacked = ctype === "stacked_dual" || view.id === "event_time_dual";
    var h = isMob
      ? (isStacked ? 360 : ((ctype === "scatter" || ctype === "hbar") ? 290 : 270))
      : (isStacked ? 380 : 310);
    return { w: w, h: h };
  }

  function updateChartCard(card, viewId) {
    var cid = card.getAttribute("data-jp-chart");
    var ch = CHARTS_BY_ID[cid];
    if (!ch) return;
    var view = ch.views.filter(function (v) { return v.id === viewId; })[0] || ch.views[0];
    ACTIVE_VIEWS[cid] = view.id;

    var tablist = card.querySelector('[role="tablist"]');
    var activeTab = null;
    card.querySelectorAll("[data-view-id]").forEach(function (btn) {
      if (btn.getAttribute("data-view-id") === view.id) activeTab = btn;
    });
    if (tablist && activeTab) {
      updateTabState(tablist, activeTab);
    } else {
      card.querySelectorAll("[data-view-id]").forEach(function (btn) {
        var on = btn.getAttribute("data-view-id") === view.id;
        btn.setAttribute("aria-selected", on ? "true" : "false");
        btn.setAttribute("tabindex", on ? "0" : "-1");
        btn.removeAttribute("aria-pressed");
      });
    }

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
      var dims = computeStageDims(stage, view);
      var res = renderViewSvg(view, cid, dims.w, dims.h);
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
        var xLbl = view.x_mode === "category" ? formatPeriodLabel(pt.x, view, pt, LOC) : (pt.label || pt.x);
        rows.push([s.id, pick(s.name), xLbl, pt.cal || "", pt.y]);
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
      return '<a class="jp-ref-chip" href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(pick(s.name)) + " ↗</a>";
    }).join("");
    document.getElementById("jp-drawer-body").innerHTML =
      '<div class="jp-drawer-stat">' + esc(pick(item.value)) + ' <span class="muted">· ' + esc(pick(item.period)) + "</span></div>" +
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
      var sw = stage.clientWidth;
      var mw = (sw > 0 && sw < 600) ? Math.max(320, Math.round(sw - 16)) : 980;
      var mh = mw < 560 ? ((view.chart_type === "stacked_dual" || view.id === "event_time_dual") ? 360 : 290) : 420;
      var res = renderViewSvg(view, cid, mw, mh);
      stage.innerHTML = res.html + '<div class="jp-tooltip" data-jp-tip hidden></div>';
      attachHover(stage, res.meta);
      document.getElementById("jp-modal-caption").textContent = pick(view.x_label || "");
    }
    backdrop.hidden = false;
    modal.hidden = false;
    renderInModal(vid);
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
    wireTablistKeyboard(expTabs);
    var initActiveExp = expTabs.querySelector('[aria-selected="true"], [aria-pressed="true"]') || expTabs.querySelector("[data-explorer-target]");
    if (initActiveExp) updateTabState(expTabs, initActiveExp);

    expTabs.querySelectorAll("[data-explorer-target]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var target = btn.getAttribute("data-explorer-target");
        updateTabState(expTabs, btn);
        document.querySelectorAll("[data-explorer-pane]").forEach(function (pane) {
          var match = pane.getAttribute("data-explorer-pane") === target;
          pane.classList.toggle("is-hidden", !match);
          if (match) {
            var card = pane.querySelector("[data-jp-chart]");
            if (card) {
              var cid = card.getAttribute("data-jp-chart");
              updateChartCard(card, ACTIVE_VIEWS[cid] || card.getAttribute("data-default-view"));
            }
          }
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

  /* ================= STICKY TOC, READING PROGRESS & COPY CITATION ================= */
  function initReadingChrome() {
    var tocRoot = document.querySelector("[data-jp-toc]");
    if (tocRoot) {
      var tocLinks = tocRoot.tagName === "A"
        ? Array.prototype.slice.call(document.querySelectorAll("a[data-jp-toc]"))
        : Array.prototype.slice.call(tocRoot.querySelectorAll('a[href^="#"]'));
      var pairs = [];
      tocLinks.forEach(function (a) {
        var href = a.getAttribute("href") || "";
        var id = href.charAt(0) === "#" ? href.slice(1) : "";
        var sec = id ? document.getElementById(id) : null;
        if (sec) pairs.push({ link: a, sec: sec });
      });
      function setActiveLink(targetSec) {
        pairs.forEach(function (pr) {
          pr.link.classList.toggle("is-active", pr.sec === targetSec);
        });
      }
      if (pairs.length && "IntersectionObserver" in window) {
        var io = new IntersectionObserver(function (entries) {
          entries.forEach(function (entry) {
            if (entry.isIntersecting) setActiveLink(entry.target);
          });
        }, { rootMargin: "-15% 0px -65% 0px", threshold: 0 });
        pairs.forEach(function (pr) { io.observe(pr.sec); });
      }
      tocLinks.forEach(function (a) {
        a.addEventListener("click", function () {
          tocLinks.forEach(function (l) { l.classList.toggle("is-active", l === a); });
        });
      });
    }

    var progEl = document.querySelector("[data-jp-progress]");
    if (progEl) {
      var rafPending = false;
      function updateProgress() {
        rafPending = false;
        var docH = document.documentElement.scrollHeight - window.innerHeight;
        var pct = docH > 0 ? Math.min(100, Math.max(0, (window.scrollY / docH) * 100)) : 0;
        progEl.style.width = pct.toFixed(1) + "%";
      }
      window.addEventListener("scroll", function () {
        if (!rafPending) { rafPending = true; requestAnimationFrame(updateProgress); }
      }, { passive: true });
      window.addEventListener("resize", updateProgress);
      updateProgress();
    }

    document.querySelectorAll("[data-jp-copy-cite]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var text = btn.getAttribute("data-cite-text");
        if (!text) {
          var asOf = (BUNDLE && BUNDLE.as_of) ? (" (" + BUNDLE.as_of + ")") : "";
          text = document.title + asOf + " — " + window.location.href;
        }
        function showCopied() {
          var orig = btn.getAttribute("data-orig-text") || btn.textContent;
          btn.setAttribute("data-orig-text", orig);
          var prevTimer = btn._citeTimer;
          if (prevTimer) clearTimeout(prevTimer);
          btn.textContent = LOC === "zh" ? "已复制" : "Copied";
          btn._citeTimer = setTimeout(function () { btn.textContent = orig; }, 1800);
        }
        function fallbackCopy() {
          var ta = document.createElement("textarea");
          ta.value = text;
          ta.setAttribute("readonly", "");
          ta.style.position = "fixed";
          ta.style.opacity = "0";
          document.body.appendChild(ta);
          ta.select();
          try { document.execCommand("copy"); } catch (e) {}
          ta.remove();
          showCopied();
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(showCopied).catch(fallbackCopy);
        } else {
          fallbackCopy();
        }
      });
    });
  }

  /* ================= RESPONSIVE RESIZE & BOOTSTRAP ================= */
  var lastObservedWidth = app.clientWidth || window.innerWidth || 0;
  var resizeTimer = null;
  function rerenderAllVisibleCharts() {
    document.querySelectorAll("[data-jp-chart]").forEach(function (card) {
      var pane = card.closest("[data-explorer-pane]");
      if (pane && pane.classList.contains("is-hidden")) return;
      var cid = card.getAttribute("data-jp-chart");
      updateChartCard(card, ACTIVE_VIEWS[cid] || card.getAttribute("data-default-view"));
    });
  }
  function scheduleResponsiveRerender() {
    if (resizeTimer) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      var curW = app.clientWidth || window.innerWidth || 0;
      if (Math.abs(curW - lastObservedWidth) > 8) {
        lastObservedWidth = curW;
        rerenderAllVisibleCharts();
      }
    }, 120);
  }
  if ("ResizeObserver" in window) {
    var ro = new ResizeObserver(scheduleResponsiveRerender);
    ro.observe(app);
  } else {
    window.addEventListener("resize", scheduleResponsiveRerender);
  }

  function bindInteractiveCharts() {
    document.querySelectorAll("[data-jp-chart]").forEach(function (card) {
      var cid = card.getAttribute("data-jp-chart");
      var defV = card.getAttribute("data-default-view");
      var tablist = card.querySelector('[role="tablist"]');
      wireTablistKeyboard(tablist);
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

  initReadingChrome();

  if (BUNDLE_URL && window.fetch) {
    fetch(BUNDLE_URL)
      .then(function (r) { return r.json(); })
      .then(function (data) {
        BUNDLE = data;
        (data.charts || []).forEach(function (c) {
          if (c.id === "c07-youth-unemployment") normalizeC07(c);
          CHARTS_BY_ID[c.id] = c;
        });
        bindInteractiveCharts();
        initCohortTracker();
      })
      .catch(function () { /* server-rendered SVGs remain intact */ });
  }
})();
