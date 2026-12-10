"""Track 02 — China Japanification Monitor offline loader and SVG chart renderers.

Reads only tracked public artifacts:
  - research/cases/cn-japanification/{case.yaml, evidence/sources.yaml, content/*.yaml}
  - data/demo/cn-japanification/charts/01-credit.json .. 06-bop.json

Follows Masonry Red design tokens and the existing site/static/charts.js tooltip contract.
"""
from __future__ import annotations

import json
import math
import shutil
from html import escape
from pathlib import Path
from typing import Any

import yaml
from markupsafe import Markup

from charts import nice_ticks

ROOT = Path(__file__).resolve().parents[1]
CASE_DIR = ROOT / "research/cases/cn-japanification"
CHARTS_DIR = ROOT / "data/demo/cn-japanification/charts"
V2_DATA_PATH = ROOT / "data/demo/cn-japanification/japanification_v2.json"

CHART_FILES = (
    ("01-credit", "01-credit.json"),
    ("02-housing", "02-housing.json"),
    ("03-prices", "03-prices.json"),
    ("04-households", "04-households.json"),
    ("05-employment", "05-employment.json"),
    ("06-bop", "06-bop.json"),
)

STATUS_META = {
    "green": {"tone": "good", "symbol": "●", "zh": "改善", "en": "Improving"},
    "red": {"tone": "bad", "symbol": "▲", "zh": "恶化", "en": "Deteriorating"},
    "yellow": {"tone": "warn", "symbol": "◆", "zh": "分化 / 混合", "en": "Mixed"},
    "gray": {"tone": "muted", "symbol": "○", "zh": "缺项 / 过期", "en": "Missing / stale"},
}

SERIES_CLASSES = ("jp-s0", "jp-s1", "jp-s2", "jp-s3", "jp-s4")


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def pick_text(val: Any, loc: str) -> str:
    if val is None:
        return ""
    if isinstance(val, dict):
        if loc in val and val[loc] is not None:
            return str(val[loc])
        for fallback in ("en", "zh"):
            if fallback in val and val[fallback] is not None:
                return str(val[fallback])
        return ""
    return str(val)


def _pick_list(val: Any, loc: str) -> list[str]:
    if not val:
        return []
    if isinstance(val, dict) and (loc in val or "en" in val or "zh" in val):
        raw = val.get(loc) or val.get("en") or val.get("zh") or []
        return [str(x) for x in raw] if isinstance(raw, list) else [str(raw)]
    if isinstance(val, list):
        return [pick_text(x, loc) for x in val if pick_text(x, loc)]
    return [str(val)]


def _period_num(period: str) -> float:
    p = str(period).strip()
    if "Q" in p:
        y, q = p.split("Q", 1)
        return int(y) + (int(q) - 1) * 0.25
    if "-" in p:
        parts = p.split("-")
        return int(parts[0]) + (int(parts[1]) - 1) / 12.0
    if "H" in p:
        y, h = p.split("H", 1)
        return int(y) + (int(h) - 1) * 0.5
    return float(p)


def _fmt_num(v: float | None, unit: str = "", digits: int = 1) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    if unit in ("percent", "%"):
        return f"{v:.{digits}f}%"
    if unit == "percent_gdp":
        return f"{v:.{digits}f}%"
    if unit == "percentage_points":
        return f"{v:+.{digits}f} pp"
    if unit == "JPY_trillion":
        return f"{v:,.1f}"
    if unit == "CNY_trillion":
        return f"{v:,.1f}"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    return f"{v:.{digits}f}"


def _unit_label(unit: str, loc: str) -> str:
    zh = {
        "JPY_trillion": "万亿日元",
        "CNY_trillion": "万亿元人民币",
        "percent_gdp": "占 GDP 比重（%）",
        "percent": "%",
        "percentage_points": "百分点",
        "index_peak_100": "峰值 = 100",
        "applications_per_100_graduates": "每百名本科毕业生报考人次",
        "persons": "人",
        "JPY_billion": "十亿日元",
    }
    en = {
        "JPY_trillion": "JPY tn",
        "CNY_trillion": "CNY tn",
        "percent_gdp": "% of GDP",
        "percent": "%",
        "percentage_points": "pp",
        "index_peak_100": "Peak = 100",
        "applications_per_100_graduates": "Applications / 100 grads",
        "persons": "persons",
        "JPY_billion": "JPY bn",
    }
    return (zh if loc == "zh" else en).get(unit, unit)


def _svg_multi_line(
    series_list: list[dict],
    *,
    chart_id: str,
    label: str,
    unit: str,
    loc: str,
    width: int = 580,
    height: int = 230,
    ref_line: float | None = None,
    x_mode: str = "period",  # "period" | "numeric"
    break_x: list[tuple[float, str]] | None = None,
    highlight_band: tuple[float, float, str] | None = None,
    digits: int = 1,
) -> Markup:
    """Render a crisp Masonry-Red SVG multi-line chart compatible with site/static/charts.js."""
    pad_l, pad_r, pad_t, pad_b = 50, 22, 18, 28
    all_pts = [pt for s in series_list for pt in s.get("points", [])]
    if not all_pts:
        msg = "暂无可绘制的公开观测。" if loc == "zh" else "No public observations available."
        return Markup(f'<p class="muted small">{escape(msg)}</p>')

    xs = [pt["x"] for pt in all_pts]
    ys = [pt["y"] for pt in all_pts]
    if ref_line is not None:
        ys.append(ref_line)
    x_min, x_max = min(xs), max(xs)
    if x_min == x_max:
        x_min, x_max = x_min - 1, x_max + 1
    ticks = nice_ticks(min(ys), max(ys), n=4)
    y0, y1 = ticks[0], ticks[-1]
    iw, ih = width - pad_l - pad_r, height - pad_t - pad_b

    def sx(v: float) -> float:
        return pad_l + iw * (v - x_min) / (x_max - x_min or 1.0)

    def sy(v: float) -> float:
        return pad_t + ih * (1.0 - (v - y0) / (y1 - y0 or 1.0))

    parts = [
        f'<svg class="chart jp-svg" id="{escape(chart_id)}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="{escape(label)}">'
    ]

    if highlight_band:
        b0, b1, blabel = highlight_band
        bx0 = max(pad_l, sx(b0))
        bx1 = min(width - pad_r, sx(b1))
        if bx1 > bx0:
            parts.append(
                f'<rect class="jp-band" x="{bx0:.1f}" y="{pad_t}" width="{bx1 - bx0:.1f}" height="{ih}"/>'
            )
            parts.append(
                f'<text class="jp-band-label" x="{(bx0 + bx1) / 2:.1f}" y="{pad_t + 11}" text-anchor="middle">{escape(blabel)}</text>'
            )

    for t in ticks:
        yy = sy(t)
        parts.append(f'<line class="grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(
            f'<text class="tick" x="{pad_l - 6}" y="{yy + 4:.1f}" text-anchor="end">{escape(_fmt_num(t, unit, digits=0 if abs(t) >= 100 else digits))}</text>'
        )

    if ref_line is not None and y0 <= ref_line <= y1:
        ry = sy(ref_line)
        parts.append(f'<line class="ref" x1="{pad_l}" x2="{width - pad_r}" y1="{ry:.1f}" y2="{ry:.1f}"/>')

    if break_x:
        for bx_val, bx_label in break_x:
            if x_min <= bx_val <= x_max:
                xx = sx(bx_val)
                parts.append(
                    f'<line class="jp-break" x1="{xx:.1f}" x2="{xx:.1f}" y1="{pad_t}" y2="{height - pad_b}"/>'
                )
                parts.append(
                    f'<text class="jp-break-label" x="{min(width - pad_r - 4, xx + 4):.1f}" y="{pad_t + 10}" text-anchor="start">{escape(bx_label)}</text>'
                )

    # X axis ticks (first, middle, last unique x values)
    uniq_x = sorted({(pt["x"], pt["x_label"]) for pt in all_pts}, key=lambda pair: pair[0])
    tick_indices = sorted({0, len(uniq_x) // 2, len(uniq_x) - 1}) if len(uniq_x) > 2 else list(range(len(uniq_x)))
    for idx in tick_indices:
        xv, xl = uniq_x[idx]
        anchor = "start" if idx == 0 else ("end" if idx == len(uniq_x) - 1 else "middle")
        parts.append(f'<text class="tick" x="{sx(xv):.1f}" y="{height - 6}" text-anchor="{anchor}">{escape(xl)}</text>')

    # Draw series
    for idx, s in enumerate(series_list):
        pts = sorted(s.get("points", []), key=lambda p: p["x"])
        if not pts:
            continue
        cls = s.get("cls") or SERIES_CLASSES[idx % len(SERIES_CLASSES)]
        scatter_only = bool(s.get("scatter_only"))
        max_gap = s.get("max_gap")
        if not scatter_only and len(pts) >= 2:
            segs = []
            for i, pt in enumerate(pts):
                cmd = "M"
                if i > 0:
                    gap = pt["x"] - pts[i - 1]["x"]
                    if not pt.get("break_before") and (max_gap is None or gap <= max_gap):
                        cmd = "L"
                segs.append(f"{cmd}{sx(pt['x']):.1f},{sy(pt['y']):.1f}")
            parts.append(f'<path class="series {cls}" d="{" ".join(segs)}"/>')
        if scatter_only or len(pts) <= 16:
            r = 3.2 if scatter_only else 2.6
            for pt in pts:
                parts.append(f'<circle class="jp-dot {cls}" cx="{sx(pt["x"]):.1f}" cy="{sy(pt["y"]):.1f}" r="{r}"/>')
        else:
            last = pts[-1]
            parts.append(f'<circle class="end {cls}" cx="{sx(last["x"]):.1f}" cy="{sy(last["y"]):.1f}" r="3.5"/>')

    parts.append('<line class="cross" x1="0" x2="0" y1="0" y2="0" visibility="hidden"/>')
    parts.append("</svg>")

    # Build tooltip data aligned by unique x coordinate
    by_x: dict[float, dict[str, Any]] = {}
    for s in series_list:
        sname = s["name"]
        for pt in s.get("points", []):
            slot = by_x.setdefault(pt["x"], {"x_label": pt["x_label"], "entries": [], "y_vals": []})
            slot["y_vals"].append(pt["y"])
            val_str = pt.get("tip_value") or _fmt_num(pt["y"], unit, digits=digits)
            slot["entries"].append(f"{sname}: {val_str}")
    sorted_xs = sorted(by_x.keys())
    unit_suffix = _unit_label(unit, loc)
    tip_data = {
        "x": [round(sx(xv), 1) for xv in sorted_xs],
        "y": [round(sy(sum(by_x[xv]["y_vals"]) / len(by_x[xv]["y_vals"])), 1) for xv in sorted_xs],
        "labels": [by_x[xv]["x_label"] for xv in sorted_xs],
        "values": [" · ".join(by_x[xv]["entries"]) for xv in sorted_xs],
        "details": [unit_suffix] * len(sorted_xs),
        "top": pad_t,
        "bottom": height - pad_b,
    }
    encoded = json.dumps(tip_data, ensure_ascii=False).replace("<", "\\u003c")
    parts.append(f'<script type="application/json" data-for="{escape(chart_id)}">{encoded}</script>')
    return Markup("".join(parts))


def _svg_grouped_bars(
    periods: list[dict],
    components: list[tuple[str, str, str]],  # (key, label, cls)
    *,
    chart_id: str,
    label: str,
    unit: str,
    loc: str,
    width: int = 580,
    height: int = 230,
) -> Markup:
    """Grouped bar chart for China BoP (CNY trillion) with current-account marker."""
    pad_l, pad_r, pad_t, pad_b = 50, 20, 18, 32
    vals = [0.0]
    for p in periods:
        bd = p.get("breakdown", {})
        for k, _, _ in components:
            if k in bd and bd[k] is not None:
                vals.append(float(bd[k]))
        if bd.get("current_account") is not None:
            vals.append(float(bd["current_account"]))
    ticks = nice_ticks(min(vals), max(vals), n=4)
    y0, y1 = ticks[0], ticks[-1]
    iw, ih = width - pad_l - pad_r, height - pad_t - pad_b

    def sy(v: float) -> float:
        return pad_t + ih * (1.0 - (v - y0) / (y1 - y0 or 1.0))

    zero_y = sy(0.0)
    n_groups = max(len(periods), 1)
    group_w = iw / n_groups
    bar_area = group_w * 0.72
    bar_w = bar_area / max(len(components), 1)

    parts = [
        f'<svg class="chart jp-svg" id="{escape(chart_id)}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="{escape(label)}">'
    ]
    for t in ticks:
        yy = sy(t)
        parts.append(f'<line class="grid" x1="{pad_l}" x2="{width - pad_r}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        parts.append(f'<text class="tick" x="{pad_l - 6}" y="{yy + 4:.1f}" text-anchor="end">{t:.1f}</text>')
    parts.append(f'<line class="ref" x1="{pad_l}" x2="{width - pad_r}" y1="{zero_y:.1f}" y2="{zero_y:.1f}"/>')

    xs, ys, labels, values = [], [], [], []
    for gi, p in enumerate(periods):
        gx = pad_l + gi * group_w + (group_w - bar_area) / 2
        cx = pad_l + (gi + 0.5) * group_w
        bd = p.get("breakdown", {})
        status_tag = p.get("status", "")
        plabel = f"{p['period']} ({status_tag})" if status_tag else p["period"]
        parts.append(f'<text class="tick" x="{cx:.1f}" y="{height - 8}" text-anchor="middle">{escape(plabel)}</text>')
        tip_items = []
        for ci, (k, cname, cls) in enumerate(components):
            v = bd.get(k)
            if v is None:
                continue
            bx = gx + ci * bar_w + 1
            by = sy(v)
            top = min(by, zero_y)
            bh = max(abs(zero_y - by), 1.0)
            parts.append(f'<rect class="jp-bar {cls}" x="{bx:.1f}" y="{top:.1f}" width="{max(bar_w - 2, 4):.1f}" height="{bh:.1f}" rx="2"/>')
            tip_items.append(f"{cname}: {v:+.2f}")
        ca = bd.get("current_account")
        if ca is not None:
            cay = sy(ca)
            parts.append(f'<circle class="end jp-s0" cx="{cx:.1f}" cy="{cay:.1f}" r="4"/>')
            ca_lbl = "经常账户" if loc == "zh" else "Current account"
            tip_items.append(f"{ca_lbl}: {ca:+.2f}")
        xs.append(round(cx, 1))
        ys.append(round(sy(ca if ca is not None else 0.0), 1))
        labels.append(plabel)
        values.append(" · ".join(tip_items))

    parts.append('<line class="cross" x1="0" x2="0" y1="0" y2="0" visibility="hidden"/>')
    parts.append("</svg>")
    unit_suffix = _unit_label(unit, loc)
    tip_data = {
        "x": xs,
        "y": ys,
        "labels": labels,
        "values": values,
        "details": [unit_suffix] * len(xs),
        "top": pad_t,
        "bottom": height - pad_b,
    }
    encoded = json.dumps(tip_data, ensure_ascii=False).replace("<", "\\u003c")
    parts.append(f'<script type="application/json" data-for="{escape(chart_id)}">{encoded}</script>')
    return Markup("".join(parts))


# ------------------------------------------------------------------ 6 chart builders
def _build_chart_01(raw: dict, loc: str) -> dict:
    facets_nominal = []
    facets_gdp = []
    archived = raw.get("archived_comparison") or {}
    vintage = archived.get("vintage") or raw.get("as_of", "")

    for facet in raw.get("facets", []):
        geo = facet["geography"]
        geo_name = ("日本" if geo == "JP" else "中国") if loc == "zh" else ("Japan" if geo == "JP" else "China")
        window = f"{facet['start']}–{facet['end']}"
        by_id = {s["series_id"]: s for s in facet.get("series", [])}
        prefix = "jp" if geo == "JP" else "cn"
        nfc_nom = by_id.get(f"{prefix}_bis_nfc_credit_nominal")
        hh_nom = by_id.get(f"{prefix}_bis_household_credit_nominal")
        nfc_gdp = by_id.get(f"{prefix}_bis_nfc_credit_gdp")
        hh_gdp = by_id.get(f"{prefix}_bis_household_credit_gdp")

        def _pct_change(s: dict | None) -> str:
            pts = (s or {}).get("points") or []
            if len(pts) < 2 or not pts[0]["value"]:
                return "—"
            chg = (pts[-1]["value"] / pts[0]["value"] - 1.0) * 100.0
            return f"{chg:+.2f}%"

        def _pp_change(s: dict | None) -> str:
            pts = (s or {}).get("points") or []
            if len(pts) < 2:
                return "—"
            chg = pts[-1]["value"] - pts[0]["value"]
            return f"{chg:+.1f} pp"

        nfc_label = "非金融企业" if loc == "zh" else "Non-financial corps"
        hh_label = "住户及 NPISH" if loc == "zh" else "Households & NPISH"

        nom_unit = (nfc_nom or {}).get("unit", f"{facet['currency']}_trillion")
        nom_series = []
        if nfc_nom:
            nom_series.append({
                "name": nfc_label, "cls": "jp-s0",
                "points": [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in nfc_nom["points"]],
            })
        if hh_nom:
            nom_series.append({
                "name": hh_label, "cls": "jp-s1",
                "points": [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in hh_nom["points"]],
            })
        facets_nominal.append({
            "geo": geo,
            "heading": f"{geo_name} · {window}",
            "unit": _unit_label(nom_unit, loc),
            "badges": [
                {"label": nfc_label, "value": _pct_change(nfc_nom), "cls": "jp-s0"},
                {"label": hh_label, "value": _pct_change(hh_nom), "cls": "jp-s1"},
            ],
            "svg": _svg_multi_line(
                nom_series,
                chart_id=f"jp-c01-{geo.lower()}-nom",
                label=f"{geo_name} {window} {_unit_label(nom_unit, loc)}",
                unit=nom_unit,
                loc=loc,
            ),
        })

        gdp_series = []
        if nfc_gdp:
            gdp_series.append({
                "name": nfc_label, "cls": "jp-s0",
                "points": [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in nfc_gdp["points"]],
            })
        if hh_gdp:
            gdp_series.append({
                "name": hh_label, "cls": "jp-s1",
                "points": [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in hh_gdp["points"]],
            })
        facets_gdp.append({
            "geo": geo,
            "heading": f"{geo_name} · {window}",
            "unit": _unit_label("percent_gdp", loc),
            "badges": [
                {"label": nfc_label, "value": _pp_change(nfc_gdp), "cls": "jp-s0"},
                {"label": hh_label, "value": _pp_change(hh_gdp), "cls": "jp-s1"},
            ],
            "svg": _svg_multi_line(
                gdp_series,
                chart_id=f"jp-c01-{geo.lower()}-gdp",
                label=f"{geo_name} {window} {_unit_label('percent_gdp', loc)}",
                unit="percent_gdp",
                loc=loc,
            ),
        })

    return {
        "id": "01-credit",
        "kind": "credit_toggle",
        "as_of": raw.get("as_of", ""),
        "vintage": vintage,
        "meta_note": (
            f"BIS 市值与断点调整口径（版本 {vintage}）。两国名义余额采用各自本币，不共轴；住户口径含非营利机构（NPISH）。"
            if loc == "zh"
            else f"BIS market-value, break-adjusted basis (vintage {vintage}). Nominal balances use separate local currencies (not shared-axis); households include NPISH."
        ),
        "facets_nominal": facets_nominal,
        "facets_gdp": facets_gdp,
    }


def _build_chart_02(raw: dict, loc: str) -> dict:
    peak_series = []
    peak_badges = []
    for idx, pa in enumerate(raw.get("peak_adjusted", [])):
        geo = pa["geography"]
        geo_name = ("日本实际住宅价" if geo == "JP" else "中国实际住宅价") if loc == "zh" else ("Japan real house prices" if geo == "JP" else "China real house prices")
        pk = pa["peak"]
        pts = pa["series"][0]["points"]
        last = pts[-1]
        peak_badges.append({
            "label": f"{geo_name} ({pk['period']} = 100)",
            "value": f"{last['value']:.1f} ({last['period']}, +{last['quarter_from_peak']}Q)",
            "cls": f"jp-s{idx}",
        })
        peak_series.append({
            "name": geo_name,
            "cls": f"jp-s{idx}",
            "points": [
                {
                    "x": float(p["quarter_from_peak"]),
                    "y": float(p["value"]),
                    "x_label": f"+{p['quarter_from_peak']}Q",
                    "tip_value": f"{p['value']:.1f} ({p['period']}, BIS {p['raw_value']:.1f})",
                }
                for p in pts
            ],
        })
    peak_svg = _svg_multi_line(
        peak_series,
        chart_id="jp-c02-peak",
        label="BIS 实际住宅价格峰值归一化（峰值=100）" if loc == "zh" else "BIS real house prices normalized to local peak = 100",
        unit="index_peak_100",
        loc=loc,
        ref_line=100.0,
        x_mode="numeric",
        width=620,
        height=240,
    )

    cn_cal = raw.get("china_calendar") or {}
    cn_series = []
    cn_badges = []
    name_map = {
        "cn_property_development_investment_ytd_yoy": ("房地产开发投资累计同比", "Property dev. investment (YTD YoY)", "jp-s0"),
        "cn_land_conveyance_revenue_ytd_yoy": ("国有土地出让收入累计同比", "Land conveyance revenue (YTD YoY)", "jp-s2"),
    }
    for s in cn_cal.get("series", []):
        zh_n, en_n, cls = name_map.get(s["series_id"], (s["series_id"], s["series_id"], "jp-s0"))
        sname = zh_n if loc == "zh" else en_n
        pts = s["points"]
        cn_badges.append({"label": sname, "value": f"{pts[-1]['value']:+.1f}% ({pts[-1]['period']})", "cls": cls})
        cn_series.append({
            "name": sname,
            "cls": cls,
            "max_gap": 0.35,
            "points": [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in pts],
        })
    reused = cn_cal.get("reused_context") or {}
    if reused.get("points"):
        rpts = [p for p in reused["points"] if p["period"] >= "2021-01"]
        rname = "商品房销售面积累计同比（背景）" if loc == "zh" else "Residential floor space sold YTD YoY (context)"
        cn_badges.append({"label": rname, "value": f"{rpts[-1]['value']:+.1f}% ({rpts[-1]['period']})", "cls": "jp-s1"})
        cn_series.append({
            "name": rname,
            "cls": "jp-s1",
            "max_gap": 0.35,
            "points": [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in rpts],
        })
    cn_svg = _svg_multi_line(
        cn_series,
        chart_id="jp-c02-cn-cal",
        label="中国房地产投资与土地出让收入累计同比" if loc == "zh" else "China property investment and land conveyance revenue YTD YoY",
        unit="percent",
        loc=loc,
        ref_line=0.0,
        width=620,
        height=240,
    )

    return {
        "id": "02-housing",
        "kind": "housing_dual",
        "as_of": raw.get("as_of", ""),
        "peak_heading": "BIS 实际住宅价格：各自局部峰值 = 100（横轴为距峰季度）" if loc == "zh" else "BIS real house prices: local peak = 100 (quarters from peak)",
        "peak_badges": peak_badges,
        "peak_svg": peak_svg,
        "cn_heading": "中国日历时间副图：地产开发投资与土地出让收入（名义累计同比，%）" if loc == "zh" else "China calendar sub-chart: property investment & land revenue (nominal YTD YoY, %)",
        "cn_badges": cn_badges,
        "cn_svg": cn_svg,
        "meta_note": (
            "BIS 实际住宅价格（版本 2026-11-26）与日本地价指数口径不同；中国副图保留国家统计局与财政部原始累计同比频率。"
            if loc == "zh"
            else "BIS real residential property prices (vintage 2026-11-26) differ from Japanese land-price indices; China sub-chart preserves official NBS and MOF YTD YoY frequency."
        ),
    }


def _build_chart_03(raw: dict, loc: str) -> dict:
    labels_map = {
        "gdp_deflator": ("GDP 平减指数同比（%）", "GDP deflator YoY (%)"),
        "core_cpi": ("核心 CPI 同比（%）", "Core CPI YoY (%)"),
        "producer_prices": ("生产价格同比（中国 PPI / 日本 CGPI，%）", "Producer prices YoY (CN PPI / JP CGPI, %)"),
    }
    scope_notes = {
        "gdp_deflator": (
            "日本 1995Q1 切换 SNA 基准（ESRI 2000 基准 → 2020 基准），断点处不连线；中国复用 Track 01 平减指数口径。",
            "Japan switches SNA benchmark at 1995Q1 (ESRI 2000 → 2020 base; line broken); China reuses Track 01 GDP deflator.",
        ),
        "core_cpi": (
            "排除项不同：中国核心 CPI 排除食品和能源；日本核心 CPI 排除生鲜食品（全国 2025 基期链接序列）。",
            "Exclusions differ: China core CPI excludes food & energy; Japan core CPI excludes fresh food (nationwide 2025-linked base).",
        ),
        "producer_prices": (
            "覆盖口径不同：中国为工业生产者出厂价格（PPI）；日本为日本银行国内企业商品价格指数（CGPI）。",
            "Scope differs: China covers industrial factory-gate PPI; Japan covers BoJ domestic corporate goods price index (CGPI).",
        ),
    }
    facets = []
    for f in raw.get("facets", []):
        metric = f["metric"]
        title_zh, title_en = labels_map.get(metric, (metric, metric))
        note_zh, note_en = scope_notes.get(metric, ("", ""))

        # CN series
        cn_s = f["CN"]
        cn_pts = [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in cn_s["points"]]
        cn_svg = _svg_multi_line(
            [{"name": "中国" if loc == "zh" else "China", "cls": "jp-s0", "points": cn_pts}],
            chart_id=f"jp-c03-{metric}-cn",
            label=f"{title_zh if loc == 'zh' else title_en} — {'中国' if loc == 'zh' else 'China'}",
            unit="percent",
            loc=loc,
            ref_line=0.0,
            width=460,
            height=190,
        )

        # JP series (may have multiple segments, e.g. 1995Q1 SNA break)
        jp_series = []
        jp_breaks = []
        jp_segs = f["JP"] if isinstance(f["JP"], list) else [f["JP"]]
        for sidx, seg in enumerate(jp_segs):
            seg_name = seg.get("segment", "")
            for s in seg.get("series", []):
                pts = [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in s["points"]]
                jp_series.append({
                    "name": f"{'日本' if loc == 'zh' else 'Japan'} ({seg_name})" if len(jp_segs) > 1 else ("日本" if loc == "zh" else "Japan"),
                    "cls": "jp-s1" if sidx == 0 else "jp-s2",
                    "points": pts,
                })
        if metric == "gdp_deflator" and raw.get("jp_deflator_sna_break"):
            jp_breaks.append((_period_num(raw["jp_deflator_sna_break"]), "1995Q1 SNA"))
        jp_svg = _svg_multi_line(
            jp_series,
            chart_id=f"jp-c03-{metric}-jp",
            label=f"{title_zh if loc == 'zh' else title_en} — {'日本' if loc == 'zh' else 'Japan'}",
            unit="percent",
            loc=loc,
            ref_line=0.0,
            break_x=jp_breaks,
            width=460,
            height=190,
        )
        cn_last = cn_s["points"][-1]
        jp_last = jp_segs[-1]["series"][0]["points"][-1]
        facets.append({
            "metric": metric,
            "title": title_zh if loc == "zh" else title_en,
            "note": note_zh if loc == "zh" else note_en,
            "cn_latest": f"{cn_last['value']:+.1f}% ({cn_last['period']})",
            "jp_latest": f"{jp_last['value']:+.1f}% ({jp_last['period']})",
            "cn_svg": cn_svg,
            "jp_svg": jp_svg,
        })
    return {
        "id": "03-prices",
        "kind": "prices_facets",
        "as_of": raw.get("as_of", ""),
        "facets": facets,
    }


def _build_chart_04(raw: dict, loc: str) -> dict:
    # China: Q1-Q4 same-quarter cumulative APC
    cn_groups = raw.get("CN", {}).get("groups", [])
    cn_series = []
    cn_badges = []
    seg_cls = {"Q1": "jp-s3", "Q2": "jp-s2", "Q3": "jp-s0", "Q4": "jp-s1"}
    for g in cn_groups:
        seg = g["segment"]
        pts = g["series"][0]["points"]
        lbl = f"中国 {seg}" if loc == "zh" else f"China {seg}"
        cn_series.append({
            "name": lbl,
            "cls": seg_cls.get(seg, "jp-s0"),
            "points": [
                {
                    "x": float(p["period"][:4]),
                    "y": float(p["value"]),
                    "x_label": p["period"][:4],
                    "tip_value": f"{p['value']:.2f}% ({p['period']})",
                }
                for p in pts
            ],
        })
        if seg == "Q3" and len(pts) >= 2:
            prev, curr = pts[-2], pts[-1]
            diff = curr["value"] - prev["value"]
            cn_badges.append({
                "label": f"{prev['period']} → {curr['period']}",
                "value": f"{prev['value']:.2f}% → {curr['value']:.2f}% ({diff:+.2f} pp)",
                "cls": "jp-s0",
            })
    cn_svg = _svg_multi_line(
        cn_series,
        chart_id="jp-c04-cn-apc",
        label="中国全国住户同季累计平均消费倾向（%）" if loc == "zh" else "China household same-quarter cumulative average propensity to consume (%)",
        unit="percent",
        loc=loc,
        x_mode="numeric",
        digits=2,
        width=580,
        height=230,
    )

    # Japan: ESRI SNA saving ratio (1993SNA vs 2008SNA, broken at 1994)
    jp_raw = raw.get("JP") or {}
    jp_series = []
    jp_badges = []
    for idx, seg in enumerate(jp_raw.get("series", [])):
        seg_id = seg["segment"]
        ratio_s = next((s for s in seg["series"] if s["series_id"] == "jp_household_saving_ratio"), None)
        if not ratio_s:
            continue
        pts = ratio_s["points"]
        sname = "日本储蓄率 (1993SNA)" if seg_id == "ESRI_HH_1993SNA" else "日本储蓄率 (2008SNA)"
        if loc == "en":
            sname = "Japan saving ratio (1993SNA)" if seg_id == "ESRI_HH_1993SNA" else "Japan saving ratio (2008SNA)"
        jp_series.append({
            "name": sname,
            "cls": "jp-s1" if idx == 0 else "jp-s0",
            "points": [{"x": float(p["period"]), "y": float(p["value"]), "x_label": p["period"]} for p in pts],
        })
        jp_badges.append({
            "label": f"{pts[0]['period']}–{pts[-1]['period']}",
            "value": f"{pts[0]['value']:.1f}% → {pts[-1]['value']:.1f}%",
            "cls": "jp-s1" if idx == 0 else "jp-s0",
        })
    fw = jp_raw.get("focus_window") or {}
    band = (float(fw["start"]), float(fw["end"]), f"{fw['start']}–{fw['end']}") if fw else None
    jp_svg = _svg_multi_line(
        jp_series,
        chart_id="jp-c04-jp-saving",
        label="日本国民账户住户净储蓄率（%，1994 年 SNA 口径分段）" if loc == "zh" else "Japan SNA household net saving ratio (%, 1994 SNA break)",
        unit="percent",
        loc=loc,
        ref_line=0.0,
        break_x=[(1994.0, "1994 SNA")],
        highlight_band=band,
        x_mode="numeric",
        width=580,
        height=230,
    )

    return {
        "id": "04-households",
        "kind": "households_dual",
        "as_of": raw.get("as_of", ""),
        "cn_heading": "中国：全国住户同季累计平均消费倾向（%，按 Q1–Q4 分组）" if loc == "zh" else "China: same-quarter cumulative average propensity to consume (%, Q1–Q4)",
        "cn_badges": cn_badges,
        "cn_svg": cn_svg,
        "cn_note": (
            "按累计人均名义消费支出 ÷ 人均可支配收入计算；年度（Q4）含自产自用，季度（Q1–Q3）不含，故同季比较。"
            if loc == "zh"
            else "Cumulative nominal consumption ÷ disposable income per capita; Q4 annual includes own-production, Q1–Q3 do not, so compare same quarters."
        ),
        "jp_heading": "日本：内阁府国民账户住户净储蓄率（%，独立分面）" if loc == "zh" else "Japan: Cabinet Office SNA household net saving ratio (%, separate facet)",
        "jp_badges": jp_badges,
        "jp_svg": jp_svg,
        "jp_note": (
            "公式：净储蓄 /（净可支配收入 + 养老金权益变动调整）。1994 年起切换 2008SNA，断点不连线，金额与比率不共轴。"
            if loc == "zh"
            else "Definition: net saving / (net disposable income + pension adjustment). Switches from 1993SNA to 2008SNA in 1994 (line broken); levels and ratios never share an axis."
        ),
    }


def _build_chart_05(raw: dict, loc: str) -> dict:
    # Left: Japan civil service exam applications per 100 university graduates
    jp_raw = raw.get("JP") or {}
    jp_series = []
    jp_badges = []
    regime_names = {
        "old_I_II": ("旧Ⅰ/Ⅱ类（1989–2011）", "Old Type I & II (1989–2011)", "jp-s0"),
        "comprehensive_and_general": ("新综合职+大卒一般职（2012–2024）", "Post-2012 Comprehensive & General", "jp-s2"),
    }
    for seg in jp_raw.get("segments", []):
        zh_n, en_n, cls = regime_names.get(seg["regime"], (seg["regime"], seg["regime"], "jp-s0"))
        pts = seg["series"][0]["points"]
        jp_series.append({
            "name": zh_n if loc == "zh" else en_n,
            "cls": cls,
            "points": [{"x": float(p["period"]), "y": float(p["value"]), "x_label": p["period"]} for p in pts],
        })
        by_y = {p["period"]: p["value"] for p in pts}
        if seg["regime"] == "old_I_II":
            for y in ("1989", "1995", "2002"):
                if y in by_y:
                    jp_badges.append({"label": y, "value": f"{by_y[y]:.2f}", "cls": cls})
        else:
            jp_badges.append({"label": pts[-1]["period"], "value": f"{pts[-1]['value']:.2f}", "cls": cls})
    jp_svg = _svg_multi_line(
        jp_series,
        chart_id="jp-c05-jp-exam",
        label="日本国家公务员每百名本科毕业生报考人次（2012 年改制断点）" if loc == "zh" else "Japan civil service exam applications per 100 university graduates (2012 regime break)",
        unit="applications_per_100_graduates",
        loc=loc,
        break_x=[(2012.0, "2012")],
        x_mode="numeric",
        digits=2,
        width=580,
        height=235,
    )

    # Right: China urban unemployment by age (new excludes students + legacy separate scatter)
    cn_raw = raw.get("CN") or {}
    cn_series = []
    cn_badges = []
    age_map = {
        "cn_urban_unemployment_16_24": ("16–24 岁（新口径，不含在校生）", "Ages 16–24 (new, excl. students)", "jp-s0"),
        "cn_urban_unemployment_25_29": ("25–29 岁（新口径）", "Ages 25–29 (new)", "jp-s2"),
        "cn_urban_unemployment_30_59": ("30–59 岁（新口径）", "Ages 30–59 (new)", "jp-s1"),
    }
    gaps = {}
    for s in cn_raw.get("new_excludes_students", []):
        sid = s["series_id"]
        if sid in age_map:
            zh_n, en_n, cls = age_map[sid]
            pts = s["points"]
            cn_series.append({
                "name": zh_n if loc == "zh" else en_n,
                "cls": cls,
                "max_gap": 0.12,
                "points": [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in pts],
            })
            cn_badges.append({"label": (zh_n.split("（")[0] if loc == "zh" else en_n.split(" (")[0]), "value": f"{pts[-1]['value']:.1f}% ({pts[-1]['period']})", "cls": cls})
        elif sid.startswith("cn_unemployment_gap_"):
            gaps[sid] = s["points"][-1]
    for s in cn_raw.get("legacy", []):
        pts = s["points"]
        cn_series.append({
            "name": "16–24 岁旧口径（2023-01–06，含在校生）" if loc == "zh" else "Ages 16–24 legacy (2023-01–06, incl. students)",
            "cls": "jp-s3",
            "scatter_only": True,
            "points": [{"x": _period_num(p["period"]), "y": p["value"], "x_label": p["period"]} for p in pts],
        })
    if "cn_unemployment_gap_16_24_vs_30_59" in gaps:
        g = gaps["cn_unemployment_gap_16_24_vs_30_59"]
        cn_badges.append({
            "label": "16–24 减 30–59 差值" if loc == "zh" else "16–24 vs 30–59 gap",
            "value": f"+{g['value']:.1f} pp ({g['period']})",
            "cls": "jp-s0",
        })
    cn_svg = _svg_multi_line(
        cn_series,
        chart_id="jp-c05-cn-unemp",
        label="中国分年龄城镇调查失业率（2023-12 新口径断点）" if loc == "zh" else "China urban surveyed unemployment by age (2023-12 methodology break)",
        unit="percent",
        loc=loc,
        break_x=[(_period_num("2023-12"), "2023-12")],
        width=580,
        height=235,
    )

    # National exam context cards
    exam_by_id = {x["series_id"]: x for x in raw.get("cn_exam_context", [])}
    attended = (exam_by_id.get("cn_national_exam_attended") or {}).get("value")
    planned = (exam_by_id.get("cn_national_exam_planned_hires") or {}).get("value")
    qualified = (exam_by_id.get("cn_national_exam_qualified") or {}).get("value")
    grads = (exam_by_id.get("cn_university_graduates_projected") or {}).get("value")
    ratio = (attended / planned) if (attended and planned) else None
    exam_cards = [
        {
            "label": "2026 国考通过资格审查" if loc == "zh" else "2026 national exam qualified",
            "value": f"{qualified / 1e4:,.1f} 万人" if (loc == "zh" and qualified) else (f"{qualified / 1e6:,.2f}M" if qualified else "—"),
            "sub": "2025-11-30 笔试批次" if loc == "zh" else "2026 recruitment cycle",
        },
        {
            "label": "实际参加笔试" if loc == "zh" else "Attended written exam",
            "value": f"{attended / 1e4:,.1f} 万人" if (loc == "zh" and attended) else (f"{attended / 1e6:,.2f}M" if attended else "—"),
            "sub": f"实考/计划 ≈ {ratio:.1f}:1" if (loc == "zh" and ratio) else (f"Attended / hires ≈ {ratio:.1f}:1" if ratio else ""),
        },
        {
            "label": "计划招录" if loc == "zh" else "Planned hires",
            "value": f"{planned:,.0f} 人" if (loc == "zh" and planned) else (f"{planned:,.0f}" if planned else "—"),
            "sub": "国家公务员局公开口径" if loc == "zh" else "National Civil Service Admin.",
        },
        {
            "label": "2026 届高校毕业生（预计）" if loc == "zh" else "Class of 2026 graduates (projected)",
            "value": f"{grads / 1e4:,.0f} 万人" if (loc == "zh" and grads) else (f"{grads / 1e6:,.2f}M" if grads else "—"),
            "sub": "教育部供给背景预估" if loc == "zh" else "MOE labor-supply projection",
        },
    ]

    return {
        "id": "05-employment",
        "kind": "employment_dual",
        "as_of": raw.get("as_of", ""),
        "jp_heading": "日本：国家公务员每百名本科毕业生报考人次（2012 年改制断点）" if loc == "zh" else "Japan: civil service exam applications per 100 university graduates (2012 break)",
        "jp_badges": jp_badges,
        "jp_svg": jp_svg,
        "jp_note": (
            "人事院报考人次 ÷ 文科省本科毕业生数；考生可跨类重复报考。2012 年改制后不与旧Ⅰ/Ⅱ类连线。"
            if loc == "zh"
            else "NPA applications ÷ MEXT undergraduate graduates; candidates may sit multiple exams. Post-2012 regime is not connected to old Type I/II."
        ),
        "cn_heading": "中国：分年龄城镇调查失业率（%，新旧口径分离）" if loc == "zh" else "China: urban surveyed unemployment by age (%, legacy & new separated)",
        "cn_badges": cn_badges,
        "cn_svg": cn_svg,
        "cn_note": (
            "2024 年 1 月起国家统计局发布不含在校生的新口径（首月 2023-12）；2023 年 1–6 月旧口径仅作散点单列，不跨断点连线。"
            if loc == "zh"
            else "New NBS methodology excluding students starts 2023-12 (published Jan 2024); 2023-01–06 legacy points are shown separately as unlinked markers."
        ),
        "exam_cards": exam_cards,
    }


def _build_chart_06(raw: dict, loc: str) -> dict:
    facets_by_geo = {f["geography"]: f for f in raw.get("facets", [])}
    featured = raw.get("featured") or {}

    # China facet (CNY trillion grouped bars)
    cn_facet = facets_by_geo.get("CN") or {}
    cn_comps = [
        ("goods", "货物" if loc == "zh" else "Goods", "jp-s0"),
        ("services", "服务" if loc == "zh" else "Services", "jp-s1"),
        ("primary_income", "初次收入" if loc == "zh" else "Primary income", "jp-s2"),
        ("secondary_income", "二次收入" if loc == "zh" else "Secondary income", "jp-s3"),
    ]
    cn_svg = _svg_grouped_bars(
        cn_facet.get("points", []),
        cn_comps,
        chart_id="jp-c06-cn-bop",
        label="中国经常账户分项（万亿元人民币，BPM6）" if loc == "zh" else "China current account components (CNY trillion, BPM6)",
        unit="CNY_trillion",
        loc=loc,
    )
    cn_feat = featured.get("CN") or {}
    cn_bd = cn_feat.get("breakdown") or {}
    cn_badges = [
        {
            "label": f"{cn_feat.get('period', '2026Q3')} {'初值 · 初次收入' if loc == 'zh' else 'prelim. · Primary income'}",
            "value": f"{cn_bd.get('primary_income', 0):+.4f} {'万亿元' if loc == 'zh' else 'CNY tn'}",
            "cls": "jp-s2",
        },
        {
            "label": f"{cn_feat.get('period', '2026Q3')} {'经常账户' if loc == 'zh' else 'Current account'}",
            "value": f"{cn_bd.get('current_account', 0):+.4f} {'万亿元' if loc == 'zh' else 'CNY tn'}",
            "cls": "jp-s0",
        },
    ]

    # Japan facet (JPY trillion multi-line, broken at 1996 BPM5 -> BPM6)
    jp_facet = facets_by_geo.get("JP") or {}
    jp_points = jp_facet.get("points", [])
    jp_series_specs = [
        ("goods", "货物" if loc == "zh" else "Goods", "jp-s0"),
        ("primary_income", "初次收入" if loc == "zh" else "Primary income", "jp-s2"),
        ("services", "服务" if loc == "zh" else "Services", "jp-s1"),
        ("current_account", "经常账户合计" if loc == "zh" else "Current account", "jp-s3"),
    ]
    jp_series = []
    for key, sname, cls in jp_series_specs:
        pts = []
        for p in jp_points:
            bd = p.get("breakdown") or {}
            if key not in bd or bd[key] is None:
                continue
            pts.append({
                "x": float(p["period"]),
                "y": float(bd[key]),
                "x_label": p["period"],
                "break_before": p["period"] == "1996",
                "tip_value": f"{bd[key]:+.2f} ({p.get('bpm_version', '')}, {p.get('status', '')})",
            })
        jp_series.append({"name": sname, "cls": cls, "points": pts})
    jp_svg = _svg_multi_line(
        jp_series,
        chart_id="jp-c06-jp-bop",
        label="日本经常账户分项（万亿日元，1996 年 BPM6 断点）" if loc == "zh" else "Japan current account components (JPY trillion, 1996 BPM6 break)",
        unit="JPY_trillion",
        loc=loc,
        ref_line=0.0,
        break_x=[(1996.0, "1996 BPM6")],
        x_mode="numeric",
        width=580,
        height=235,
    )
    jp_feat = featured.get("JP") or {}
    jp_bd = jp_feat.get("breakdown") or {}
    jp_rev_2025 = next((p for p in jp_points if p["period"] == "2025"), None)
    jp_badges = [
        {
            "label": f"{jp_feat.get('period', '2025')} {'初值 · 初次收入' if loc == 'zh' else 'prelim. · Primary income'}",
            "value": f"{jp_bd.get('primary_income', 0):+.4f} {'万亿日元' if loc == 'zh' else 'JPY tn'}",
            "cls": "jp-s2",
        },
    ]
    if jp_rev_2025:
        jp_badges.append({
            "label": "2025 修订 · 初次收入" if loc == "zh" else "2025 revised · Primary income",
            "value": f"{jp_rev_2025['breakdown']['primary_income']:+.4f} {'万亿日元' if loc == 'zh' else 'JPY tn'}",
            "cls": "jp-s0",
        })

    return {
        "id": "06-bop",
        "kind": "bop_dual",
        "as_of": raw.get("as_of", ""),
        "cn_heading": "中国：经常账户分项（万亿元人民币，SAFE BPM6）" if loc == "zh" else "China: current account breakdown (CNY trillion, SAFE BPM6)",
        "cn_badges": cn_badges,
        "cn_svg": cn_svg,
        "cn_note": (
            "人民币与日元独立分面、不共轴。2026Q3 为前三季度累计初值；初次收入含应计再投资收益，母公司实收分红需单独核验。"
            if loc == "zh"
            else "CNY and JPY facets never share an axis. 2026Q3 is YTD preliminary; primary income includes accrued reinvested earnings, distinct from parent cash dividends."
        ),
        "jp_heading": "日本：经常账户分项（万亿日元，MOF/BOJ 1985–2025）" if loc == "zh" else "Japan: current account breakdown (JPY trillion, MOF/BOJ 1985–2025)",
        "jp_badges": jp_badges,
        "jp_svg": jp_svg,
        "jp_note": (
            "1985–1987 年货物与服务仅公布合计，1988–1995 年采 BPM5 分项，1996 年起为 BPM6（断点不连线）；2006 年日本初次收入顺差历史性超过货物顺差。"
            if loc == "zh"
            else "1985–1987 report goods & services combined; 1988–1995 use BPM5 split; 1996+ use BPM6 (line broken). Japan's primary income surplus surpassed goods in 2006."
        ),
    }


def _default_chart_title(cid: str, loc: str) -> str:
    zh = {
        "01-credit": "图 1 · 资产负债表衰退试金石：非金融企业与住户信用",
        "02-housing": "图 2 · 房地产峰值调整压力与中国地产财政副图",
        "03-prices": "图 3 · 通缩与名义循环：GDP 平减指数、核心 CPI 与生产价格",
        "04-households": "图 4 · 住户消费倾向与日本国民账户储蓄率",
        "05-employment": "图 5 · 求稳与青年就业分化：日本国考报考强度与中国分年龄失业率",
        "06-bop": "图 6 · 经常账户与海外初次收入：人民币与日元独立分面",
    }
    en = {
        "01-credit": "Chart 1 · Balance-sheet recession litmus test: corporate & household credit",
        "02-housing": "Chart 2 · Real house price peak adjustment & China property/fiscal sub-chart",
        "03-prices": "Chart 3 · Deflation & nominal cycle: GDP deflator, core CPI & producer prices",
        "04-households": "Chart 4 · Household propensity to consume & Japan SNA saving ratio",
        "05-employment": "Chart 5 · Security-seeking & youth employment: Japan civil-service intensity & China age unemployment",
        "06-bop": "Chart 6 · Current account & primary income: separate CNY and JPY facets",
    }
    return (zh if loc == "zh" else en).get(cid, cid)


def _localize_v2(obj: Any, loc: str) -> Any:
    """Recursively resolve bilingual {zh, en} leaf dicts for template SSR."""
    if isinstance(obj, dict):
        if set(obj.keys()) == {"zh", "en"} and all(isinstance(v, (str, type(None))) for v in obj.values()):
            return pick_text(obj, loc)
        return {k: _localize_v2(v, loc) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_localize_v2(x, loc) for x in obj]
    return obj


# ------------------------------------------------------------------ public API
def build_japanification_model() -> dict:
    """Load all Track 02 static public YAML and JSON artifacts once (language-neutral)."""
    case = _load_yaml(CASE_DIR / "case.yaml")
    sources = _load_yaml(CASE_DIR / "evidence/sources.yaml")
    monitor = _load_yaml(CASE_DIR / "content/monitor.yaml")
    buy_side = _load_yaml(CASE_DIR / "content/buy_side.yaml")
    evidence = _load_yaml(CASE_DIR / "content/evidence.yaml")
    charts_raw = {cid: _load_json(CHARTS_DIR / fname) for cid, fname in CHART_FILES}
    v2_raw = _load_json(V2_DATA_PATH)
    return {
        "case": case,
        "sources": sources,
        "monitor": monitor,
        "buy_side": buy_side,
        "evidence": evidence,
        "charts_raw": charts_raw,
        "v2_raw": v2_raw,
    }


def write_japanification_assets(out: Path) -> list[dict]:
    """Copy redistributable public chart snapshots and japanification_v2.json into site/dist/data/japanification/.

    Never copies link_only sources (e.g. Nikkei, MSCI). Returns manifest metadata.
    """
    target = out / "data/japanification"
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for cid, fname in CHART_FILES:
        src = CHARTS_DIR / fname
        if src.exists():
            shutil.copy2(src, target / fname)
            written.append({"id": cid, "filename": fname, "href": f"../data/japanification/{fname}"})
    if V2_DATA_PATH.exists():
        shutil.copy2(V2_DATA_PATH, target / "japanification_v2.json")
        written.append({"id": "v2", "filename": "japanification_v2.json", "href": "../data/japanification/japanification_v2.json"})
    return written


def japanification_context(jp_model: dict, loc: str) -> dict:
    """Build localized template context for /{loc}/japanification.html."""
    case = jp_model.get("case") or {}
    sources_reg = (jp_model.get("sources") or {}).get("sources") or {}
    monitor = jp_model.get("monitor") or {}
    buy_side = jp_model.get("buy_side") or {}
    evidence = jp_model.get("evidence") or {}
    charts_raw = jp_model.get("charts_raw") or {}

    # Evidence items indexed by ID so all internal #evidence-<id> links are verified
    ev_items = []
    ev_ids = set()
    for it in evidence.get("items") or []:
        eid = it["id"]
        ev_ids.add(eid)
        sid = it.get("source_id")
        smeta = sources_reg.get(sid) or {}
        url = it.get("url") or smeta.get("url") or ""
        ev_items.append({
            "id": eid,
            "anchor": f"evidence-{eid}",
            "label": pick_text(it.get("label"), loc),
            "source_id": sid or "",
            "publisher": smeta.get("publisher") or sid or "",
            "url": url,
            "redistribution": smeta.get("redistribution", ""),
            "period": str(it.get("period") or ""),
            "release_date": str(it.get("release_date") or ""),
            "vintage": str(it.get("vintage") or ""),
            "chart_id": str(it.get("chart_id") or ""),
            "series_id": str(it.get("series_id") or ""),
            "value": it.get("value"),
            "unit": str(it.get("unit") or ""),
            "unit_label": _unit_label(str(it.get("unit") or ""), loc) if it.get("unit") else "",
            "definition": pick_text(it.get("definition"), loc),
        })

    def _resolve_refs(refs: list[str] | None) -> list[dict]:
        out = []
        for r in refs or []:
            if r in ev_ids:
                item = next(x for x in ev_items if x["id"] == r)
                out.append({"id": r, "anchor": f"#evidence-{r}", "label": item["label"]})
        return out

    # Headline evidence
    headline_evidence = []
    for h in monitor.get("headline_evidence") or []:
        headline_evidence.append({
            "id": h["id"],
            "title": pick_text(h.get("title"), loc),
            "observation": pick_text(h.get("observation"), loc),
            "interpretation": pick_text(h.get("interpretation"), loc),
            "refs": _resolve_refs(h.get("evidence_refs")),
        })

    # Scenarios A/B/C
    scenarios = []
    for sc in monitor.get("scenarios") or []:
        st = sc.get("status", "watch")
        st_label = (
            ("当前基准草案" if st == "draft_baseline" else "并行观察")
            if loc == "zh"
            else ("Draft baseline" if st == "draft_baseline" else "Active watch")
        )
        scenarios.append({
            "id": sc["id"],
            "anchor": f"scenario-{sc['id']}",
            "status": st,
            "status_label": st_label,
            "title": pick_text(sc.get("title"), loc),
            "trigger": pick_text(sc.get("trigger"), loc),
            "confirmation": pick_text(sc.get("confirmation"), loc),
            "reconsider_if": pick_text(sc.get("reconsider_if"), loc),
            "asset_pricing": pick_text(sc.get("asset_pricing"), loc),
            "refs": _resolve_refs(sc.get("evidence_refs")),
        })

    # 10 monitoring indicators
    indicators = []
    for ind in monitor.get("indicators") or []:
        st = str(ind.get("status") or "gray").lower()
        sm = STATUS_META.get(st, STATUS_META["gray"])
        indicators.append({
            "id": ind.get("id", ""),
            "name": pick_text(ind.get("title") or ind.get("name"), loc),
            "status": st,
            "status_tone": sm["tone"],
            "status_symbol": sm["symbol"],
            "status_label": sm[loc],
            "period": str(ind.get("period") or ""),
            "frequency": pick_text(ind.get("frequency"), loc),
            "basis": pick_text(ind.get("basis") or ind.get("observation") or ind.get("evidence"), loc),
            "improvement": pick_text(ind.get("improvement"), loc),
            "counter_signal": pick_text(ind.get("reverse_signal") or ind.get("counter_signal") or ind.get("reconsider_if"), loc),
            "refs": _resolve_refs(ind.get("evidence_refs")),
        })

    # 5-pillar revision rule
    rev_raw = monitor.get("revision_rule") or {}
    pillars = []
    for p in rev_raw.get("pillars") or []:
        if isinstance(p, dict):
            pillars.append({
                "id": p.get("id", ""),
                "name": pick_text(p.get("title") or p.get("name"), loc),
                "detail": pick_text(p.get("measure") or p.get("detail") or p.get("description"), loc),
            })
        else:
            pillars.append({"id": "", "name": pick_text(p, loc), "detail": ""})
    revision_rule = {
        "summary": pick_text(rev_raw.get("summary") or rev_raw.get("scope") or rev_raw.get("description"), loc),
        "upgrade_a": pick_text(rev_raw.get("upgrade_a") or rev_raw.get("to_a"), loc),
        "upgrade_b": pick_text(rev_raw.get("upgrade_b") or rev_raw.get("to_b"), loc),
        "constraints": pick_text(rev_raw.get("scope") if rev_raw.get("summary") else rev_raw.get("constraints"), loc),
        "pillars": pillars,
    } if rev_raw else None

    # 4x2 mechanisms matrix (dict with dimensions/matrix/buffers/constraints, or list fallback)
    mech_raw = monitor.get("mechanisms")
    mechanisms = []
    mechanisms_summary = ""
    if isinstance(mech_raw, dict):
        mechanisms_summary = pick_text(mech_raw.get("summary"), loc)
        dim_map = {d["id"]: pick_text(d.get("title"), loc) for d in (mech_raw.get("dimensions") or [])}
        buffers_by_row: dict[str, list[dict]] = {}
        for b in mech_raw.get("buffers") or []:
            buffers_by_row.setdefault(b.get("matrix_id", ""), []).append({
                "kind": "buffer",
                "title": pick_text(b.get("title"), loc),
                "detail": pick_text(b.get("detail"), loc),
                "refs": _resolve_refs(b.get("evidence_refs")),
            })
        for c in mech_raw.get("constraints") or []:
            buffers_by_row.setdefault(c.get("matrix_id", ""), []).append({
                "kind": "constraint",
                "title": pick_text(c.get("title"), loc),
                "detail": pick_text(c.get("detail"), loc),
                "refs": _resolve_refs(c.get("evidence_refs")),
            })
        for m in mech_raw.get("matrix") or []:
            mid = m.get("id", "")
            mechanisms.append({
                "id": mid,
                "dimension": dim_map.get(m.get("dimension"), pick_text(m.get("dimension"), loc)),
                "item": pick_text(m.get("title") or m.get("item"), loc),
                "japan": pick_text(m.get("japan") or m.get("japan_mechanism"), loc),
                "china": pick_text(m.get("china") or m.get("china_observation"), loc),
                "comparability": pick_text(m.get("comparability"), loc),
                "counterevidence": pick_text(m.get("counterevidence") or m.get("conditions"), loc),
                "modifiers": buffers_by_row.get(mid, []),
                "refs": _resolve_refs(m.get("evidence_refs")),
            })
    elif isinstance(mech_raw, list):
        for m in mech_raw:
            mechanisms.append({
                "id": m.get("id", ""),
                "dimension": pick_text(m.get("dimension"), loc),
                "item": pick_text(m.get("item") or m.get("title"), loc),
                "japan": pick_text(m.get("japan") or m.get("japan_mechanism"), loc),
                "china": pick_text(m.get("china") or m.get("china_observation"), loc),
                "comparability": pick_text(m.get("comparability"), loc),
                "counterevidence": pick_text(m.get("counterevidence") or m.get("conditions"), loc),
                "modifiers": [],
                "refs": _resolve_refs(m.get("evidence_refs")),
            })

    # 4 financial transmission propositions
    propositions = []
    for pr in monitor.get("propositions") or []:
        propositions.append({
            "id": pr.get("id", ""),
            "title": pick_text(pr.get("title") or pr.get("question"), loc),
            "hypothesis": pick_text(pr.get("hypothesis"), loc),
            "signal": pick_text(pr.get("minimum_evidence") or pr.get("signal"), loc),
            "falsification": pick_text(pr.get("counterevidence") or pr.get("falsification") or pr.get("reconsider_if"), loc),
            "boundary": pick_text(pr.get("boundary"), loc),
            "refs": _resolve_refs(pr.get("evidence_refs")),
        })

    # Employment narrative block (quantity / quality / mobility / methodology / exams)
    emp_raw = monitor.get("employment") or {}
    if emp_raw:
        q_blk = emp_raw.get("quantity") or {}
        ql_blk = emp_raw.get("quality") or {}
        m_blk = emp_raw.get("mobility") or {}
        employment = {
            "quantity": {
                "title": pick_text(q_blk.get("title"), loc),
                "text": pick_text(q_blk.get("observation"), loc),
                "refs": _resolve_refs(q_blk.get("evidence_refs")),
            } if q_blk else None,
            "quality": {
                "title": pick_text(ql_blk.get("title"), loc),
                "text": pick_text(ql_blk.get("observation"), loc),
                "boundary": pick_text(ql_blk.get("boundary"), loc),
                "refs": _resolve_refs(ql_blk.get("evidence_refs")),
            } if ql_blk else None,
            "mobility": {
                "title": pick_text(m_blk.get("title"), loc),
                "text": pick_text(m_blk.get("interpretation"), loc),
                "data_gap": pick_text(m_blk.get("data_gap"), loc),
                "refs": _resolve_refs(m_blk.get("evidence_refs")),
            } if m_blk else None,
            "exams": [
                {
                    "id": ex.get("id", ""),
                    "title": pick_text(ex.get("title"), loc),
                    "observation": pick_text(ex.get("observation"), loc),
                    "boundary": pick_text(ex.get("boundary"), loc),
                    "refs": _resolve_refs(ex.get("evidence_refs")),
                }
                for ex in (emp_raw.get("exams") or [])
            ],
            "methodology": [
                {
                    "id": mt.get("id", ""),
                    "break_period": str(mt.get("break_period") or ""),
                    "title": pick_text(mt.get("title"), loc),
                    "detail": pick_text(mt.get("detail"), loc),
                    "refs": _resolve_refs(mt.get("evidence_refs")),
                }
                for mt in (emp_raw.get("methodology") or [])
            ],
        }
    else:
        employment = None

    # Build all 6 real charts + merge Worker B chart_notes
    builders = {
        "01-credit": _build_chart_01,
        "02-housing": _build_chart_02,
        "03-prices": _build_chart_03,
        "04-households": _build_chart_04,
        "05-employment": _build_chart_05,
        "06-bop": _build_chart_06,
    }
    chart_notes = monitor.get("chart_notes") or {}
    charts = {}
    for cid, builder in builders.items():
        rendered = builder(charts_raw.get(cid) or {}, loc)
        note = chart_notes.get(cid) or {}
        rendered["anchor"] = f"chart-{cid}"
        rendered["title"] = pick_text(note.get("title"), loc) or _default_chart_title(cid, loc)
        rendered["observation"] = pick_text(note.get("observation"), loc)
        rendered["mechanism"] = pick_text(note.get("mechanism"), loc)
        rendered["reconsider_if"] = pick_text(note.get("reconsider_if"), loc)
        rendered["similarity"] = pick_text(note.get("similarity"), loc)
        rendered["counterevidence"] = pick_text(note.get("counterevidence"), loc)
        rendered["refs"] = _resolve_refs(note.get("evidence_refs"))
        rendered["download_href"] = f"../data/japanification/{cid}.json"
        charts[cid] = rendered

    # Buy-side themes + filters
    themes = []
    industries_seen = {}
    for th in buy_side.get("themes") or []:
        tid = th["id"]
        ind_label = pick_text(th.get("industry"), loc)
        ind_key = th.get("industry_id") or tid
        industries_seen[ind_key] = ind_label
        detail = th.get("detail") or {}
        themes.append({
            "id": tid,
            "anchor": f"theme-{tid}",
            "industry_key": ind_key,
            "industry": ind_label,
            "scenarios": [str(s).lower() for s in (th.get("scenarios") or [])],
            "title": pick_text(th.get("title"), loc),
            "summary": pick_text(th.get("summary"), loc),
            "detail": {
                "japan_benchmarks": pick_text(detail.get("japan_benchmarks"), loc),
                "japan_counterexamples": pick_text(detail.get("japan_counterexamples"), loc),
                "china_opportunity": pick_text(detail.get("china_opportunity"), loc),
                "business_model": pick_text(detail.get("business_model"), loc),
                "financial_red_flags": pick_text(detail.get("financial_red_flags"), loc),
                "reconsider_if": pick_text(detail.get("reconsider_if"), loc),
            },
            "refs": _resolve_refs(th.get("evidence_refs")),
        })

    valuation_anchors = []
    for va in buy_side.get("valuation_anchors") or []:
        valuation_anchors.append({
            "id": va.get("id", ""),
            "sector": pick_text(va.get("title") or va.get("sector"), loc),
            "metric": pick_text(va.get("metric") or va.get("anchor"), loc),
            "conditions": pick_text(va.get("summary") or va.get("conditions") or va.get("detail"), loc),
            "refs": _resolve_refs(va.get("evidence_refs")),
        })

    red_flags = []
    for rf in buy_side.get("red_flags") or []:
        red_flags.append({
            "id": rf.get("id", ""),
            "title": pick_text(rf.get("title"), loc),
            "detail": pick_text(rf.get("summary") or rf.get("detail") or rf.get("description"), loc),
            "refs": _resolve_refs(rf.get("evidence_refs")),
        })

    returns_raw = buy_side.get("returns_context") or {}
    if isinstance(returns_raw, dict) and returns_raw:
        groups = []
        for gkey in ("nikkei", "msci"):
            g = returns_raw.get(gkey)
            if isinstance(g, dict):
                groups.append({
                    "id": gkey,
                    "title": pick_text(g.get("title"), loc),
                    "currency": str(g.get("currency") or ""),
                    "method": pick_text(g.get("method"), loc),
                    "windows": [
                        {
                            "id": w.get("id", ""),
                            "period": f"{w.get('start', '')}–{w.get('end', '')}",
                            "observation": pick_text(w.get("observation"), loc),
                        }
                        for w in (g.get("windows") or [])
                    ],
                    "refs": _resolve_refs(g.get("evidence_refs")),
                })
        returns_context = {
            "summary": pick_text(returns_raw.get("summary"), loc),
            "groups": groups,
            "protocol": pick_text(returns_raw.get("sample_bias") or returns_raw.get("protocol"), loc),
            "publication": pick_text(returns_raw.get("publication"), loc),
        }
    else:
        returns_context = None

    # Evidence library: viewpoint matrix, calculations, source registry, update log
    views_matrix = []
    for vw in evidence.get("views") or []:
        views_matrix.append({
            "id": vw.get("id", ""),
            "author": pick_text(vw.get("title") or vw.get("author") or vw.get("source"), loc),
            "thesis": pick_text(vw.get("claim") or vw.get("thesis"), loc),
            "conditions": pick_text(vw.get("applies_when") or vw.get("conditions") or vw.get("applicability"), loc),
            "counterevidence": pick_text(vw.get("counterevidence"), loc),
            "refs": _resolve_refs(vw.get("evidence_refs")),
        })

    calculations = []
    for cal in evidence.get("calculations") or []:
        calculations.append({
            "id": cal.get("id", ""),
            "title": pick_text(cal.get("title"), loc),
            "definition": pick_text(cal.get("definition"), loc),
            "refs": _resolve_refs(cal.get("evidence_refs")),
        })

    update_log = []
    for ul in evidence.get("update_log") or []:
        update_log.append({
            "id": ul.get("id", ""),
            "date": str(ul.get("compiled_on") or ul.get("as_of") or ul.get("date") or ""),
            "title": pick_text(ul.get("title"), loc),
            "summary": pick_text(ul.get("summary") or ul.get("note"), loc),
            "status": str(ul.get("review_status") or ul.get("status") or ""),
        })

    # Sources list with redistribution boundary
    sources_list = []
    for sid, sm in sources_reg.items():
        redist = sm.get("redistribution", "")
        sources_list.append({
            "id": sid,
            "publisher": sm.get("publisher", sid),
            "url": sm.get("url", ""),
            "terms": sm.get("terms", ""),
            "redistribution": redist,
            "is_link_only": redist == "link_only",
            "coverage": sm.get("coverage", ""),
        })

    downloads = [
        {"id": cid, "filename": fname, "href": f"../data/japanification/{fname}", "label": _default_chart_title(cid, loc)}
        for cid, fname in CHART_FILES
    ]

    sw = case.get("scenario_window") or {}
    window_str = f"{sw.get('start', 2027)}–{sw.get('end', 2029)}"

    return {
        "id": case.get("id", "cn-japanification"),
        "title": pick_text(case.get("title"), loc) or ("中国日本化观察" if loc == "zh" else "China Japanification Monitor"),
        "as_of": str(case.get("as_of") or "2026-11"),
        "chart_data_as_of": str(case.get("chart_data_as_of") or "2026-12-01"),
        "review_status": str(case.get("review_status") or "draft"),
        "review_label": pick_text(case.get("review_label"), loc) or ("研究草案，待 Owner 确认" if loc == "zh" else "Research draft pending owner review"),
        "scenario_window": window_str,
        "summary": pick_text(monitor.get("summary"), loc),
        "headline_evidence": headline_evidence,
        "scenarios": scenarios,
        "indicators": indicators,
        "revision_rule": revision_rule,
        "mechanisms": mechanisms,
        "mechanisms_summary": mechanisms_summary,
        "propositions": propositions,
        "employment": employment,
        "charts": charts,
        "themes": themes,
        "industries": [{"key": k, "label": v} for k, v in industries_seen.items()],
        "valuation_anchors": valuation_anchors,
        "red_flags": red_flags,
        "returns_context": returns_context,
        "evidence_items": ev_items,
        "views_matrix": views_matrix,
        "calculations": calculations,
        "update_log": update_log,
        "sources": sources_list,
        "downloads": downloads,
        "v2": _localize_v2(jp_model.get("v2_raw") or {}, loc),
        "v2_json_href": "../data/japanification/japanification_v2.json",
    }
