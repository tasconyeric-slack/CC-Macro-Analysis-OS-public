"""Build the Track 02 V3 datasets, or refresh their public-source series.

Reads empirical CSVs from `.local_workspace/drafts/{08,09,10,11,13}_data_*` and emits
tracked public JSON payloads into `data/demo/cn-japanification/v3/`:
  - `charts/`                              (12 core research chart groups)
  - `v3_bundle.json`                        (consolidated macro-first site model)

The checked-in `sources/` extracts pin IMF WEO October 2026, ESRI's historical
household accounts, BIS WS_DSR December 2026, period-end Chinese public reports and Japan
MOF 10-year yields, and WDI population indicators based on UN WPP.

With --refresh, extend the published bundle from the BIS and NBS snapshots
written by the existing importers. That mode uses only repository data.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from datetime import date
from pathlib import Path
from statistics import mean
from typing import Any

from build_track02_data import AGE_BREAK, AGE_PREFIX, DATA, INCOME, SPENDING, atomic_write, read_csv, snapshot
from verify_track02_data import V3_DIR, check, period_order, quarter_number, verify_v3_bundle, views

ROOT = Path(__file__).resolve().parents[1]
DRAFTS = ROOT / ".local_workspace/drafts"
D08 = DRAFTS / "08_data_中国BS衰退"
D09 = DRAFTS / "09_data_增长的微观体感"
D10 = DRAFTS / "10_data_中国就业冰河期"
D11 = DRAFTS / "11_data_ai"
D13 = DRAFTS / "13_data_结构性机会/data"
BASELINE_DATE = "2026-12-09"
SOURCES = V3_DIR / "sources"
CN_PROPERTY_PEAK = "2021Q3"
ESRI_GDP = "https://www.esri.cao.go.jp/jp/sna/data/data_list/sokuhou/files/2026/qe263/gdemenuja.html"
WEO_VINTAGE = "2026-10"
WEO = "https://data.imf.org/en/datasets/IMF.RES:WEO?indicator_id=NGDP_D"
NBS_HOUSEHOLDS = "https://data.stats.gov.cn/"
ESRI_HOUSEHOLDS = "https://www.esri.cao.go.jp/jp/sna/data/data_list/kakuhou/files/h19/tables/1980i5_jp.xls"
BIS_DSR = "https://data.bis.org/topics/DSR"
CGB = "https://yield.chinabond.com.cn/cbweb-czb-web/czb/showHistory?locale=en_US"
JGB = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv"
WPP = "https://population.un.org/wpp"
IFR_DENSITY = "https://ifr.org/downloads/press_docs/DE-2026-NOV-12-IFR_Pressemeldung_Roboterdichte.pdf"
NBS_POPULATION = "https://www.stats.gov.cn/sj/zxfb/202602/t20260228_1962662.html"
JP_CENSUS = "https://www.stat.go.jp/english/data/kokusei/2025/summary.html"
FSA_NPL = "https://www.fsa.go.jp/en/newsletter/2005/10c.html"
NPL_TIMELINE = (
    "资产价格 1991 年见顶 → 大行不良率 2002 年 3 月峰值 8.4% → 2005 年 3 月 2.9%",
    "Asset prices peaked in 1991 → major-bank NPL ratio peaked at 8.4% in March 2002 → 2.9% in March 2005",
)
MSCI_JAPAN_IT = "https://www.msci.com/documents/10199/7d609b38-6f96-5c7d-411c-9c31b572b0d1"


def _clean_zh(s: str) -> str:
    return re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", (s or "").strip())


def _bi(zh: str, en: str) -> dict[str, str]:
    return {"zh": _clean_zh(zh), "en": en}


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _num(val: Any, digits: int = 2) -> float | None:
    if val is None:
        return None
    s = str(val).strip().replace(",", "")
    if not s or s in ("—", "-", "NA", "N/A", "null", "None"):
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    if not math.isfinite(v):
        return None
    return round(v, digits)


def _pts(rows: list[dict], x_key: str, y_key: str, *, cal_key: str | None = None, x_num: bool = False, digits: int = 2) -> list[dict]:
    out: list[dict] = []
    for r in rows:
        xv = _num(r.get(x_key), 2) if x_num else (r.get(x_key) or "").strip()
        yv = _num(r.get(y_key), digits)
        if xv == "" or xv is None or yv is None:
            continue
        pt: dict[str, Any] = {"x": xv, "y": yv}
        if cal_key and r.get(cal_key):
            pt["cal"] = str(r[cal_key]).strip()
        out.append(pt)
    return out


def annual_event_points(points, anchor, start, end, *, change_from_anchor=False):
    baseline = 0
    if change_from_anchor:
        baseline = next(p["y"] for p in points if int(p["x"][:4]) == anchor)
    return [
        {**point, "x": int(point["x"][:4]) - anchor, "cal": point["x"], "y": round(point["y"] - baseline, 2)}
        for point in points if start <= int(point["x"][:4]) - anchor <= end
    ]


# ---------------------------------------------------------------------------
# CORE RESEARCH CHART GROUPS
# ---------------------------------------------------------------------------

def build_c01_gdp_deflator() -> dict[str, Any]:
    r_cal = _read_csv(D09 / "fig01_cn_jp_real_nominal_gdp_growth.csv")
    cn_ent = [r for r in _read_csv(D09 / "fig05_enterprise_revenue_margin_profit.csv")
              if r["country"] == "China"]
    cn_cal = [r for r in r_cal if r.get("country") == "China"]
    weo = _read_csv(SOURCES / "jp-gdp-weo-oct2026.csv")
    jp_cal = [
        {
            "period": row["year"],
            "real_gdp_yoy_pct": row["real_gdp_yoy"],
            "nominal_gdp_yoy_pct": 100 * (float(row["nominal_gdp"]) / float(prev["nominal_gdp"]) - 1),
            "gdp_deflator_yoy_pct": 100 * (float(row["gdp_deflator"]) / float(prev["gdp_deflator"]) - 1),
        }
        for prev, row in zip(weo, weo[1:])
    ]
    jp_deflator = _pts(jp_cal, "period", "gdp_deflator_yoy_pct")
    jp_nominal = _pts(jp_cal, "period", "nominal_gdp_yoy_pct")
    jp_real = _pts(jp_cal, "period", "real_gdp_yoy_pct")
    for points in (jp_deflator, jp_nominal, jp_real):
        points[-1]["is_estimate"] = True  # WEO reports 2025 as the latest actual year for all three series.
    cn_deflator = _pts(cn_cal, "period", "gdp_deflator_yoy_pct")
    cn_nominal = _pts(cn_cal, "period", "nominal_gdp_yoy_pct")
    cn_real = _pts(cn_cal, "period", "real_gdp_yoy_pct")
    for points in (cn_deflator, cn_nominal, cn_real):
        for point in points:
            if point["x"].endswith("Q1-Q3"):
                point["is_ytd"] = True

    return {
        "id": "c01-gdp-deflator",
        "group": 1,
        "code": "C01",
        "anchor": "chart-c01-gdp",
        "title": _bi("实际与名义 GDP 分化：中日平减指数 Event Time 对照", "Real vs. Nominal GDP: CN–JP Deflator Event Time"),
        "question": _bi("真实增长与名义增长为何分化？中国是否步入日本式长期通缩？", "Why do real and nominal growth diverge, and is China entering Japanese-style deflation?"),
        "takeaway": _bi(
            "中国 GDP 平减指数在房价拐点后第 2–4 年连续为负，2026 年前三季度回正至 +0.88%。日本对照采用 IMF 2026 年 10 月 WEO 同一版自然年序列，2026 年为全年估计。",
            "China’s GDP deflator was negative in years T+2 through T+4 and rose to +0.88% in Q1–Q3 2026. Japan uses a single October 2026 IMF WEO annual vintage, with a full-year estimate for 2026."
        ),
        "jp_vintage": WEO_VINTAGE,
        "default_view": "event_time",
        "views": [
            {
                "id": "event_time",
                "label": _bi("Event Time（中日同图对齐）", "Event Time (CN vs JP)"),
                "chart_type": "line",
                "x_mode": "numeric",
                "x_label": _bi("距地产拐点年数（T=0：中 2021 / 日 1991；辅线日 1997 危机）", "Years from turning point (T=0: CN 2021 / JP 1991; ref JP 1997)"),
                "y_unit": "%",
                "ref_lines": [{"y": 0, "label": _bi("0% 通缩线", "0% Deflation")}],
                "v_lines": [{"x": 0, "label": _bi("T=0 拐点", "T=0 Turn")}],
                "series": [
                    {"id": "cn_defl", "country": "CN", "style": "cn-primary", "name": _bi("中国 GDP 平减指数 (T0=2021)", "China GDP Deflator (T0=2021)"), "points": annual_event_points(cn_deflator, 2021, -5, 10)},
                    {"id": "jp91_defl", "country": "JP", "style": "jp-primary", "name": _bi("日本 GDP 平减指数 (T0=1991)", "Japan GDP Deflator (T0=1991)"), "points": annual_event_points(jp_deflator, 1991, -5, 10)},
                    {"id": "jp97_defl", "country": "JP", "style": "jp-secondary", "name": _bi("日本 GDP 平减指数 (T0=1997危机)", "Japan GDP Deflator (T0=1997 Crisis)"), "points": annual_event_points(jp_deflator, 1997, -5, 10)},
                ],
            },
            {
                "id": "cn_calendar",
                "label": _bi("中国自然年（实际 vs 名义）", "China Calendar (Real vs Nominal)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("中国年份（2010–2026Q1–Q3）", "China Year (2010–2026Q1–Q3)"),
                "y_unit": "%",
                "ref_lines": [{"y": 0, "label": "0%"}],
                "series": [
                    {"id": "cn_nom", "country": "CN", "style": "cn-primary", "name": _bi("中国名义 GDP 同比", "China Nominal GDP YoY"), "points": cn_nominal},
                    {"id": "cn_real", "country": "CN", "style": "cn-secondary", "name": _bi("中国实际 GDP 同比", "China Real GDP YoY"), "points": cn_real},
                    {"id": "cn_defl_c", "country": "CN", "style": "accent-warn", "name": _bi("中国 GDP 平减指数", "China GDP Deflator"), "points": cn_deflator},
                ],
            },
            {
                "id": "jp_calendar",
                "label": _bi("日本自然年（1990–2026）", "Japan Calendar (1990–2026)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("日本自然年（2026 为 IMF 全年估计）", "Japan Calendar Year (2026 IMF full-year estimate)"),
                "y_unit": "%",
                "ref_lines": [{"y": 0, "label": "0%"}],
                "series": [
                    {"id": "jp_nom", "country": "JP", "style": "jp-primary", "name": _bi("日本名义 GDP 同比", "Japan Nominal GDP YoY"), "points": jp_nominal},
                    {"id": "jp_real", "country": "JP", "style": "jp-secondary", "name": _bi("日本实际 GDP 同比", "Japan Real GDP YoY"), "points": jp_real},
                    {"id": "jp_defl_c", "country": "JP", "style": "accent-warn", "name": _bi("日本 GDP 平减指数", "Japan GDP Deflator"), "points": jp_deflator},
                ],
            },
            {
                "id": "cn_margin",
                "label": _bi("中国规上工业利润率与利润增速", "China Industrial Margins & Profit YoY"),
                "chart_type": "bar_line",
                "x_mode": "category",
                "x_label": _bi("中国年份（2011–2026_10M）", "China Period (2011–2026_10M)"),
                "y_unit": "%",
                "ref_lines": [{"y": 0, "label": "0%"}],
                "series": [
                    {"id": "cn_p_yoy", "country": "CN", "style": "jp-primary", "kind": "bar", "name": _bi("工业利润总额同比 (%)", "Industrial Profit YoY (%)"), "points": _pts(cn_ent, "period", "profit_yoy_pct")},
                    {"id": "cn_pm", "country": "CN", "style": "cn-primary", "kind": "line", "name": _bi("营业收入利润率 (%)", "Profit Margin (%)"), "points": _pts(cn_ent, "period", "profit_margin_pct")},
                ],
            },
        ],
        "commentary": {
            "observation": _bi("2023–2025 年中国实际 GDP 均增 5.13%、名义仅 4.34%；2026Q1–Q3 名义（+5.52%）重回实际（+4.60%）上方，而 CPI 仍仅 +0.9%。", "China averaged 5.13% real vs. 4.34% nominal GDP in 2023–2025; Q1–Q3 2026 nominal (+5.52%) moved above real (+4.60%), while CPI stays low at +0.9%."),
            "mechanism": _bi("当 PPI 长期为负时，企业营收与税基被名义压缩，导致 5% 实际增速下的微观体感偏冷。", "Negative PPI compresses nominal revenues and tax receipts, leaving micro feel cold despite ~5% real growth."),
        },
        "sources": ["NBS National Accounts", "IMF World Economic Outlook (October 2026)"],
        "evidence_ids": ["ev_gdp_deflator", "ev_cn_profit_margin"],
    }


def build_c02_housing() -> dict[str, Any]:
    r_ev = _read_csv(D08 / "fig01_event_time_credit_and_housing.csv")
    r_land = _read_csv(D08 / "fig08b_cn_land_property_bank_quality.csv")
    for row in r_land:
        if row["period"] == "2026_latest":
            row["period"] = "2026M1-M10"
    cn_ev = [r for r in r_ev if r.get("anchor_series") == "CN_prop_peak_2021Q3"]
    jp_ev = [r for r in r_ev if r.get("anchor_series") == "JP_prop_peak_1991Q1" and -16 <= int(r["event_quarter_t"]) <= 60]

    return {
        "id": "c02-housing",
        "group": 2,
        "code": "C02",
        "anchor": "chart-c02-housing",
        "title": _bi("中日住宅价格周期（Event Time 同图）与土地财政", "CN–JP Housing Price Cycle (Event Time) & Land Finance"),
        "question": _bi("资产价格调整持续多久？中国房价跌幅相对日本泡沫破裂初期处于什么位置？", "How does China's housing decline compare to post-1991 Japan at the same stage?"),
        "takeaway": _bi(
            "以房价见顶为 T=0（日 1991Q1 / 中 2021Q3），峰后第 19 季中国实际房价累计跌 −25.3%，深于日本同期的 −16.4%；2026 前 10 月土地出让金再降 −25.8%。",
            "By quarter +19 post-peak (T=0: JP 1991Q1, CN 2021Q3), China's real housing prices fell −25.3% vs. −16.4% for Japan; land-transfer revenue dropped −25.8% YoY in 1–10M 2026."
        ),
        "default_view": "event_real",
        "views": [
            {
                "id": "event_real",
                "label": _bi("Event Time 实际房价 (T0=100)", "Event Time Real Prices (T0=100)"),
                "chart_type": "line",
                "x_mode": "numeric",
                "x_label": _bi("距房价峰值季度数（T=0：中 2021-Q3 / 日 1991-Q1）", "Quarters from housing peak (T=0: CN 2021-Q3 / JP 1991-Q1)"),
                "y_unit": "T0=100",
                "ref_lines": [{"y": 100, "label": _bi("峰值 = 100", "Peak = 100")}],
                "v_lines": [{"x": 0, "label": _bi("T=0 见顶", "T=0 Peak")}],
                "series": [
                    {"id": "cn_hp_r", "country": "CN", "style": "cn-primary", "name": _bi("中国 BIS 实际住宅价格 (2021Q3=100)", "China BIS Real Housing (2021Q3=100)"), "points": _pts(cn_ev, "event_quarter_t", "housing_real_idx_t0_100", cal_key="calendar_quarter", x_num=True)},
                    {"id": "jp_hp_r", "country": "JP", "style": "jp-primary", "name": _bi("日本 BIS 实际住宅价格 (1991Q1=100)", "Japan BIS Real Housing (1991Q1=100)"), "points": _pts(jp_ev, "event_quarter_t", "housing_real_idx_t0_100", cal_key="calendar_quarter", x_num=True)},
                ],
            },
            {
                "id": "event_nominal",
                "label": _bi("Event Time 名义房价 (T0=100)", "Event Time Nominal Prices (T0=100)"),
                "chart_type": "line",
                "x_mode": "numeric",
                "x_label": _bi("距房价峰值季度数（T=0：中 2021-Q3 / 日 1991-Q1）", "Quarters from housing peak (T=0: CN 2021-Q3 / JP 1991-Q1)"),
                "y_unit": "T0=100",
                "ref_lines": [{"y": 100, "label": "Peak = 100"}],
                "v_lines": [{"x": 0, "label": "T=0"}],
                "series": [
                    {"id": "cn_hp_n", "country": "CN", "style": "cn-primary", "name": _bi("中国 BIS 名义住宅价格 (2021Q3=100)", "China BIS Nominal Housing (2021Q3=100)"), "points": _pts(cn_ev, "event_quarter_t", "housing_nominal_idx_t0_100", cal_key="calendar_quarter", x_num=True)},
                    {"id": "jp_hp_n", "country": "JP", "style": "jp-primary", "name": _bi("日本 BIS 名义住宅价格 (1991Q1=100)", "Japan BIS Nominal Housing (1991Q1=100)"), "points": _pts(jp_ev, "event_quarter_t", "housing_nominal_idx_t0_100", cal_key="calendar_quarter", x_num=True)},
                ],
            },
            {
                "id": "cn_land_fiscal",
                "label": _bi("中国地产投资与土地收入（自然年）", "China Property Inv & Land Rev"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("中国年份（2015–2026_10M）", "China Period (2015–2026_10M)"),
                "y_unit": "%",
                "ref_lines": [{"y": 0, "label": "0%"}],
                "series": [
                    {"id": "cn_re_inv", "country": "CN", "style": "cn-primary", "name": _bi("房地产开发投资同比 (%)", "Property Dev Investment YoY (%)"), "points": _pts(r_land, "period", "prop_dev_inv_yoy_pct")},
                    {"id": "cn_land_yoy", "country": "CN", "style": "accent-warn", "name": _bi("国有土地出让收入同比 (%)", "Land Transfer Revenue YoY (%)"), "points": _pts(r_land, "period", "mof_land_transfer_rev_yoy_pct")},
                ],
            },
        ],
        "commentary": {
            "observation": _bi("土地出让金从 2021 年 8.71 万亿元降至 2025 年 4.15 万亿元，2026 年前 10 个月为 1.85 万亿元。日本房价窗口延伸至 2006Q1。", "Land revenue fell from CNY 8.71T in 2021 to CNY 4.15T in 2025 and was CNY 1.85T in January–October 2026. Japan’s housing window extends through Q1 2006."),
            "mechanism": _bi("日本泡沫主杠杆在企业商业地产，中国则高度绑定家庭住宅财富（占总资产 ~47%）、预售制与地方土地财政。", "Japan's bubble centered on corporate commercial land; China's ties together household housing wealth (~47% of assets), presales, and local land budgets."),
        },
        "sources": ["BIS Residential Property Prices", "NBS", "MOF"],
        "evidence_ids": ["ev_housing_event"],
    }


def build_c03_credit() -> dict[str, Any]:
    bis_credit = _read_csv(SOURCES / "bis-credit-2026-12.csv")
    r_tsf = _read_csv(D08 / "fig02a_cn_credit_stock_vs_net_flow.csv")
    r_div = _read_csv(D08 / "fig06_corporate_ownership_sector_divergence.csv")
    r_cn = _read_csv(D08 / "fig09_fiscal_expansion_vs_private_credit.csv")
    state_fai = _read_csv(SOURCES / "nbs-state-fai.csv")
    fiscal_deposits = _read_csv(SOURCES / "pboc-fiscal-deposits.csv")
    fiscal_points = [{"x": r["period"], "y": float(r["change_cny_100m"]) / 10_000} for r in fiscal_deposits]
    for row in r_cn:
        if row["period"] == "2026_10M_Q3":
            row["period"] = "2026M1-M10"

    def event_credit(country, anchor, last_quarter):
        rows = [r for r in bis_credit if r["country"] == country]
        base = next(r for r in rows if r["calendar_quarter"] == anchor)
        anchor_q = quarter_number(anchor)
        result = []
        for row in rows:
            t = quarter_number(row["calendar_quarter"]) - anchor_q
            if not -16 <= t <= last_quarter:
                continue
            point = {**row, "event_quarter_t": t}
            for sector in ("nfc", "hh"):
                key = f"{sector}_credit_billion"
                point[f"{sector}_credit_idx_t0_100"] = 100 * float(row[key]) / float(base[key])
            result.append(point)
        return result

    cn_ev = event_credit("CN", "2021-Q3", 19)
    jp_ev = event_credit("JP", "1991-Q1", 44)
    calendar = {}
    for row in bis_credit:
        quarter = row["calendar_quarter"]
        if quarter.endswith("-Q4") or quarter == "2026-Q2":
            point = calendar.setdefault(quarter, {"quarter": quarter})
            country = row["country"].lower()
            for sector in ("nfc", "gov"):
                point[f"{country}_{sector}_pct_gdp"] = row[f"{sector}_credit_pct_gdp"]
    bis_yr = [calendar[period] for period in sorted(calendar)]
    nfc_growth = cn_ev[-1]["nfc_credit_idx_t0_100"] - 100

    return {
        "id": "c03-credit",
        "group": 3,
        "code": "C03",
        "anchor": "chart-c03-credit",
        "title": _bi("部门信用与杠杆分化：中日 Event Time 同图对照", "Sectoral Credit & Leverage: CN–JP Event Time"),
        "question": _bi("哪些部门在缩表，哪些在扩表？为什么中国未发生 1997 日本式金融冻结？", "Which sectors are deleveraging, and why has China avoided a 1997-style credit freeze?"),
        "takeaway": _bi(
            f"截至 2026Q2，中国企业名义信用余额较房价峰值季度（2021Q3）扩张 {nfc_growth:.1f}%。2026 年前 10 个月，住户贷款净减少 1.46 万亿元，政府债占社融增量 40.2%，财政性存款净增 3.03 万亿元。",
            f"By Q2 2026, China’s nominal corporate credit stock had grown {nfc_growth:.1f}% from the housing-price peak quarter (Q3 2021). In January–October 2026, household loans fell by CNY 1.46T, government bonds made up 40.2% of TSF flows, and fiscal deposits rose CNY 3.03T."
        ),
        "default_view": "event_gdp",
        "views": [
            {
                "id": "event_index",
                "label": _bi("Event Time 信用指数 (T0=100)", "Event Time Credit Index (T0=100)"),
                "chart_type": "line",
                "x_mode": "numeric",
                "x_label": _bi("距房价峰值季度数（T=0：中 2021-Q3 / 日 1991-Q1）", "Quarters from property peak (T=0: CN 2021-Q3 / JP 1991-Q1)"),
                "y_unit": "T0=100",
                "ref_lines": [{"y": 100, "label": "T0 = 100"}],
                "v_lines": [{"x": 0, "label": "T=0"}, {"x": 27, "label": _bi("日 1997Q4 危机", "JP 1997Q4 Crisis")}],
                "series": [
                    {"id": "cn_nfc", "country": "CN", "style": "cn-primary", "name": _bi("中国企业信用 (2021Q3=100)", "China NFC Credit (2021Q3=100)"), "points": _pts(cn_ev, "event_quarter_t", "nfc_credit_idx_t0_100", cal_key="calendar_quarter", x_num=True)},
                    {"id": "cn_hh", "country": "CN", "style": "cn-secondary", "name": _bi("中国住户信用 (2021Q3=100)", "China Household Credit (2021Q3=100)"), "points": _pts(cn_ev, "event_quarter_t", "hh_credit_idx_t0_100", cal_key="calendar_quarter", x_num=True)},
                    {"id": "jp_nfc", "country": "JP", "style": "jp-primary", "name": _bi("日本企业信用 (1991Q1=100)", "Japan NFC Credit (1991Q1=100)"), "points": _pts(jp_ev, "event_quarter_t", "nfc_credit_idx_t0_100", cal_key="calendar_quarter", x_num=True)},
                    {"id": "jp_hh", "country": "JP", "style": "jp-secondary", "name": _bi("日本住户信用 (1991Q1=100)", "Japan Household Credit (1991Q1=100)"), "points": _pts(jp_ev, "event_quarter_t", "hh_credit_idx_t0_100", cal_key="calendar_quarter", x_num=True)},
                ],
            },
            {
                "id": "event_gdp",
                "label": _bi("Event Time 占 GDP 比重 (%)", "Event Time % of GDP"),
                "chart_type": "line",
                "x_mode": "numeric",
                "x_label": _bi("距房价峰值季度数（T=0：中 2021-Q3 / 日 1991-Q1）", "Quarters from property peak"),
                "y_unit": "% GDP",
                "v_lines": [{"x": 0, "label": "T=0"}],
                "series": [
                    {"id": "cn_nfc_g", "country": "CN", "style": "cn-primary", "name": _bi("中国企业信用 / GDP", "China NFC / GDP"), "points": _pts(cn_ev, "event_quarter_t", "nfc_credit_pct_gdp", cal_key="calendar_quarter", x_num=True)},
                    {"id": "jp_nfc_g", "country": "JP", "style": "jp-primary", "name": _bi("日本企业信用 / GDP", "Japan NFC / GDP"), "points": _pts(jp_ev, "event_quarter_t", "nfc_credit_pct_gdp", cal_key="calendar_quarter", x_num=True)},
                    {"id": "cn_hh_g", "country": "CN", "style": "cn-secondary", "name": _bi("中国住户信用 / GDP", "China HH / GDP"), "points": _pts(cn_ev, "event_quarter_t", "hh_credit_pct_gdp", cal_key="calendar_quarter", x_num=True)},
                    {"id": "jp_hh_g", "country": "JP", "style": "jp-secondary", "name": _bi("日本住户信用 / GDP", "Japan HH / GDP"), "points": _pts(jp_ev, "event_quarter_t", "hh_credit_pct_gdp", cal_key="calendar_quarter", x_num=True)},
                ],
            },
            {
                "id": "cn_tsf_shift",
                "label": _bi("中国社融结构替代（政府 vs 住户）", "China TSF Shift (Gov vs HH)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("2015–2025 年度；2026 年 1–10 月", "2015–2025 full years; January–October 2026"),
                "y_unit": "%",
                "ref_lines": [{"y": 0, "label": "0%"}],
                "series": [
                    {"id": "gov_sh", "country": "CN", "style": "cn-primary", "name": _bi("政府债占社融增量比重 (%)", "Gov Bond Share of TSF (%)"), "points": _pts(r_tsf, "period", "gov_bond_share_of_tsf_flow_pct")},
                    {"id": "hh_sh", "country": "CN", "style": "accent-warn", "name": _bi("住户贷款占人民币贷款比重 (%)", "Household Share of Loans (%)"), "points": _pts(r_tsf, "period", "hh_share_of_total_rmb_loans_pct")},
                ],
            },
            {
                "id": "cn_corp_k",
                "label": _bi("中国企业三元分化（国企/民企/地产）", "China Corporate 3-Way Split"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("2018–2025 全年同比；2026 年 1–10 月同比", "2018–2025 full-year growth; January–October 2026 growth"),
                "y_unit": "%",
                "ref_lines": [{"y": 0, "label": "0%"}],
                "series": [
                    {"id": "soe_fai", "country": "CN", "style": "cn-primary", "name": _bi("国有控股投资同比", "State-Controlled FAI YoY"), "points": _pts(state_fai, "period", "value")},
                    {"id": "priv_fai", "country": "CN", "style": "accent-warn", "name": _bi("民间固定资产投资同比", "Private FAI YoY"), "points": _pts(r_div, "period", "private_fai_yoy_pct_proxy")},
                    {"id": "prop_fai", "country": "CN", "style": "jp-primary", "name": _bi("房地产开发投资同比", "Property Dev Investment YoY"), "points": _pts(r_div, "period", "prop_dev_inv_yoy_pct")},
                ],
            },
            {
                "id": "cn_fiscal_hoard",
                "label": _bi("中国财政发债 vs 私人社融与存款沉淀", "China Fiscal Issuance vs Private TSF"),
                "chart_type": "bar_line",
                "x_mode": "category",
                "x_label": _bi("2019–2025 年度净增量；2026 年为 1–10 月累计", "2019–2025 annual net flows; January–October 2026 cumulative flows"),
                "y_unit": _bi("万亿元", "CNY tn"),
                "ref_lines": [{"y": 0, "label": "0"}],
                "series": [
                    {"id": "cn_gov_tsf", "country": "CN", "style": "cn-primary", "kind": "bar", "name": _bi("政府债券净融资", "Gov Bond Net Financing"), "points": _pts(r_cn, "period", "tsf_gov_bond_net_flow_trillion_rmb")},
                    {"id": "cn_priv_tsf", "country": "CN", "style": "jp-primary", "kind": "bar", "name": _bi("非政府部门社融增量", "Private / Non-Gov TSF Flow"), "points": _pts(r_cn, "period", "tsf_private_non_gov_flow_trillion_rmb")},
                    {"id": "cn_fisc_dep", "country": "CN", "style": "accent-warn", "kind": "line", "name": _bi("财政性存款净变动", "Fiscal Deposits Change"), "points": fiscal_points},
                ],
            },
            {
                "id": "calendar_bis",
                "label": _bi("中日长周期杠杆率（自然年）", "CN–JP Long-Run Calendar (% GDP)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("历年四季度；2026 年为二季度", "Fourth quarters; second quarter for 2026"),
                "y_unit": "% GDP",
                "series": [
                    {"id": "cn_nfc_c", "country": "CN", "style": "cn-primary", "name": _bi("中国企业信用 / GDP", "China NFC / GDP"), "points": _pts(bis_yr, "quarter", "cn_nfc_pct_gdp")},
                    {"id": "jp_nfc_c", "country": "JP", "style": "jp-primary", "name": _bi("日本企业信用 / GDP", "Japan NFC / GDP"), "points": _pts(bis_yr, "quarter", "jp_nfc_pct_gdp")},
                    {"id": "cn_gov_c", "country": "CN", "style": "cn-secondary", "name": _bi("中国政府信用 / GDP", "China Gov / GDP"), "points": _pts(bis_yr, "quarter", "cn_gov_pct_gdp")},
                    {"id": "jp_gov_c", "country": "JP", "style": "jp-secondary", "name": _bi("日本政府信用 / GDP", "Japan Gov / GDP"), "points": _pts(bis_yr, "quarter", "jp_gov_pct_gdp")},
                ],
            },
        ],
        "commentary": {
            "observation": _bi("NIFD 2026Q3 住户和政府杠杆率分别为 56.4% 和 73.0%。同季度，金融监管总局披露商业银行净息差为 1.41%。", "NIFD put household and government leverage at 56.4% and 73.0% in Q3 2026. The NFRA reported a commercial-bank net interest margin of 1.41% for the same quarter."),
            "mechanism": _bi("国有大行阻断了 1997 日本式同业挤兑，信用结构转为“居民缩表 + 房企出清 + 国企与财政扩表”。", "State banks prevented a 1997-style interbank freeze, shifting credit expansion onto sovereign and SOE balance sheets."),
        },
        "sources": ["BIS Total Credit (WS_TC)", "PBOC", "NIFD", "NBS", "MOF", "NFRA"],
        "evidence_ids": ["ev_tsf_structure", "ev_fiscal_pass_through"],
    }


def build_c04_flow_of_funds() -> dict[str, Any]:
    r_jp = _read_csv(D08 / "fig04a_jp_boj_flow_of_funds_phases.csv")

    return {
        "id": "c04-flow-of-funds",
        "group": 4,
        "code": "C04",
        "anchor": "chart-c04-fof",
        "title": _bi("日本企业还债、再借贷与出海", "Japan’s Corporate Paydown, Renewed Borrowing & Outward FDI"),
        "question": _bi("日本企业何时净还贷？为何资金盈余也能与净借款并存？", "When did Japanese firms repay loans, and how could net lending coexist with net borrowing?"),
        "takeaway": _bi(
            "日本私人非金融企业在 1997–2005 财年阶段净还贷，2006–2007 财年恢复净借贷，2008–2010 财年阶段再次净还贷。2011 财年后净借贷与对外直接投资并存。",
            "Japan’s private nonfinancial firms repaid loans on net in FY1997–2005 and FY2008–2010, with renewed borrowing in FY2006–2007. Net borrowing and outward FDI coexisted from FY2011."
        ),
        "default_view": "jp_fof",
        "views": [
            {
                "id": "jp_fof",
                "label": _bi("日本 10 阶段资金循环（1988–2024）", "Japan 10-Phase Flow of Funds"),
                "chart_type": "bar_line",
                "x_mode": "category",
                "x_label": _bi("日本财年阶段（1988–2024）", "Japan Fiscal Year Groups (1988–2024)"),
                "y_unit": _bi("万亿日元", "JPY tn"),
                "gap_band": {"x1": "1997-1999 FY", "x2": "2002-2005 FY",
                             "label": _bi("持续净还贷", "Sustained net loan repayment")},
                "ref_lines": [{"y": 0, "label": "0"}],
                "series": [
                    {"id": "jp_nfc_nl", "country": "JP", "style": "jp-primary", "kind": "bar", "name": _bi("私人企业资金盈余 (净贷出)", "Private NFC Net Lending"), "points": _pts(r_jp, "fy_period", "jp_priv_nfc_net_lending_trillion_jpy")},
                    {"id": "jp_gov_nl", "country": "JP", "style": "accent-warn", "kind": "bar", "name": _bi("广义政府资金余额", "General Government Net Lending"), "points": _pts(r_jp, "fy_period", "jp_gen_gov_net_lending_trillion_jpy")},
                    {"id": "jp_nfc_bor", "country": "JP", "style": "cn-primary", "kind": "line", "name": _bi("企业贷款净借入（负值为净还贷）", "Corporate Net Loan Borrowing (negative = net repayment)"), "points": _pts(r_jp, "fy_period", "jp_priv_nfc_net_loan_borrowing_trillion_jpy")},
                ],
            },
        ],
        "commentary": {
            "observation": _bi("2008–2010 财年阶段企业贷款净借入为 −5.46 万亿日元，资金余额仍为盈余。", "Corporate net loan borrowing was −JPY 5.46T in FY2008–2010 while the sector maintained a financial surplus."),
            "mechanism": _bi("资金盈余反映净金融投资，贷款净借入只衡量贷款融资。两者可同时为正，须结合企业资金用途判断。", "The financial surplus reflects net financial investment, while net loan borrowing captures one funding channel. Both can be positive, so the use of funds matters."),
        },
        "sources": ["Bank of Japan Flow of Funds"],
        "evidence_ids": ["ev_jp_flow_of_funds"],
    }


def build_c05_profit_wages() -> dict[str, Any]:
    r_ent = _read_csv(D09 / "fig05_enterprise_revenue_margin_profit.csv")
    r_mfg = _read_csv(D09 / "fig11_jp_mfg_output_employment_wage_cn_compare.csv")
    jp_ent = [r for r in r_ent if r.get("country") == "Japan"]
    jp_mfg = [r for r in r_mfg if r.get("country") == "Japan" and r.get("subsector") == "Total_Manufacturing"]

    base = jp_mfg[0] if jp_mfg else {}
    def _idx(rows, key):
        b = _num(base.get(key), 4)
        if not b:
            return []
        return [{"x": r["period"], "y": round(_num(r.get(key), 4) / b * 100.0, 1)} for r in rows if _num(r.get(key), 4) is not None]

    return {
        "id": "c05-profit-wages",
        "group": 5,
        "code": "C05",
        "anchor": "chart-c05-profit",
        "title": _bi("日本制造业的实际产出、就业与利润", "Japan Manufacturing Output, Employment & Profits"),
        "question": _bi("为什么实物产出增长不一定转化为企业利润率与劳动者报酬？", "Why does real output growth fail to lift margins and total wages?"),
        "takeaway": _bi(
            "日本制造业 1994–2024 年实际增加值增长 31%，人均实际增加值增长 83%，同期就业减少 28%、雇员报酬总额减少 9%。",
            "In 1994–2024, Japanese manufacturing real value added grew 31% and real value added per worker grew 83%, while employment fell 28% and total employee compensation fell 9%."
        ),
        "default_view": "jp_mfg_paradox",
        "views": [
            {
                "id": "jp_mfg_paradox",
                "label": _bi("日本制造业悖论（1994=100）", "Japan Mfg Paradox (1994=100)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("日本制造业年份（1994–2024，1994=100）", "Japan Manufacturing (1994–2024, 1994=100)"),
                "y_unit": "1994=100",
                "ref_lines": [{"y": 100, "label": "1994 = 100"}],
                "series": [
                    {"id": "jp_rva_pw", "country": "JP", "style": "cn-primary", "name": _bi("人均实际增加值 (+83%)", "Real VA per Worker"), "points": _idx(jp_mfg, "rva_per_worker_million")},
                    {"id": "jp_rva", "country": "JP", "style": "jp-primary", "name": _bi("制造业实际增加值 (+31%)", "Real Value Added"), "points": _idx(jp_mfg, "real_va_billion")},
                    {"id": "jp_nva", "country": "JP", "style": "cn-secondary", "name": _bi("制造业名义增加值 (−2%)", "Nominal Value Added"), "points": _idx(jp_mfg, "nominal_va_billion")},
                    {"id": "jp_comp", "country": "JP", "style": "accent-warn", "name": _bi("雇员报酬总额 (−9%)", "Total Employee Comp"), "points": _idx(jp_mfg, "comp_billion")},
                    {"id": "jp_emp", "country": "JP", "style": "jp-secondary", "name": _bi("制造业就业人数 (−28%)", "Manufacturing Employment"), "points": _idx(jp_mfg, "employment_10k")},
                ],
            },
            {
                "id": "jp_corp_share",
                "label": _bi("日本法人经常利润 vs 劳动分配率", "Japan Corp Profit vs Labor Share"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("日本财年（FY2015–FY2025）", "Japan FY2015–FY2025"),
                "y_unit": "% / JPY tn",
                "series": [
                    {"id": "jp_ls", "country": "JP", "style": "accent-warn", "name": _bi("法人劳动分配率 (%)", "Corporate Labor Share (%)"), "points": _pts(jp_ent, "period", "labor_share_pct")},
                    {"id": "jp_tp", "country": "JP", "style": "jp-primary", "name": _bi("法人经常利润 (万亿日元)", "Ordinary Profit (JPY tn)"), "points": _pts(jp_ent, "period", "tot_profit_trillion_lcu")},
                ],
            },
        ],
        "commentary": {
            "observation": _bi("日本 2025 财年法人经常利润创新高，劳动分配率降至 63.0%。", "Japan’s ordinary corporate profits reached a record in FY2025, while the corporate labor share fell to 63.0%."),
            "mechanism": _bi("缺乏终端定价权的重资产扩产会同时触发价格下跌与折旧上升，双向压薄利润与工资传导。", "Heavy-asset expansion without pricing power lowers prices while lifting depreciation, compressing both margins and wages."),
        },
        "sources": ["MOF Japan", "ESRI SNA"],
        "evidence_ids": ["ev_profit_margin"],
    }


def build_c06_households() -> dict[str, Any]:
    r_hh08 = _read_csv(D08 / "fig05_household_deposits_loans_apc.csv")
    r_het = _read_csv(D09 / "fig09_mean_median_income_heterogeneity.csv")
    jp_rows = _read_csv(SOURCES / "jp-household-apc-q3.csv")
    cn_points, _ = household_apc_points(snapshot(DATA / "households.csv", BASELINE_DATE))
    jp_points = [
        {"x": row["year"] + "Q3", "y": round(100 * float(row["consumption"]) / float(row["net_disposable_income"]), 2),
         "is_ytd": True}
        for row in jp_rows
    ]
    cn_het = [r for r in r_het if r.get("country") == "China"]
    cn_dep_rows = [r for r in r_hh08 if r.get("hh_deposits_increment_trillion_rmb")]

    return {
        "id": "c06-households",
        "group": 6,
        "code": "C06",
        "anchor": "chart-c06-households",
        "title": _bi("居民消费倾向（中日 Event Time）与住户防御性缩表", "Household Propensity to Consume (CN–JP Event Time) & Savings Defense"),
        "question": _bi("房价见顶后，两国各自的居民消费倾向如何变化？", "How did each country’s household propensity to consume change after housing peaked?"),
        "takeaway": household_apc_takeaway(cn_points),
        "default_view": "event_apc",
        "views": [
            {
                "id": "event_apc",
                "label": _bi("中日消费倾向相对 T0 变化（Δpp）", "CN–JP APC Change from T0 (Δpp)"),
                "chart_type": "line",
                "x_mode": "numeric",
                "x_label": _bi("距锚点年数（中 2021 / 日 1991，各年均为前三季度）", "Years from anchor (CN 2021 / JP 1991, Q1–Q3 of each year)"),
                "y_unit": "pp",
                "v_lines": [{"x": 0, "label": "T=0"}],
                "ref_lines": [{"y": 0, "label": "0 pp"}],
                "series": [
                    {"id": "cn_apc_e", "country": "CN", "style": "cn-primary", "name": _bi("中国 APC 较 2021 年同期", "China APC vs Q1–Q3 2021"), "points": annual_event_points(cn_points, 2021, -5, 10, change_from_anchor=True)},
                    {"id": "jp_apc_e", "country": "JP", "style": "jp-primary", "name": _bi("日本 APC 较 1991 年同期", "Japan APC vs Q1–Q3 1991"), "points": annual_event_points(jp_points, 1991, -5, 10, change_from_anchor=True)},
                ],
            },
            {
                "id": "cn_apc_q3",
                "label": _bi("中国 APC（历年前三季度）", "China APC (Q1–Q3 of Each Year)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("前三季度累计期末", "Q1–Q3 cumulative period end"),
                "y_unit": "%",
                "series": [
                    {"id": "cn_apc", "country": "CN", "style": "cn-primary", "name": _bi("累计人均支出 / 可支配收入", "Cumulative per capita spending / disposable income"), "points": cn_points},
                ],
            },
            {
                "id": "jp_apc_q3",
                "label": _bi("日本 APC（历年前三季度）", "Japan APC (Q1–Q3 of Each Year)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("前三季度累计期末", "Q1–Q3 cumulative period end"),
                "y_unit": "%",
                "series": [
                    {"id": "jp_apc", "country": "JP", "style": "jp-primary", "name": _bi("住户最终消费 / 净可支配收入", "Household final consumption / net disposable income"), "points": jp_points},
                ],
            },
            {
                "id": "cn_dep_loan",
                "label": _bi("中国住户存款高增 vs 贷款缩表", "China Household Deposits vs Loans"),
                "chart_type": "bar_line",
                "x_mode": "category",
                "x_label": _bi("中国年份（2015–2026_10M）", "China Period (2015–2026_10M)"),
                "y_unit": _bi("万亿元", "CNY tn"),
                "ref_lines": [{"y": 0, "label": "0"}],
                "series": [
                    {"id": "hh_dep", "country": "CN", "style": "cn-primary", "kind": "bar", "name": _bi("住户存款增量（万亿）", "Household Deposit Flow (CNY tn)"), "points": _pts(cn_dep_rows, "year", "hh_deposits_increment_trillion_rmb")},
                    {"id": "hh_loan", "country": "CN", "style": "accent-warn", "kind": "bar", "name": _bi("住户贷款增量（万亿）", "Household Loan Flow (CNY tn)"), "points": _pts(cn_dep_rows, "year", "hh_loans_increment_trillion_rmb")},
                ],
            },
            {
                "id": "cn_median_gap",
                "label": _bi("中国收入中位数/平均数比值", "China Median-to-Mean Income Ratio"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("中国年份（2013–2026Q1–Q3）", "China Period (2013–2026Q1–Q3)"),
                "y_unit": "%",
                "series": [
                    {"id": "med_ratio", "country": "CN", "style": "cn-primary", "name": _bi("居民可支配收入中位数 / 平均数 (%)", "Median / Mean Income (%)"), "points": _pts(cn_het, "period", "median_to_mean_pct")},
                ],
            },
        ],
        "commentary": {
            "observation": _bi("中国采用国家统计局住户调查，日本采用内阁府住户部门国民账户。两种口径的 APC 绝对水平不可比，同图仅比较各自相对 T0 的百分点变化。", "China uses its NBS household survey and Japan uses Cabinet Office household national accounts. Their absolute APC levels are incomparable. The shared chart shows percentage-point changes from each country’s T0."),
            "mechanism": _bi("住房财富缩水和收入预期转弱可能提高预防性储蓄。消费倾向、贷款流量和收入分布需要结合观察。", "Weaker housing wealth and income expectations may raise precautionary savings. Read APC alongside loan flows and income distribution."),
        },
        "sources": ["NBS Household Survey", "PBOC", "ESRI SNA"],
        "evidence_ids": ["ev_hh_apc_2026"],
    }


def build_c07_youth_unemployment() -> dict[str, Any]:
    r_m = _read_csv(D10 / "youth_employment_monthly.csv")
    r_a = _read_csv(D10 / "youth_employment_annual.csv")
    r_cs = _read_csv(D10 / "civil_service_exam.csv")
    r_et = _read_csv(D10 / "japan_china_event_time.csv")

    old_rows = [r for r in r_m if r.get("old_16_24")]
    new_rows = [r for r in r_m if r.get("new_16_24")]
    def _ym_num(p: str) -> float:
        y, m = p.split("-")
        return round(int(y) + (int(m) - 1) / 12.0, 4)
    def _m_pts(rows: list[dict], key: str) -> list[dict]:
        return [{"x": _ym_num(r["period"]), "y": _num(r.get(key)), "cal": r["period"]} for r in rows if _num(r.get(key)) is not None]

    jp_et = [{"x": int(r["event_year"]), "y": _num(r["jp_works_university_vacancy_ratio"]), "cal": r["year"]} for r in r_et if _num(r.get("jp_works_university_vacancy_ratio")) is not None]
    cn_et_old = [{"x": int(r["event_year"]), "y": _num(r["cn_june_gap_old"]), "cal": r["cn_year"]} for r in r_et if _num(r.get("cn_june_gap_old")) is not None]
    cn_et_new = [{"x": int(r["event_year"]), "y": _num(r["cn_june_gap_new"]), "cal": r["cn_year"]} for r in r_et if _num(r.get("cn_june_gap_new")) is not None]
    averages = {}
    for key in ("new_16_24", "new_25_29"):
        averages[key] = []
        for year in range(2024, 2027):
            months = {r["period"]: float(r[key]) for r in new_rows if r["period"].startswith(str(year)) and r.get(key)}
            keys = [f"{year}-{month:02d}" for month in range(1, 11)]
            averages[key].append({"x": str(year), "y": round(mean(months[month] for month in keys), 2), "is_ytd": True})
    youth, young_adult = (" → ".join(f"{p['y']:.2f}%" for p in points) for points in averages.values())
    robustness = employment_break_robustness()
    june_note = _bi(
        "中国统一选用 6 月，以控制毕业季季节性，并保留 2023 年停发前最后一个旧口径读数。旧口径以 25–59 岁为参照，新口径以 30–59 岁为参照。日本用 Recruit Works 每届大卒求人倍率，双轴展示各自方向。",
        "June holds graduation-season timing fixed and retains the last pre-suspension release in 2023. The comparison group shifts from ages 25–59 to 30–59 under the new definition. Japan uses Recruit Works’ vacancy ratio by graduating cohort, with a separate axis."
    )

    return {
        "id": "c07-youth-unemployment",
        "group": 7,
        "code": "C07",
        "anchor": "chart-05-employment",
        "title": _bi("青年就业冰河期：中日 Event Time、口径分段与国考竞争", "Youth Employment Ice Age: CN–JP Event Time, Segmented Rates & Civil Service"),
        "question": _bi("中国是否已进入日本式青年就业冰河期？压力拐点究竟在何时？", "Has China entered a Japanese-style youth employment ice age, and when did it begin?"),
        "takeaway": _bi(
            f"含线性趋势的 BIC 检验识别出 2022 年 4 月为主要断点，2023 年压力加深。2024、2025、2026 年 1–10 月不含在校生的失业率均值小幅上升，16–24 岁为 {youth}，25–29 岁为 {young_adult}。",
            f"BIC models with a linear trend identify April 2022 as the main break, with further pressure in 2023. January–October averages excluding students edged up across 2024, 2025 and 2026. Ages 16–24: {youth}. Ages 25–29: {young_adult}."
        ),
        "default_view": "event_time_dual",
        "views": [
            {
                "id": "event_time_dual",
                "label": _bi("Event Time 中日对比（1993 vs 2022）", "Event Time CN vs JP (1993 vs 2022)"),
                "chart_type": "dual_line",
                "x_mode": "numeric",
                "x_label": _bi("距入口承压起点年数（T=0：日本 1993 / 中国 2022；双纵轴独立标尺）", "Years from onset (T=0: JP 1993 / CN 2022; independent Y axes)"),
                "y_unit": _bi("中国 6 月年龄差 (pp)", "CN June Gap (pp)"),
                "y2_unit": _bi("日本大卒求人倍率 (x)", "JP Grad Vacancy Ratio (x)"),
                "v_lines": [{"x": 0, "label": _bi("T=0 起点", "T=0 Onset")}],
                "series": [
                    {"id": "cn_gap_o", "country": "CN", "axis": "left", "style": "cn-primary", "name": _bi("中国 6 月青年–成熟组差（旧口径，左轴 pp）", "China Youth–Mature Gap, Old Def (L, pp)"), "points": cn_et_old},
                    {"id": "cn_gap_n", "country": "CN", "axis": "left", "style": "accent-warn", "name": _bi("中国 6 月青年–成熟组差（新口径不含在校，左轴 pp）", "China Youth–Mature Gap, New Def (L, pp)"), "points": cn_et_new},
                    {"id": "jp_vac", "country": "JP", "axis": "right", "style": "jp-primary", "name": _bi("日本大卒民间求人倍率（右轴，越低越难就业）", "Japan Graduate Vacancy Ratio (right, lower = harder to find a job)"), "points": jp_et},
                ],
            },
            {
                "id": "cn_monthly",
                "label": _bi("中国月度分年龄失业率（2018–2026）", "China Monthly Rates (2018–2026)"),
                "chart_type": "line",
                "x_mode": "numeric",
                "x_label": _bi("自然年月（2023.07–11 停发段严格断开，旧/新口径不拼接）", "Calendar Month (2023.07–11 break preserved)"),
                "y_unit": "%",
                "v_lines": [{"x": 2022.25, "label": _bi("2022-04 主断点", "2022-04 Break")}],
                "gap_band": {"x1": 2023.5, "x2": 2023.9167, "label": _bi("口径切换停发", "Def Break")},
                "series": [
                    {"id": "old_1624", "country": "CN", "style": "cn-primary", "name": _bi("16–24 岁（旧口径至 2023-06）", "Ages 16–24 (Old def)"), "points": _m_pts(old_rows, "old_16_24")},
                    {"id": "new_1624", "country": "CN", "style": "accent-warn", "name": _bi("16–24 岁不含在校生（新口径）", "Ages 16–24 excl. students"), "points": _m_pts(new_rows, "new_16_24")},
                    {"id": "new_2529", "country": "CN", "style": "jp-primary", "name": _bi("25–29 岁不含在校生", "Ages 25–29 excl. students"), "points": _m_pts(new_rows, "new_25_29")},
                    {"id": "old_2559", "country": "CN", "style": "cn-secondary", "name": _bi("25–59 岁（旧口径）", "Ages 25–59 (Old def)"), "points": _m_pts(old_rows, "old_25_59")},
                    {"id": "new_3059", "country": "CN", "style": "jp-secondary", "name": _bi("30–59 岁（新口径）", "Ages 30–59 (New def)"), "points": _m_pts(new_rows, "new_30_59")},
                ],
            },
            {
                "id": "cn_jan_oct",
                "label": _bi("中国青年失业率（同年 1–10 月均值）", "China Youth Unemployment (January–October Means)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("自然年（各年 1–10 月）", "Calendar year (January–October each year)"),
                "y_unit": "%",
                "series": [
                    {"id": "avg_1624", "country": "CN", "style": "cn-primary", "name": _bi("16–24 岁不含在校生", "Ages 16–24 excluding students"), "points": averages["new_16_24"]},
                    {"id": "avg_2529", "country": "CN", "style": "cn-secondary", "name": _bi("25–29 岁不含在校生", "Ages 25–29 excluding students"), "points": averages["new_25_29"]},
                ],
            },
            {
                "id": "supply_cier",
                "label": _bi("高校毕业规模 vs 招聘景气 CIER", "Graduate Supply vs CIER"),
                "chart_type": "dual_line",
                "x_mode": "category",
                "x_label": _bi("毕业年份（2016–2026）；同口径全国二季度 CIER 样本截至 2022 年", "Graduation year (2016–2026); comparable national Q2 CIER coverage ends in 2022"),
                "y_unit": _bi("百万人", "Millions"),
                "y2_unit": "CIER",
                "series": [
                    {"id": "grads", "country": "CN", "axis": "left", "style": "cn-primary", "name": _bi("高校毕业生规模（百万，左轴）", "College Graduates (M, Left)"), "points": _pts(r_a, "year", "graduate_headline_million")},
                    {"id": "cier", "country": "CN", "axis": "right", "style": "accent-warn", "name": _bi("智联 Q2 全国 CIER 指数（右轴）", "National Q2 CIER (Right)"), "points": _pts(r_a, "year", "cier_all_q2")},
                ],
            },
            {
                "id": "civil_service",
                "label": _bi("国考四维拆解（2016–2027）", "Civil Service 4-Metric View"),
                "chart_type": "dual_line",
                "x_mode": "category",
                "x_label": _bi("国考年度（2016–2027）", "Exam Cycle (2016–2027)"),
                "y_unit": _bi("实考/计划倍率", "Sat / Slots Ratio"),
                "y2_unit": _bi("每百名毕业生实考", "Sat / 100 Grads"),
                "series": [
                    {"id": "cs_ratio", "country": "CN", "axis": "left", "style": "cn-primary", "name": _bi("实考 / 计划招录倍率（左轴）", "Actual Sat / Planned Slots (L)"), "points": _pts(r_cs, "exam_year", "actual_per_planned")},
                    {"id": "cs_per100", "country": "CN", "axis": "right", "style": "accent-warn", "name": _bi("每百名毕业生对应实考人数（右轴）", "Sat per 100 Graduates (R)"), "points": _pts(r_cs, "exam_year", "actual_per_100_headline_graduates")},
                ],
            },
        ],
        "commentary": {
            "observation": _bi("2026 届高校毕业生达 1,270 万；2027 年度国考 270.4 万实考、倍率 75.8 倍（实考降 −4.5%，因计划名额降 −6.4% 推高倍率）。", "2026 graduates reached 12.7M; the 2027 civil-service ratio hit 75.8x even as actual takers dipped −4.5% due to −6.4% fewer slots."),
            "mechanism": _bi("中国青年入口承压已成事实，但因不存在日本式“终身雇佣+新卒一括采用”铁板锁死，是否演化为终身代际伤痕取决于未来宏观复苏与跨行流动。", "Entry-level pressure is clear, yet without Japan's rigid lifetime-employment lock-in, whether this causes lifelong scarring remains an open empirical question."),
            "robustness": robustness,
            "june_comparison": june_note,
        },
        "sources": ["NBS Labor Force Survey", "MOE", "National Civil Service Admin", "Recruit Works Institute"],
        "evidence_ids": ["ev_youth_break_2022"],
    }


def employment_break_robustness():
    best = [r for r in _read_csv(D10 / "break_tests.csv") if r["rank"] == "1"]
    trend = [r for r in best if r["linear_trend"] == "True"]
    check(len(trend) == 4 and {r["break_first_month"] for r in trend} == {"2022-04"},
          "the C07 break-test result has changed")
    deltas = [float(r["delta_bic_vs_no_step"]) for r in trend]
    alternatives = "、".join(sorted({r["break_first_month"] for r in best if r["linear_trend"] == "False"}))
    delta_range = f"{min(deltas):.1f} to {max(deltas):.1f}"
    return _bi(
        f"旧口径 16–24 岁失业率及其与 25–59 岁的差，在样本分别截止 2022-12、2023-06 时，含线性趋势模型均识别出 2022-04（相对无阶跃模型的 ΔBIC 为 {delta_range.replace(' to ', ' 至 ')}）。去掉趋势项，候选月份变为 {alternatives}。结果反映模型下的时点识别，因果机制与长期队列伤痕仍需验证。",
        f"For both the old 16–24 rate and its gap against ages 25–59, sample endpoints in December 2022 and June 2023 identify April 2022 with a linear trend (ΔBIC versus the no-step model: {delta_range}). Without a trend, selected months shift to {alternatives.replace('、', ', ')}. The break dates a statistical shift. Causal mechanisms and long-term scarring remain open."
    )


def localized_bars(series_id, name, bars):
    return {
        "id": series_id, "style": "cn-primary", "name": name,
        "points": [{"x": zh, "y": value} for zh, _, value in bars],
        "points_en": [{"x": en, "y": value} for _, en, value in bars],
    }


def build_c08_cohorts_ai() -> dict[str, Any]:
    r_giq = _read_csv(D10 / "graduate_income_quality.csv")
    bach_pay = [r for r in r_giq if r["education"] == "bachelor" and r["metric"] == "mean_income" and r["observed"] == "0.5" and r["subgroup"] == "all" and r["status"] == "observed"]
    voc_pay = [r for r in r_giq if r["education"] == "vocational" and r["metric"] == "mean_income" and r["observed"] == "0.5" and r["subgroup"] == "all" and r["status"] == "observed"]

    workers = [
        ("中国受访白领每周使用", "Chinese white-collar respondents, weekly use", 97.5),
        ("日本个人使用生成式 AI", "Japan, personal GenAI use", 58.8),
        ("欧元区受访员工工作中使用", "Euro-area surveyed workers, use at work", 40.0),
        ("日本受访人员工作中正式使用", "Japan, formal use at work", 8.4),
    ]
    firms = [
        ("财富中国 500 强采用或试点", "Fortune China 500, adoption or pilot", 74.6),
        ("美国企业（就业加权 BTOS）", "US firms, BTOS employment-weighted", 32.0),
        ("美国企业（BTOS）", "US firms, BTOS firm-weighted", 18.0),
        ("中国上市企业（招聘文本识别）", "Listed Chinese firms, job-posting measure", 14.0),
        ("中国非上市企业（招聘文本识别）", "Unlisted Chinese firms, job-posting measure", 0.17),
    ]

    return {
        "id": "c08-cohorts-ai",
        "group": 8,
        "code": "C08",
        "anchor": "chart-c08-cohorts",
        "title": _bi("毕业生实际起薪与中日技术替代差异（机器人 + AI）", "Graduate Real Starting Pay & CN–JP Automation Contrast"),
        "question": _bi("毕业生起薪是否坍塌？AI 与工厂自动化如何构成中国不同于 1990 年代日本的新变量？", "Did graduate pay collapse, and how do AI and robotics differentiate China from 1990s Japan?"),
        "takeaway": _bi(
            "已就业本科毕业生的 2025 届实际起薪比 2019 届高 11.7%。2025 年中国工业机器人安装量约占全球 59%，日本制造业每万名员工的在役机器人数量高于中国。",
            "Real starting pay among employed bachelor’s graduates was 11.7% higher in 2025 than in 2019. China accounted for about 59% of world robot installations in 2025, while Japan had more operating robots per manufacturing employee."
        ),
        "default_view": "robots_cn_jp",
        "views": [
            {
                "id": "robots_cn_jp",
                "label": _bi("工厂自动化：中日工业机器人安装", "Factory Robotics: CN vs JP (IFR 2025)"),
                "chart_type": "hbar",
                "x_mode": "category",
                "x_label": _bi("2025 年工业机器人单年新安装台数（千台）", "2025 Annual Industrial Robot Installations (thousands)"),
                "y_unit": _bi("千台", "k units"),
                "series": [localized_bars(
                    "robots", _bi("2025 工业机器人安装量", "2025 industrial robot installations"),
                    [("中国", "China", 354.226), ("日本", "Japan", 36.219)]
                )],
            },
            {
                "id": "robot_density",
                "label": _bi("中日工业机器人密度（2025 年）", "Industrial Robot Density in China and Japan (2025)"),
                "chart_type": "hbar",
                "x_mode": "category",
                "x_label": _bi("制造业每万名员工在役机器人", "Operating robots per 10,000 manufacturing employees"),
                "y_unit": _bi("台 / 万人", "Robots / 10,000 employees"),
                "series": [localized_bars(
                    "density", _bi("2025 年工业机器人密度", "2025 industrial robot density"),
                    [("中国", "China", 193), ("日本", "Japan", 452)]
                )],
            },
            {
                "id": "real_pay",
                "label": _bi("中国毕业生实际起薪（2019 不变元）", "China Graduate Real Pay (2019 RMB)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("毕业届（2016–2025 届，毕业半年就业者月均收入）", "Cohort (2016–2025, 6m post-grad employed mean)"),
                "y_unit": _bi("元/月", "RMB/mo"),
                "series": [
                    {"id": "b_nom", "country": "CN", "style": "cn-secondary", "name": _bi("本科名义月起薪", "Bachelor Nominal Pay"), "points": _pts(bach_pay, "cohort", "value", digits=0)},
                    {"id": "b_real", "country": "CN", "style": "cn-primary", "name": _bi("本科实际月起薪（2019元）", "Bachelor Real Pay (2019 RMB)"), "points": _pts(bach_pay, "cohort", "real_at_graduation_cpi_2019_cny", digits=0)},
                    {"id": "v_real", "country": "CN", "style": "jp-primary", "name": _bi("高职实际月起薪（2019元）", "Vocational Real Pay (2019 RMB)"), "points": _pts(voc_pay, "cohort", "real_at_graduation_cpi_2019_cny", digits=0)},
                ],
            },
            *[
                {
                    "id": view_id,
                    "label": label,
                    "chart_type": "hbar",
                    "x_mode": "category",
                    "x_label": label,
                    "y_unit": "%",
                    "series": [localized_bars(view_id, label, bars)],
                }
                for view_id, label, bars in (
                    ("ai_individual", _bi("个人 AI 使用率（不同调查）", "Individual AI Use by Survey"), workers),
                    ("ai_enterprise", _bi("企业 AI 采用率（不同样本）", "Enterprise AI Adoption by Sample"), firms),
                )
            ],
        ],
        "commentary": {
            "observation": _bi("IFR 2025 年密度使用同年制造业就业分母。中国历史密度受到分母修订影响。", "IFR’s 2025 density uses same-year manufacturing employment. Revisions to China’s manufacturing headcount affect comparison with earlier releases."),
            "mechanism": _bi("个人使用率来自问卷，企业采用率来自企业调查或招聘文本推断。样本和定义差异限制跨国比较，也无法据此识别 AI 对就业的净效应。", "Individual use comes from worker surveys. Enterprise adoption draws on firm surveys or job postings. Differences in samples and definitions limit international comparisons and any inference about AI’s net impact on employment."),
        },
        "sources": ["IFR World Robotics 2026", "MyCOS", "World Bank × PKU NSD (2026)", "Zhaopin × PKU (2026)"],
        "evidence_ids": ["ev_starting_pay", "ev_robot_density"],
    }


def build_c09_industry_growth() -> dict[str, Any]:
    r_q = _read_csv(D13 / "产出就业四象限.csv")
    r_jp7 = _read_csv(D13 / "日本制造细分1994至2019.csv")
    r_eng = _read_csv(D09 / "fig10_property_vs_new_engines_contribution.csv")
    q_na = [r for r in r_q if r["口径"] == "国民账户×法人"]

    en_ind_map = {
        "交通运输、仓储和邮政业": "Transport & Logistics",
        "住宿和餐饮业": "Accommodation & Catering",
        "信息传输、软件和信息技术服务业": "IT & Software",
        "制造业": "Manufacturing",
        "建筑业": "Construction",
        "房地产业": "Real Estate",
        "批发和零售业": "Wholesale & Retail",
        "租赁和商务服务业": "Leasing & Business Services",
        "金融业": "Finance",
        "纺织品": "Textiles",
        "信息及通信设备": "ICT Equipment",
        "电气机械": "Electrical Machinery",
        "电子零部件与器件": "Electronic Components",
        "化工": "Chemicals",
        "通用、生产及业务用设备": "General & Prod Machinery",
        "运输设备": "Transport Equipment",
    }

    scatter_pts = [
        {"x": _num(r["实际产出累计pct"]), "y": _num(r["就业累计pct"]), "label": r["行业"], "label_en": en_ind_map.get(r["行业"], r["行业"]), "quad": r["象限"]}
        for r in q_na if _num(r["实际产出累计pct"]) is not None and _num(r["就业累计pct"]) is not None
    ]
    jp7_nom = [{"x": r["行业"], "x_en": en_ind_map.get(r["行业"], r["行业"]), "y": _num(r["名义增加值累计pct"])} for r in r_jp7]
    jp7_emp = [{"x": r["行业"], "x_en": en_ind_map.get(r["行业"], r["行业"]), "y": _num(r["就业累计pct"])} for r in r_jp7]

    return {
        "id": "c09-industry-growth",
        "group": 9,
        "code": "C09",
        "anchor": "chart-c09-industry",
        "title": _bi("中日产业分化：中国产出–就业四象限与日本制造七业", "Industry Divergence: China 4-Quadrants & Japan Manufacturing"),
        "question": _bi("低增长期哪些产业能跑赢宏观？新动能能否替代地产的就业与产值？", "Which sectors outperform in low growth, and can new engines replace property jobs?"),
        "takeaway": _bi(
            "2018–2023 中国制造业实际产出增 +27.5% 而法人就业仅 +0.1%（IT 业双增 +98.5%/+50.2%）；日本 1994–2019 仅化工、设备与运输设备实现名义增加值正增长。",
            "China mfg real VA grew +27.5% (2018–2023) with +0.1% corporate jobs while IT surged +98.5%/+50.2%. In Japan (1994–2019), only chemicals, machinery, and transport equipment grew nominal VA."
        ),
        "default_view": "cn_quadrants",
        "views": [
            {
                "id": "cn_quadrants",
                "label": _bi("中国产出–就业四象限（2018–2023）", "China Output–Jobs 4-Quadrants"),
                "chart_type": "scatter",
                "x_mode": "numeric",
                "x_label": _bi("2018–2023 实际增加值累计变化 (%)", "2018–2023 Cumulative Real VA (%)"),
                "y_unit": _bi("就业变化 (%)", "Employment (%)"),
                "ref_lines": [{"y": 0, "label": "0%"}],
                "v_lines": [{"x": 0, "label": "0%"}],
                "series": [{"id": "q_na", "country": "CN", "style": "cn-primary", "name": _bi("中国国民账户主要行业", "China Major Sectors"), "points": scatter_pts}],
            },
            {
                "id": "jp_mfg_7",
                "label": _bi("日本 1994–2019 制造七业名义与就业", "Japan Mfg 7 Subsectors (1994–2019)"),
                "chart_type": "grouped_bar",
                "x_mode": "category",
                "x_label": _bi("日本制造业细分行业", "Japan Manufacturing Subsector"),
                "y_unit": "%",
                "ref_lines": [{"y": 0, "label": "0%"}],
                "series": [
                    {"id": "jp7_nom", "country": "JP", "style": "cn-primary", "name": _bi("名义增加值累计 (%)", "Nominal VA (%)"), "points": jp7_nom},
                    {"id": "jp7_emp", "country": "JP", "style": "accent-warn", "name": _bi("就业人数累计 (%)", "Employment (%)"), "points": jp7_emp},
                ],
            },
            {
                "id": "cn_engines",
                "label": _bi("中国新旧动能占 GDP 比重", "China Property vs New Engines (% GDP)"),
                "chart_type": "line",
                "x_mode": "category",
                "x_label": _bi("中国年份（2015–2026Q1–Q3）", "China Period (2015–2026Q1–Q3)"),
                "y_unit": "% GDP",
                "series": [
                    {"id": "new_eng", "country": "CN", "style": "cn-primary", "name": _bi("制造业 + 信息软件占 GDP (%)", "Mfg + IT Share of GDP (%)"), "points": _pts(r_eng, "period", "mfg_info_gdp_pct")},
                    {"id": "old_eng", "country": "CN", "style": "accent-warn", "name": _bi("房地产 + 建筑业占 GDP (%)", "Real Estate + Construction (% GDP)"), "points": _pts(r_eng, "period", "re_const_gdp_pct")},
                    {"id": "ht_ind", "country": "CN", "style": "jp-primary", "name": _bi("高技术制造占规上工业比重 (%)", "High-Tech Share of Industry (%)"), "points": _pts(r_eng, "period", "hightech_mfg_share_ind_pct")},
                ],
            },
        ],
        "commentary": {
            "observation": _bi("制造业+信息软件占 GDP 已达 31.2%（远超地产+建筑的 11.1%），但信息软件用工（553 万）仅约建筑业（1,682 万）的三分之一。", "Mfg + IT reached 31.2% of GDP (vs. 11.1% for property + construction), yet IT employment (5.53M) is only one-third of construction (16.82M)."),
            "mechanism": _bi("产出能否留存为名义利润与股东回报，取决于客户工艺验证壁垒与定价权，而非单纯产能扩张。", "Whether output converts to nominal profits depends on validation switching costs and pricing power, not raw volume."),
        },
        "sources": ["NBS Economic Census (2018/2023)", "NBS National Accounts", "ESRI SNA"],
        "evidence_ids": ["ev_catl_longi"],
    }


def build_c10_alpha_returns() -> dict[str, Any]:
    r_cash = _read_csv(D13 / "电池光伏公司现金流.csv")
    r_wage = _read_csv(D13 / "工资相对水平.csv")

    np_w = [r for r in r_wage if r["城镇单位"] == "非私营" and "合" not in r["行业"]]
    np_w_sorted = sorted(np_w, key=lambda r: _num(r["相对同类单位全国均值"]) or 0, reverse=True)
    top_bot = np_w_sorted[:6] + np_w_sorted[-4:]

    wage_en = {
        "信息传输、软件和信息技术服务业": "IT & Software",
        "金融业": "Finance",
        "科学研究和技术服务业": "Scientific R&D",
        "电力、热力、燃气及水生产和供应业": "Utilities",
        "卫生和社会工作": "Healthcare & Social",
        "采矿业": "Mining",
        "制造业": "Manufacturing",
        "房地产业": "Real Estate",
        "建筑业": "Construction",
        "农、林、牧、渔业": "Agriculture",
        "居民服务、修理和其他服务业": "Household Services",
        "住宿和餐饮业": "Hotels & Catering",
        "水利、环境和公共设施管理业": "Water & Env Mgmt",
    }

    return {
        "id": "c10-alpha-returns",
        "group": 10,
        "code": "C10",
        "anchor": "chart-c10-alpha",
        "title": _bi("价值捕获实证：能源链现金流分化与行业薪酬", "Value Capture: Cash Flows & Industry Pay"),
        "question": _bi("低增长时代，新增产出的价值最终被股东、消费者还是哪些行业捕获？", "In low growth, who captures value—shareholders, consumers, or specific sectors?"),
        "takeaway": _bi(
            "中国占据全球 70–80% 电池与光伏产能，但 2025 年宁德时代简化自由现金流为 +908.8 亿元，隆基为 −15.4 亿元。",
            "Despite China's 70–80% global battery and solar capacity share, the 2025 free cash flow proxies diverged (CATL +RMB 90.9B vs. LONGi −RMB 1.5B)."
        ),
        "default_view": "cashflow_exp",
        "views": [
            {
                "id": "cashflow_exp",
                "label": _bi("能源链现金流对照（宁德 vs 隆基）", "Cash-Flow Split (CATL vs LONGi)"),
                "chart_type": "grouped_bar",
                "x_mode": "category",
                "x_label": _bi("公司与年份（亿元人民币）", "Company & Year (RMB 100M)"),
                "y_unit": _bi("亿元", "RMB 100M"),
                "ref_lines": [{"y": 0, "label": "0"}],
                "series": [
                    {"id": "ocf", "country": "CN", "style": "cn-primary", "name": _bi("经营活动现金流", "Operating Cash Flow"), "points": [{"x": f"{r['公司']} {r['年']}", "x_en": f"{'CATL' if '宁德' in r['公司'] else 'LONGi'} {r['年']}", "y": _num(r["经营现金流亿元"], 1)} for r in r_cash]},
                    {"id": "fcf", "country": "CN", "style": "accent-warn", "name": _bi("简化自由现金流 (OCF − Capex)", "FCF Proxy (OCF − Capex)"), "points": [{"x": f"{r['公司']} {r['年']}", "x_en": f"{'CATL' if '宁德' in r['公司'] else 'LONGi'} {r['年']}", "y": _num(r["经营现金流减购建亿元"], 1)} for r in r_cash]},
                ],
            },
            {
                "id": "career_wages",
                "label": _bi("中国 2025 行业薪资相对均值", "China 2025 Relative Industry Pay"),
                "chart_type": "hbar",
                "x_mode": "category",
                "x_label": _bi("非私营平均年薪 / 全国均值（1.0x = 12.94 万元）", "Ratio to National Mean (1.0x = RMB 129.4k)"),
                "y_unit": "x",
                "ref_lines": [{"y": 1.0, "label": "1.0x"}],
                "series": [
                    {
                        "id": "w_rel",
                        "country": "CN",
                        "style": "cn-primary",
                        "name": _bi("行业相对工资倍数 (2025)", "Relative Wage Multiple (2025)"),
                        "points": [{"x": r["行业"], "y": _num(r["相对同类单位全国均值"], 2)} for r in top_bot],
                        "points_en": [{"x": wage_en.get(r["行业"], r["行业"]), "y": _num(r["相对同类单位全国均值"], 2)} for r in top_bot],
                    }
                ],
            },
        ],
        "commentary": {
            "observation": _bi("信息软件与金融非私营年薪达全国均值 1.92 倍与 1.63 倍，但 38 城招聘均值（10,058 元）显著高于典型中位报价（8,000 元）。", "IT and finance pay 1.92x and 1.63x the urban mean, while 38-city recruiting averages (RMB 10,058) exceed the median (RMB 8,000)."),
            "mechanism": _bi("低增长时代能够持续产生自由现金流的资产，具备三类收款权之一：客户高验证切换成本、海外本地化续费或软件边际低成本复用。", "Durable FCF franchises share one of three moats: high buyer validation costs, localized overseas recurring demand, or low-marginal-cost software leverage."),
        },
        "sources": ["CATL & LONGi Filings", "NBS 2025 Wage Survey"],
        "evidence_ids": ["ev_catl_longi"],
    }


# ---------------------------------------------------------------------------
# MACRO-FIRST MONITOR + JAPAN ANATOMY + CN-JP STAGE SCORECARD + THEMATIC LIBRARY
# ---------------------------------------------------------------------------

def calendar_view(view_id, label, x_label, unit, series):
    return {
        "id": view_id, "label": label, "chart_type": "line", "x_mode": "category",
        "x_label": x_label, "y_unit": unit, "series": series,
    }


def country_series(series_id, country, label, points):
    return {
        "id": series_id, "country": country, "style": f"{country.lower()}-primary",
        "name": label, "points": points,
    }


def build_c11_rates_dsr(gdp):
    cn = _read_csv(D08 / "fig07a_cn_nominal_growth_rates_dsr.csv")
    jp = _read_csv(D08 / "fig07b_jp_deflator_and_dsr.csv")
    dsr = _read_csv(SOURCES / "bis-private-dsr.csv")
    yields = _read_csv(SOURCES / "sovereign-10y.csv")
    checkpoints = {("JP", row["year"] + "Q4"): float(row["jp_bis_private_dsr_checkpoint_pct"])
                   for row in jp if row["jp_bis_private_dsr_checkpoint_pct"]}
    checkpoints.update({("CN", {"2025": "2025Q4", "2026_Q1_Q3": "2026Q1"}[row["period"]]):
                        float(row["cn_bis_private_dsr_pct"]) for row in cn if row["cn_bis_private_dsr_pct"]})
    observed = {(row["country"], row["period"]): float(row["value"]) for row in dsr}
    check(all(observed[key] == value for key, value in checkpoints.items()), "C11: inconsistent BIS DSR checkpoints")
    growth_points = [p.copy() for p in series_points(gdp, "cn_calendar", "cn_nom") if int(p["x"][:4]) >= 2015]
    loan_rates = _read_csv(SOURCES / "pboc-loan-rates-2019-2021.csv") + cn
    loans = {**country_series("cn_mortgage_rate", "CN", _bi("新发房贷利率", "New mortgage rate"),
                              _pts(loan_rates, "period", "cn_new_mortgage_rate_pct")), "style": "accent-warn"}
    corp = {**country_series("cn_corp_rate", "CN", _bi("新发企业贷款利率", "New corporate loan rate"),
                             _pts(loan_rates, "period", "cn_new_corp_loan_rate_pct")), "style": "cn-secondary"}
    for series in (loans, corp):
        for point in series["points"]:
            year = point["x"][:4]
            point["cal"] = year + ("-09" if year == "2026" else "-12")
            if year == "2026":
                point["x"] = "2026Q1-Q3"
    return {
        "id": "c11-rates-dsr", "group": 11, "code": "C11", "anchor": "chart-c11-rates-dsr",
        "title": _bi("利率、名义增长与私人债务偿付压力", "Rates, Nominal Growth & Private Debt Service"),
        "question": _bi("国债收益率下降后，私人部门偿债压力是否同步缓解？", "Does debt service ease when sovereign yields decline?"),
        "takeaway": _bi("BIS 估算 2026Q2 中国私人非金融部门偿债率为 19.0%，日本为 15.6%。债务存量、存量贷款利率和部门收入都会影响偿债率。",
                         "BIS estimated Q2 2026 private nonfinancial debt service at 19.0% of income in China and 15.6% in Japan. Debt stocks, rates on existing debt and sector income all matter."),
        "default_view": "private_dsr",
        "views": [
            calendar_view("private_dsr", _bi("BIS 私人非金融部门偿债率", "BIS Private Nonfinancial Debt Service"),
                          _bi("自然季度", "Calendar quarter"), "%",
                          [country_series(f"{country.lower()}_dsr", country, label,
                                          _pts([r for r in dsr if r["country"] == country], "period", "value"))
                           for country, label in (("CN", _bi("中国", "China")), ("JP", _bi("日本", "Japan")))]),
            calendar_view("sovereign_10y", _bi("中日 10 年期国债收益率", "China and Japan 10-Year Sovereign Yields"),
                          _bi("年末水平，2026 为 9 月末；日期表示期末", "Year-end levels, September-end for 2026; dates denote period-end"), "%",
                          [country_series(f"{country.lower()}_10y", country, label,
                                          _pts(yields, "period", f"{country.lower()}_yield",
                                               cal_key=f"{country.lower()}_date", digits=3))
                           for country, label in (("CN", _bi("中国（央行市场报告）", "China (PBOC market reports)")),
                                                  ("JP", _bi("日本（财务省）", "Japan (Ministry of Finance)")))]),
            calendar_view("cn_growth_and_loan_rates", _bi("中国名义 GDP 增速与新发贷款利率", "China Nominal GDP Growth and New Lending Rates"),
                          _bi("GDP 为年度或前三季度同比；新发贷款利率自 2019 年起，取对应期末月份", "Full-year or Q1–Q3 GDP growth; new lending rates begin in 2019 and refer to the final month of each period"), "%",
                          [country_series("cn_nominal_growth", "CN", _bi("名义 GDP 同比", "Nominal GDP growth"), growth_points),
                           corp, loans]),
        ],
        "commentary": {
            "observation": _bi("BIS 偿债率估计利息和本金偿付占收入的比例。跨国水平受期限假设影响，各国自身时间变化更可比。",
                               "BIS estimates interest plus principal repayments as a share of income. Maturity assumptions limit comparisons of levels across countries. Within-country changes are more comparable."),
            "mechanism": _bi("国债曲线反映市场定价，新发贷款报价只覆盖新增借款。实际偿债压力还取决于存量债务的利率重定价与收入变化。",
                             "Sovereign curves reflect market pricing and new lending rates apply to new borrowing. Debt service also depends on when existing debt reprices and how incomes change."),
        },
        "sources": ["BIS WS_DSR (2026-12-07)", "PBOC financial market reports", "Japan Ministry of Finance", "NBS"],
        "evidence_ids": ["ev_rates_dsr"],
    }


def build_c12_demographics():
    rows = _read_csv(SOURCES / "population-wdi.csv")
    specs = (
        ("working_share", _bi("15–64 岁人口占比", "Ages 15–64 as a Share of Population"), "%"),
        ("older_share", _bi("65 岁及以上人口占比", "Ages 65+ as a Share of Population"), "%"),
        ("working_population", _bi("15–64 岁人口规模", "Population Aged 15–64"), _bi("百万人", "Millions")),
    )
    chart_views = []
    for metric, label, unit in specs:
        series = []
        for country, iso, name in (("CN", "CHN", _bi("中国", "China")), ("JP", "JPN", _bi("日本", "Japan"))):
            points = [{"x": row["year"], "y": round(float(row[metric]) / (1e6 if metric == "working_population" else 1), 2)}
                      for row in rows if row["country"] == iso]
            series.append(country_series(f"{country.lower()}_{metric}", country, name, points))
        chart_views.append(calendar_view(metric, label, _bi("自然年", "Calendar year"), unit, series))
    return {
        "id": "c12-demographics", "group": 12, "code": "C12", "anchor": "chart-c12-demographics",
        "title": _bi("劳动年龄人口与老龄化", "Working-Age Population & Aging"),
        "question": _bi("当前中国的人口结构相对于泡沫后日本处于什么位置？", "How does China’s age structure compare with Japan’s after its bubble?"),
        "takeaway": _bi("2024 年中日 65 岁及以上人口占比分别为 14.67% 和 29.78%。两国的 15–64 岁人口占比均已低于各自历史高点。",
                         "In 2024, people aged 65+ accounted for 14.67% of China’s population and 29.78% of Japan’s. Both countries’ working-age shares were below their historical peaks."),
        "default_view": "working_share",
        "views": chart_views,
        "commentary": {
            "observation": _bi("图中采用世界银行基于联合国 WPP 的同口径年中人口估计。中国国家统计局 2025 年末 65+ 占 15.9%，日本 2025 年 10 月普查为 29.4%。",
                               "The curves use World Bank midyear estimates based on UN WPP. Separately, China’s official year-end 2025 share aged 65+ was 15.9%, and Japan’s October 2025 census share was 29.4%."),
            "mechanism": _bi("中国公报的劳动年龄人口为 16–59 岁。跨国图统一用 15–64 岁。人口年龄结构通过劳动力参与率、生产率和公共支出影响增长。",
                             "China’s national bulletin uses ages 16–59. The cross-country chart uses ages 15–64 throughout. Age structure affects growth through participation, productivity and public spending."),
        },
        "sources": ["UN WPP / World Bank WDI", "NBS 2025 Statistical Communiqué", "Statistics Bureau of Japan 2025 Population Census"],
        "evidence_ids": ["ev_demographics"],
    }


def build_monitor_payload(households) -> dict[str, Any]:
    apc = {p["x"]: p["y"] for p in series_points(households, "cn_apc_q3", "cn_apc")}
    apc_period = max(apc)
    return {
        "as_of": BASELINE_DATE,
        "scenario_window": "2027–2029",
        "headline": _bi(
            "中国日本化观察：日本冰河期解剖与中日宏观对照",
            "China Japanification Monitor: Macro Cycle & Structural Alpha"
        ),
        "verdict": _bi(
            "中国未发生 1998–2005 日本式全域企业缩表与银行业系统性崩溃，但已进入“部门结构性资产负债表再平衡”：房价跌速深于日本同期、住户端率先净缩表，而国有大行、高端制造与中央财政托住了总量底盘。",
            "China has avoided a 1998–2005 Japan-style corporate deleveraging spiral and banking collapse, but has entered sectoral balance-sheet rebalancing: housing fell faster than post-1991 Japan and households shifted to net debt paydown, while state banks, advanced manufacturing, and sovereign debt hold the aggregate floor."
        ),
        "kpis": [
            {"id": "kpi-hp", "label": _bi("实际房价（峰后 19 季）", "Real Housing (T+19Q)"), "value": _bi("−25.3%", "−25.3%"), "delta": _bi("日本 1991 同期：−16.4%", "Japan post-1991: −16.4%"), "trend": "down", "drawer_id": "ev_housing_event"},
            {"id": "kpi-nfc", "label": _bi("企业名义信用（峰后 18 季）", "Nominal NFC Credit (T+18Q)"), "value": _bi("+45.0%", "+45.0%"), "delta": _bi("日本 1991 同期：+13.2%", "Japan post-1991: +13.2%"), "trend": "up", "drawer_id": "ev_tsf_structure"},
            {"id": "kpi-hhloan", "label": _bi("住户贷款增量（2026 1–10M）", "HH RMB Loans (1–10M 2026)"), "value": _bi("−1.46万亿", "−RMB 1.46T"), "delta": _bi("住户杠杆 61.4% → 56.4%", "HH leverage 61.4% → 56.4%"), "trend": "down", "drawer_id": "ev_tsf_structure"},
            {"id": "kpi-gdp", "label": _bi("GDP 平减指数（2026Q1–Q3）", "GDP Deflator (Q1–Q3 2026)"), "value": _bi("+0.88%", "+0.88%"), "delta": _bi("连负三年后回正 · CPI +0.9%", "Positive after 3 neg yrs"), "trend": "up", "drawer_id": "ev_gdp_deflator"},
            {"id": "kpi-apc", "label": _bi(f"居民 APC（{apc_period[:4]} 年前三季度）", f"Household APC (Q1–Q3 {apc_period[:4]})"), "value": _bi(f"{apc[apc_period]:.2f}%", f"{apc[apc_period]:.2f}%"), "delta": _bi(f"2019 年同期 {apc['2019Q3']:.2f}%", f"Q1–Q3 2019: {apc['2019Q3']:.2f}%"), "trend": "down", "drawer_id": "ev_hh_apc_2026"},
            {"id": "kpi-jp-npl", "label": _bi("日本大行不良贷款率", "Japan Major-Bank NPL Ratio"), "value": _bi("8.4% → 2.9%", "8.4% → 2.9%"), "delta": _bi(*NPL_TIMELINE), "trend": "down", "drawer_id": "ev_jp_npl"},
            {"id": "kpi-youth", "label": _bi("16–24 岁非在校失业率", "Youth Rate 16–24 (New)"), "value": _bi("17.2%", "17.2%"), "delta": _bi("2022-04 断点 · 30–59岁 3.9%", "2022-04 break · 30–59: 3.9%"), "trend": "down", "drawer_id": "ev_youth_break_2022"},
        ],
        # NEW: Japan Ice Age Macro Anatomy (5 visual historical phases)
        "japan_phases": [
            {"period": "1985–1990", "stage": _bi("泡沫锻造", "Bubble Forge"), "metric": _bi("商业地价 5 年 4 倍", "Land 4x in 5Y"), "why": _bi("广场协议后 2.5% 低息维持 27 个月，大企业脱媒，银行资金涌入地产。", "27 months of 2.5% rates post-Plaza; bank lending flooded property."), "tone": "warn"},
            {"period": "1991–1996", "stage": _bi("估值回落与拖延", "Forbearance"), "metric": _bi("峰后 19 季房价 −16.4%", "Housing −16.4%"), "why": _bi("地价见顶但监管宽容掩盖坏账，企业信用仍增 +13%，平减指数迟至 1995 转负。", "Regulators tolerated forbearance; credit kept rising and deflator stayed positive until 1995."), "tone": "warn"},
            {"period": "1997–2005", "stage": _bi("危机与主动缩表", "Crisis & Deleveraging"), "metric": _bi(*NPL_TIMELINE), "why": _bi("消费税上调+银行破产触发同业冻结；企业净借贷连续 8 年为负，青年冰河期定型。", "1997 bank failures froze credit; firms paid down debt for 8 years, locking in the employment ice age."), "tone": "stress"},
            {"period": "2008–2012", "stage": _bi("技术失位与通缩固化", "Deflation Lock-In"), "metric": _bi("平减连负 · 名义<实际 1.1pp", "Persistent Deflation"), "why": _bi("错失移动互联网与芯片水平分工，制造就业减 368 万，企业转向海外 FDI 扩表。", "Missed digital/semicon shifts; manufacturing shed 3.68M jobs as firms expanded abroad."), "tone": "stress"},
            {"period": "2013–2026", "stage": _bi("出海与治理重估", "FDI & Rerating"), "metric": _bi("初次所得 +41 万亿 · 春斗 >5%", "Primary Inc +41T JPY"), "why": _bi("海外净收益与十年公司治理改革推动日股创 35 年新高，缺工倒逼名义工资重启。", "Overseas income and governance reform drove equity highs; labor shortages restarted wage inflation."), "tone": "good"},
        ],
        # NEW: Where China Stands vs Japan (Visual Comparative Scorecard)
        "cn_vs_jp_scorecard": [
            {"dim": _bi("房价调整斜率", "Housing Decline"), "cn": _bi("峰后 19 季 −25.3%（已快于日本）", "T+19Q −25.3% (faster than JP)"), "jp": _bi("1991 峰后 19 季 −16.4%", "Post-1991 T+19Q −16.4%"), "verdict": _bi("更陡峭", "Steeper"), "tone": "stress"},
            {"dim": _bi("住户部门杠杆", "Household Leverage"), "cn": _bi("2026 贷款 −1.46 万亿，率先缩表", "−1.46T loans in 2026; paying down"), "jp": _bi("泡沫杠杆主在企业，住户缓冲厚", "Bubble debt was corporate-heavy"), "verdict": _bi("已现缩表", "Deleveraging"), "tone": "stress"},
            {"dim": _bi("银行体系与企业信用", "Banks & Corp Credit"), "cn": _bi("国有大行护城河，企业信用 +45%", "State-bank floor; NFC credit +45%"), "jp": _bi("1997 大行连环破产，企业信用 −21%", "1997 bank runs; NFC credit −21%"), "verdict": _bi("显著更稳", "Much Stronger"), "tone": "good"},
            {"dim": _bi("价格与通缩周期", "Price / Deflator"), "cn": _bi("2023–25 连负，2026Q1–Q3 回正 +0.88%", "Neg 2023–25; +0.88% Q1–Q3 2026"), "jp": _bi("1990 年代末至 2010 年代初多次通缩", "Repeated deflation from the late 1990s into the early 2010s"), "verdict": _bi("拉锯拐点", "Inflection"), "tone": "warn"},
            {"dim": _bi("科技与产业站位", "Technology and Industry"), "cn": _bi("2025 年占全球机器人安装量约 59%", "About 59% of global robot installations in 2025"), "jp": _bi("2025 年制造业机器人密度每万人 452 台", "452 operating robots per 10,000 manufacturing workers in 2025"), "verdict": _bi("安装规模与密度各有优势", "Installation scale and density diverge"), "tone": "good"},
            {"dim": _bi("人口与老龄化", "Demographics"), "cn": _bi("未富先老（65+ 占 15.9%，人均 1.3 万$）", "Aging before rich (15.9% 65+)"), "jp": _bi("1990 先富后老（65+ 占 12%，人均 2.7 万$）", "Rich before aging (12% 65+ in 1990)"), "verdict": _bi("约束更紧", "Tighter Constraint"), "tone": "stress"},
        ],
        # Compact visual 5-step causal flow data (rendered as connected SVG/visual pipeline, NOT 5 paragraphs!)
        "transmission_chain": [
            {"id": "L1", "title": _bi("资产与土地", "Property & Land"), "metric": "−25.3%", "sub": _bi("实际房价 · 土地 −25.8%", "Real HP · Land −25.8%"), "tone": "stress", "href": "#monitor-explorer", "drawer_id": "ev_housing_event"},
            {"id": "L2", "title": _bi("部门资产负债表", "Balance Sheets"), "metric": "−1.46T", "sub": _bi("住户贷款 · 政府债 40.2%", "HH Loans · Gov 40.2%"), "tone": "warn", "href": "japanification-research.html#chart-c03-credit", "drawer_id": "ev_tsf_structure"},
            {"id": "L3", "title": _bi("名义增长与盈利", "Nominal & Margins"), "metric": "+0.88%", "sub": _bi("平减回正 · 利润率 5.69%", "Deflator · Margin 5.69%"), "tone": "warn", "href": "japanification-research.html#chart-c01-gdp", "drawer_id": "ev_cn_profit_margin"},
            {"id": "L4", "title": _bi("青年就业入口", "Youth Entry"), "metric": "17.2%", "sub": _bi("16–24岁 · 2022-04 断点", "16–24 Rate · 2022-04"), "tone": "stress", "href": "japanification-research.html#chart-05-employment", "drawer_id": "ev_youth_break_2022"},
            {"id": "L5", "title": _bi("消费与产业 Alpha", "Demand & Alpha"), "metric": f"{apc[apc_period]:.1f}%", "sub": _bi("居民 APC · 现金流分化", "HH APC · FCF Split"), "tone": "good", "href": "japanification-alpha.html", "drawer_id": "ev_catl_longi"},
        ],
        "sector_balance_sheet": [
            {"sector": _bi("住户部门", "Households"), "cn_stock": "56.4% GDP (2026Q3)", "cn_flow": _bi("贷款 −1.46 万亿 · 按揭余额连降四年", "Loans −1.46T · Mortgages down 4th yr"), "jp_ref": _bi("1997–2005 净贷出收窄，2025 储蓄率 −0.8%", "1997–2005 surplus narrowed; 2025 −0.8%"), "diagnosis": _bi("主动净缩表", "Active Deleveraging"), "tone": "stress"},
            {"sector": _bi("房地产开发企业", "Property Developers"), "cn_stock": _bi("到位资金 20.1→6.2 万亿", "Funding 20.1T→6.2T"), "cn_flow": _bi("开发投资 −21.6% · 国内贷款 −33.4%", "Dev inv −21.6% · Loans −33.4%"), "jp_ref": _bi("1991–2002 商业地产与住专出清", "1991–2002 commercial & jusen clearing"), "diagnosis": _bi("强制出清", "Forced Clearing"), "tone": "stress"},
            {"sector": _bi("非地产民营企业", "Private Firms"), "cn_stock": _bi("工业利润率 5.69%", "Industrial margin 5.69%"), "cn_flow": _bi("民间投资 −11.4% (2026 1–10M)", "Private FAI −11.4% (1–10M 2026)"), "jp_ref": _bi("1998–2005 企业净偿债", "1998–2005 net debt paydown"), "diagnosis": _bi("毛利挤压偏慎", "Margin Caution"), "tone": "warn"},
            {"sector": _bi("国企与先进制造", "SOEs & Hi-Tech Mfg"), "cn_stock": _bi("国企资产负债率 65.6%", "SOE debt/asset 65.6%"), "cn_flow": _bi("企业债 +3.10 万亿 · 高技术利润 +52%", "Corp bonds +3.10T · Hi-tech +52%"), "jp_ref": _bi("2011 后跨国日企海外 FDI 扩表", "Post-2011 outward FDI expansion"), "diagnosis": _bi("逆周期扩表", "Counter-Cyclical"), "tone": "good"},
            {"sector": _bi("广义政府", "General Government"), "cn_stock": "73.0% GDP (+12.1 pp)", "cn_flow": _bi("占社融 40.2% · 财政存款 +3.03 万亿", "40.2% of TSF · Deposits +3.03T"), "jp_ref": _bi("1998–2005 财政赤字 −4% 至 −10.5% GDP", "1998–2005 deficits −4% to −10.5%"), "diagnosis": _bi("防风险强·穿透弱", "Strong Backstop"), "tone": "warn"},
            {"sector": _bi("外部部门 (BoP)", "External / BoP"), "cn_stock": _bi("经常账户顺差 4.18% GDP", "CA surplus 4.18% GDP"), "cn_flow": _bi("货物 +8,764亿$ · 初次收入 −602亿$", "Goods +$876B · Primary −$60B"), "jp_ref": _bi("2025 初次所得顺差 +41.1 万亿日元", "2025 primary income +41.1T JPY"), "diagnosis": _bi("商品顺差主导", "Goods Surplus"), "tone": "good"},
        ],
        # Compact 3x3 Scenario Matrix (Rows=3 scenarios, Cols=Trigger / Key Thresholds / Implications)
        "scenarios": [
            {
                "id": "sc-a",
                "code": _bi("情景 A · 正循环破局", "Scenario A · Reflation"),
                "trigger": _bi("财政转向“投资于人”（期房兜底+社保扩容）叠加反内卷改善毛利", "Fiscal pivot to households & presale clearing + margin recovery"),
                "watch": _bi("核心城市二手房价企稳 · APC > 68% · 核心 CPI > 1.5%", "Core housing stabilizes · APC > 68% · Core CPI > 1.5%"),
                "implication": _bi("权益估值与盈利双击：消费质价比龙头、现代服务业全面修复", "Broad equity rerating across value consumer & modern services"),
                "tone": "good",
                "is_base": False,
            },
            {
                "id": "sc-c",
                "code": _bi("情景 C · 双轨分化（当前基准）", "Scenario C · Two-Track (Base)"),
                "trigger": _bi("金融稳定+制造/AI 出海领先，但内需修复偏慢、国内价格竞争延续", "Financial stability + global tech/mfg lead vs. sluggish domestic demand"),
                "watch": _bi("高技术利润与出口高增，但 APC 徘徊 65%、住户信用偏弱", "Strong hi-tech profits & exports alongside ~65% APC & weak HH loans"),
                "implication": _bi("结构性 Alpha 主战场：验证壁垒硬科技 + 本地化出海 + 高现金流红利", "Structural Alpha: verified-moat tech, localized global leaders & FCF yield"),
                "tone": "warn",
                "is_base": True,
            },
            {
                "id": "sc-b",
                "code": _bi("情景 B · 低均衡拖延", "Scenario B · Low Equilibrium"),
                "trigger": _bi("土地财政下滑外溢至区域行与健康民企，低通胀预期固化", "Land-fiscal drag spills into regional banks & private credit; deflation sticks"),
                "watch": _bi("平减重回负值 · 区域行不良抬升 · 25–29 岁失业差继续走阔", "Deflator negative again · Regional NPLs rise · 25–29 gap widens"),
                "implication": _bi("极致防御：长久期利率债与垄断高自由现金流红利，规避重资产", "Defensive tilt: long sovereigns & monopoly FCF dividends; avoid heavy capex"),
                "tone": "stress",
                "is_base": False,
            },
        ],
    }


def build_alpha_module() -> dict[str, Any]:
    """Hard-data only Structural Alpha (monitoring checklists moved to local backlog)."""
    return {
        "headline": _bi("参考日本看中国：低增长时代的结构性产业与投资机会", "Structural Alpha: Lessons from Japan for China's Industry & Capital"),
        "core_question": _bi(
            "2018–2023 中国制造业实际产出增 +27.5% 而法人就业仅 +0.1%；日本 1994–2019 实际增 +38% 而就业降 −26%。核心问题只有一个：新增产出经过价格竞争与再投资后，有多少能留给股东？",
            "China manufacturing real VA rose +27.5% (2018–2023) with +0.1% corporate jobs; Japan rose +38% (1994–2019) while losing 26% of jobs. The only question that matters: how much output converts into durable shareholder cash flow?"
        ),
        "three_alphas": [
            {"tag": _bi("收款权壁垒", "Pricing Moat"), "metric": "51.9% OPM", "title": _bi("高验证切换成本（基恩士 / 上游材料）", "Validation Switching Costs (Keyence / Materials)"), "text": _bi("日本电子终端与面板陷入价格战亏损，但掌握工艺认证与停线痛点的上游设备/材料维持高毛利。", "While Japanese panels and DRAM bled cash, certified upstream materials and direct-sales automation kept 50%+ margins.")},
            {"tag": _bi("现金流纪律", "FCF Discipline"), "metric": "+908.8亿 vs −15.4亿", "title": _bi("产能份额 ≠ 自由现金流（宁德 vs 隆基）", "Volume Share ≠ Free Cash Flow (CATL vs LONGi)"), "text": _bi("同样占全球 70–80% 产能份额，2025 年电池龙头自由现金流近千亿而光伏龙头仍为负值。", "Both sit inside China's 70–80% global energy share, yet 2025 FCF diverged by over RMB 92B.")},
            {"tag": _bi("长期复利", "Long-Run Alpha"), "metric": "18.6% OPM", "title": _bi("估值起点 + 治理重估 + 本地化出海", "Entry Valuation + Governance + Localized Global"), "text": _bi("迅销国际优衣库利润率升至 18.6%，同期日本国内实际服装消费下降 42%。", "Fast Retailing lifted international Uniqlo's operating margin to 18.6% amid a 42% decline in real domestic apparel spending.")},
        ],
        "jp_case_pairs": [
            {"winner": _bi("优衣库、宜得利", "Uniqlo & Nitori"), "loser": _bi("传统百货、大冢家具", "Dept Stores"), "anchor": "OPM 14.2% → 18.6%", "mech": _bi("少 SKU 集中采购 + SPA 供应链，逆日本服装实际消费 −42.3% 实现全球扩利。", "Focused SKU + SPA supply chain drove global margin expansion despite −42.3% domestic apparel decline.")},
            {"winner": _bi("基恩士、发那科", "Keyence & Fanuc"), "loser": _bi("标准硬件集成商", "Standard Hardware"), "anchor": "FY25 OPM 51.9%", "mech": _bi("直销切入客户停线痛点，把客户生产率红利留在供应商账上。", "Direct engineering sales captured customer productivity gains as 51.9% operating margins.")},
            {"winner": _bi("村田、信越、东京电子", "Murata, Shin-Etsu, TEL"), "loser": _bi("夏普、尔必达", "Sharp & Elpida"), "anchor": _bi("夏普 FY13 亏 5,453 亿¥", "Sharp FY13 −545B JPY"), "mech": _bi("工艺认证与耗材复购壁垒完胜重资产面板与存储价格战。", "Process certification and consumables beat capital-heavy panel and DRAM price wars.")},
            {"winner": _bi("丰田、小松、龟甲万", "Toyota, Komatsu, Kikkoman"), "loser": _bi("八佰伴", "Yaohan"), "anchor": _bi("初次所得 +41.1 万亿¥", "Primary Inc +41.1T JPY"), "mech": _bi("先建渠道与售后现金循环再本地投产，而非借债烧钱铺店。", "Localized aftermarket cash cycles outperformed leveraged store expansion.")},
            {"winner": _bi("MUFG 与重组大行", "MUFG & Megabanks"), "loser": _bi("拓殖、长银、区域行", "Takushoku & Regionals"), "anchor": _bi(*NPL_TIMELINE), "mech": _bi("2002 铁腕出清后大行凭海外贷款重配资本，区域行受制人口萎缩。", "Post-2002 cleanup let megabanks expand globally while regional banks faced local demographic drag.")},
            {"winner": _bi("五大综合商社", "Five Trading Houses"), "loser": _bi("纯佣金贸易商", "Commission Traders"), "anchor": "$13.8B → $23.5B", "mech": _bi("伯克希尔以低息日元债配全球产业股权，2025 预期股息 8.12 亿美元。", "Berkshire paired low-cost JPY debt with global industrial equities generating $812M dividends.")},
        ],
        "red_flags": [
            {"id": "rf1", "title": _bi("无供应链降本的“伪质价比”", "Discounting Without Cost Moat"), "detail": _bi("单纯补贴打折只会摧毁毛利，并非优衣库/宜得利模式。", "Subsidized price cuts destroy margins rather than replicating SPA retail.")},
            {"id": "rf2", "title": _bi("无支付方的“伪银发经济”", "Unfunded Silver Narratives"), "detail": _bi("日本介护依托法定长护险，老人数量不自动等于可收费订单。", "Demographics do not convert to revenue without clear institutional payers.")},
            {"id": "rf3", "title": _bi("重资本扩产的“高产量陷阱”", "High-Volume, Negative-FCF Trap"), "detail": _bi("2025 光伏产业链证明：80% 全球份额下缺定价权仍是现金净流出。", "80% global market share without pricing power still burns cash.")},
            {"id": "rf4", "title": _bi("只看建厂不看动销的“伪出海”", "Leveraged 'Yaohan' Expansion"), "detail": _bi("忽略关税原产地与终端动销回流的出海扩张易重演八佰伴危机。", "Factory capex without local sell-through and cash repatriation creates balance-sheet risk.")},
            {"id": "rf5", "title": _bi("靠举债分红的“静态高股息陷阱”", "Static Yield Value Trap"), "detail": _bi("盈利中枢下移或自由现金流无法覆盖分红的标的持续侵蚀本金。", "Trailing yields unfunded by free cash flow erode capital over time.")},
            {"id": "rf6", "title": _bi("低利率环境的险企利差损", "Insurer Negative Spread"), "detail": _bi("日本 1990 年代末多家寿险因高预定利率保单叠加利率骤降破产。", "Guaranteed high policy rates amid falling bond yields broke 1990s Japanese insurers.")},
        ],
    }


def evidence(title, period, value, definition, sources):
    return {"title": title, "period": period, "value": value, "definition": definition,
            "sources": [{"name": name, "url": url} for name, url in sources]}


def build_library_thematic(households, employment) -> dict[str, Any]:
    youth_notes = employment["commentary"]
    """Unnumbered thematic research map (no 01–13 file IDs, no file counts)."""
    pillars = [
        {
            "id": "pillar-jp-macro",
            "group": "macro",
            "kicker": _bi("研究维度 · 日本历史解剖", "Pillar · Japan Macro Anatomy"),
            "title": _bi("日本冰河时期是怎么形成的？", "How Japan's Ice Age Formed"),
            "summary": _bi("贯通日本战后增长换挡、1980 年代末泡沫锻造、1997 年系统性金融危机与 1998–2005 主动缩表，还原“无恶意的自保”如何将短期坏账拖延为十五年通缩均衡，以及 2011 年后企业如何靠海外 FDI 与治理改革重塑回报。", "Traces Japan's postwar growth step-down, late-1980s bubble, 1997 systemic crisis, and 1998–2005 deleveraging—explaining how regulatory forbearance entrenched deflation and how post-2011 outward FDI and governance reforms drove recovery."),
            "anchors": [_bi("1955–73 实增 9.22% → 1973–80 3.38%", "Real GDP 9.22% → 3.38%"), _bi(*NPL_TIMELINE), _bi("2025 初次所得顺差 41.1 万亿¥", "Primary Inc +41.1T JPY")],
            "links": [
                {"label": _bi("C04 · 日本 10 阶段资金循环", "C04 · Japan Flow of Funds"), "href": "japanification-research.html#chart-c04-fof"},
                {"label": _bi("C05 · 日本制造业量价背离", "C05 · Japan Mfg Paradox"), "href": "japanification-research.html#chart-c05-profit"},
            ],
        },
        {
            "id": "pillar-cn-jp-compare",
            "group": "macro",
            "kicker": _bi("研究维度 · 中日宏观对照", "Pillar · CN–JP Macro Comparison"),
            "title": _bi("比照日本，中国当前处于哪一步？", "Where China Stands vs. Historical Japan"),
            "summary": _bi("拒绝机械年份映射，通过 Event Time 同图比较房价、部门信用、资金流量与平减指数。核心结论：中国房价跌速更陡且住户率先缩表，但国有大行防线、全球科技站位与政策空间使中国并未走向 1997 式金融崩溃，而是进入部门再平衡与名义体感偏冷的拉锯期。", "Rejects simplistic calendar analogies in favor of Event Time comparisons across housing, credit, flow of funds, and deflators: China's property drop and household paydown are steeper, yet state banks and tech leadership prevent a 1997-style banking collapse."),
            "anchors": [_bi("峰后 19 季房价 −25.3% vs 日 −16.4%", "Housing −25.3% vs JP −16.4%"), _bi("住户贷款 −1.46 万亿 · 政府债 40.2%", "HH −1.46T · Gov 40.2% TSF"), _bi("2026Q1–Q3 平减回正 +0.88% · APC 65.3%", "Deflator +0.88% · APC 65.3%")],
            "links": [
                {"label": _bi("C01 · 中日平减指数 Event Time", "C01 · Deflator Event Time"), "href": "japanification.html#chart-c01-gdp"},
                {"label": _bi("C02 · 中日房价周期同图", "C02 · Housing Event Time"), "href": "japanification-research.html#chart-c02-housing"},
                {"label": _bi("C03 · 部门信用与三元分化", "C03 · Sectoral Credit"), "href": "japanification-research.html#chart-c03-credit"},
                {"label": _bi("C06 · 居民消费倾向对照", "C06 · Household APC"), "href": "japanification-research.html#chart-c06-households"},
                {"label": _bi("利率与偿债率", "Rates and Debt Service"), "href": "japanification-research.html#chart-c11-rates-dsr"},
            ],
        },
        {
            "id": "pillar-generation",
            "group": "secondary",
            "kicker": _bi("研究维度 · 代际与技术变量", "Pillar · Youth & Automation"),
            "title": _bi("中国是否存在“失落的一代”？", "Is a 'Lost Generation' Forming in China?"),
            "summary": _bi("以 2016–2026 分年龄失业率、毕业规模与国考四维数据做结构断点检验：确认 2022 年 4 月为青年入口承压主断点、2023 年为加深期；同时对比中国独有的“白领 AI + 占全球 59% 工业机器人”双轨冲击。由于中国不存在日本式终身雇佣铁板锁死，长期伤痕仍待未来宏观复苏检验。", "Structural break tests on 2016–2026 data locate entry-level stress starting April 2022 and deepening in 2023, compounded by white-collar AI and 59% of global robotics—yet higher mobility avoids Japan's rigid lifetime-employment lock-in."),
            "anchors": [_bi("BIC 主断点 2022-04", "Primary Break: Apr 2022"), _bi("2026 届 1,270 万 · 国考 75.8x", "12.7M Grads · 75.8x Exam"), _bi("工业机器人年装 35.4 万台 (59%)", "354k Robots (59% Global)")],
            "links": [
                {"label": _bi("C07 · 中日青年就业与国考", "C07 · Youth & Civil Service"), "href": "japanification-research.html#chart-05-employment"},
                {"label": _bi("C08 · 实际起薪与自动化对照", "C08 · Real Pay & Robotics"), "href": "japanification-research.html#chart-c08-cohorts"},
                {"label": _bi("劳动年龄人口与老龄化", "Working-Age Population and Aging"), "href": "japanification-research.html#chart-c12-demographics"},
            ],
        },
        {
            "id": "pillar-alpha",
            "group": "secondary",
            "kicker": _bi("研究维度 · 结构性产业机会", "Pillar · Structural Alpha"),
            "title": _bi("低增长时代的钱与产业机会流向哪里？", "Where Structural Industry & Capital Alpha Live"),
            "summary": _bi("复盘日本消费零售洗牌、制造业上游隐形冠军、企业出海与日股治理重估，映射至中国 2018–2023 产出–就业四象限与能源链现金流分化。证明产能份额不等于股东回报，价值向高验证壁垒、本地化出海与高自由现金流资产集中。", "Maps Japan's retail winners, upstream manufacturing moats, overseas expansion, and equity rerating onto China's 4-quadrant industry map and energy-chain cash flows—proving value concentrates in pricing power and FCF."),
            "anchors": [_bi("基恩士 OPM 51.9% · 优衣库 18.6%", "Keyence 51.9% · Uniqlo 18.6%"), _bi("宁德 FCF +908.8亿 vs 隆基 −15.4亿", "CATL +90.9B vs LONGi −1.5B")],
            "links": [
                {"label": _bi("C09 · 中国产出–就业四象限", "C09 · China 4-Quadrants"), "href": "japanification-alpha.html#chart-c09-industry"},
                {"label": _bi("C10 · 现金流分化与回报", "C10 · Cash Flow & Returns"), "href": "japanification-alpha.html#chart-c10-alpha"},
            ],
        },
    ]

    debates = [
        {"school": _bi("辜朝明（资产负债表衰退）", "Richard Koo (Balance-Sheet Recession)"), "claim": _bi("资产缩水迫使私营部门转向债务最小化，货币失灵，须由财政充当最后借款人。", "Private sector minimizes debt after asset collapse; fiscal borrowing must absorb savings."), "evidence": _bi("日本 1998–2005 企业净偿债；中国 2026 住户贷款转负（−1.46 万亿）。", "Matches Japan 1998–2005 corporate paydown and China's 2026 household contraction."), "limit": _bi("无法解释日本 2011 后海外扩表，亦未涵盖中国国企逆周期扩表与财政存款沉淀。", "Misses Japan's post-2011 outward FDI and China's SOE expansion + fiscal deposit drag.")},
        {"school": _bi("野口悠纪雄 / 金子胜（结构僵化与坏账拖延）", "Noguchi / Kaneko (Structural & Forbearance)"), "claim": _bi("停滞根源在于产业僵化、错失 IT 水平分工与银行长期掩盖坏账。", "Stagnation came from industrial rigidity, missed IT shifts, and bank forbearance."), "evidence": _bi("日本坏账拖延 12 年至 2002 才核销，电子/ICT 名义产值大幅缩水。", "12-year bad-debt delay until 2002 and ICT nominal value erosion."), "limit": _bi("中国在 AI、新能源与工业机器人居全球第一梯队，并未错失本轮技术周期。", "China leads in AI, renewables, and robotics rather than missing the tech wave.")},
        {"school": _bi("Stanford / Harvard vs 丹麦 NBER / OECD（AI 就业争议）", "Stanford/Harvard vs. Denmark NBER/OECD (AI Labor)"), "claim": _bi("前者捕捉到美国高暴露初级岗招聘 −9% 至 −19%；后者证实宏观总量效应近零。", "Canaries see −9% to −19% US junior hiring drops; admin DiD finds near-zero macro effect."), "evidence": _bi("美国 ADP 高频薪酬 vs 丹麦 2.5 万人税务面板与 OECD 13 国雇主调查。", "US ADP payroll panels vs. Danish 25k admin DiD and OECD 13-country survey."), "limit": _bi("中国 250 万非上市企业采用率仍仅 0.17%，宏观周期仍是当前青年承压主因。", "Only 0.17% of China's 2.5M SMEs adopted GenAI; macro cycle still dominates today.")},
    ]

    apc_points = series_points(households, "cn_apc_q3", "cn_apc")
    evidence_cards = {
        "ev_gdp_deflator": {"title": _bi("中日 GDP 平减指数与名义/实际增速", "CN–JP GDP Deflator & Real/Nominal Growth"), "period": "1990–2026Q3", "value": _bi("中国 2026 年前三季度 +0.88%", "China Q1–Q3 2026: +0.88%"), "definition": _bi("中国平减指数采用国家统计局现价与不变价 GDP。日本采用 IMF 2026 年 10 月 WEO 的 NGDP_D 同比，所有视图同版，2026 为全年估计。", "China uses NBS nominal and real GDP. Japan uses year-over-year NGDP_D from the October 2026 IMF WEO in every view. The 2026 Japan figure is a full-year estimate."), "sources": [{"name": "NBS China", "url": "https://www.stats.gov.cn/"}, {"name": "IMF WEO October 2026", "url": WEO}]},
        "ev_housing_event": {"title": _bi("BIS 中日住宅价格 Event Time 与土地财政", "BIS CN–JP Housing Event Time & Land Revenue"), "period": "1987Q1–2026Q2", "value": _bi("峰后第 19 季实际房价：中国 −25.33%、日本 −16.40%", "Real housing, T+19 quarters: China −25.33%, Japan −16.40%"), "definition": _bi("BIS 住宅价格指数重基至峰值季度=100（日本 1991-Q1，中国 2021-Q3）；中国土地出让收入取自财政部。", "BIS residential property prices rebased to peak=100 (JP 1991-Q1, CN 2021-Q3); land revenue from China MOF."), "sources": [{"name": "BIS Property Prices (WS_SPP)", "url": "https://data.bis.org/"}, {"name": "Ministry of Finance (MOF)", "url": "https://www.mof.gov.cn/"}]},
        "ev_tsf_structure": {"title": _bi("BIS 部门信用、NIFD 杠杆率与央行社融", "BIS Credit, NIFD Leverage & PBOC TSF"), "period": "1985Q1–2026.10", "value": _bi("住户贷款 −1.46 万亿元，政府债占社融增量 40.2%", "Household loans −CNY 1.46T, government bonds 40.2% of TSF flows"), "definition": _bi("跨国信用存量取自 BIS WS_TC；2025–2026 边际流量取自人民银行金融统计报告与 NIFD 国家资产负债表。", "Cross-country stocks from BIS WS_TC; 2025–2026 marginal flows from PBOC and NIFD."), "sources": [{"name": "BIS Total Credit (WS_TC)", "url": "https://data.bis.org/"}, {"name": "PBOC", "url": "https://www.pbc.gov.cn/"}, {"name": "NIFD", "url": "http://www.nifd.cn/"}]},
        "ev_fiscal_pass_through": evidence(
            _bi("中国政府发债与财政性存款", "China Sovereign Issuance and Fiscal Deposits"),
            "2019–2026", _bi("2026 年前 10 月财政性存款净增 3.03 万亿元", "Fiscal deposits rose CNY 3.03T in January–October 2026"),
            _bi("政府债券融资与财政性存款净变动取自人民银行。财政存款上升记录资金余额变化，资金支出的时点与用途需另查。",
                "Government-bond financing and fiscal deposit flows come from PBOC releases. Deposits measure changes in cash balances. Spending timing and use require separate evidence."),
            [("PBOC", "https://www.pbc.gov.cn/")],
        ),
        "ev_jp_flow_of_funds": evidence(
            _bi("日本私人非金融企业资金循环", "Japan Private Nonfinancial Corporate Flow of Funds"),
            "1988–2024", _bi("2008–2010 财年阶段净借入 −5.46 万亿日元", "FY2008–2010 net loan borrowing −JPY 5.46T"),
            _bi("使用日本央行资金循环表。企业资金余额与贷款净借入为独立指标。", "Bank of Japan flow-of-funds data. Net lending and net loan borrowing are separate measures."),
            [("Bank of Japan Flow of Funds", "https://www.boj.or.jp/en/statistics/sj/")],
        ),
        "ev_cn_profit_margin": evidence(
            _bi("中国规上工业利润与营收利润率", "China Above-Scale Industrial Profits and Margin"),
            "2011–2026", _bi("2026 年前 10 个月营收利润率 5.69%", "Revenue margin 5.69% in January–October 2026"),
            _bi("利润增速按可比口径，营收利润率为利润总额除以营业收入。", "Profit growth is measured on a comparable basis, and the margin divides total profit by operating revenue."),
            [("NBS Industrial Profits", "https://www.stats.gov.cn/")],
        ),
        "ev_profit_margin": evidence(
            _bi("日本法人经常利润与制造业就业", "Japanese Corporate Ordinary Profit and Manufacturing Employment"),
            "1994–2025", _bi("1994–2024 年制造业就业减少 28%", "Manufacturing employment fell 28% over 1994–2024"),
            _bi("制造业增加值与就业来自 ESRI SNA，经常利润与劳动分配率来自法人企业统计。", "Manufacturing value added and employment come from ESRI SNA. Ordinary profit and labor share use corporate statistics."),
            [("MOF Japan", "https://www.mof.go.jp/english/pri/reference/ssc/"), ("ESRI SNA", ESRI_GDP)],
        ),
        "ev_hh_apc_2026": evidence(
            _bi("居民前三季度消费倾向（APC）", "Household Propensity to Consume in Q1–Q3"),
            "2013–" + apc_points[-1]["x"],
            household_apc_takeaway(apc_points), households["commentary"]["observation"],
            [("NBS Household Survey", NBS_HOUSEHOLDS), ("Cabinet Office ESRI, 1993 SNA", ESRI_HOUSEHOLDS)],
        ),
        "ev_youth_break_2022": {
            **evidence(
                _bi("青年失业率口径切换与 2022 年断点", "Youth Unemployment Definition Change and 2022 Break"),
                "2018–2026", employment["takeaway"],
                _bi("2023 年 7–11 月分年龄失业率停发。自 2023 年 12 月起采用不含在校生的新口径。"
                    + youth_notes["robustness"]["zh"] + youth_notes["june_comparison"]["zh"],
                    "Age-group rates were suspended in July–November 2023. From December 2023 the new series excludes students. "
                    + youth_notes["robustness"]["en"] + " " + youth_notes["june_comparison"]["en"]),
                [("NBS Labor Force Survey", "https://data.stats.gov.cn/"), ("Recruit Works Institute", "https://www.works-i.com/")],
            ),
            "robustness": youth_notes["robustness"],
            "june_comparison": youth_notes["june_comparison"],
        },
        "ev_starting_pay": {"title": _bi("毕业生实际起薪与工业机器人安装", "Graduate Real Pay & Industrial Robotics"), "period": "2016–2026", "value": _bi("2025 届本科实际起薪较 2019 届高 11.7%", "2025 bachelor’s real starting pay 11.7% above 2019"), "definition": _bi("起薪来自麦可思毕业半年调查并按全国 CPI 折算至 2019 元；工业机器人安装量取自 IFR World Robotics 2026；中国企业 AI 采用取自世界银行×北大国发院与智联×北大。", "Starting pay from MyCOS 6m surveys deflated by NBS CPI; robot installs from IFR World Robotics 2026; China AI adoption from World Bank/PKU and Zhaopin/PKU."), "sources": [{"name": "IFR World Robotics 2026", "url": "https://ifr.org/worldrobotics/report-2026"}, {"name": "World Bank × PKU NSD (2026)", "url": "https://thedocs.worldbank.org/en/doc/cbdef4ef57efdbb3c29aa4c07edf860b-0050062026/original/Now-hiring-Firm-Level-Li-etal.pdf"}]},
        "ev_catl_longi": {"title": _bi("中国能源链现金流与行业相对工资", "Energy Cash Flows & Industry Pay"), "period": "2018–2025", "value": _bi("自由现金流：宁德时代 +908.8 亿元、隆基 −15.4 亿元", "Free cash flow: CATL +CNY 90.88B, LONGi −CNY 1.54B"), "definition": _bi("宁德时代与隆基现金流取自 2024–2025 年报；产出–就业四象限取自第四/五次全国经济普查与国民账户；行业相对工资取自国家统计局 2025 年工资公报。", "CATL and LONGi cash flows from FY24–25 reports; 4-quadrants from China's 4th & 5th Economic Censuses; industry wages from NBS 2025."), "sources": [{"name": "NBS Economic Census & Wages", "url": "https://www.stats.gov.cn/"}, {"name": "IEA Global EV Outlook 2026", "url": "https://www.iea.org/reports/global-ev-outlook-2026/manufacturing-and-trade"}, {"name": "MSCI Japan Information Technology Index", "url": MSCI_JAPAN_IT}]},
        "ev_jp_npl": evidence(
            _bi("日本房价峰值至大行不良贷款出清", "From Japan’s Housing Peak to Major-Bank NPL Resolution"),
            "1991–2005", _bi(*NPL_TIMELINE),
            _bi("大行不良贷款率按日本金融厅金融再生法披露口径。", "Major-bank NPL ratios use Japan FSA’s Financial Reconstruction Law disclosures."),
            [("Japan Financial Services Agency", FSA_NPL)],
        ),
        "ev_robot_density": evidence(
            _bi("工业机器人密度", "Industrial Robot Density"),
            "2025", _bi("每万名制造业员工：中国 193 台、日本 452 台", "Per 10,000 manufacturing workers: China 193, Japan 452"),
            _bi("按 2025 年在役机器人数量除以同年制造业就业。中国历史序列的就业分母经过修订。", "Operating robot stock divided by same-year manufacturing employment. The Chinese employment denominator was revised in earlier releases."),
            [("IFR World Robotics, November 2026", IFR_DENSITY)],
        ),
        "ev_rates_dsr": evidence(
            _bi("私人偿债率与主权收益率", "Private Debt Service and Sovereign Yields"),
            "1999–2026", _bi("2026Q2 偿债率：中国 19.0%、日本 15.6%", "Q2 2026 debt service: China 19.0%, Japan 15.6%"),
            _bi("BIS 私人非金融部门偿债率为本息还款占收入。中国收益率为公开金融市场报告中的期末水平，日本收益率来自财务省；日期表示期末。", "BIS private nonfinancial DSR measures principal plus interest as a share of income. China yields are period-end levels reported in public financial market reports; Japan yields are from MOF. Dates denote period-end."),
            [("BIS WS_DSR", BIS_DSR), ("PBOC 2025 financial market report", "https://cif.mofcom.gov.cn/cif/html/upload/20260313161404781_2025%E5%B9%B4%E9%87%91%E8%9E%8D%E5%B8%82%E5%9C%BA%E8%BF%90%E8%A1%8C%E6%83%85%E5%86%B51.pdf"), ("Japan MOF", JGB)],
        ),
        "ev_demographics": evidence(
            _bi("劳动年龄人口与 65 岁及以上占比", "Working-Age Population and Age 65+ Share"),
            "1990–2025", _bi("2025 年官方 65+ 占比：中国 15.9%、日本 29.4%", "Official 2025 age 65+ share: China 15.9%, Japan 29.4%"),
            _bi("长序列基于联合国 WPP 经世界银行发布的年中估计。官方对照分别取中国年末、日本 10 月 1 日，单独列示。", "The long-run curves use UN WPP midyear estimates via the World Bank. Official checkpoints use China’s year-end figures and Japan’s October 1 census."),
            [("UN WPP", WPP), ("World Bank WDI, age 15–64", "https://data.worldbank.org/indicator/SP.POP.1564.TO.ZS"),
             ("World Bank WDI, age 65+", "https://data.worldbank.org/indicator/SP.POP.65UP.TO.ZS"),
             ("NBS China", NBS_POPULATION), ("Statistics Bureau of Japan", JP_CENSUS)],
        ),
    }

    return {
        "pillars": pillars,
        "debates": debates,
        "evidence_cards": evidence_cards,
        "sources": [
            {"id": "BIS", "name": "Bank for International Settlements (WS_TC, WS_SPP)", "url": "https://data.bis.org/", "scope": _bi("中日部门信用、住宅价格长周期", "CN–JP sectoral credit & residential property prices")},
            {"id": "NBS", "name": "National Bureau of Statistics of China", "url": "https://www.stats.gov.cn/", "scope": _bi("GDP、规上工业、住户收支、分年龄失业率、经济普查、行业工资", "GDP, industrial profits, household survey, age unemployment, census & wages")},
            {"id": "PBOC", "name": "People's Bank of China & SAFE", "url": "https://www.pbc.gov.cn/", "scope": _bi("社融、住户与企业存贷款、财政存款、国际收支", "TSF, household/corporate loans & deposits, fiscal deposits, BoP")},
            {"id": "MOF", "name": "Ministry of Finance (CN & JP) / NIFD", "url": "https://www.mof.gov.cn/", "scope": _bi("土地出让收入、隐债置换、NIFD 宏观杠杆率、日本法人企业统计", "Land revenue, debt swap, NIFD leverage, Japan corporate stats")},
            {"id": "ESRI", "name": "Cabinet Office ESRI & Bank of Japan", "url": "https://www.esri.cao.go.jp/en/sna/menu.html", "scope": _bi("日本 SNA 国民账户、制造业折旧与雇员报酬、资金循环表", "Japan SNA accounts, manufacturing CFC/compensation, Flow of Funds")},
            {"id": "GLOBAL", "name": "IFR / World Bank / OECD / IEA / Recruit Works", "url": "https://www.oecd.org/", "scope": _bi("工业机器人、AI 企业采用实证、全球能源份额、日本大卒求人倍率", "Industrial robots, AI adoption empirics, global energy share, Japan grad vacancies")},
        ],
    }


def build_research_page(monitor, evidence_cards):
    scorecard = [
        {**row, "id": dimension, "evidence_ids": refs}
        for row, dimension, refs in zip(
            monitor["cn_vs_jp_scorecard"],
            ("housing", "households", "corporate_credit", "prices", "technology", "demographics"),
            (["ev_housing_event"], ["ev_hh_apc_2026", "ev_tsf_structure"], ["ev_tsf_structure", "ev_rates_dsr"],
             ["ev_gdp_deflator"], ["ev_robot_density"], ["ev_demographics"]),
        )
    ]
    scorecard.append({
        "id": "youth_employment", "dim": _bi("青年就业入口", "Youth Labor-Market Entry"),
        "cn": _bi("同口径 1–10 月青年失业率温和上行", "Comparable January–October youth unemployment edged higher"),
        "jp": _bi("泡沫后大卒求人倍率下行", "Graduate job-opening ratio declined after the bubble"),
        "verdict": _bi("入口承压，长期队列有待观察", "Entry pressure with cohort outcomes still open"),
        "tone": "warn", "evidence_ids": ["ev_youth_break_2022", "ev_starting_pay"],
    })
    thesis_bridge = [
        {"id": hypothesis, "label": label, "assessment": assessment, "evidence_ids": refs}
        for hypothesis, label, assessment, refs in (
            ("H0", _bi("供给端驱动的反弹", "Supply-Driven Rebound"),
             _bi("名义增长改善与消费偏弱并存，供给或外需带动的解释仍成立。", "Nominal growth improved alongside weak consumption, leaving a supply- or export-led explanation plausible."),
             ["ev_gdp_deflator", "ev_hh_apc_2026", "ev_cn_profit_margin"]),
            ("H1", _bi("价格拐点", "Price Turning Point"),
             _bi("平减指数回正提供筑底信号，仍需观察持续性和价格改善范围。", "The positive deflator is a stabilization signal. Persistence and broadening across prices remain to be tested."),
             ["ev_gdp_deflator", "ev_cn_profit_margin"]),
            ("H2", _bi("私人内需", "Private Domestic Demand"),
             _bi("房价、住户贷款和同期消费倾向仍指向内需约束。", "Housing, household loans and like-for-like APC still point to constraints on domestic demand."),
             ["ev_housing_event", "ev_tsf_structure", "ev_hh_apc_2026"]),
            ("H3", _bi("政策力度", "Policy Impulse"),
             _bi("政府发债托底，财政存款增加使终端支出的力度与时点仍需验证。", "Government bond issuance provides support, while rising fiscal deposits leave the size and timing of spending open."),
             ["ev_tsf_structure", "ev_fiscal_pass_through", "ev_rates_dsr"]),
            ("H4", _bi("外部需求", "External Demand"),
             _bi("产业和海外收入对照提供外需渠道的背景。检验出口对名义增长的净贡献需要贸易量价数据。", "Industry and overseas income are context for external demand. Testing the net export contribution to nominal growth requires trade volumes and prices."),
             ["ev_catl_longi", "ev_cn_profit_margin"]),
        )
    ]
    anchors = ("ev_jp_npl", "ev_gdp_deflator", "ev_housing_event", "ev_tsf_structure",
               "ev_fiscal_pass_through", "ev_hh_apc_2026", "ev_youth_break_2022", "ev_rates_dsr", "ev_demographics")
    anchor_table = [
        {"id": anchor, "label": evidence_cards[anchor]["title"], "period": evidence_cards[anchor]["period"],
         "value": evidence_cards[anchor]["value"], "evidence_ids": [anchor]}
        for anchor in anchors
    ]
    chapter_counter_cases = [
        {"id": chapter, "label": label, "counter_case": counter_case, "chart_ids": chart_ids}
        for chapter, label, counter_case, chart_ids in (
            ("japan", _bi("日本历史", "Historical Japan"),
             _bi("2006–2007 年短暂再借贷及 2011 年后的对外投资表明，企业盈余期间也可能出现扩张。", "Renewed borrowing in 2006–2007 and outward investment after 2011 show that corporate surpluses can coexist with expansion."),
             ["c04-flow-of-funds", "c05-profit-wages"]),
            ("china", _bi("中国资产负债表", "China’s Balance Sheets"),
             _bi("房价调整若伴随私人信用和消费倾向回升，部门缩表的持续性需下调。", "A recovery in private credit and APC during the housing adjustment would weaken the case for persistent deleveraging."),
             ["c01-gdp-deflator", "c02-housing", "c03-credit", "c06-households", "c11-rates-dsr"]),
            ("employment", _bi("就业与人口", "Employment and Demographics"),
             _bi("入口压力可能随总需求和岗位匹配改善而缓和。长期判断需要同届就业率与工资跟踪。", "Entry pressures could ease as demand and matching improve. Long-term claims require follow-up on employment and wages by cohort."),
             ["c07-youth-unemployment", "c08-cohorts-ai", "c12-demographics"]),
            ("industry", _bi("产业与投资", "Industry and Investment"),
             _bi("高产量或高安装份额可与低定价权、资本开支压力和自由现金流走弱并存。", "Large output or installation shares can coexist with weak pricing power, capex pressure and weaker free cash flow."),
             ["c09-industry-growth", "c10-alpha-returns"]),
        )
    ]
    return {
        "bluf": _bi(
            "中国房价与住户信用承压，GDP 平减指数回正，企业信用和政府融资仍扩张。日本经验提示关注偿债与就业传导，并用同期数据检验内需是否接力。",
            "China’s housing and household credit remain under pressure, while its GDP deflator has turned positive and corporate credit and government financing have expanded. Japan’s experience points to debt service and labor-market entry as channels to watch for signs of a domestic demand recovery."
        ),
        "scorecard": scorecard, "thesis_bridge": thesis_bridge, "anchor_table": anchor_table,
        "chapter_counter_cases": chapter_counter_cases,
    }


def add_chart_categories(charts):
    for chart in charts:
        for view in chart["views"]:
            for annotation in [*view.get("ref_lines", []), *view.get("v_lines", [])]:
                label = annotation.get("label")
                if isinstance(label, str):
                    annotation["label"] = _bi(label, label)
            if view["x_mode"] != "category":
                continue
            categories = {}
            for series in view["series"]:
                points = series["points"]
                english = series.get("points_en", points)
                for point, en in zip(points, english):
                    label = _bi(point["x"], point.get("x_en", en["x"]))
                    check(categories.setdefault(point["x"], label) == label, f"{view['id']}: conflicting category labels")
            is_timeline = all(period_order(key) is not None for key in categories)
            if is_timeline:
                categories = dict(sorted(categories.items(), key=lambda item: period_order(item[0])))
                view["series"].sort(key=lambda s: period_order(s["points"][0]["x"]))
            view["categories"] = [{"id": key, "label": label} for key, label in categories.items()]


def build_all() -> dict[str, Any]:
    gdp = build_c01_gdp_deflator()
    charts_list = [
        gdp,
        build_c02_housing(),
        build_c03_credit(),
        build_c04_flow_of_funds(),
        build_c05_profit_wages(),
        build_c06_households(),
        build_c07_youth_unemployment(),
        build_c08_cohorts_ai(),
        build_c09_industry_growth(),
        build_c10_alpha_returns(),
        build_c11_rates_dsr(gdp),
        build_c12_demographics(),
    ]
    add_chart_categories(charts_list)
    households, employment = charts_list[5:7]
    monitor = build_monitor_payload(households)
    library = build_library_thematic(households, employment)
    return {
        "schema_version": "track02-v3.2",
        "as_of": BASELINE_DATE,
        "signoff": {
            "status": "pending", "signed_by": None, "signed_at": None,
            "scope": _bi("Track 02 外部数据使用与研究专题合规", "Track 02 external data use and research compliance"),
        },
        "research_page": build_research_page(monitor, library["evidence_cards"]),
        "monitor": monitor,
        "charts": charts_list,
        "alpha": build_alpha_module(),
        "library": library,
    }

def series_points(chart, view_id, series_id):
    return next(s["points"] for s in views(chart)[view_id]["series"] if s["id"] == series_id)


def extend_bis(charts, rows, peak_rows):
    specs = (
        ("c02-housing", "event_real", "cn_hp_r", "real_house_prices"),
        ("c03-credit", "event_index", "cn_nfc", "nfc_credit_nominal"),
        ("c03-credit", "event_index", "cn_hh", "household_credit_nominal"),
        ("c03-credit", "event_gdp", "cn_nfc_g", "nfc_credit_gdp"),
        ("c03-credit", "event_gdp", "cn_hh_g", "household_credit_gdp"),
    )
    anchor = quarter_number(CN_PROPERTY_PEAK)
    used = []
    for chart_id, view_id, series_id, metric in specs:
        points = series_points(charts[chart_id], view_id, series_id)
        values = {r["period"]: r for r in rows if r["series_id"] == f"cn_bis_{metric}"}
        additions = [r for period, r in values.items() if quarter_number(period) - anchor > points[-1]["x"]]
        if not additions:
            continue
        # Keep numerator and denominator on the same source vintage.
        peak_by_vintage = {r["vintage"]: float(r["value"]) for r in peak_rows
                           if r["series_id"] == f"cn_bis_{metric}"}
        for row in additions:
            period = row["period"]
            if view_id == "event_gdp":
                value = row["value"]
            else:
                base = peak_by_vintage.get(row["vintage"], 0)
                check(base > 0, f"BIS {metric}: missing positive T0 in the source vintage")
                value = 100 * row["value"] / base
            points.append({"x": quarter_number(period) - anchor, "y": round(value, 2),
                           "cal": period.replace("Q", "-Q")})
        used.extend(additions)
    return used


def household_apc_points(rows):
    periods = {}
    for row in rows:
        if row["series_id"] in (INCOME, SPENDING) and row["period"].endswith("Q3"):
            periods.setdefault(row["period"], {})[row["series_id"]] = row
    points, used = [], []
    for period, pair in sorted(periods.items()):
        if pair.keys() != {INCOME, SPENDING}:
            continue
        income = pair[INCOME]["value"]
        check(income > 0 and pair[SPENDING]["value"] >= 0, "NBS household APC: invalid income or spending")
        points.append({"x": period, "y": round(100 * pair[SPENDING]["value"] / income, 2), "is_ytd": True})
        used.extend(pair.values())
    return points, used


def household_apc_takeaway(points):
    apc = {p["x"]: p["y"] for p in points}
    latest = points[-1]["x"]
    return _bi(
        f"按前三季度累计值比较，中国居民消费倾向从 2019 年的 {apc['2019Q3']:.2f}% 降至 {latest[:4]} 年的 {apc[latest]:.2f}%。两国绝对水平不可比。",
        f"China’s household APC was {apc['2019Q3']:.2f}% in Q1–Q3 2019 and {apc[latest]:.2f}% in Q1–Q3 {latest[:4]}. Absolute levels are incomparable across the two countries."
    )


def extend_households(bundle, chart, rows):
    incoming, used = household_apc_points(rows)
    points = series_points(chart, "cn_apc_q3", "cn_apc")
    if not incoming or incoming == points:
        return []
    check(incoming[-1]["x"] >= points[-1]["x"], "NBS household APC: refresh would drop recent data")
    points[:] = incoming
    series_points(chart, "event_apc", "cn_apc_e")[:] = annual_event_points(
        points, 2021, -5, max(10, int(points[-1]["x"][:4]) - 2021), change_from_anchor=True
    )
    chart["takeaway"] = household_apc_takeaway(points)
    fresh_monitor = build_monitor_payload(chart)
    for key, ids in (("kpis", {"kpi-apc"}), ("transmission_chain", {"L5"})):
        by_id = {item["id"]: item for item in fresh_monitor[key]}
        for item in bundle["monitor"][key]:
            if item["id"] in ids:
                item.update(by_id[item["id"]])
    card = bundle["library"]["evidence_cards"]["ev_hh_apc_2026"]
    card.update(period=f"2013–{points[-1]['x']}", value=chart["takeaway"])
    for anchor in bundle["research_page"]["anchor_table"]:
        if anchor["id"] == "ev_hh_apc_2026":
            anchor.update(period=card["period"], value=card["value"])
    return used


def extend_employment(chart, rows):
    used = []
    for age in ("16_24", "25_29", "30_59"):
        points = series_points(chart, "cn_monthly", "new_" + age.replace("_", ""))
        latest = points[-1]["cal"]
        for row in rows:
            period = row["period"]
            if row["series_id"] == AGE_PREFIX + age and period >= AGE_BREAK and period > latest:
                year, month = map(int, period.split("-"))
                points.append({"x": round(year + (month - 1) / 12, 4), "y": row["value"], "cal": period})
                used.append(row)
    gap = series_points(chart, "event_time_dual", "cn_gap_n")
    youth = series_points(chart, "cn_monthly", "new_1624")
    mature = {p["cal"]: p["y"] for p in series_points(chart, "cn_monthly", "new_3059")}
    for point in youth:
        year, month = point["cal"].split("-")
        if month == "06" and year > gap[-1]["cal"] and point["cal"] in mature:
            gap.append({"x": int(year) - 2022, "cal": year, "y": round(point["y"] - mature[point["cal"]], 2)})
    return used


def refresh_bundle(bundle, as_of):
    previous = bundle.get("chart_data_as_of", bundle["as_of"])
    check(as_of >= previous, f"refresh cutoff must be on or after {previous}")
    charts = {chart["id"]: chart for chart in bundle["charts"]}
    bis_path = DATA / "bis.csv"
    bis = snapshot(bis_path, as_of)
    peak_rows = [r for r in read_csv(bis_path) if r["period"] == CN_PROPERTY_PEAK]
    used = extend_bis(charts, bis, peak_rows)
    used.extend(extend_households(bundle, charts["c06-households"], snapshot(DATA / "households.csv", as_of)))
    used.extend(extend_employment(charts["c07-youth-unemployment"], snapshot(DATA / "employment.csv", as_of)))
    if used:
        bundle["chart_data_as_of"] = max(previous, *(r["vintage"][:10] for r in used))
        add_chart_categories(bundle["charts"])


def write_bundle(directory, bundle):
    verify_v3_bundle(bundle)
    payloads = {directory / "charts" / f"{chart['id']}.json": chart for chart in bundle["charts"]}
    payloads[directory / "v3_bundle.json"] = bundle
    for path, data in payloads.items():
        payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if not path.exists() or path.read_text(encoding="utf-8") != payload:
            atomic_write(path, lambda file: file.write(payload))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="extend the tracked V3 bundle from public snapshots")
    parser.add_argument("--as-of", type=date.fromisoformat, help="latest source vintage for --refresh")
    parser.add_argument("--out", type=Path, default=V3_DIR)
    args = parser.parse_args()
    if args.refresh != (args.as_of is not None):
        parser.error("--refresh and --as-of must be supplied together")
    args.out.mkdir(parents=True, exist_ok=True)
    lock = args.out / ".build.lock"
    try:
        lock.touch(exist_ok=False)
        try:
            if args.refresh:
                path = args.out / "v3_bundle.json"
                bundle = json.loads(path.read_text(encoding="utf-8"))
                verify_v3_bundle(bundle)
                refresh_bundle(bundle, args.as_of.isoformat())
            else:
                bundle = build_all()
            write_bundle(args.out, bundle)
        finally:
            lock.unlink()
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"V3 build failed: {error}\n")
    print(f"Track 02 V3: {len(bundle['charts'])} validated chart groups, chart data through "
          f"{bundle.get('chart_data_as_of', bundle['as_of'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
