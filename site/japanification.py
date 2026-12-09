"""Track 02 v3 — China Japanification Monitor & Structural Alpha loader and SVG engine.

Reads tracked public artifacts from `data/demo/cn-japanification/v3/v3_bundle.json`
and renders publication-grade Masonry Red server-side SVGs (progressively enhanced
client-side by `site/static/japanification.js`).
"""
from __future__ import annotations

import json
import math
import shutil
from html import escape
from pathlib import Path
from typing import Any

from markupsafe import Markup

from charts import nice_ticks

ROOT = Path(__file__).resolve().parents[1]
V3_DIR = ROOT / "data/demo/cn-japanification/v3"
V3_BUNDLE = V3_DIR / "v3_bundle.json"
LEGACY_CHARTS_DIR = ROOT / "data/demo/cn-japanification/charts"

STYLE_CLASS = {
    "cn-primary": "jp-s-cn1",
    "cn-secondary": "jp-s-cn2",
    "jp-primary": "jp-s-jp1",
    "jp-secondary": "jp-s-jp2",
    "accent-warn": "jp-s-warn",
}


def pick_text(val: Any, loc: str) -> str:
    if val is None:
        return ""
    if isinstance(val, dict):
        if loc in val and val[loc] is not None:
            return str(val[loc])
        for fb in ("zh", "en"):
            if fb in val and val[fb] is not None:
                return str(val[fb])
        return ""
    return str(val)


def _localize(obj: Any, loc: str) -> Any:
    if isinstance(obj, dict):
        if set(obj.keys()) <= {"zh", "en"} and ("zh" in obj or "en" in obj):
            return pick_text(obj, loc)
        return {k: _localize(v, loc) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_localize(x, loc) for x in obj]
    return obj


def _fmt_val(v: float, unit: str = "") -> str:
    if abs(v) >= 1000:
        s = f"{v:,.0f}"
    elif abs(v) >= 100:
        s = f"{v:.1f}"
    else:
        s = f"{v:.2f}".rstrip("0").rstrip(".")
    if unit == "%":
        return f"{s}%"
    if unit == "x":
        return f"{s}x"
    return s


def _nice_range(lo: float, hi: float, n: int = 5) -> tuple[float, float, list[float]]:
    ticks = list(nice_ticks(lo, hi, n))
    if not ticks:
        return lo, hi if hi > lo else lo + 1.0, [lo, hi if hi > lo else lo + 1.0]
    return ticks[0], ticks[-1], ticks


def _render_view_svg(view: dict[str, Any], chart_id: str, loc: str, width: int = 760, height: int = 310) -> Markup:
    """Render server-side Masonry Red SVG for any of the 6 v3 chart types."""
    ctype = view.get("chart_type", "line")
    if ctype == "hbar":
        return _svg_hbar(view, chart_id, loc, width=width, height=max(height, 290))
    if ctype == "scatter":
        return _svg_scatter(view, chart_id, loc, width=width, height=340)
    if ctype in ("grouped_bar", "bar_line"):
        return _svg_bar_line(view, chart_id, loc, width=width, height=height)
    if ctype == "dual_line":
        return _svg_dual_line(view, chart_id, loc, width=width, height=height)
    return _svg_line(view, chart_id, loc, width=width, height=height)


def _svg_line(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    pad_l, pad_r, pad_t, pad_b = 56, 22, 22, 42
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    series = view.get("series") or []
    x_mode = view.get("x_mode", "numeric")
    y_unit = pick_text(view.get("y_unit", ""), loc)

    all_y = [p["y"] for s in series for p in s.get("points", []) if p.get("y") is not None]
    for rl in view.get("ref_lines") or []:
        all_y.append(rl["y"])
    if not all_y:
        return Markup("")
    ylo, yhi, yticks = _nice_range(min(all_y), max(all_y), 5)
    if yhi == ylo:
        yhi = ylo + 1.0

    def sy(v: float) -> float:
        return pad_t + ph - (v - ylo) / (yhi - ylo) * ph

    if x_mode == "numeric":
        all_x = [float(p["x"]) for s in series for p in s.get("points", [])]
        xlo, xhi = min(all_x), max(all_x)
        if xhi == xlo:
            xhi = xlo + 1.0
        def sx(v: Any) -> float:
            return pad_l + (float(v) - xlo) / (xhi - xlo) * pw
        _, _, xticks = _nice_range(xlo, xhi, 7)
        x_tick_pairs = [(sx(t), (f"T{int(t):+d}" if xlo < 0 and xhi < 100 and t != 0 else ("T=0" if xlo < 0 and xhi < 100 and t == 0 else str(int(t))))) for t in xticks if xlo - 0.01 <= t <= xhi + 0.01]
    else:
        cats: list[str] = []
        for s in series:
            for p in s.get("points", []):
                lbl = str(p.get("x_en") if loc == "en" and p.get("x_en") else p["x"])
                if lbl not in cats:
                    cats.append(lbl)
        n = max(len(cats) - 1, 1)
        cat_idx = {c: i for i, c in enumerate(cats)}
        def sx(v: Any) -> float:
            return pad_l + cat_idx.get(str(v), 0) / n * pw
        step = max(1, len(cats) // 7)
        x_tick_pairs = [(sx(cats[i]), cats[i]) for i in range(0, len(cats), step)]
        if cats and (len(cats) - 1) % step != 0:
            x_tick_pairs.append((sx(cats[-1]), cats[-1]))

    parts = [f'<svg class="chart jp-svg" id="svg-{escape(chart_id)}-{escape(view["id"])}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(pick_text(view.get("label"), loc))}">']
    # Horizontal grid & Y ticks
    for yt in yticks:
        yy = sy(yt)
        parts.append(f'<line class="jp-grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="jp-axis-txt" x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end">{escape(_fmt_val(yt, y_unit if y_unit in ("%", "x") else ""))}</text>')

    # Gap band (e.g. NBS 2023.07-11 break)
    gb = view.get("gap_band")
    if gb and x_mode == "numeric":
        gx1, gx2 = sx(gb["x1"]), sx(gb["x2"])
        parts.append(f'<rect class="jp-gap-band" x="{gx1:.1f}" y="{pad_t}" width="{max(gx2 - gx1, 4):.1f}" height="{ph:.1f}"/>')
        parts.append(f'<text class="jp-anno-txt" x="{(gx1 + gx2)/2:.1f}" y="{pad_t + 14}" text-anchor="middle">{escape(pick_text(gb.get("label"), loc))}</text>')

    # Reference lines
    for rl in view.get("ref_lines") or []:
        ry = sy(rl["y"])
        parts.append(f'<line class="jp-ref-line" x1="{pad_l}" x2="{width - pad_r}" y1="{ry:.1f}" y2="{ry:.1f}"/>')
        if rl.get("label"):
            parts.append(f'<text class="jp-anno-txt" x="{width - pad_r - 4}" y="{ry - 5:.1f}" text-anchor="end">{escape(pick_text(rl["label"], loc))}</text>')

    # Vertical event markers
    for vl in view.get("v_lines") or []:
        if x_mode == "numeric":
            vx = sx(vl["x"])
            if pad_l <= vx <= width - pad_r:
                parts.append(f'<line class="jp-v-line" x1="{vx:.1f}" x2="{vx:.1f}" y1="{pad_t}" y2="{pad_t + ph:.1f}"/>')
                parts.append(f'<text class="jp-anno-txt" x="{vx:.1f}" y="{pad_t - 7}" text-anchor="middle">{escape(pick_text(vl.get("label"), loc))}</text>')

    # X axis ticks
    parts.append(f'<line class="jp-axis-line" x1="{pad_l}" x2="{width - pad_r}" y1="{pad_t + ph:.1f}" y2="{pad_t + ph:.1f}"/>')
    for tx, tlbl in x_tick_pairs:
        parts.append(f'<text class="jp-axis-txt" x="{tx:.1f}" y="{pad_t + ph + 18:.1f}" text-anchor="middle">{escape(tlbl)}</text>')

    # Series paths
    for s in series:
        cls = STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1")
        pts = s.get("points") or []
        if not pts:
            continue
        coords = []
        for p in pts:
            xkey = p.get("x_en") if loc == "en" and p.get("x_en") else p["x"]
            coords.append((sx(xkey), sy(p["y"])))
        d = " ".join(f"{'M' if i == 0 else 'L'}{cx:.1f},{cy:.1f}" for i, (cx, cy) in enumerate(coords))
        parts.append(f'<path class="jp-line {cls}" data-series="{escape(s["id"])}" d="{d}"/>')
        lx, ly = coords[-1]
        parts.append(f'<circle class="jp-dot {cls}" data-series="{escape(s["id"])}" cx="{lx:.1f}" cy="{ly:.1f}" r="3.5"/>')

    parts.append(f'<line class="jp-cross" x1="0" x2="0" y1="{pad_t}" y2="{pad_t + ph:.1f}" visibility="hidden"/>')
    if y_unit and y_unit not in ("%", "x"):
        parts.append(f'<text class="jp-unit-txt" x="{pad_l}" y="{pad_t - 7}">{escape(y_unit)}</text>')
    parts.append("</svg>")
    return Markup("".join(parts))


def _svg_dual_line(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    pad_l, pad_r, pad_t, pad_b = 54, 54, 24, 42
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    series = view.get("series") or []
    x_mode = view.get("x_mode", "numeric")
    y1_unit = pick_text(view.get("y_unit", ""), loc)
    y2_unit = pick_text(view.get("y2_unit", ""), loc)

    left_s = [s for s in series if s.get("axis", "left") == "left"]
    right_s = [s for s in series if s.get("axis") == "right"]
    y1_vals = [p["y"] for s in left_s for p in s.get("points", [])] or [0.0, 1.0]
    y2_vals = [p["y"] for s in right_s for p in s.get("points", [])] or [0.0, 1.0]
    y1lo, y1hi, y1ticks = _nice_range(min(y1_vals), max(y1_vals), 5)
    y2lo, y2hi, y2ticks = _nice_range(min(y2_vals), max(y2_vals), 5)

    def sy1(v: float) -> float:
        return pad_t + ph - (v - y1lo) / max(y1hi - y1lo, 1e-6) * ph
    def sy2(v: float) -> float:
        return pad_t + ph - (v - y2lo) / max(y2hi - y2lo, 1e-6) * ph

    if x_mode == "numeric":
        all_x = [float(p["x"]) for s in series for p in s.get("points", [])]
        xlo, xhi = min(all_x), max(all_x)
        def sx(v: Any) -> float:
            return pad_l + (float(v) - xlo) / max(xhi - xlo, 1e-6) * pw
        _, _, xticks = _nice_range(xlo, xhi, 7)
        x_tick_pairs = [(sx(t), (f"T{int(t):+d}" if t != 0 else "T=0")) for t in xticks if xlo - 0.01 <= t <= xhi + 0.01]
    else:
        cats: list[str] = []
        for s in series:
            for p in s.get("points", []):
                if str(p["x"]) not in cats:
                    cats.append(str(p["x"]))
        n = max(len(cats) - 1, 1)
        cat_idx = {c: i for i, c in enumerate(cats)}
        def sx(v: Any) -> float:
            return pad_l + cat_idx.get(str(v), 0) / n * pw
        step = max(1, len(cats) // 7)
        x_tick_pairs = [(sx(cats[i]), cats[i]) for i in range(0, len(cats), step)]

    parts = [f'<svg class="chart jp-svg" id="svg-{escape(chart_id)}-{escape(view["id"])}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(pick_text(view.get("label"), loc))}">']
    for yt in y1ticks:
        yy = sy1(yt)
        parts.append(f'<line class="jp-grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="jp-axis-txt" x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end">{escape(_fmt_val(yt))}</text>')
    for yt in y2ticks:
        yy = sy2(yt)
        parts.append(f'<text class="jp-axis-txt jp-axis-r" x="{width - pad_r + 8}" y="{yy + 4:.1f}" text-anchor="start">{escape(_fmt_val(yt))}</text>')

    for vl in view.get("v_lines") or []:
        if x_mode == "numeric":
            vx = sx(vl["x"])
            parts.append(f'<line class="jp-v-line" x1="{vx:.1f}" x2="{vx:.1f}" y1="{pad_t}" y2="{pad_t + ph:.1f}"/>')
            parts.append(f'<text class="jp-anno-txt" x="{vx:.1f}" y="{pad_t - 7}" text-anchor="middle">{escape(pick_text(vl.get("label"), loc))}</text>')

    parts.append(f'<line class="jp-axis-line" x1="{pad_l}" x2="{width - pad_r}" y1="{pad_t + ph:.1f}" y2="{pad_t + ph:.1f}"/>')
    for tx, tlbl in x_tick_pairs:
        parts.append(f'<text class="jp-axis-txt" x="{tx:.1f}" y="{pad_t + ph + 18:.1f}" text-anchor="middle">{escape(tlbl)}</text>')

    for s in series:
        cls = STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1")
        pts = s.get("points") or []
        if not pts:
            continue
        fy = sy2 if s.get("axis") == "right" else sy1
        coords = [(sx(p["x"]), fy(p["y"])) for p in pts]
        d = " ".join(f"{'M' if i == 0 else 'L'}{cx:.1f},{cy:.1f}" for i, (cx, cy) in enumerate(coords))
        parts.append(f'<path class="jp-line {cls}" data-series="{escape(s["id"])}" d="{d}"/>')
        lx, ly = coords[-1]
        parts.append(f'<circle class="jp-dot {cls}" data-series="{escape(s["id"])}" cx="{lx:.1f}" cy="{ly:.1f}" r="3.5"/>')

    parts.append(f'<text class="jp-unit-txt" x="{pad_l}" y="{pad_t - 7}">{escape(y1_unit)}</text>')
    parts.append(f'<text class="jp-unit-txt jp-axis-r" x="{width - pad_r}" y="{pad_t - 7}" text-anchor="end">{escape(y2_unit)}</text>')
    parts.append(f'<line class="jp-cross" x1="0" x2="0" y1="{pad_t}" y2="{pad_t + ph:.1f}" visibility="hidden"/>')
    parts.append("</svg>")
    return Markup("".join(parts))


def _svg_bar_line(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    pad_l, pad_r, pad_t, pad_b = 56, 22, 24, 52
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    series = view.get("series") or []
    y_unit = pick_text(view.get("y_unit", ""), loc)
    cats: list[str] = []
    for s in series:
        for p in s.get("points", []):
            lbl = str(p.get("x_en") if loc == "en" and p.get("x_en") else p["x"])
            if lbl not in cats:
                cats.append(lbl)
    if not cats:
        return Markup("")

    all_y = [p["y"] for s in series for p in s.get("points", [])] + [0.0]
    ylo, yhi, yticks = _nice_range(min(all_y), max(all_y), 5)
    def sy(v: float) -> float:
        return pad_t + ph - (v - ylo) / max(yhi - ylo, 1e-6) * ph
    y0 = sy(0.0)
    slot_w = pw / len(cats)

    bar_s = [s for s in series if s.get("kind", "bar") == "bar"]
    line_s = [s for s in series if s.get("kind") == "line"]
    bw = min(22.0, (slot_w * 0.72) / max(len(bar_s), 1))

    parts = [f'<svg class="chart jp-svg" id="svg-{escape(chart_id)}-{escape(view["id"])}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(pick_text(view.get("label"), loc))}">']
    for yt in yticks:
        yy = sy(yt)
        parts.append(f'<line class="jp-grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="jp-axis-txt" x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end">{escape(_fmt_val(yt, y_unit if y_unit == "%" else ""))}</text>')

    parts.append(f'<line class="jp-ref-line" x1="{pad_l}" x2="{width - pad_r}" y1="{y0:.1f}" y2="{y0:.1f}"/>')

    for bi, s in enumerate(bar_s):
        cls = STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1")
        pmap = {str(p.get("x_en") if loc == "en" and p.get("x_en") else p["x"]): p["y"] for p in s.get("points", [])}
        offset = (bi - (len(bar_s) - 1) / 2.0) * (bw + 2)
        for ci, c in enumerate(cats):
            if c not in pmap:
                continue
            v = pmap[c]
            cx = pad_l + (ci + 0.5) * slot_w + offset - bw / 2.0
            yv = sy(v)
            top, bh = (yv, y0 - yv) if v >= 0 else (y0, yv - y0)
            parts.append(f'<rect class="jp-bar {cls}" data-series="{escape(s["id"])}" x="{cx:.1f}" y="{top:.1f}" width="{bw:.1f}" height="{max(bh, 1.5):.1f}" rx="3"/>')

    for s in line_s:
        cls = STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1")
        pmap = {str(p.get("x_en") if loc == "en" and p.get("x_en") else p["x"]): p["y"] for p in s.get("points", [])}
        coords = [(pad_l + (ci + 0.5) * slot_w, sy(pmap[c])) for ci, c in enumerate(cats) if c in pmap]
        if coords:
            d = " ".join(f"{'M' if i == 0 else 'L'}{cx:.1f},{cy:.1f}" for i, (cx, cy) in enumerate(coords))
            parts.append(f'<path class="jp-line {cls}" data-series="{escape(s["id"])}" d="{d}"/>')
            for cx, cy in coords:
                parts.append(f'<circle class="jp-dot {cls}" data-series="{escape(s["id"])}" cx="{cx:.1f}" cy="{cy:.1f}" r="3"/>')

    step = max(1, len(cats) // 8)
    for ci, c in enumerate(cats):
        if ci % step == 0 or ci == len(cats) - 1:
            lbl = c if len(c) <= 13 else c[:12] + "…"
            parts.append(f'<text class="jp-axis-txt" x="{pad_l + (ci + 0.5) * slot_w:.1f}" y="{pad_t + ph + 18:.1f}" text-anchor="middle">{escape(lbl)}</text>')

    if y_unit and y_unit != "%":
        parts.append(f'<text class="jp-unit-txt" x="{pad_l}" y="{pad_t - 7}">{escape(y_unit)}</text>')
    parts.append("</svg>")
    return Markup("".join(parts))


def _svg_hbar(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    s = (view.get("series") or [{}])[0]
    pts = s.get("points_en") if loc == "en" and s.get("points_en") else s.get("points", [])
    if not pts:
        return Markup("")
    pad_l, pad_r, pad_t, pad_b = 185, 62, 18, 28
    row_h = max(24, min(32, (height - pad_t - pad_b) // max(len(pts), 1)))
    real_h = pad_t + pad_b + row_h * len(pts)
    pw = width - pad_l - pad_r
    y_unit = pick_text(view.get("y_unit", ""), loc)
    vmax = max(max(p["y"] for p in pts), 1.0) * 1.08

    def sx(v: float) -> float:
        return pad_l + (v / vmax) * pw

    parts = [f'<svg class="chart jp-svg" id="svg-{escape(chart_id)}-{escape(view["id"])}" viewBox="0 0 {width} {real_h}" role="img" aria-label="{escape(pick_text(view.get("label"), loc))}">']
    for rl in view.get("ref_lines") or []:
        rx = sx(rl["y"])
        parts.append(f'<line class="jp-v-line" x1="{rx:.1f}" x2="{rx:.1f}" y1="{pad_t}" y2="{real_h - pad_b}"/>')

    for i, p in enumerate(pts):
        cy = pad_t + i * row_h + row_h * 0.5
        bw = max((p["y"] / vmax) * pw, 2.5)
        lbl = str(p["x"])
        if len(lbl) > 22:
            lbl = lbl[:21] + "…"
        cls = "jp-s-cn1" if ("中国" in lbl or "CN" in lbl or "China" in lbl or i == 0) else "jp-s-jp1"
        parts.append(f'<text class="jp-axis-txt" x="{pad_l - 10}" y="{cy + 4:.1f}" text-anchor="end">{escape(lbl)}</text>')
        parts.append(f'<rect class="jp-bar {cls}" x="{pad_l}" y="{cy - 8:.1f}" width="{bw:.1f}" height="16" rx="4"/>')
        parts.append(f'<text class="jp-val-txt" x="{pad_l + bw + 7:.1f}" y="{cy + 4:.1f}">{escape(_fmt_val(p["y"], y_unit if y_unit in ("%", "x") else ""))}</text>')

    parts.append("</svg>")
    return Markup("".join(parts))


def _svg_scatter(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    pad_l, pad_r, pad_t, pad_b = 58, 36, 28, 44
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    s = (view.get("series") or [{}])[0]
    pts = s.get("points") or []
    if not pts:
        return Markup("")
    xlo, xhi, xticks = _nice_range(min(min(p["x"] for p in pts), -5), max(p["x"] for p in pts) * 1.08, 6)
    ylo, yhi, yticks = _nice_range(min(min(p["y"] for p in pts), -10), max(p["y"] for p in pts) * 1.1, 6)

    def sx(v: float) -> float:
        return pad_l + (v - xlo) / max(xhi - xlo, 1e-6) * pw
    def sy(v: float) -> float:
        return pad_t + ph - (v - ylo) / max(yhi - ylo, 1e-6) * ph

    parts = [f'<svg class="chart jp-svg" id="svg-{escape(chart_id)}-{escape(view["id"])}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(pick_text(view.get("label"), loc))}">']
    for yt in yticks:
        yy = sy(yt)
        parts.append(f'<line class="jp-grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="jp-axis-txt" x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end">{escape(_fmt_val(yt, "%"))}</text>')
    for xt in xticks:
        xx = sx(xt)
        parts.append(f'<line class="jp-grid" x1="{xx:.1f}" x2="{xx:.1f}" y1="{pad_t}" y2="{pad_t + ph:.1f}"/>')
        parts.append(f'<text class="jp-axis-txt" x="{xx:.1f}" y="{pad_t + ph + 18:.1f}" text-anchor="middle">{escape(_fmt_val(xt, "%"))}</text>')

    x0, y0 = sx(0.0), sy(0.0)
    parts.append(f'<line class="jp-ref-line" x1="{pad_l}" x2="{width - pad_r}" y1="{y0:.1f}" y2="{y0:.1f}"/>')
    parts.append(f'<line class="jp-v-line" x1="{x0:.1f}" x2="{x0:.1f}" y1="{pad_t}" y2="{pad_t + ph:.1f}"/>')
    # Quadrant badges
    q_a = "A · 产出↑ 就业↑" if loc == "zh" else "A · Output↑ Jobs↑"
    q_b = "B · 产出↑ 就业↓" if loc == "zh" else "B · Output↑ Jobs↓"
    parts.append(f'<text class="jp-quad-tag" x="{width - pad_r - 6}" y="{pad_t + 14}" text-anchor="end">{escape(q_a)}</text>')
    parts.append(f'<text class="jp-quad-tag" x="{width - pad_r - 6}" y="{pad_t + ph - 8}" text-anchor="end">{escape(q_b)}</text>')

    for p in pts:
        cx, cy = sx(p["x"]), sy(p["y"])
        lbl = p.get("label_en") if loc == "en" and p.get("label_en") else p.get("label", "")
        if len(lbl) > 10 and loc == "zh":
            lbl = lbl[:8] + "…"
        cls = "jp-s-cn1" if p.get("quad") == "A" else "jp-s-warn"
        parts.append(f'<circle class="jp-dot {cls}" cx="{cx:.1f}" cy="{cy:.1f}" r="5.5"/>')
        anchor = "end" if cx > width - 130 else "start"
        dx = -8 if anchor == "end" else 8
        parts.append(f'<text class="jp-scatter-lbl" x="{cx + dx:.1f}" y="{cy + 4:.1f}" text-anchor="{anchor}">{escape(lbl)}</text>')

    parts.append("</svg>")
    return Markup("".join(parts))


# ---------------------------------------------------------------------------
# MODEL BUILDER & LOCALIZED CONTEXT FOR site/build.py
# ---------------------------------------------------------------------------

def build_japanification_model() -> dict[str, Any]:
    if not V3_BUNDLE.exists():
        return {}
    return json.loads(V3_BUNDLE.read_text(encoding="utf-8"))


def write_japanification_assets(out: Path) -> None:
    """Copy Track 02 v3 JSON payloads (plus legacy chart JSONs for backward link safety) to site/dist/data/japanification/."""
    dst = out / "data/japanification"
    dst_v3 = dst / "v3"
    dst_charts = dst_v3 / "charts"
    dst_charts.mkdir(parents=True, exist_ok=True)
    if V3_BUNDLE.exists():
        shutil.copy2(V3_BUNDLE, dst_v3 / "v3_bundle.json")
    if (V3_DIR / "charts").exists():
        for p in sorted((V3_DIR / "charts").glob("*.json")):
            shutil.copy2(p, dst_charts / p.name)
    if LEGACY_CHARTS_DIR.exists():
        for p in sorted(LEGACY_CHARTS_DIR.glob("*.json")):
            shutil.copy2(p, dst / p.name)


def japanification_context(model: dict[str, Any], loc: str) -> dict[str, Any]:
    if not model:
        return {}
    loc_data = _localize(model, loc)
    raw_charts = model.get("charts") or []
    charts_by_id: dict[str, dict[str, Any]] = {}
    charts_rendered: list[dict[str, Any]] = []

    for raw_c, loc_c in zip(raw_charts, loc_data.get("charts") or []):
        def_id = raw_c.get("default_view") or raw_c["views"][0]["id"]
        def_view = next((v for v in raw_c["views"] if v["id"] == def_id), raw_c["views"][0])
        svg = _render_view_svg(def_view, raw_c["id"], loc)
        item = {
            **loc_c,
            "default_svg": svg,
            "download_json": f"../data/japanification/v3/charts/{raw_c['id']}.json",
            "views_meta": [
                {
                    "id": v["id"],
                    "label": pick_text(v.get("label"), loc),
                    "is_default": v["id"] == def_id,
                    "x_label": pick_text(v.get("x_label"), loc),
                    "series": [
                        {
                            "id": s["id"],
                            "name": pick_text(s.get("name"), loc),
                            "style": STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1"),
                            "country": s.get("country", "CN"),
                        }
                        for s in v.get("series") or []
                    ],
                }
                for v in raw_c["views"]
            ],
        }
        charts_by_id[raw_c["id"]] = item
        charts_rendered.append(item)

    mon = loc_data.get("monitor") or {}
    return {
        "as_of": loc_data.get("as_of", "2026-12-02"),
        "title": mon.get("headline", ""),
        "summary": mon.get("verdict", ""),
        "v3_bundle_href": "../data/japanification/v3/v3_bundle.json",
        "monitor": mon,
        "charts": charts_rendered,
        "charts_by_id": charts_by_id,
        "cohort_tracker": loc_data.get("cohort_tracker") or {},
        "ai_module": loc_data.get("ai_module") or {},
        "alpha": loc_data.get("alpha") or {},
        "library": loc_data.get("library") or {},
    }
