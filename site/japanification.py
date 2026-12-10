"""Track 02 v3 — China Japanification Monitor & Structural Alpha loader and SVG engine.

Reads tracked public artifacts from `data/demo/cn-japanification/v3/v3_bundle.json`
and renders publication-grade Masonry Red server-side SVGs (progressively enhanced
client-side by `site/static/japanification.js`).
"""
from __future__ import annotations

import copy
import json
import math
import re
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

C03_SHORT_TABS = {
    "event_index": {"zh": "信用指数", "en": "Index"},
    "event_gdp": {"zh": "占 GDP (%)", "en": "% GDP"},
    "cn_tsf_shift": {"zh": "社融替代", "en": "TSF Shift"},
    "cn_corp_k": {"zh": "国企/民企", "en": "Corp Split"},
    "calendar_bis": {"zh": "长周期", "en": "Long-Run"},
}

_RE_YYYY = re.compile(r"^(\d{4})$")
_RE_YQ = re.compile(r"^(\d{4})[-_]?Q([1-4])$", re.IGNORECASE)
_RE_YQQ = re.compile(r"^(\d{4})[-_]?Q([1-4])[-_]Q([1-4])$", re.IGNORECASE)
_RE_Y_MQ = re.compile(r"^(\d{4})_(\d{1,2})M_Q([1-4])$", re.IGNORECASE)
_RE_Y_M = re.compile(r"^(\d{4})_(\d{1,2})M$", re.IGNORECASE)
_RE_Y_MM = re.compile(r"^(\d{4})M(\d{1,2})[-_]M(\d{1,2})$", re.IGNORECASE)
_RE_Y_LATEST = re.compile(r"^(\d{4})_latest$", re.IGNORECASE)
_RE_YM = re.compile(r"^(\d{4})[-./](0?[1-9]|1[0-2])$")
_RE_FY = re.compile(r"^FY(\d{4})$", re.IGNORECASE)
_RE_FY_SPAN = re.compile(r"^(\d{4})[-–](\d{4})\s*FY$", re.IGNORECASE)
_RE_YTD = re.compile(r"(Q1[-_]Q3|_10M|_latest|M1[-_]M\d{1,2})", re.IGNORECASE)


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


def _normalize_c07(obj: Any) -> Any:
    """Normalize c07-youth-unemployment wording without modifying source data."""
    if isinstance(obj, str):
        return (
            obj.replace("越低越紧", "越低越难就业")
            .replace("lower=tighter", "lower=harder to find jobs")
        )
    if isinstance(obj, dict):
        return {k: _normalize_c07(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_normalize_c07(x) for x in obj]
    return obj


def _is_finite_num(v: Any) -> bool:
    if v is None or isinstance(v, bool):
        return False
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _period_sort_key(k: Any) -> float | None:
    """Return a chronological float key for period strings, or None for non-period labels."""
    if k is None:
        return None
    s = str(k).strip()
    if not s:
        return None
    m = _RE_YYYY.match(s)
    if m:
        return float(int(m.group(1)))
    m = _RE_YQ.match(s)
    if m:
        return int(m.group(1)) + (int(m.group(2)) - 1) * 0.25
    m = _RE_YQQ.match(s)
    if m:
        y, q2 = int(m.group(1)), int(m.group(3))
        return y + (0.70 if q2 == 3 else min(0.90, q2 * 0.23))
    m = _RE_Y_MQ.match(s)
    if m:
        y, mo, q = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return y + (0.82 if (mo == 10 and q == 3) else min(0.92, mo / 12.0 - 0.01))
    m = _RE_Y_M.match(s)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        return y + (0.83 if mo == 10 else min(0.94, mo / 12.0))
    m = _RE_Y_MM.match(s)
    if m:
        y, mo2 = int(m.group(1)), int(m.group(3))
        return y + (0.83 if mo2 == 10 else min(0.94, mo2 / 12.0))
    m = _RE_Y_LATEST.match(s)
    if m:
        return int(m.group(1)) + 0.95
    m = _RE_YM.match(s)
    if m:
        return int(m.group(1)) + (int(m.group(2)) - 1) / 12.0
    m = _RE_FY.match(s)
    if m:
        return float(int(m.group(1)))
    m = _RE_FY_SPAN.match(s)
    if m:
        return float(int(m.group(1)))
    return None


def _fmt_period_label(raw: Any, view: dict[str, Any], pt: dict[str, Any] | None, loc: str) -> str:
    """Resolve human-readable period/category label for tooltips and axes."""
    s = str(raw) if raw is not None else ""
    if pt and pt.get("label"):
        return pick_text(pt["label"], loc)
    cat_labels = view.get("category_labels") or {}
    if s in cat_labels and cat_labels[s] is not None:
        return pick_text(cat_labels[s], loc)
    if loc == "en" and pt and pt.get("x_en"):
        return str(pt["x_en"])
    m = _RE_Y_MQ.match(s)
    if m and int(m.group(2)) == 10 and int(m.group(3)) == 3:
        y = m.group(1)
        return f"{y} 前三季/10月" if loc == "zh" else f"{y} YTD"
    m = _RE_Y_M.match(s)
    if m and int(m.group(2)) == 10:
        y = m.group(1)
        return f"{y} 前 10 月" if loc == "zh" else f"1–10M {y}"
    m = _RE_Y_MM.match(s)
    if m and int(m.group(2)) == 1 and int(m.group(3)) == 10:
        y = m.group(1)
        return f"{y} 前 10 月" if loc == "zh" else f"1–10M {y}"
    m = _RE_YQQ.match(s)
    if m:
        return f"{m.group(1)}Q{m.group(2)}–Q{m.group(3)}"
    m = _RE_Y_LATEST.match(s)
    if m:
        y = m.group(1)
        return f"{y} 最新" if loc == "zh" else f"{y} Latest"
    for category in view.get("categories", []):
        if isinstance(category, dict) and str(category["id"]) == s:
            return pick_text(category["label"], loc)
    return s


def _fmt_axis_tick(raw: Any, view: dict[str, Any], pt: dict[str, Any] | None, loc: str) -> str:
    s = str(raw) if raw is not None else ""
    m = _RE_FY_SPAN.match(s)
    if m:
        return f"{m.group(1)[2:]}–{m.group(2)[2:]}"
    return _fmt_period_label(raw, view, pt, loc)


def _is_ytd_point(pt: dict[str, Any] | None, raw_x: Any) -> bool:
    if pt and pt.get("is_ytd") is True:
        return True
    cal = str((pt or {}).get("cal") or "")
    rx = str(raw_x or "")
    return bool(_RE_YTD.search(cal) or _RE_YTD.search(rx))


def _fmt_val(v: float, unit: str = "") -> str:
    if abs(v) < 1e-9:
        v = 0.0
    if abs(v) >= 1000:
        s = f"{v:,.0f}"
    elif abs(v) >= 100:
        s = f"{v:.1f}".rstrip("0").rstrip(".")
    else:
        s = f"{v:.2f}".rstrip("0").rstrip(".")
    if s in ("-0", "-0.0", ""):
        s = "0"
    if unit == "%":
        return f"{s}%"
    if unit == "x":
        return f"{s}x"
    return s


def _unit_suffix(unit_text: str) -> str:
    u = (unit_text or "").strip()
    if u == "%":
        return "%"
    if u == "x" or u.endswith("(x)"):
        return "x"
    return ""


def _nice_range(lo: float, hi: float, n: int = 5) -> tuple[float, float, list[float]]:
    ticks = list(nice_ticks(lo, hi, n))
    if not ticks:
        hi_v = hi if hi > lo else lo + 1.0
        return lo, hi_v, [lo, hi_v]
    return ticks[0], ticks[-1], ticks


def _padded_range(lo: float, hi: float, n: int = 5) -> tuple[float, float, list[float]]:
    orig_lo, orig_hi = float(lo), float(hi)
    span = max(orig_hi - orig_lo, 1e-6)
    hi_pad = orig_hi + max(span * 0.08, abs(orig_hi) * 0.05)
    if orig_lo < 0:
        lo_pad = orig_lo - span * 0.05
    elif orig_lo == 0:
        lo_pad = 0.0
    else:
        lo_pad = max(0.0, orig_lo - span * 0.05)
    ylo, yhi, ticks = _nice_range(lo_pad, hi_pad, n)
    step = abs(ticks[1] - ticks[0]) if len(ticks) > 1 else 1.0
    while ticks[-1] < orig_hi - 1e-9:
        ticks.append(round(ticks[-1] + step, 10))
    while ticks[0] > orig_lo + 1e-9:
        ticks.insert(0, round(ticks[0] - step, 10))
    return ticks[0], ticks[-1], ticks


def _resolve_categories(view: dict[str, Any]) -> tuple[list[str], dict[str, int], dict[str, dict[str, Any]], bool]:
    raw_cats: list[str] = []
    pt_by_cat: dict[str, dict[str, Any]] = {}
    t_by_cat: dict[str, float] = {}
    for s in view.get("series") or []:
        for p in s.get("points") or []:
            raw = str(p.get("x"))
            if raw not in pt_by_cat:
                pt_by_cat[raw] = p
                raw_cats.append(raw)
            if raw not in t_by_cat and _is_finite_num(p.get("t")):
                t_by_cat[raw] = float(p["t"])

    explicit = view.get("categories")
    if isinstance(explicit, list) and len(explicit) > 0:
        cats = [str(c["id"] if isinstance(c, dict) else c) for c in explicit]
        time_ordered = all((c in t_by_cat or _period_sort_key(c) is not None) for c in cats)
    else:
        time_ordered = len(raw_cats) > 0 and all(
            (c in t_by_cat or _period_sort_key(c) is not None) for c in raw_cats
        )
        if time_ordered:
            cats = sorted(
                raw_cats,
                key=lambda c: t_by_cat[c] if c in t_by_cat else (_period_sort_key(c) or 0.0),
            )
        else:
            cats = raw_cats

    cat_idx = {c: i for i, c in enumerate(cats)}
    return cats, cat_idx, pt_by_cat, time_ordered


def _prepare_series_points(
    s: dict[str, Any],
    x_mode: str,
    cat_idx: dict[str, int],
    time_ordered: bool,
) -> list[tuple[bool, Any, float | None, dict[str, Any], str]]:
    """Return ordered list of (is_valid, x_coord_key, y_val, pt, raw_x)."""
    items: list[tuple[float, int, bool, Any, float | None, dict[str, Any], str]] = []
    last_pos = -1.0
    for orig_i, pt in enumerate(s.get("points") or []):
        raw_x = str(pt.get("x"))
        y_raw = pt.get("y")
        y_ok = _is_finite_num(y_raw)
        y_val = float(y_raw) if y_ok else None

        if x_mode == "category":
            idx = cat_idx.get(raw_x, -1)
            valid = idx >= 0 and y_ok
            sort_pos = float(idx) if idx >= 0 else (last_pos + 0.5)
            if idx >= 0:
                last_pos = float(idx)
            items.append((sort_pos, orig_i, valid, raw_x, y_val, pt, raw_x))
        else:
            x_raw = pt.get("x")
            x_ok = _is_finite_num(x_raw)
            x_val = float(x_raw) if x_ok else None
            valid = x_ok and y_ok
            sort_pos = x_val if x_val is not None else (last_pos + 0.5)
            if x_val is not None:
                last_pos = x_val
            items.append((sort_pos, orig_i, valid, x_val, y_val, pt, raw_x))

    if x_mode == "numeric" or time_ordered or len(cat_idx) > 0:
        items.sort(key=lambda item: (item[0], item[1]))
    return [(it[2], it[3], it[4], it[5], it[6]) for it in items]


def _svg_open(view: dict[str, Any], chart_id: str, loc: str, width: int, height: int) -> list[str]:
    title_txt = pick_text(view.get("label"), loc) or chart_id
    x_lbl = pick_text(view.get("x_label"), loc)
    s_names = ", ".join(
        pick_text(s.get("name"), loc)
        for s in (view.get("series") or [])
        if pick_text(s.get("name"), loc)
    )
    desc_txt = " — ".join(p for p in (x_lbl, s_names) if p) or title_txt
    return [
        f'<svg class="chart jp-svg" id="svg-{escape(chart_id)}-{escape(view["id"])}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title_txt)}">',
        f"<title>{escape(title_txt)}</title>",
        f"<desc>{escape(desc_txt)}</desc>",
    ]


def _render_v_lines(
    parts: list[str],
    v_lines: list[dict[str, Any]],
    sx: Any,
    pad_l: int,
    pad_r: int,
    pad_t: int,
    y_top: float,
    y_bot: float,
    width: int,
    loc: str,
    *,
    has_right_unit: bool = False,
) -> None:
    for vl in v_lines:
        if not _is_finite_num(vl.get("x")):
            continue
        vx = sx(float(vl["x"]))
        if pad_l <= vx <= width - pad_r:
            parts.append(
                f'<line class="jp-v-line" x1="{vx:.1f}" x2="{vx:.1f}" y1="{y_top:.1f}" y2="{y_bot:.1f}"/>'
            )
            lbl = pick_text(vl.get("label"), loc)
            if lbl:
                if vx - pad_l < 70:
                    lx, ly, anchor = vx + 6, pad_t + 14, "start"
                elif (has_right_unit and width - pad_r - vx < 70) or (width - pad_r - vx < 45):
                    lx, ly, anchor = vx - 6, pad_t + 14, "end"
                else:
                    lx, ly, anchor = vx, pad_t - 7, "middle"
                parts.append(
                    f'<text class="jp-anno-txt" x="{lx:.1f}" y="{ly}" text-anchor="{anchor}">{escape(lbl)}</text>'
                )


def _render_series_path_and_dots(
    parts: list[str],
    cls: str,
    sid: str,
    ordered_pts: list[tuple[bool, Any, float | None, dict[str, Any], str]],
    sx: Any,
    sy: Any,
) -> tuple[float, float, float, dict[str, Any], str] | None:
    """Emit segmented SVG path(s), YTD dashed final segment, and endpoint dot.

    Returns (last_cx, last_cy, last_y, last_pt, last_raw_x) for endpoint annotation, or None.
    """
    segments: list[list[tuple[float, float, float, dict[str, Any], str]]] = []
    cur: list[tuple[float, float, float, dict[str, Any], str]] = []
    for valid, x_key, y_val, pt, raw_x in ordered_pts:
        if not valid or y_val is None:
            if cur:
                segments.append(cur)
                cur = []
            continue
        cx, cy = sx(x_key), sy(y_val)
        cur.append((cx, cy, y_val, pt, raw_x))
    if cur:
        segments.append(cur)

    if not segments:
        return None

    last_seg = segments[-1]
    last_cx, last_cy, last_y, last_pt, last_raw_x = last_seg[-1]
    is_ytd = _is_ytd_point(last_pt, last_raw_x)

    solid_segments = list(segments[:-1])
    ytd_seg: tuple[tuple[float, float], tuple[float, float]] | None = None
    if is_ytd:
        if len(last_seg) >= 2:
            solid_segments.append(last_seg[:-1])
            p0, p1 = last_seg[-2], last_seg[-1]
            ytd_seg = ((p0[0], p0[1]), (p1[0], p1[1]))
    else:
        solid_segments.append(last_seg)

    d_parts: list[str] = []
    for seg in solid_segments:
        if len(seg) >= 2:
            d_parts.append(
                " ".join(f"{'M' if i == 0 else 'L'}{cx:.1f},{cy:.1f}" for i, (cx, cy, _, _, _) in enumerate(seg))
            )
        elif len(seg) == 1 and seg is not last_seg:
            cx, cy, _, _, _ = seg[0]
            parts.append(
                f'<circle class="jp-dot {cls}" data-series="{escape(sid)}" cx="{cx:.1f}" cy="{cy:.1f}" r="3"/>'
            )

    if d_parts:
        parts.append(f'<path class="jp-line {cls}" data-series="{escape(sid)}" d="{" ".join(d_parts)}"/>')

    if ytd_seg is not None:
        (x0, y0), (x1, y1) = ytd_seg
        parts.append(
            f'<path class="jp-line jp-line-ytd {cls}" data-series="{escape(sid)}" '
            f'stroke-dasharray="4 3" d="M{x0:.1f},{y0:.1f} L{x1:.1f},{y1:.1f}"/>'
        )

    dot_cls = f"jp-dot jp-dot-ytd {cls}" if is_ytd else f"jp-dot {cls}"
    parts.append(
        f'<circle class="{dot_cls}" data-series="{escape(sid)}" cx="{last_cx:.1f}" cy="{last_cy:.1f}" r="3.5"/>'
    )
    return (last_cx, last_cy, last_y, last_pt, last_raw_x)


def _render_end_annotations(
    parts: list[str],
    endpoints: list[dict[str, Any]],
    panel_top: float,
    panel_bot: float,
) -> None:
    if not endpoints:
        return
    ordered = sorted(endpoints, key=lambda e: e["y"])
    for i in range(1, len(ordered)):
        if ordered[i]["y"] < ordered[i - 1]["y"] + 14.0:
            ordered[i]["y"] = ordered[i - 1]["y"] + 14.0
    max_y = panel_bot - 4.0
    min_y = panel_top + 10.0
    if ordered[-1]["y"] > max_y:
        ordered[-1]["y"] = max_y
        for i in range(len(ordered) - 2, -1, -1):
            if ordered[i]["y"] > ordered[i + 1]["y"] - 14.0:
                ordered[i]["y"] = ordered[i + 1]["y"] - 14.0
        if ordered[0]["y"] < min_y:
            ordered[0]["y"] = min_y
    for ep in ordered:
        parts.append(
            f'<text class="jp-end-lbl {ep["cls"]}" x="{ep["x"] + 7:.1f}" y="{ep["y"] + 3.5:.1f}" text-anchor="start">{escape(ep["text"])}</text>'
        )


def _render_view_svg(view: dict[str, Any], chart_id: str, loc: str, width: int = 760, height: int = 310) -> Markup:
    """Render server-side Masonry Red SVG for any v3 / v3.2 chart type."""
    ctype = view.get("chart_type", "line")
    if ctype == "hbar":
        return _svg_hbar(view, chart_id, loc, width=width, height=max(height, 290))
    if ctype == "scatter":
        return _svg_scatter(view, chart_id, loc, width=width, height=340)
    if ctype in ("grouped_bar", "bar_line"):
        return _svg_bar_line(view, chart_id, loc, width=width, height=height)
    if ctype == "stacked_dual" or view.get("id") == "event_time_dual":
        return _svg_stacked_dual(view, chart_id, loc, width=width, height=max(height, 380))
    if ctype == "dual_line":
        return _svg_dual_line(view, chart_id, loc, width=width, height=height)
    return _svg_line(view, chart_id, loc, width=width, height=height)


def _svg_line(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    series = view.get("series") or []
    show_end_labels = width >= 520 and len(series) <= 4 and view.get("end_annotations") is not False
    pad_l, pad_r, pad_t, pad_b = 56, (68 if show_end_labels else 22), 32, 42
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    x_mode = view.get("x_mode", "numeric")
    y_unit = pick_text(view.get("y_unit", ""), loc)
    unit_sfx = _unit_suffix(y_unit)

    all_y = [float(p["y"]) for s in series for p in s.get("points", []) if _is_finite_num(p.get("y"))]
    for rl in view.get("ref_lines") or []:
        if _is_finite_num(rl.get("y")):
            all_y.append(float(rl["y"]))
    if not all_y:
        return Markup("")
    ylo, yhi, yticks = _padded_range(min(all_y), max(all_y), 5)
    if yhi == ylo:
        yhi = ylo + 1.0

    def sy(v: float) -> float:
        return pad_t + ph - (v - ylo) / (yhi - ylo) * ph

    cat_idx: dict[str, int] = {}
    time_ordered = False
    if x_mode == "numeric":
        all_x = [float(p["x"]) for s in series for p in s.get("points", []) if _is_finite_num(p.get("x"))]
        if not all_x:
            return Markup("")
        xlo, xhi = min(all_x), max(all_x)
        if xhi == xlo:
            xhi = xlo + 1.0

        def sx(v: Any) -> float:
            return pad_l + (float(v) - xlo) / (xhi - xlo) * pw

        _, _, xticks = _nice_range(xlo, xhi, 7)
        x_tick_pairs = [
            (
                sx(t),
                (
                    f"T{t:+g}"
                    if xlo < 0 and xhi < 100 and t != 0
                    else ("T=0" if xlo < 0 and xhi < 100 and t == 0 else f"{t:g}")
                ),
            )
            for t in xticks
            if xlo - 0.01 <= t <= xhi + 0.01
        ]
    else:
        cats, cat_idx, pt_by_cat, time_ordered = _resolve_categories(view)
        if not cats:
            return Markup("")
        n = max(len(cats) - 1, 1)

        def sx(v: Any) -> float:
            return pad_l + cat_idx.get(str(v), 0) / n * pw

        step = max(1, len(cats) // 7)
        x_tick_pairs = [
            (sx(cats[i]), _fmt_axis_tick(cats[i], view, pt_by_cat.get(cats[i]), loc))
            for i in range(0, len(cats), step)
        ]
        if cats and (len(cats) - 1) % step != 0:
            x_tick_pairs.append((sx(cats[-1]), _fmt_axis_tick(cats[-1], view, pt_by_cat.get(cats[-1]), loc)))

    parts = _svg_open(view, chart_id, loc, width, height)
    for yt in yticks:
        yy = sy(yt)
        parts.append(f'<line class="jp-grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(
            f'<text class="jp-axis-txt" x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end">'
            f'{escape(_fmt_val(yt, unit_sfx))}</text>'
        )

    gb = view.get("gap_band")
    if gb and x_mode == "numeric" and _is_finite_num(gb.get("x1")) and _is_finite_num(gb.get("x2")):
        gx1, gx2 = sx(gb["x1"]), sx(gb["x2"])
        parts.append(
            f'<rect class="jp-gap-band" x="{gx1:.1f}" y="{pad_t}" width="{max(gx2 - gx1, 4):.1f}" height="{ph:.1f}"/>'
        )
        parts.append(
            f'<text class="jp-anno-txt" x="{(gx1 + gx2)/2:.1f}" y="{pad_t + 14}" text-anchor="middle">'
            f'{escape(pick_text(gb.get("label"), loc))}</text>'
        )

    for rl in view.get("ref_lines") or []:
        if not _is_finite_num(rl.get("y")):
            continue
        ry = sy(float(rl["y"]))
        parts.append(f'<line class="jp-ref-line" x1="{pad_l}" x2="{width - pad_r}" y1="{ry:.1f}" y2="{ry:.1f}"/>')
        if rl.get("label"):
            parts.append(
                f'<text class="jp-anno-txt" x="{width - pad_r - 4}" y="{ry - 5:.1f}" text-anchor="end">'
                f'{escape(pick_text(rl["label"], loc))}</text>'
            )

    if x_mode == "numeric":
        _render_v_lines(parts, view.get("v_lines") or [], sx, pad_l, pad_r, pad_t, pad_t, pad_t + ph, width, loc)

    parts.append(f'<line class="jp-axis-line" x1="{pad_l}" x2="{width - pad_r}" y1="{pad_t + ph:.1f}" y2="{pad_t + ph:.1f}"/>')
    for tx, tlbl in x_tick_pairs:
        parts.append(f'<text class="jp-axis-txt" x="{tx:.1f}" y="{pad_t + ph + 18:.1f}" text-anchor="middle">{escape(tlbl)}</text>')

    endpoints: list[dict[str, Any]] = []
    for s in series:
        cls = STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1")
        ordered_pts = _prepare_series_points(s, x_mode, cat_idx, time_ordered)
        ep = _render_series_path_and_dots(parts, cls, s["id"], ordered_pts, sx, sy)
        if ep and show_end_labels:
            lx, ly, last_y, _, _ = ep
            endpoints.append({"cls": cls, "x": lx, "y": ly, "text": _fmt_val(last_y, unit_sfx)})

    if show_end_labels:
        _render_end_annotations(parts, endpoints, pad_t, pad_t + ph)

    parts.append(f'<line class="jp-cross" x1="0" x2="0" y1="{pad_t}" y2="{pad_t + ph:.1f}" visibility="hidden"/>')
    if y_unit and y_unit not in ("%", "x"):
        parts.append(f'<text class="jp-unit-txt" x="{pad_l}" y="16">{escape(y_unit)}</text>')
    parts.append("</svg>")
    return Markup("".join(parts))


def _svg_dual_line(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    pad_l, pad_r, pad_t, pad_b = 54, 54, 32, 42
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    series = view.get("series") or []
    x_mode = view.get("x_mode", "numeric")
    y1_unit = pick_text(view.get("y_unit", ""), loc)
    y2_unit = pick_text(view.get("y2_unit", ""), loc)

    left_s = [s for s in series if s.get("axis", "left") == "left"]
    right_s = [s for s in series if s.get("axis") == "right"]
    y1_vals = [float(p["y"]) for s in left_s for p in s.get("points", []) if _is_finite_num(p.get("y"))] or [0.0, 1.0]
    y2_vals = [float(p["y"]) for s in right_s for p in s.get("points", []) if _is_finite_num(p.get("y"))] or [0.0, 1.0]
    y1lo, y1hi, y1ticks = _padded_range(min(y1_vals), max(y1_vals), 5)
    y2lo, y2hi, y2ticks = _padded_range(min(y2_vals), max(y2_vals), 5)

    def sy1(v: float) -> float:
        return pad_t + ph - (v - y1lo) / max(y1hi - y1lo, 1e-6) * ph

    def sy2(v: float) -> float:
        return pad_t + ph - (v - y2lo) / max(y2hi - y2lo, 1e-6) * ph

    cat_idx: dict[str, int] = {}
    time_ordered = False
    if x_mode == "numeric":
        all_x = [float(p["x"]) for s in series for p in s.get("points", []) if _is_finite_num(p.get("x"))]
        if not all_x:
            return Markup("")
        xlo, xhi = min(all_x), max(all_x)
        if xhi == xlo:
            xhi = xlo + 1.0

        def sx(v: Any) -> float:
            return pad_l + (float(v) - xlo) / max(xhi - xlo, 1e-6) * pw

        _, _, xticks = _nice_range(xlo, xhi, 7)
        x_tick_pairs = [
            (sx(t), (f"T{t:+g}" if xlo < 0 and xhi < 100 and t != 0 else ("T=0" if xlo < 0 and xhi < 100 and t == 0 else f"{t:g}")))
            for t in xticks
            if xlo - 0.01 <= t <= xhi + 0.01
        ]
    else:
        cats, cat_idx, pt_by_cat, time_ordered = _resolve_categories(view)
        if not cats:
            return Markup("")
        n = max(len(cats) - 1, 1)

        def sx(v: Any) -> float:
            return pad_l + cat_idx.get(str(v), 0) / n * pw

        step = max(1, len(cats) // 7)
        x_tick_pairs = [
            (sx(cats[i]), _fmt_axis_tick(cats[i], view, pt_by_cat.get(cats[i]), loc))
            for i in range(0, len(cats), step)
        ]
        if cats and (len(cats) - 1) % step != 0:
            x_tick_pairs.append((sx(cats[-1]), _fmt_axis_tick(cats[-1], view, pt_by_cat.get(cats[-1]), loc)))

    parts = _svg_open(view, chart_id, loc, width, height)
    for yt in y1ticks:
        yy = sy1(yt)
        parts.append(f'<line class="jp-grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="jp-axis-txt" x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end">{escape(_fmt_val(yt))}</text>')
    for yt in y2ticks:
        yy = sy2(yt)
        parts.append(f'<text class="jp-axis-txt jp-axis-r" x="{width - pad_r + 8}" y="{yy + 4:.1f}" text-anchor="start">{escape(_fmt_val(yt))}</text>')

    if x_mode == "numeric":
        _render_v_lines(
            parts, view.get("v_lines") or [], sx, pad_l, pad_r, pad_t, pad_t, pad_t + ph, width, loc,
            has_right_unit=bool(y2_unit),
        )

    parts.append(f'<line class="jp-axis-line" x1="{pad_l}" x2="{width - pad_r}" y1="{pad_t + ph:.1f}" y2="{pad_t + ph:.1f}"/>')
    for tx, tlbl in x_tick_pairs:
        parts.append(f'<text class="jp-axis-txt" x="{tx:.1f}" y="{pad_t + ph + 18:.1f}" text-anchor="middle">{escape(tlbl)}</text>')

    for s in series:
        cls = STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1")
        fy = sy2 if s.get("axis") == "right" else sy1
        ordered_pts = _prepare_series_points(s, x_mode, cat_idx, time_ordered)
        _render_series_path_and_dots(parts, cls, s["id"], ordered_pts, sx, fy)

    parts.append(f'<text class="jp-unit-txt" x="{pad_l}" y="16">{escape(y1_unit)}</text>')
    parts.append(f'<text class="jp-unit-txt jp-axis-r" x="{width - pad_r}" y="16" text-anchor="end">{escape(y2_unit)}</text>')
    parts.append(f'<line class="jp-cross" x1="0" x2="0" y1="{pad_t}" y2="{pad_t + ph:.1f}" visibility="hidden"/>')
    parts.append("</svg>")
    return Markup("".join(parts))


def _svg_stacked_dual(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    """Two vertically stacked aligned SVG panels sharing one X-axis and crosshair."""
    series = view.get("series") or []
    show_end_labels = width >= 520 and len(series) <= 4 and view.get("end_annotations") is not False
    pad_l, pad_r, pad_t, pad_b = 56, (68 if show_end_labels else 24), 32, 42
    gap_h = 38
    pw = width - pad_l - pad_r
    avail_h = max(height - pad_t - pad_b - gap_h, 160)
    ph1 = round(avail_h * 0.5)
    ph2 = avail_h - ph1
    top1, bot1 = pad_t, pad_t + ph1
    top2, bot2 = bot1 + gap_h, bot1 + gap_h + ph2

    x_mode = view.get("x_mode", "numeric")
    y1_unit = pick_text(view.get("y_unit", ""), loc)
    y2_unit = pick_text(view.get("y2_unit", ""), loc)
    u1_sfx = _unit_suffix(y1_unit)
    u2_sfx = _unit_suffix(y2_unit)

    left_s = [s for s in series if s.get("axis", "left") != "right"]
    right_s = [s for s in series if s.get("axis") == "right"]
    y1_vals = [float(p["y"]) for s in left_s for p in s.get("points", []) if _is_finite_num(p.get("y"))] or [0.0, 1.0]
    y2_vals = [float(p["y"]) for s in right_s for p in s.get("points", []) if _is_finite_num(p.get("y"))] or [0.0, 1.0]
    y1lo, y1hi, y1ticks = _padded_range(min(y1_vals), max(y1_vals), 4)
    y2lo, y2hi, y2ticks = _padded_range(min(y2_vals), max(y2_vals), 4)

    def sy1(v: float) -> float:
        return top1 + ph1 - (v - y1lo) / max(y1hi - y1lo, 1e-6) * ph1

    def sy2(v: float) -> float:
        return top2 + ph2 - (v - y2lo) / max(y2hi - y2lo, 1e-6) * ph2

    cat_idx: dict[str, int] = {}
    time_ordered = False
    if x_mode == "numeric":
        all_x = [float(p["x"]) for s in series for p in s.get("points", []) if _is_finite_num(p.get("x"))]
        if not all_x:
            return Markup("")
        xlo, xhi = min(all_x), max(all_x)
        if xhi == xlo:
            xhi = xlo + 1.0

        def sx(v: Any) -> float:
            return pad_l + (float(v) - xlo) / max(xhi - xlo, 1e-6) * pw

        _, _, xticks = _nice_range(xlo, xhi, 7)
        x_tick_pairs = [
            (sx(t), (f"T{t:+g}" if xlo < 0 and xhi < 100 and t != 0 else ("T=0" if xlo < 0 and xhi < 100 and t == 0 else f"{t:g}")))
            for t in xticks
            if xlo - 0.01 <= t <= xhi + 0.01
        ]
    else:
        cats, cat_idx, pt_by_cat, time_ordered = _resolve_categories(view)
        if not cats:
            return Markup("")
        n = max(len(cats) - 1, 1)

        def sx(v: Any) -> float:
            return pad_l + cat_idx.get(str(v), 0) / n * pw

        step = max(1, len(cats) // 7)
        x_tick_pairs = [
            (sx(cats[i]), _fmt_axis_tick(cats[i], view, pt_by_cat.get(cats[i]), loc))
            for i in range(0, len(cats), step)
        ]

    parts = _svg_open(view, chart_id, loc, width, height)
    # Top panel grid & ticks
    for yt in y1ticks:
        yy = sy1(yt)
        parts.append(f'<line class="jp-grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="jp-axis-txt" x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end">{escape(_fmt_val(yt, u1_sfx))}</text>')
    parts.append(f'<line class="jp-axis-line" x1="{pad_l}" x2="{width - pad_r}" y1="{bot1:.1f}" y2="{bot1:.1f}"/>')

    # Bottom panel grid & ticks
    for yt in y2ticks:
        yy = sy2(yt)
        parts.append(f'<line class="jp-grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="jp-axis-txt jp-axis-r" x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end">{escape(_fmt_val(yt, u2_sfx))}</text>')
    parts.append(f'<line class="jp-axis-line" x1="{pad_l}" x2="{width - pad_r}" y1="{bot2:.1f}" y2="{bot2:.1f}"/>')

    # Shared vertical event markers across both panels
    if x_mode == "numeric":
        _render_v_lines(parts, view.get("v_lines") or [], sx, pad_l, pad_r, pad_t, top1, bot2, width, loc)

    # Shared X ticks at bottom
    for tx, tlbl in x_tick_pairs:
        parts.append(f'<text class="jp-axis-txt" x="{tx:.1f}" y="{bot2 + 18:.1f}" text-anchor="middle">{escape(tlbl)}</text>')

    # Panel titles / units
    top_title = pick_text(view.get("top_title"), loc) or y1_unit
    bot_title = pick_text(view.get("bottom_title"), loc) or y2_unit
    if top_title:
        parts.append(f'<text class="jp-unit-txt" x="{pad_l}" y="16">{escape(top_title)}</text>')
    if bot_title:
        parts.append(f'<text class="jp-unit-txt jp-axis-r" x="{pad_l}" y="{top2 - 10:.1f}">{escape(bot_title)}</text>')

    # Render series in respective panels
    ep_top: list[dict[str, Any]] = []
    ep_bot: list[dict[str, Any]] = []
    for s in series:
        cls = STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1")
        is_right = s.get("axis") == "right"
        fy = sy2 if is_right else sy1
        ordered_pts = _prepare_series_points(s, x_mode, cat_idx, time_ordered)
        ep = _render_series_path_and_dots(parts, cls, s["id"], ordered_pts, sx, fy)
        if ep and show_end_labels:
            lx, ly, last_y, _, _ = ep
            target = ep_bot if is_right else ep_top
            target.append({"cls": cls, "x": lx, "y": ly, "text": _fmt_val(last_y, u2_sfx if is_right else u1_sfx)})

    if show_end_labels:
        _render_end_annotations(parts, ep_top, top1, bot1)
        _render_end_annotations(parts, ep_bot, top2, bot2)

    parts.append(f'<line class="jp-cross" x1="0" x2="0" y1="{top1:.1f}" y2="{bot2:.1f}" visibility="hidden"/>')
    parts.append("</svg>")
    return Markup("".join(parts))


def _svg_bar_line(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    pad_l, pad_r, pad_t, pad_b = 56, 22, 32, 56
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    series = view.get("series") or []
    y_unit = pick_text(view.get("y_unit", ""), loc)
    unit_sfx = _unit_suffix(y_unit)
    cats, cat_idx, pt_by_cat, _ = _resolve_categories(view)
    if not cats:
        return Markup("")

    all_y = [float(p["y"]) for s in series for p in s.get("points", []) if _is_finite_num(p.get("y"))] + [0.0]
    ylo, yhi, yticks = _padded_range(min(all_y), max(all_y), 5)

    def sy(v: float) -> float:
        return pad_t + ph - (v - ylo) / max(yhi - ylo, 1e-6) * ph

    y0 = sy(0.0)
    slot_w = pw / len(cats)

    bar_s = [s for s in series if s.get("kind", "bar") == "bar"]
    line_s = [s for s in series if s.get("kind") == "line"]
    bw = min(22.0, (slot_w * 0.72) / max(len(bar_s), 1))

    parts = _svg_open(view, chart_id, loc, width, height)
    for yt in yticks:
        yy = sy(yt)
        parts.append(f'<line class="jp-grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="jp-axis-txt" x="{pad_l - 8}" y="{yy + 4:.1f}" text-anchor="end">{escape(_fmt_val(yt, unit_sfx))}</text>')

    # Category gap band (e.g. C04 jp_fof 1997-2005 deleveraging)
    gb = view.get("gap_band")
    if not gb and view.get("id") == "jp_fof":
        gb = {
            "x1_cat": "1997-1999 FY",
            "x2_cat": "2002-2005 FY",
            "label": {"zh": "1997–2005 主动缩表期", "en": "1997–2005 Deleveraging"},
        }
    if gb:
        i1 = cat_idx.get(str(gb.get("x1_cat", gb.get("x1"))), -1)
        i2 = cat_idx.get(str(gb.get("x2_cat", gb.get("x2"))), -1)
        if i1 >= 0 and i2 >= 0:
            lo_i, hi_i = min(i1, i2), max(i1, i2)
            gx1 = pad_l + lo_i * slot_w
            gx2 = pad_l + (hi_i + 1) * slot_w
            parts.append(
                f'<rect class="jp-gap-band" x="{gx1:.1f}" y="{pad_t}" width="{max(gx2 - gx1, 4):.1f}" height="{ph:.1f}"/>'
            )
            lbl = pick_text(gb.get("label"), loc)
            if lbl:
                parts.append(
                    f'<text class="jp-anno-txt" x="{(gx1 + gx2)/2:.1f}" y="{pad_t + 14}" text-anchor="middle">{escape(lbl)}</text>'
                )

    parts.append(f'<line class="jp-ref-line" x1="{pad_l}" x2="{width - pad_r}" y1="{y0:.1f}" y2="{y0:.1f}"/>')

    for bi, s in enumerate(bar_s):
        cls = STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1")
        pmap: dict[str, float] = {}
        for p in s.get("points", []):
            if _is_finite_num(p.get("y")):
                pmap[str(p["x"])] = float(p["y"])
        offset = (bi - (len(bar_s) - 1) / 2.0) * (bw + 2)
        for ci, c in enumerate(cats):
            if c not in pmap:
                continue
            v = pmap[c]
            cx = pad_l + (ci + 0.5) * slot_w + offset - bw / 2.0
            yv = sy(v)
            top, bh = (yv, y0 - yv) if v >= 0 else (y0, yv - y0)
            parts.append(
                f'<rect class="jp-bar {cls}" data-series="{escape(s["id"])}" x="{cx:.1f}" y="{top:.1f}" '
                f'width="{bw:.1f}" height="{max(bh, 1.5):.1f}" rx="3"/>'
            )

    for s in line_s:
        cls = STYLE_CLASS.get(s.get("style", "cn-primary"), "jp-s-cn1")
        pmap_pt: dict[str, dict[str, Any]] = {}
        for p in s.get("points", []):
            if _is_finite_num(p.get("y")):
                pmap_pt[str(p["x"])] = p
        segments: list[list[tuple[float, float, dict[str, Any], str]]] = []
        cur: list[tuple[float, float, dict[str, Any], str]] = []
        for ci, c in enumerate(cats):
            if c not in pmap_pt:
                if cur:
                    segments.append(cur)
                    cur = []
                continue
            pt = pmap_pt[c]
            cur.append((pad_l + (ci + 0.5) * slot_w, sy(float(pt["y"])), pt, c))
        if cur:
            segments.append(cur)
        if segments:
            d_parts = [
                " ".join(f"{'M' if i == 0 else 'L'}{cx:.1f},{cy:.1f}" for i, (cx, cy, _, _) in enumerate(seg))
                for seg in segments if len(seg) >= 2
            ]
            if d_parts:
                parts.append(f'<path class="jp-line {cls}" data-series="{escape(s["id"])}" d="{" ".join(d_parts)}"/>')
            for seg in segments:
                for cx, cy, pt, raw_c in seg:
                    dcls = f"jp-dot jp-dot-ytd {cls}" if _is_ytd_point(pt, raw_c) else f"jp-dot {cls}"
                    parts.append(f'<circle class="{dcls}" data-series="{escape(s["id"])}" cx="{cx:.1f}" cy="{cy:.1f}" r="3"/>')

    step = max(1, len(cats) // 8)
    for ci, c in enumerate(cats):
        if ci % step == 0 or ci == len(cats) - 1:
            lbl = _fmt_axis_tick(c, view, pt_by_cat.get(c), loc)
            if len(lbl) > 13:
                lbl = lbl[:12] + "…"
            parts.append(
                f'<text class="jp-axis-txt" x="{pad_l + (ci + 0.5) * slot_w:.1f}" '
                f'y="{pad_t + ph + 18:.1f}" text-anchor="middle">{escape(lbl)}</text>'
            )

    if y_unit and y_unit not in ("%", "x"):
        parts.append(f'<text class="jp-unit-txt" x="{pad_l}" y="16">{escape(y_unit)}</text>')
    parts.append(f'<line class="jp-cross" x1="0" x2="0" y1="{pad_t}" y2="{pad_t + ph:.1f}" visibility="hidden"/>')
    parts.append("</svg>")
    return Markup("".join(parts))


def _svg_hbar(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    s = (view.get("series") or [{}])[0]
    pts = s.get("points_en") if loc == "en" and s.get("points_en") else s.get("points", [])
    pts = [p for p in pts if _is_finite_num(p.get("y"))]
    if not pts:
        return Markup("")
    pad_l, pad_r, pad_t, pad_b = 185, 62, 18, 28
    row_h = max(24, min(32, (height - pad_t - pad_b) // max(len(pts), 1)))
    real_h = pad_t + pad_b + row_h * len(pts)
    pw = width - pad_l - pad_r
    y_unit = pick_text(view.get("y_unit", ""), loc)
    unit_sfx = _unit_suffix(y_unit)
    vmax = max(max(float(p["y"]) for p in pts), 1.0) * 1.10

    def sx(v: float) -> float:
        return pad_l + (v / vmax) * pw

    parts = _svg_open(view, chart_id, loc, width, real_h)
    for rl in view.get("ref_lines") or []:
        if _is_finite_num(rl.get("y")):
            rx = sx(float(rl["y"]))
            parts.append(f'<line class="jp-v-line" x1="{rx:.1f}" x2="{rx:.1f}" y1="{pad_t}" y2="{real_h - pad_b}"/>')

    for i, p in enumerate(pts):
        cy = pad_t + i * row_h + row_h * 0.5
        val = float(p["y"])
        bw = max((val / vmax) * pw, 2.5)
        full_lbl = str(p["x"])
        lbl = full_lbl if len(full_lbl) <= 22 else full_lbl[:21] + "…"
        cls = "jp-s-jp1" if full_lbl.startswith(("日本", "Japan")) else STYLE_CLASS.get(s.get("style"), "jp-s-cn1")
        parts.append('<g class="jp-hbar-row">')
        parts.append(f'<text class="jp-axis-txt" x="{pad_l - 10}" y="{cy + 4:.1f}" text-anchor="end">{escape(lbl)}</text>')
        parts.append(f'<rect class="jp-bar {cls}" x="{pad_l}" y="{cy - 8:.1f}" width="{bw:.1f}" height="16" rx="4"/>')
        parts.append(f'<text class="jp-val-txt" x="{pad_l + bw + 7:.1f}" y="{cy + 4:.1f}">{escape(_fmt_val(val, unit_sfx))}</text>')
        parts.append("</g>")

    parts.append("</svg>")
    return Markup("".join(parts))


def _svg_scatter(view: dict[str, Any], chart_id: str, loc: str, *, width: int, height: int) -> Markup:
    pad_l, pad_r, pad_t, pad_b = 58, 36, 32, 44
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    s = (view.get("series") or [{}])[0]
    pts = [p for p in (s.get("points") or []) if _is_finite_num(p.get("x")) and _is_finite_num(p.get("y"))]
    if not pts:
        return Markup("")
    xlo, xhi, xticks = _padded_range(min(min(float(p["x"]) for p in pts), -5.0), max(float(p["x"]) for p in pts), 6)
    ylo, yhi, yticks = _padded_range(min(min(float(p["y"]) for p in pts), -10.0), max(float(p["y"]) for p in pts), 6)

    def sx(v: float) -> float:
        return pad_l + (v - xlo) / max(xhi - xlo, 1e-6) * pw

    def sy(v: float) -> float:
        return pad_t + ph - (v - ylo) / max(yhi - ylo, 1e-6) * ph

    parts = _svg_open(view, chart_id, loc, width, height)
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
    q_a = "A · 产出↑ 就业↑" if loc == "zh" else "A · Output↑ Jobs↑"
    q_b = "B · 产出↑ 就业↓" if loc == "zh" else "B · Output↑ Jobs↓"
    parts.append(f'<text class="jp-quad-tag" x="{width - pad_r - 6}" y="{pad_t + 14}" text-anchor="end">{escape(q_a)}</text>')
    parts.append(f'<text class="jp-quad-tag" x="{width - pad_r - 6}" y="{pad_t + ph - 8}" text-anchor="end">{escape(q_b)}</text>')

    for p in pts:
        cx, cy = sx(float(p["x"])), sy(float(p["y"]))
        lbl = p.get("label_en") if loc == "en" and p.get("label_en") else p.get("label", "")
        if len(lbl) > 10 and loc == "zh":
            lbl = lbl[:8] + "…"
        cls = "jp-s-cn1" if p.get("quad") == "A" else "jp-s-warn"
        parts.append(f'<circle class="jp-dot {cls}" cx="{cx:.1f}" cy="{cy:.1f}" r="5.5"/>')
        anchor = "end" if cx > width - 130 else "start"
        dx = -8 if anchor == "end" else 8
        parts.append(f'<text class="jp-scatter-lbl" x="{cx + dx:.1f}" y="{cy + 4:.1f}" text-anchor="{anchor}">{escape(lbl)}</text>')

    parts.append(f'<line class="jp-cross" x1="0" x2="0" y1="{pad_t}" y2="{pad_t + ph:.1f}" visibility="hidden"/>')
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


def _view_tab_label(chart_id: str, view: dict[str, Any], loc: str, use_short_c03: bool) -> str:
    if chart_id == "c03-credit" and use_short_c03 and view.get("id") in C03_SHORT_TABS:
        return pick_text(C03_SHORT_TABS[view["id"]], loc)
    return pick_text(view.get("label"), loc)


def japanification_context(model: dict[str, Any], loc: str) -> dict[str, Any]:
    if not model:
        return {}
    loc_data = _localize(model, loc)
    raw_charts = model.get("charts") or []
    charts_by_id: dict[str, dict[str, Any]] = {}
    charts_rendered: list[dict[str, Any]] = []

    for raw_c, loc_c in zip(raw_charts, loc_data.get("charts") or []):
        cid = raw_c["id"]
        if cid == "c07-youth-unemployment":
            raw_c = _normalize_c07(copy.deepcopy(raw_c))
            loc_c = _normalize_c07(loc_c)

        use_short_c03 = False
        if cid == "c03-credit":
            limit = 12 if loc == "zh" else 20
            use_short_c03 = any(len(pick_text(v.get("label"), loc)) > limit for v in raw_c.get("views") or [])

        def_id = raw_c.get("default_view") or raw_c["views"][0]["id"]
        def_view = next((v for v in raw_c["views"] if v["id"] == def_id), raw_c["views"][0])
        svg = _render_view_svg(def_view, cid, loc)

        item = {
            **loc_c,
            "default_svg": svg,
            "download_json": f"../data/japanification/v3/charts/{cid}.json",
            "views_meta": [
                {
                    "id": v["id"],
                    "label": _view_tab_label(cid, v, loc, use_short_c03),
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
        if loc_c.get("display_num") is not None:
            item["display_num"] = loc_c.get("display_num")
        charts_by_id[cid] = item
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
        "signoff": loc_data.get("signoff") or {},
        "research_page": loc_data.get("research_page") or {},
    }
