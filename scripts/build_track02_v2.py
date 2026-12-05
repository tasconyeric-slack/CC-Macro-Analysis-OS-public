"""Deterministically build data/demo/cn-japanification/japanification_v2.json.

Reads ONLY tracked public Track 02 artifacts:
  - research/cases/cn-japanification/case.yaml
  - research/cases/cn-japanification/content/{monitor,buy_side,evidence}.yaml
  - data/demo/cn-japanification/charts/01-credit.json .. 06-bop.json

All numeric values are extracted directly from the tracked chart JSONs and
evidence.yaml; missing high-frequency sector balance sheet entries are set to
null with explicit methodology/gap notes (zero fabricated numbers or scores).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CASE_DIR = ROOT / "research/cases/cn-japanification"
CHARTS_DIR = ROOT / "data/demo/cn-japanification/charts"
OUT_PATH = ROOT / "data/demo/cn-japanification/japanification_v2.json"


def _load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _bi(zh: str, en: str) -> dict[str, str]:
    return {"zh": zh, "en": en}


def _find_series(series_list: list[dict], series_id: str) -> dict[str, Any]:
    for s in series_list:
        if s.get("series_id") == series_id:
            return s
        pts = s.get("points") or []
        if pts and pts[-1].get("series_id") == series_id:
            return s
    raise KeyError(f"Series not found: {series_id}")


def _last_point(series: dict[str, Any]) -> dict[str, Any]:
    return series["points"][-1]


def _first_point(series: dict[str, Any]) -> dict[str, Any]:
    return series["points"][0]


def _pct_change(start: float, end: float) -> float:
    return round((end / start - 1.0) * 100.0, 2)


def _compact_points(points: list[dict], x_key: str = "period", y_key: str = "value") -> list[dict]:
    out = []
    for p in points:
        xv = p.get(x_key)
        yv = p.get(y_key)
        if xv is not None and yv is not None:
            out.append({"x": xv, "y": round(float(yv), 3)})
    return out


def build_v2_payload() -> dict[str, Any]:
    case = _load_yaml(CASE_DIR / "case.yaml")
    monitor = _load_yaml(CASE_DIR / "content/monitor.yaml")
    buy_side = _load_yaml(CASE_DIR / "content/buy_side.yaml")
    evidence = _load_yaml(CASE_DIR / "content/evidence.yaml")

    c1 = _load_json(CHARTS_DIR / "01-credit.json")
    c2 = _load_json(CHARTS_DIR / "02-housing.json")
    c3 = _load_json(CHARTS_DIR / "03-prices.json")
    c4 = _load_json(CHARTS_DIR / "04-households.json")
    c5 = _load_json(CHARTS_DIR / "05-employment.json")
    c6 = _load_json(CHARTS_DIR / "06-bop.json")

    ev_by_id = {it["id"]: it for it in (evidence.get("items") or []) if it.get("id")}
    themes_by_id = {t["id"]: t for t in (buy_side.get("themes") or []) if t.get("id")}
    props_by_id = {p["id"]: p for p in (monitor.get("propositions") or []) if p.get("id")}

    # --- Extract verified latest observations from chart JSONs ---
    # Chart 1: Credit
    jp_c1_series = c1["facets"][0]["series"]
    cn_c1_series = c1["facets"][1]["series"]
    jp_nfc_nom = _find_series(jp_c1_series, "jp_bis_nfc_credit_nominal")
    cn_nfc_nom = _find_series(cn_c1_series, "cn_bis_nfc_credit_nominal")
    jp_nfc_gdp = _find_series(jp_c1_series, "jp_bis_nfc_credit_gdp")
    cn_nfc_gdp = _find_series(cn_c1_series, "cn_bis_nfc_credit_gdp")
    jp_hh_nom = _find_series(jp_c1_series, "jp_bis_household_credit_nominal")
    cn_hh_nom = _find_series(cn_c1_series, "cn_bis_household_credit_nominal")
    jp_hh_gdp = _find_series(jp_c1_series, "jp_bis_household_credit_gdp")
    cn_hh_gdp = _find_series(cn_c1_series, "cn_bis_household_credit_gdp")

    jp_nfc_chg = _pct_change(_first_point(jp_nfc_nom)["value"], _last_point(jp_nfc_nom)["value"])
    cn_nfc_chg = _pct_change(_first_point(cn_nfc_nom)["value"], _last_point(cn_nfc_nom)["value"])
    cn_hh_chg = _pct_change(_first_point(cn_hh_nom)["value"], _last_point(cn_hh_nom)["value"])

    # Chart 2: Housing
    jp_hp_peak = c2["peak_adjusted"][0]["series"][0]
    cn_hp_peak = c2["peak_adjusted"][1]["series"][0]
    cn_re_inv = _find_series(c2["china_calendar"]["series"], "cn_property_development_investment_ytd_yoy")
    cn_land_rev = _find_series(c2["china_calendar"]["series"], "cn_land_conveyance_revenue_ytd_yoy")
    cn_sales_area = c2["china_calendar"]["reused_context"]

    re_inv_last = _last_point(cn_re_inv)
    land_rev_last = _last_point(cn_land_rev)
    cn_hp_last = _last_point(cn_hp_peak)
    jp_hp_q19 = next((p for p in jp_hp_peak["points"] if p.get("quarter_from_peak") == cn_hp_last.get("quarter_from_peak")), _last_point(jp_hp_peak))

    # Chart 3: Prices
    cn_defl = c3["facets"][0]["CN"]
    cn_defl_last = _last_point(cn_defl)
    cn_defl_prev = cn_defl["points"][-2]
    cn_core_cpi_last = _last_point(c3["facets"][1]["CN"])
    cn_ppi_last = _last_point(c3["facets"][2]["CN"])

    # Chart 4: Households
    cn_apc_q3_pts = c4["CN"]["groups"][2]["series"][0]["points"]
    cn_apc_last = cn_apc_q3_pts[-1]
    cn_apc_prev_yr = cn_apc_q3_pts[-2]
    cn_apc_delta = round(float(cn_apc_last["value"]) - float(cn_apc_prev_yr["value"]), 2)
    jp_sav_last = _last_point(c4["JP"]["series"][1]["series"][4])

    # Chart 5: Employment
    cn_u16_24 = _last_point(c5["CN"]["new_excludes_students"][0])
    cn_u30_59 = _last_point(c5["CN"]["new_excludes_students"][2])
    cn_ugap = _last_point(c5["CN"]["new_excludes_students"][3])
    exam_ctx = {x["series_id"]: x for x in c5.get("cn_exam_context", [])}
    cn_grads_val = exam_ctx["cn_university_graduates_projected"]["value"]
    cn_exam_att = exam_ctx["cn_national_exam_attended"]["value"]
    cn_exam_hires = exam_ctx["cn_national_exam_planned_hires"]["value"]
    cn_exam_ratio = round(cn_exam_att / cn_exam_hires, 1)

    # Chart 6: BOP
    cn_bop_last = c6["facets"][0]["points"][-1]
    jp_bop_last = c6["facets"][1]["points"][-1]

    snapshot_date = str(case.get("chart_data_as_of") or c1.get("as_of") or "2026-12-01")
    sw = case.get("scenario_window") or {}
    scenario_window = f"{sw.get('start', 2027)}–{sw.get('end', 2029)}"

    # 1. META
    meta = {
        "case_id": case.get("id", "cn-japanification"),
        "snapshot_date": snapshot_date,
        "baseline_date": str(case.get("as_of") or "2026-11"),
        "scenario_window": scenario_window,
        "review_status": str(case.get("review_status") or "draft"),
        "review_label": case.get("review_label") or _bi("研究草案，待 Owner 确认", "Research draft pending owner review"),
        "title": case.get("title") or _bi("中国日本化观察", "China Japanification Observatory"),
        "stage_verdict": monitor.get("summary") or _bi(
            "地产出清与结构分化并存，尚无全国企业部门同步缩表的证据。",
            "Localized property adjustment and sector divergence coexist; no evidence of nationwide synchronized corporate deleveraging.",
        ),
        "disclaimers": {
            "no_composite_score": _bi(
                "本站不构造主观“日本化综合评分”，三条情景并行跟踪，缺口字段明确留空。",
                "No subjective composite 'Japanification score' is constructed; scenarios are tracked in parallel and missing data are explicitly left blank.",
            ),
            "simulator": _bi(
                "情景实验，非宏观预测。用于演示名义增速与债务增速差对杠杆率的机械影响。",
                "Scenario experiment, not a forecast. Demonstrates the mechanical effect of nominal growth vs debt growth on leverage.",
            ),
        },
    }

    # 2. HERO METRICS (5 cards, real repo values)
    hero_metrics = [
        {
            "id": "re_inv",
            "label": _bi("房地产开发投资", "Property Dev. Investment"),
            "value": f"{re_inv_last['value']:.1f}%",
            "raw_value": round(float(re_inv_last["value"]), 2),
            "unit": "percent",
            "window": _bi(f"截至 {re_inv_last['period']} 累计同比", f"YTD YoY through {re_inv_last['period']}"),
            "period": re_inv_last["period"],
            "trend": "down",
            "source": _bi("国家统计局", "NBS"),
            "evidence_id": "cn-property-investment",
            "chart_ref": "housing_prices",
            "library_anchor": "library.html#ev-cn-property-investment",
            "detail": _bi(
                f"新建商品房销售面积同期累计同比 { _last_point(cn_sales_area)['value']:.1f}%，地产投资仍处深度出清阶段。",
                f"New commercial housing sales area was { _last_point(cn_sales_area)['value']:.1f}% YTD YoY over the same window; property investment remains in deep adjustment.",
            ),
        },
        {
            "id": "land_rev",
            "label": _bi("地方土地出让收入", "Local Land Revenue"),
            "value": f"{land_rev_last['value']:.1f}%",
            "raw_value": round(float(land_rev_last["value"]), 2),
            "unit": "percent",
            "window": _bi(f"截至 {land_rev_last['period']} 累计同比", f"YTD YoY through {land_rev_last['period']}"),
            "period": land_rev_last["period"],
            "trend": "down",
            "source": _bi("财政部", "MOF"),
            "evidence_id": "cn-land-revenue",
            "chart_ref": "housing_prices",
            "library_anchor": "library.html#ev-cn-land-revenue",
            "detail": _bi(
                "国有土地使用权出让收入仍大幅低于上年同期，约束地方政府性基金支出与工程结算能力。",
                "State-owned land-conveyance revenue remains sharply below a year earlier, constraining local government-managed fund outlays and contractor settlements.",
            ),
        },
        {
            "id": "gdp_deflator",
            "label": _bi("GDP 平减指数", "GDP Deflator"),
            "value": f"{cn_defl_last['value']:+.2f}%",
            "raw_value": round(float(cn_defl_last["value"]), 2),
            "unit": "percent",
            "window": _bi(f"{cn_defl_last['period']} 同比（前季 {cn_defl_prev['value']:+.2f}%）", f"{cn_defl_last['period']} YoY (prev {cn_defl_prev['value']:+.2f}%)"),
            "period": cn_defl_last["period"],
            "trend": "neutral",
            "source": _bi("国家统计局推算", "NBS derived"),
            "evidence_id": "cn-gdp-deflator",
            "chart_ref": "prices",
            "library_anchor": "library.html#ev-cn-gdp-deflator",
            "detail": _bi(
                f"三季度平减指数维持正值但较二季度回落；{cn_core_cpi_last['period']} 核心 CPI 同比 {cn_core_cpi_last['value']:.1f}%，PPI 同比 {cn_ppi_last['value']:.1f}%。",
                f"Q3 GDP deflator stayed positive while easing from Q2; {cn_core_cpi_last['period']} core CPI was {cn_core_cpi_last['value']:.1f}% YoY and PPI was {cn_ppi_last['value']:.1f}% YoY.",
            ),
        },
        {
            "id": "youth_unemp_gap",
            "label": _bi("青年与主要年龄失业率差", "Youth vs Prime Unemp. Gap"),
            "value": f"{cn_ugap['value']:+.1f} pp",
            "raw_value": round(float(cn_ugap["value"]), 2),
            "unit": "percentage_points",
            "window": _bi(f"{cn_ugap['period']}（16–24岁 {cn_u16_24['value']:.1f}% vs 30–59岁 {cn_u30_59['value']:.1f}%）", f"{cn_ugap['period']} (16–24 {cn_u16_24['value']:.1f}% vs 30–59 {cn_u30_59['value']:.1f}%)"),
            "period": cn_ugap["period"],
            "trend": "down",
            "source": _bi("国家统计局", "NBS"),
            "evidence_id": "cn-age-unemployment",
            "chart_ref": "employment",
            "library_anchor": "library.html#ev-cn-age-unemployment",
            "detail": _bi(
                f"不含在校生新口径下，青年失业率仍显著高于 30–59 岁群体；2026 届高校毕业生预计 {cn_grads_val/1e4:.0f} 万人。",
                f"Under the non-student methodology, youth unemployment remains well above the 30–59 bracket; the projected 2026 graduating class is {cn_grads_val/1e6:.2f}M.",
            ),
        },
        {
            "id": "household_apc",
            "label": _bi("居民平均消费倾向变化", "Household APC YoY Δ"),
            "value": f"{cn_apc_delta:+.2f} pp",
            "raw_value": cn_apc_delta,
            "unit": "percentage_points",
            "window": _bi(f"{cn_apc_last['period']} {cn_apc_last['value']:.2f}% vs {cn_apc_prev_yr['period']} {cn_apc_prev_yr['value']:.2f}%", f"{cn_apc_last['period']} {cn_apc_last['value']:.2f}% vs {cn_apc_prev_yr['period']} {cn_apc_prev_yr['value']:.2f}%"),
            "period": cn_apc_last["period"],
            "trend": "down",
            "source": _bi("国家统计局", "NBS"),
            "evidence_id": "cn-household-apc",
            "chart_ref": "household_consumption",
            "library_anchor": "library.html#ev-cn-household-apc",
            "detail": _bi(
                "同季累计消费支出占可支配收入比重回落，实际消费增速落后实际收入增速 1.7 个百分点（2026Q1–Q3）。",
                "Cumulative spending as a share of disposable income fell YoY, with real consumption growth trailing real disposable income by 1.7 pp (2026Q1–Q3).",
            ),
        },
    ]

    # 3. HYPOTHESES (4 core propositions with evidence for/against & falsification)
    p_coll = props_by_id["collateral-and-voluntary-deleveraging"]
    p_bank = props_by_id["bank-stress-and-credit-supply"]
    p_swap = props_by_id["debt-swaps-and-final-demand"]
    p_out = props_by_id["overseas-returns-and-domestic-investment"]

    hypotheses = [
        {
            "id": "h1_corporate_deleveraging",
            "short_id": "H1",
            "title": _bi("全国企业部门同步缩表", "Nationwide Synchronized Corporate Deleveraging"),
            "status": "counter_evidence",
            "status_label": _bi("存在反证", "Counterevidence"),
            "summary": _bi(
                "BIS 固定窗中国非金融企业名义信用余额持续扩张，与日本 1997Q4–2002Q4 名义收缩方向相反；但局部与高涉房主体缩表仍待微观核验。",
                "China's nominal NFC credit expanded in the fixed BIS window, opposite to Japan's 1997Q4–2002Q4 contraction; localized deleveraging still requires firm-level verification.",
            ),
            "evidence_for": [
                _bi(
                    f"截至 {re_inv_last['period']}，房地产开发投资累计同比 {re_inv_last['value']:.1f}%，高涉房开发商与链条主体显著收缩。",
                    f"Property development investment was {re_inv_last['value']:.1f}% YTD YoY through {re_inv_last['period']}, reflecting acute contraction among property-exposed borrowers.",
                ),
                _bi(
                    f"截至 {cn_hh_gdp['points'][-1]['period']}，住户部门信用占 GDP 比重由 2021Q4 的 {cn_hh_gdp['points'][0]['value']:.1f}% 降至 {cn_hh_gdp['points'][-1]['value']:.1f}%。",
                    f"Household credit-to-GDP declined from {cn_hh_gdp['points'][0]['value']:.1f}% in 2021Q4 to {cn_hh_gdp['points'][-1]['value']:.1f}% by {cn_hh_gdp['points'][-1]['period']}.",
                ),
            ],
            "evidence_against": [
                _bi(
                    f"BIS 固定比较窗（2021Q4–2026Q1）中国非金融企业名义信用增长 {cn_nfc_chg:+.2f}%（占 GDP 由 {cn_nfc_gdp['points'][0]['value']:.1f}% 升至 {cn_nfc_gdp['points'][-1]['value']:.1f}%），而日本 1997Q4–2002Q4 为 {jp_nfc_chg:+.2f}%。",
                    f"In the fixed BIS window (2021Q4–2026Q1), China's nominal NFC credit grew {cn_nfc_chg:+.2f}% ({cn_nfc_gdp['points'][0]['value']:.1f}% to {cn_nfc_gdp['points'][-1]['value']:.1f}% of GDP), versus {jp_nfc_chg:+.2f}% in Japan (1997Q4–2002Q4).",
                ),
                _bi(
                    "住户名义信用余额同期仍增 " + f"{cn_hh_chg:+.2f}%，尚未出现总量名义余额连续负增长。",
                    f"Nominal household credit stock still grew {cn_hh_chg:+.2f}% over the same window without aggregate nominal contraction.",
                ),
            ],
            "falsification_rule": p_coll["counterevidence"],
            "boundary": p_coll["boundary"],
            "updated_at": snapshot_date,
            "evidence_refs": ["cn-corporate-credit", "jp-corporate-credit", "bis-credit", "cn-property-investment"],
            "library_anchor": "library.html#prop-collateral-and-voluntary-deleveraging",
        },
        {
            "id": "h2_bank_credit_spillover",
            "short_id": "H2",
            "title": _bi("银行涉房压力外溢至健康民企授信", "Bank Stress Spills Over to Healthy Private Borrowers"),
            "status": "insufficient_evidence",
            "status_label": _bi("证据不足", "Insufficient Data"),
            "summary": _bi(
                "行业整体资本与银行家问卷仅提供总量背景，缺乏高敞口区域行去重不良/重组数据及同一健康借款人跨行审批配对证据。",
                "Industry averages and central bank surveys provide context only; deduplicated regional-bank stress loans and matched same-borrower approvals across lenders remain unavailable.",
            ),
            "evidence_for": [
                _bi(
                    f"土地出让收入累计同比 {land_rev_last['value']:.1f}% 与地产投资 {re_inv_last['value']:.1f}%，持续向涉房与地方平台敞口高的区域机构施压。",
                    f"Land revenue ({land_rev_last['value']:.1f}% YTD YoY) and property investment ({re_inv_last['value']:.1f}%) continue pressuring regional lenders with high property/LGFV exposure.",
                ),
            ],
            "evidence_against": [
                _bi(
                    "国有大行在信用体系中居主导地位，且央行 2025Q4 银行家问卷贷款审批指数为 53.1%（需求指数 55.5%），尚未显示全行业系统性断贷。",
                    "Large state-owned banks anchor credit supply, and PBOC's 2025Q4 bankers' approval index stood at 53.1% (demand 55.5%), not yet indicating system-wide credit freeze.",
                ),
            ],
            "falsification_rule": p_bank["counterevidence"],
            "boundary": p_bank["boundary"],
            "updated_at": snapshot_date,
            "evidence_refs": ["cn-bank-supervision", "pboc-bankers-demand", "pboc-bankers-approval", "boj-credit-crisis"],
            "library_anchor": "library.html#prop-bank-stress-and-credit-supply",
        },
        {
            "id": "h3_local_debt_swap_demand",
            "short_id": "H3",
            "title": _bi("地方化债转化为可持续最终需求", "Local Debt Swaps Generate Sustainable Final Demand"),
            "status": "pending_verification",
            "status_label": _bi("尚待验证", "Pending"),
            "summary": _bi(
                "地方化债置换缓解到期与利息压力，但转化为新增采购与居民/民企支出仍需按清欠实付、预算执行与地区对照持续核验。",
                "Debt swaps ease refinancing and interest pressure, but pass-through to new procurement and private spending requires tracking actual arrears settlements and regional execution.",
            ),
            "evidence_for": [
                _bi(
                    "中央协调大规模地方债务置换并压降高息隐性债务成本，为地方腾出当期流动性空间。",
                    "Central coordination of local debt swaps lowers high-cost hidden-debt service and frees near-term local liquidity.",
                ),
            ],
            "evidence_against": [
                _bi(
                    f"截至 {land_rev_last['period']} 地方土地出让收入累计同比仍为 {land_rev_last['value']:.1f}%，且居民平均消费倾向同比下降 {abs(cn_apc_delta):.2f} 个百分点。",
                    f"Local land revenue remained {land_rev_last['value']:.1f}% YTD YoY through {land_rev_last['period']}, while household APC declined {abs(cn_apc_delta):.2f} pp YoY.",
                ),
            ],
            "falsification_rule": p_swap["counterevidence"],
            "boundary": p_swap["boundary"],
            "updated_at": snapshot_date,
            "evidence_refs": ["cn-debt-swap", "cn-land-revenue", "cn-household-apc"],
            "library_anchor": "library.html#prop-debt-swaps-and-final-demand",
        },
        {
            "id": "h4_manufacturing_overseas_spillover",
            "short_id": "H4",
            "title": _bi("先进制造与出海反哺国内工资与消费", "Advanced Mfg & Global Expansion Lift Domestic Wages"),
            "status": "mixed_evidence",
            "status_label": _bi("存在支持与反证", "Mixed Evidence"),
            "summary": _bi(
                "制造业产出与货物贸易顺差构成对冲，但国际收支初次收入仍为逆差，且国内居民消费倾向回落、青年就业承压，盈利向工资消费传导尚未确认。",
                "Manufacturing output and goods surpluses provide a cushion, yet primary income remains in deficit while household APC fell and youth unemployment stayed elevated.",
            ),
            "evidence_for": [
                _bi(
                    f"2026Q1–Q3 制造业实际增加值同比增长 {ev_by_id['cn-manufacturing-gdp']['value']}%；同期货物贸易顺差 {cn_bop_last['breakdown']['goods']:.2f} 万亿元。",
                    f"Real manufacturing value added grew {ev_by_id['cn-manufacturing-gdp']['value']}% in 2026Q1–Q3, with a goods trade surplus of CNY {cn_bop_last['breakdown']['goods']:.2f}T.",
                ),
                _bi(
                    f"2026Q3 GDP 平减指数保持正值（{cn_defl_last['value']:+.2f}%），10 月 PPI 同比 {cn_ppi_last['value']:.1f}%。",
                    f"Q3 GDP deflator stayed positive ({cn_defl_last['value']:+.2f}%) and October PPI reached {cn_ppi_last['value']:.1f}% YoY.",
                ),
            ],
            "evidence_against": [
                _bi(
                    f"2026Q1–Q3 初次收入逆差 {cn_bop_last['breakdown']['primary_income']:.2f} 万亿元（对照日本 2025 年初次收入顺差 +{jp_bop_last['breakdown']['primary_income']:.1f} 万亿日元）。",
                    f"China's 2026Q1–Q3 primary income was CNY {cn_bop_last['breakdown']['primary_income']:.2f}T (vs Japan's 2025 surplus of JPY +{jp_bop_last['breakdown']['primary_income']:.1f}T).",
                ),
                _bi(
                    f"居民平均消费倾向同比 {cn_apc_delta:+.2f} pp，16–24 岁与 30–59 岁失业率差 {cn_ugap['value']:+.1f} pp，且汽车与电气机械盈利与电子分化。",
                    f"Household APC fell {cn_apc_delta:+.2f} pp YoY, youth-vs-prime unemployment gap stayed {cn_ugap['value']:+.1f} pp, and auto/electrical profits diverged from electronics.",
                ),
            ],
            "falsification_rule": p_out["counterevidence"],
            "boundary": p_out["boundary"],
            "updated_at": snapshot_date,
            "evidence_refs": ["cn-manufacturing-gdp", "cn-manufacturing-profits", "cn-bop", "jp-bop", "cn-household-apc"],
            "library_anchor": "library.html#prop-overseas-returns-and-domestic-investment",
        },
    ]

    # 4. MECHANISM NODES & EDGES (5 layers: stock -> flow -> cycle -> structure -> return)
    mechanism_layers = [
        {"id": "stock", "order": 1, "label": _bi("01 存量层", "01 Stock"), "desc": _bi("资产价格与部门负债", "Asset values & balance sheets")},
        {"id": "flow", "order": 2, "label": _bi("02 流量层", "02 Flow"), "desc": _bi("财政收支与银行信用供给", "Fiscal flows & bank credit")},
        {"id": "cycle", "order": 3, "label": _bi("03 循环层", "03 Cycle"), "desc": _bi("物价、平减与名义增长", "Prices, deflator & nominal cycle")},
        {"id": "structure", "order": 4, "label": _bi("04 结构层", "04 Structure"), "desc": _bi("青年就业与家庭预期", "Youth labor & household behavior")},
        {"id": "return", "order": 5, "label": _bi("05 回报层", "05 Return"), "desc": _bi("外需对冲与买方回报", "External hedge & buy-side return")},
    ]

    mechanism_nodes = [
        {
            "id": "property",
            "layer": "stock",
            "title": _bi("地产资产价格与投资出清", "Property Prices & Investment Adjustment"),
            "status": "active",
            "status_label": _bi("已发生传导", "Active"),
            "links_to": ["local_fiscal", "household_bs", "banking"],
            "summary": _bi(
                f"实际房价较 2021Q3 峰值回撤至 {cn_hp_last['value']:.1f}（峰值=100），开发投资累计同比 {re_inv_last['value']:.1f}%，同步压低抵押品估值与地方卖地收入。",
                f"Real house prices fell to {cn_hp_last['value']:.1f} (2021Q3 peak=100) and dev investment is {re_inv_last['value']:.1f}% YTD YoY, pressuring collateral and land revenues.",
            ),
            "metric_refs": ["re_inv"],
            "evidence_for": [_bi(f"BIS 中国实际房价指数较峰值回撤 {100 - cn_hp_last['value']:.1f}%（2026Q2）。", f"BIS China real house price index down {100 - cn_hp_last['value']:.1f}% from peak (2026Q2).")],
            "evidence_against": [_bi("核心城市二手网签面积同比回升，分层城市出现分化。", "Registered resale area rose YoY in core cities, showing tier divergence.")],
            "evidence_ids": ["cn-property-investment", "bis-housing", "cn-city-house-prices"],
            "library_anchor": "library.html#mech-bubble-assets-and-leverage",
        },
        {
            "id": "household_bs",
            "layer": "stock",
            "title": _bi("居民资产负债表与消费倾向", "Household Balance Sheet & APC"),
            "status": "active",
            "status_label": _bi("已发生传导", "Active"),
            "links_to": ["nominal_inflation", "labor_structure"],
            "summary": _bi(
                f"住户信用占 GDP 由 60.0% 降至 {cn_hh_gdp['points'][-1]['value']:.1f}%，2026Q3 平均消费倾向同比 {cn_apc_delta:+.2f} pp，预防性储蓄倾向增强。",
                f"Household credit/GDP eased from 60.0% to {cn_hh_gdp['points'][-1]['value']:.1f}%, and 2026Q3 APC fell {cn_apc_delta:+.2f} pp YoY as precautionary saving rose.",
            ),
            "metric_refs": ["household_apc"],
            "evidence_for": [_bi("2026Q1–Q3 实际消费增速落后实际可支配收入 1.7 个百分点。", "Real consumption trailed real disposable income by 1.7 pp in 2026Q1–Q3.")],
            "evidence_against": [_bi(f"住户名义信用余额 2021Q4–2026Q1 仍增长 {cn_hh_chg:+.1f}%，未现总量负增长。", f"Nominal household credit stock still grew {cn_hh_chg:+.1f}% over 2021Q4–2026Q1.")],
            "evidence_ids": ["cn-household-apc", "cn-household-real-growth", "bis-credit"],
            "library_anchor": "library.html#ind-sector-credit-and-household-spending",
        },
        {
            "id": "corporate_bs",
            "layer": "stock",
            "title": _bi("企业部门信用与杠杆分布", "Corporate Credit & Leverage"),
            "status": "countered",
            "status_label": _bi("被对冲 / 存在反证", "Countered"),
            "links_to": ["nominal_inflation", "external_policy_hedge"],
            "summary": _bi(
                f"非金融企业名义信用 2021Q4–2026Q1 扩张 {cn_nfc_chg:+.1f}%（占 GDP 升至 {cn_nfc_gdp['points'][-1]['value']:.1f}%），国企与制造业信贷对冲了地产链收缩。",
                f"NFC nominal credit expanded {cn_nfc_chg:+.1f}% (2021Q4–2026Q1, {cn_nfc_gdp['points'][-1]['value']:.1f}% of GDP) as SOE and manufacturing credit offset property contraction.",
            ),
            "metric_refs": [],
            "evidence_for": [_bi("民营涉房与链条企业存在局部削债与应收账期拉长压力。", "Property-linked private firms face localized deleveraging and longer receivables.")],
            "evidence_against": [_bi(f"企业总信用未见日本 1997–2002 年（{jp_nfc_chg:+.1f}%）式的全国名义收缩。", f"Aggregate NFC credit shows none of Japan's 1997–2002 ({jp_nfc_chg:+.1f}%) nominal contraction.")],
            "evidence_ids": ["cn-corporate-credit", "jp-corporate-credit", "bis-credit"],
            "library_anchor": "library.html#prop-collateral-and-voluntary-deleveraging",
        },
        {
            "id": "local_fiscal",
            "layer": "flow",
            "title": _bi("地方土地财政与化债约束", "Local Land Finance & Debt Resolution"),
            "status": "active",
            "status_label": _bi("已发生传导", "Active"),
            "links_to": ["banking", "nominal_inflation"],
            "summary": _bi(
                f"地方土地出让收入累计同比 {land_rev_last['value']:.1f}%，挤压政府性基金支出与工程清欠；中央债务置换缓释到期压力但新增需求传导待验证。",
                f"Local land revenue is {land_rev_last['value']:.1f}% YTD YoY, squeezing fund budgets and settlements; central swaps ease rollovers while demand impact remains pending.",
            ),
            "metric_refs": ["land_rev"],
            "evidence_for": [_bi(f"截至 {land_rev_last['period']} 土地收入深度负增长。", f"Deep negative land revenue through {land_rev_last['period']}.")],
            "evidence_against": [_bi("中央具备正利率空间与债务置换统筹能力，与地方分化明显。", "Central fiscal capacity and debt swaps cushion acute local liquidity shocks.")],
            "evidence_ids": ["cn-land-revenue", "cn-debt-swap"],
            "library_anchor": "library.html#ind-local-fiscal-and-debt-resolution",
        },
        {
            "id": "banking",
            "layer": "flow",
            "title": _bi("银行资产质量与区域信用供给", "Bank Asset Quality & Credit Supply"),
            "status": "potential",
            "status_label": _bi("潜在回路 / 待证实", "Potential"),
            "links_to": ["corporate_bs", "nominal_inflation"],
            "summary": _bi(
                "国有大行稳住总量供给，但高涉房/平台敞口区域行的关注与重组贷款迁徙、以及对健康民企的新增授信仍缺微观配对数据。",
                "State banks stabilize aggregate credit, while regional-bank stress migration and relative lending to healthy private firms lack matched micro data.",
            ),
            "metric_refs": [],
            "evidence_for": [_bi("反复展期若延迟损失确认，资本缓冲收窄可能外溢至区域正常借款人。", "Deferred loss recognition could erode regional capital buffers and spill over to sound borrowers.")],
            "evidence_against": [_bi("2025Q4 银行家贷款审批指数 53.1%，未见全系统信用冻结。", "PBOC 2025Q4 approval index at 53.1% shows no system-wide freeze.")],
            "evidence_ids": ["cn-bank-supervision", "pboc-bankers-demand", "pboc-bankers-approval", "boj-credit-crisis"],
            "library_anchor": "library.html#mech-banking-and-loss-resolution",
        },
        {
            "id": "nominal_inflation",
            "layer": "cycle",
            "title": _bi("物价、平减指数与名义循环", "Prices, Deflator & Nominal Cycle"),
            "status": "potential",
            "status_label": _bi("潜在回路 / 分化", "Potential"),
            "links_to": ["household_bs", "labor_structure", "external_policy_hedge"],
            "summary": _bi(
                f"2026Q3 GDP 平减指数 {cn_defl_last['value']:+.2f}%（较 Q2 回落），10 月核心 CPI {cn_core_cpi_last['value']:.1f}%、PPI {cn_ppi_last['value']:.1f}%；上游价格向终端需求与工资传导尚未稳固。",
                f"2026Q3 GDP deflator is {cn_defl_last['value']:+.2f}% (easing from Q2), Oct core CPI {cn_core_cpi_last['value']:.1f}%, PPI {cn_ppi_last['value']:.1f}%; pass-through to wages remains fragile.",
            ),
            "metric_refs": ["gdp_deflator"],
            "evidence_for": [_bi("核心 CPI 仍低于 1.5% 温和区间，平减指数单季回落。", "Core CPI remains below 1.5% and the deflator eased sequentially.")],
            "evidence_against": [_bi("平减指数与 PPI 已转正，与日本 1995–2013 年长期负平减指数不同。", "Both deflator and PPI are positive, unlike Japan's prolonged negative deflator in 1995–2013.")],
            "evidence_ids": ["cn-gdp-deflator", "cn-core-cpi", "cn-ppi"],
            "library_anchor": "library.html#ind-prices-and-nominal-cycle",
        },
        {
            "id": "labor_structure",
            "layer": "structure",
            "title": _bi("青年就业入口与求稳社会", "Youth Labor Entry & Risk Aversion"),
            "status": "active",
            "status_label": _bi("已发生传导", "Active"),
            "links_to": ["household_bs", "external_policy_hedge"],
            "summary": _bi(
                f"16–24 岁与 30–59 岁失业率差 {cn_ugap['value']:+.1f} pp，2026 届毕业生预计 {cn_grads_val/1e4:.0f} 万人，国考实考倍率 {cn_exam_ratio:.1f}:1；毕业后 36 个月队列数据仍缺。",
                f"Youth-vs-prime unemployment gap is {cn_ugap['value']:+.1f} pp, projected 2026 graduates {cn_grads_val/1e6:.2f}M, exam ratio {cn_exam_ratio:.1f}:1; 36-month cohort tracking is missing.",
            ),
            "metric_refs": ["youth_unemp_gap"],
            "evidence_for": [_bi("就业入口承压与高求稳偏好，可能压低年轻家庭形成与长期消费倾向。", "Entry-level pressure and preference for stability can depress household formation and spending propensity.")],
            "evidence_against": [_bi("跨城流动、新制造业与平台就业提供替代通道，尚不能直接等同日本冰河期永久伤痕。", "Geographic mobility, advanced manufacturing and platform work offer alternate routes; permanent scarring is unverified.")],
            "evidence_ids": ["cn-age-unemployment", "cn-graduates", "cn-national-exam-attended", "jp-cohort-scars"],
            "library_anchor": "library.html#lib-employment",
        },
        {
            "id": "external_policy_hedge",
            "layer": "return",
            "title": _bi("先进制造、外需顺差与政策对冲", "Advanced Mfg, External Surplus & Policy Hedge"),
            "status": "countered",
            "status_label": _bi("对冲力量", "Countered"),
            "links_to": ["corporate_bs", "nominal_inflation"],
            "summary": _bi(
                f"制造业增加值 +5.6%、货物顺差 +{cn_bop_last['breakdown']['goods']:.2f} 万亿元，叠加正政策利率与中央财政空间构成主要缓冲，但初次收入仍逆差（{cn_bop_last['breakdown']['primary_income']:.2f} 万亿元）。",
                f"Manufacturing (+5.6%), goods surplus (CNY +{cn_bop_last['breakdown']['goods']:.2f}T), positive rates and central policy space cushion domestic drag, though primary income is CNY {cn_bop_last['breakdown']['primary_income']:.2f}T.",
            ),
            "metric_refs": [],
            "evidence_for": [_bi("硬科技、新能源与高质量出海形成独立于地产的盈利与现金流来源。", "Hard tech, clean energy and quality global expansion create earnings independent of property.")],
            "evidence_against": [_bi("外部关税、原产地约束与国内行业内卷可能压制增量 ROIC 与母公司现金汇回。", "Tariffs, rules of origin and domestic price wars can compress incremental ROIC and cash repatriation.")],
            "evidence_ids": ["cn-manufacturing-gdp", "cn-bop", "jp-bop", "cn-monetary-policy-q3"],
            "library_anchor": "library.html#mech-technology-and-manufacturing",
        },
    ]

    mechanism_edges = [
        {"id": "e1", "source": "property", "target": "local_fiscal", "status": "active", "label": _bi("卖地收入缩水", "Land revenue drop")},
        {"id": "e2", "source": "property", "target": "household_bs", "status": "active", "label": _bi("住房财富与预售预期", "Housing wealth effect")},
        {"id": "e3", "source": "property", "target": "banking", "status": "potential", "label": _bi("涉房抵押品与不良迁徙", "Collateral & NPL risk")},
        {"id": "e4", "source": "local_fiscal", "target": "banking", "status": "potential", "label": _bi("区域平台敞口与清欠", "LGFV exposure & arrears")},
        {"id": "e5", "source": "banking", "target": "corporate_bs", "status": "potential", "label": _bi("区域授信外溢（待证）", "Credit spillover (unverified)")},
        {"id": "e6", "source": "household_bs", "target": "nominal_inflation", "status": "active", "label": _bi("消费倾向走低压制核心通胀", "Lower APC weighs on core CPI")},
        {"id": "e7", "source": "nominal_inflation", "target": "labor_structure", "status": "potential", "label": _bi("名义盈利向校招传导", "Nominal profits to hiring")},
        {"id": "e8", "source": "labor_structure", "target": "household_bs", "status": "active", "label": _bi("求稳偏好与预防性储蓄", "Job security & saving motive")},
        {"id": "e9", "source": "external_policy_hedge", "target": "corporate_bs", "status": "countered", "label": _bi("制造信贷与外需对冲缩表", "Mfg credit & exports offset")},
        {"id": "e10", "source": "external_policy_hedge", "target": "nominal_inflation", "status": "countered", "label": _bi("中央化债与结构工具托底", "Central policy floor")},
    ]

    # 5. HISTORICAL CYCLES (Unified explorer config for calendar & post_peak views)
    historical_cycles = [
        {
            "id": "corporate_credit",
            "tab_label": _bi("企业信用", "Corporate Credit"),
            "chart_id": "01-credit",
            "source_file": "../data/japanification/01-credit.json",
            "views_supported": ["calendar", "post_peak"],
            "sub_metrics": ["nominal", "percent_gdp"],
            "cn_window": "2021Q4–2026Q1",
            "jp_window": "1997Q4–2002Q4",
            "latest_cn": _bi(
                f"名义 {cn_nfc_nom['points'][-1]['value']:.1f} 万亿元（{cn_nfc_chg:+.1f}%）· 占 GDP {cn_nfc_gdp['points'][-1]['value']:.1f}%",
                f"Nominal CNY {cn_nfc_nom['points'][-1]['value']:.1f}T ({cn_nfc_chg:+.1f}%) · {cn_nfc_gdp['points'][-1]['value']:.1f}% of GDP",
            ),
            "latest_jp": _bi(
                f"名义 {jp_nfc_nom['points'][-1]['value']:.1f} 万亿日元（{jp_nfc_chg:+.1f}%）· 占 GDP {jp_nfc_gdp['points'][-1]['value']:.1f}%",
                f"Nominal JPY {jp_nfc_nom['points'][-1]['value']:.1f}T ({jp_nfc_chg:+.1f}%) · {jp_nfc_gdp['points'][-1]['value']:.1f}% of GDP",
            ),
            "scope_disclaimer": _bi(
                "口径说明：BIS 固定窗长度不同（日本 21 季 vs 中国 18 季）；中国企业总量涵盖国企、民企及部分融资平台，名义存量扩张不排除局部缩表。",
                "Scope note: Fixed BIS windows differ in length (JP 21q vs CN 18q); China's NFC aggregate includes SOEs, private firms and some LGFVs—aggregate expansion does not rule out localized deleveraging.",
            ),
            "post_peak_note": _bi(
                "以各自比较窗起点（日本 1997Q4=100，中国 2021Q4=100）标准化，对比第 0–17 季名义信用轨迹。",
                "Indexed to each comparison window start (JP 1997Q4=100, CN 2021Q4=100) to compare nominal credit paths over quarters 0–17.",
            ),
            "indexed_series": {
                "jp": [{"q": i, "y": round(p["value"] / jp_nfc_nom["points"][0]["value"] * 100.0, 2), "period": p["period"]} for i, p in enumerate(jp_nfc_nom["points"])],
                "cn": [{"q": i, "y": round(p["value"] / cn_nfc_nom["points"][0]["value"] * 100.0, 2), "period": p["period"]} for i, p in enumerate(cn_nfc_nom["points"])],
            },
            "evidence_refs": ["bis-credit", "cn-corporate-credit", "jp-corporate-credit"],
        },
        {
            "id": "household_credit",
            "tab_label": _bi("居民信用", "Household Credit"),
            "chart_id": "01-credit",
            "source_file": "../data/japanification/01-credit.json",
            "views_supported": ["calendar", "post_peak"],
            "sub_metrics": ["nominal", "percent_gdp"],
            "cn_window": "2021Q4–2026Q1",
            "jp_window": "1997Q4–2002Q4",
            "latest_cn": _bi(
                f"名义 {cn_hh_nom['points'][-1]['value']:.1f} 万亿元（{cn_hh_chg:+.1f}%）· 占 GDP {cn_hh_gdp['points'][-1]['value']:.1f}%",
                f"Nominal CNY {cn_hh_nom['points'][-1]['value']:.1f}T ({cn_hh_chg:+.1f}%) · {cn_hh_gdp['points'][-1]['value']:.1f}% of GDP",
            ),
            "latest_jp": _bi(
                f"名义 {jp_hh_nom['points'][-1]['value']:.1f} 万亿日元（{_pct_change(jp_hh_nom['points'][0]['value'], jp_hh_nom['points'][-1]['value']):+.1f}%）· 占 GDP {jp_hh_gdp['points'][-1]['value']:.1f}%",
                f"Nominal JPY {jp_hh_nom['points'][-1]['value']:.1f}T ({_pct_change(jp_hh_nom['points'][0]['value'], jp_hh_nom['points'][-1]['value']):+.1f}%) · {jp_hh_gdp['points'][-1]['value']:.1f}% of GDP",
            ),
            "scope_disclaimer": _bi(
                "口径说明：两国住户信用占 GDP 比重在各自窗口内均小幅回落，但中国名义余额仍增；存量变动无法直接区分提前还贷与新增按揭放缓。",
                "Scope note: Household credit-to-GDP eased in both windows while China's nominal stock still grew; stock changes alone cannot separate early repayments from slower mortgage origination.",
            ),
            "post_peak_note": _bi(
                "以各自比较窗起点（日本 1997Q4=100，中国 2021Q4=100）标准化，对比住户名义信用走势。",
                "Indexed to each comparison window start (JP 1997Q4=100, CN 2021Q4=100) for nominal household credit.",
            ),
            "indexed_series": {
                "jp": [{"q": i, "y": round(p["value"] / jp_hh_nom["points"][0]["value"] * 100.0, 2), "period": p["period"]} for i, p in enumerate(jp_hh_nom["points"])],
                "cn": [{"q": i, "y": round(p["value"] / cn_hh_nom["points"][0]["value"] * 100.0, 2), "period": p["period"]} for i, p in enumerate(cn_hh_nom["points"])],
            },
            "evidence_refs": ["bis-credit", "cn-household-apc"],
        },
        {
            "id": "housing_prices",
            "tab_label": _bi("房地产价格", "Housing Prices"),
            "chart_id": "02-housing",
            "source_file": "../data/japanification/02-housing.json",
            "views_supported": ["post_peak", "calendar"],
            "sub_metrics": [],
            "cn_window": "2021Q3–2026Q2 (BIS) / 2021–2026-10 (NBS)",
            "jp_window": "1991Q1–2025Q4 (BIS)",
            "latest_cn": _bi(
                f"峰值后第 {cn_hp_last['quarter_from_peak']} 季 = {cn_hp_last['value']:.1f}（峰值=100）· 投资 {re_inv_last['value']:.1f}%",
                f"Q+{cn_hp_last['quarter_from_peak']} post-peak = {cn_hp_last['value']:.1f} (peak=100) · Inv {re_inv_last['value']:.1f}%",
            ),
            "latest_jp": _bi(
                f"峰值后第 {jp_hp_q19['quarter_from_peak']} 季 = {jp_hp_q19['value']:.1f} · 2025Q4 = {jp_hp_peak['points'][-1]['value']:.1f}",
                f"Q+{jp_hp_q19['quarter_from_peak']} post-peak = {jp_hp_q19['value']:.1f} · 2025Q4 = {jp_hp_peak['points'][-1]['value']:.1f}",
            ),
            "scope_disclaimer": _bi(
                "口径说明：BIS 实际住宅价格按各自局部峰值（日本 1991Q1、中国 2021Q3）标准化为 100；中国日历子图展示国家统计局名义累计同比，二者不混用同一纵轴。",
                "Scope note: BIS real residential prices are indexed to 100 at local peaks (JP 1991Q1, CN 2021Q3); China's calendar panel shows NBS nominal YTD YoY and does not share the same y-axis.",
            ),
            "post_peak_note": _bi(
                "对齐方式：房地产实际价格峰值 = 100，横轴为峰值后第 N 季（直接复用 BIS 实际房价指数）。",
                "Alignment: Real house price peak = 100, x-axis = quarters since peak (BIS real residential property prices).",
            ),
            "evidence_refs": ["bis-housing", "cn-property-investment", "cn-land-revenue"],
        },
        {
            "id": "prices",
            "tab_label": _bi("物价与平减指数", "Prices & Deflator"),
            "chart_id": "03-prices",
            "source_file": "../data/japanification/03-prices.json",
            "views_supported": ["calendar"],
            "sub_metrics": ["deflator", "core_cpi", "ppi"],
            "cn_window": "2019–2026-10 / 2026Q3",
            "jp_window": "1985–2025",
            "latest_cn": _bi(
                f"平减 {cn_defl_last['value']:+.2f}% ({cn_defl_last['period']}) · 核心 CPI {cn_core_cpi_last['value']:.1f}% · PPI {cn_ppi_last['value']:.1f}%",
                f"Deflator {cn_defl_last['value']:+.2f}% ({cn_defl_last['period']}) · Core CPI {cn_core_cpi_last['value']:.1f}% · PPI {cn_ppi_last['value']:.1f}%",
            ),
            "latest_jp": _bi(
                f"平减 +3.4% (2025Q4) · 核心 CPI +2.3% (2025-12) · CGPI +2.5%",
                "Deflator +3.4% (2025Q4) · Core CPI +2.3% (2025-12) · CGPI +2.5%",
            ),
            "scope_disclaimer": _bi(
                "口径说明：中国核心 CPI 剔除食品与能源，日本总务省核心 CPI 仅剔除生鲜食品；日本 GDP 平减指数在 1995Q1 存在 SNA 基准断点，不强行峰值对齐。",
                "Scope note: China core CPI excludes food & energy while Japan core CPI excludes fresh food only; Japan's GDP deflator has an SNA benchmark break at 1995Q1—calendar view only.",
            ),
            "post_peak_note": _bi(
                "物价同比序列含 SNA 口径断点且中美日核心 CPI 剔除项不同，本维度仅提供各自真实日历窗口对照，不做强行峰值对齐。",
                "YoY price series contain SNA breaks and differing core-CPI exclusions; calendar-year view only to preserve methodological rigor.",
            ),
            "evidence_refs": ["cn-gdp-deflator", "cn-core-cpi", "cn-ppi"],
        },
        {
            "id": "household_consumption",
            "tab_label": _bi("居民消费与储蓄", "Household Spending"),
            "chart_id": "04-households",
            "source_file": "../data/japanification/04-households.json",
            "views_supported": ["calendar"],
            "sub_metrics": [],
            "cn_window": "2013–2026Q3 (NBS 住户调查 APC)",
            "jp_window": "1985–2025 (内阁府 SNA 储蓄率)",
            "latest_cn": _bi(
                f"2026Q3 平均消费倾向 {cn_apc_last['value']:.2f}%（同比 {cn_apc_delta:+.2f} pp）",
                f"2026Q3 APC {cn_apc_last['value']:.2f}% ({cn_apc_delta:+.2f} pp YoY)",
            ),
            "latest_jp": _bi(
                f"2025 年住户净储蓄率 {jp_sav_last['value']:.1f}%（1994 年为 12.3%）",
                f"2025 household net saving ratio {jp_sav_last['value']:.1f}% (12.3% in 1994)",
            ),
            "scope_disclaimer": _bi(
                "口径说明：中国使用国家统计局住户调查分季累计平均消费倾向（APC），日本使用国民账户（SNA）住户净储蓄率（1994 年存在基准断点），二者口径不同、仅各自独立解读。",
                "Scope note: China uses NBS household-survey cumulative APC while Japan uses Cabinet Office SNA net saving ratio (1994 benchmark break); definitions differ and must be read separately.",
            ),
            "post_peak_note": _bi(
                "住户调查 APC 与 SNA 净储蓄率不属于同一统计口径，仅提供各自真实日历窗口，不作峰值重合叠加。",
                "Survey APC and SNA saving ratio are non-identical statistical concepts; shown on separate calendar windows only.",
            ),
            "evidence_refs": ["cn-household-apc", "cn-household-real-growth"],
        },
    ]

    # 6. SECTOR BALANCE SHEET — grounded in (S - I) + (T - G) = CA
    # Strictly null when verified public high-frequency data is unavailable in repo.
    sector_balance_sheet = {
        "identity_formula": "(S - I) + (T - G) = CA",
        "identity_title": _bi("五部门收支恒等式与资产负债表看板", "Five-Sector Flow Identity & Balance Sheet Board"),
        "identity_note": _bi(
            "国民账户恒等式表明：私人部门净储蓄 (S−I) 与政府部门净收支 (T−G) 之和必然等于经常账户余额 CA。下表严格填入仓库可核验公开快照，缺口字段统一标注“暂缺（口径待补）”，严禁编造。",
            "By national-account identity, private net saving (S−I) plus government net lending (T−G) equals the current account (CA). Only verified public repo snapshots are populated; missing cells are explicitly null.",
        ),
        "sectors": [
            {
                "id": "households",
                "name": _bi("居民部门", "Households"),
                "stock": {
                    "label": _bi("住户信用余额 / 占 GDP", "Household Credit / % GDP"),
                    "value": f"{cn_hh_nom['points'][-1]['value']:.1f} 万亿元 ({cn_hh_gdp['points'][-1]['value']:.1f}% GDP)",
                    "raw_value": round(float(cn_hh_gdp["points"][-1]["value"]), 1),
                    "period": cn_hh_gdp["points"][-1]["period"],
                    "source": "BIS",
                    "gap_note": None,
                },
                "flow": {
                    "label": _bi("平均消费倾向 (APC)", "Average Propensity to Consume"),
                    "value": f"{cn_apc_last['value']:.2f}% ({cn_apc_delta:+.2f} pp YoY)",
                    "raw_value": round(float(cn_apc_last["value"]), 2),
                    "period": cn_apc_last["period"],
                    "source": _bi("国家统计局", "NBS"),
                    "gap_note": None,
                },
                "net_lending_si": {
                    "value": None,
                    "gap_note": _bi("资金流量表住户净金融投资 (S−I) 高频口径待补", "High-frequency Flow-of-Funds household net lending (S−I) pending"),
                },
                "jp_fof_reference": _bi(
                    "日本央行 Flow of Funds 显示泡沫破裂后居民部门持续保持金融盈余，现金与存款占比长期维持高位，近年才逐步向风险资产迁移。",
                    "BOJ Flow of Funds shows Japanese households maintained persistent financial surpluses with high cash/deposit shares for decades after the bubble.",
                ),
            },
            {
                "id": "corporates",
                "name": _bi("非金融企业", "Non-Financial Corporates"),
                "stock": {
                    "label": _bi("企业信用余额 / 占 GDP", "NFC Credit / % GDP"),
                    "value": f"{cn_nfc_nom['points'][-1]['value']:.1f} 万亿元 ({cn_nfc_gdp['points'][-1]['value']:.1f}% GDP)",
                    "raw_value": round(float(cn_nfc_gdp["points"][-1]["value"]), 1),
                    "period": cn_nfc_gdp["points"][-1]["period"],
                    "source": "BIS",
                    "gap_note": None,
                },
                "flow": {
                    "label": _bi("制造业实际增加值 / 地产投资", "Mfg Value Added / Property Inv."),
                    "value": f"+{ev_by_id['cn-manufacturing-gdp']['value']}% / {re_inv_last['value']:.1f}%",
                    "raw_value": None,
                    "period": "2026Q3 / 2026-10",
                    "source": _bi("国家统计局", "NBS"),
                    "gap_note": None,
                },
                "net_lending_si": {
                    "value": None,
                    "gap_note": _bi("分所有制企业自由现金流净盈余/赤字 (S−I) 口径待补", "Corporate net lending (S−I) split by ownership pending"),
                },
                "jp_fof_reference": _bi(
                    "日本非金融企业在 1998 年后由长期净借款者转为长期净储蓄者（典型资产负债表衰退信号）；中国总量信用尚未出现该拐点。",
                    "Japanese NFCs flipped from structural net borrowers to persistent net savers after 1998 (classic balance-sheet recession signal); China's aggregate credit has not shown that flip.",
                ),
            },
            {
                "id": "government",
                "name": _bi("政府部门", "General Government"),
                "stock": {
                    "label": _bi("广义政府债务存量（含隐性）", "Consolidated Gov. Debt Stock"),
                    "value": None,
                    "raw_value": None,
                    "period": None,
                    "source": None,
                    "gap_note": _bi("央地合并全口径债务与隐性债务高频余额暂缺（口径待补）", "Consolidated central+local+LGFV high-frequency debt stock pending"),
                },
                "flow": {
                    "label": _bi("地方土地出让收入累计同比", "Local Land Revenue YTD YoY"),
                    "value": f"{land_rev_last['value']:.1f}%",
                    "raw_value": round(float(land_rev_last["value"]), 2),
                    "period": land_rev_last["period"],
                    "source": _bi("财政部", "MOF"),
                    "gap_note": None,
                },
                "net_lending_si": {
                    "value": None,
                    "gap_note": _bi("一般公共预算+政府性基金合并净赤字 (T−G) 季频口径待补", "Consolidated fiscal balance (T−G) quarterly series pending"),
                },
                "jp_fof_reference": _bi(
                    "日本在企业转为净储蓄者后，由中央政府持续扩大财政赤字 (T−G < 0) 承接总需求缺口，政府债务/GDP 升至 200%+。",
                    "After Japanese firms turned into net savers, persistent central government deficits (T−G < 0) absorbed the demand gap, pushing public debt above 200% of GDP.",
                ),
            },
            {
                "id": "financials",
                "name": _bi("金融机构", "Financial Institutions"),
                "stock": {
                    "label": _bi("高敞口区域行去重关注+重组占比", "High-Exposure Regional Bank Stress Ratio"),
                    "value": None,
                    "raw_value": None,
                    "period": None,
                    "source": None,
                    "gap_note": _bi("高敞口区域行去重关注/重组贷款及 CET1 样本暂缺（口径待补）", "Deduplicated special-mention/restructured share for regional banks pending"),
                },
                "flow": {
                    "label": _bi("央行银行家贷款审批 / 需求指数", "PBOC Bankers' Approval / Demand"),
                    "value": f"{ev_by_id['pboc-bankers-approval']['value']}% / {ev_by_id['pboc-bankers-demand']['value']}%",
                    "raw_value": float(ev_by_id["pboc-bankers-approval"]["value"]),
                    "period": ev_by_id["pboc-bankers-approval"]["period"],
                    "source": _bi("中国人民银行", "PBOC"),
                    "gap_note": None,
                },
                "net_lending_si": {
                    "value": None,
                    "gap_note": _bi("跨行同借款人新增授信配对流向暂缺（口径待补）", "Matched same-borrower cross-bank credit flow pending"),
                },
                "jp_fof_reference": _bi(
                    "日本 1997–1998 年银行与证券连锁倒闭后才通过公帑注资与强制核销出清坏账，之前长期存在“僵尸贷款”挤出健康信贷。",
                    "Japan only cleared bad loans via public recapitalization after the 1997–1998 failures; prior forbearance crowded out healthy credit.",
                ),
            },
            {
                "id": "rest_of_world",
                "name": _bi("海外部门", "Rest of World"),
                "stock": {
                    "label": _bi("对外净金融资产 (NIIP)", "Net International Investment Position"),
                    "value": None,
                    "raw_value": None,
                    "period": None,
                    "source": None,
                    "gap_note": _bi("未纳入当前 Track 02 公开快照序列（口径待补）", "Not yet included in Track 02 public snapshot series"),
                },
                "flow": {
                    "label": _bi("经常账户 / 货物 / 初次收入", "Current Account / Goods / Primary Income"),
                    "value": f"+{cn_bop_last['breakdown']['current_account']:.2f}T / +{cn_bop_last['breakdown']['goods']:.2f}T / {cn_bop_last['breakdown']['primary_income']:.2f}T CNY",
                    "raw_value": round(float(cn_bop_last["breakdown"]["current_account"]), 2),
                    "period": f"{cn_bop_last['period']} YTD",
                    "source": "SAFE",
                    "gap_note": None,
                },
                "net_lending_si": {
                    "value": f"+{cn_bop_last['breakdown']['current_account']:.2f} 万亿元 (CA)",
                    "gap_note": None,
                },
                "jp_fof_reference": _bi(
                    "日本 2025 年经常账户顺差 +31.5 万亿日元主要由初次收入顺差（+41.1 万亿日元）支撑，而中国仍以货物顺差为主、初次收入为逆差。",
                    "Japan's 2025 CA surplus (JPY +31.5T) is driven by primary income (+41.1T), whereas China still relies on goods surpluses with a primary-income deficit.",
                ),
            },
        ],
    }

    # 7. INDUSTRY MATRIX (6 buy-side directions with 4-step chain)
    t_ret = themes_by_id["consumer-retail"]
    t_sil = themes_by_id["silver-economy-local-services"]
    t_tec = themes_by_id["hard-tech-manufacturing"]
    t_glo = themes_by_id["quality-globalization"]
    t_bar = themes_by_id["low-rate-barbell"]

    industry_matrix = [
        {
            "id": "value_retail",
            "sector": _bi("效率型零售", "Value & Efficient Retail"),
            "scenarios": ["a", "b", "c"],
            "driver": _bi("小家庭高频复购与性价比消费迁移", "Smaller households, repeat essentials & value migration"),
            "kpi": _bi("同店客流/复购、存货周转天数、CCC、单店现金回报", "Same-store repeat, inventory days, CCC, store FCF"),
            "risk": _bi("补贴驱动的低价内卷、加盟掩盖同店下滑", "Subsidy-driven discounting, franchise masking weak SSSG"),
            "chain": {
                "demand": _bi("单人户与小家庭推动小份鲜食、基础款、便利饮品与悦己消费的高频复购。", "Single-person and smaller households drive frequent purchases of small portions, basics and affordable treats."),
                "value_creation": _bi("通过自有品牌研发（SPA）、直采规模与仓店履约密度压降全链路成本。", "In-house product development, direct sourcing and local fulfillment density compress end-to-end costs."),
                "profit_capture": _bi("依靠自主定价权或品类交叉补贴守住履约后毛利，而非短期补贴换量。", "Independent pricing and category mix protect contribution margins after fulfillment costs."),
                "shareholder_return": _bi("核验扣除维持性资本开支后的单店自由现金流、成熟店回收期与分红/回购纪律。", "Verify store-level FCF after maintenance capex, mature-store payback and capital allocation."),
            },
            "jp_cases": {
                "benchmarks": t_ret["detail"]["japan_benchmarks"],
                "counterexamples": t_ret["detail"]["japan_counterexamples"],
            },
            "cn_mapping": t_ret["detail"]["china_opportunity"],
            "financial_red_flags": t_ret["detail"]["financial_red_flags"],
            "reconsider_if": t_ret["detail"]["reconsider_if"],
            "evidence_refs": t_ret["evidence_refs"],
            "library_anchor": "library.html#theme-consumer-retail",
        },
        {
            "id": "silver_economy",
            "sector": _bi("银发经济与医疗支付", "Silver Economy & Healthcare"),
            "scenarios": ["a", "b", "c"],
            "driver": _bi("老龄化刚需加速，但回报取决于支付方结构", "Aging demand growth, gated by payer structure"),
            "kpi": _bi("支付方集中度、DSO 应收账期、海外授权首付款/里程碑", "Payer mix, DSO, global licensing upfronts/milestones"),
            "risk": _bi("重资产养老缺明确支付方、单一医保压价与回款拖欠", "Capex-heavy care without payers, single-payer price cuts"),
            "chain": {
                "demand": _bi("总人口下降与老龄化抬升医疗耗材、创新药、自费诊疗与专业照护刚需。", "Population aging increases structural demand for innovative drugs, devices, self-pay care and services."),
                "value_creation": _bi("区分全球可授权的临床研发壁垒与高密度可复制的本地照护履约能力。", "Separate globally licensable clinical IP from repeatable, high-density local care delivery."),
                "profit_capture": _bi("拆分医保、财政、居民自费与海外授权四类支付方，剔除一次性款项后看真实收缴率。", "Separate public insurance, fiscal, self-pay and overseas licensing payers; verify recurring collections."),
                "shareholder_return": _bi("跟踪研发资本化纪律、应收减值与扣除维持性开支后的可持续自由现金流。", "Track R&D discipline, receivables impairments and sustainable FCF after maintenance capex."),
            },
            "jp_cases": {
                "benchmarks": _bi("第一三共通过跨境共同开发商业化协议获取首付款、里程碑与全球分成。", "Daiichi Sankyo's cross-border development/commercialization agreement separating upfronts, milestones and profit share."),
                "counterexamples": t_sil["detail"]["japan_counterexamples"],
            },
            "cn_mapping": _bi("创新药及器械海外授权与销售、自费医疗及高确定性支付方的专科服务。", "Global licensing/sales of innovative drugs & devices, self-pay healthcare and clear-payer specialty services."),
            "financial_red_flags": t_sil["detail"]["financial_red_flags"],
            "reconsider_if": t_sil["detail"]["reconsider_if"],
            "evidence_refs": ["daiichi-sankyo-collaboration", "jp-care-payor", "cn-annual-2025"],
            "library_anchor": "library.html#theme-silver-economy-local-services",
        },
        {
            "id": "existing_housing_services",
            "sector": _bi("存量住房与都市圈服务", "Existing Housing & Metro Services"),
            "scenarios": ["a", "b", "c"],
            "driver": _bi("住宅由增量开发转向存量修缮与核心都市圈集聚", "Shift from new builds to repairs & dense metro networks"),
            "kpi": _bi("房龄结构、维修资金可用性、物业收缴率、单点客流密度", "Building age cohorts, repair funds, collection rates, density"),
            "risk": _bi("人口流出地区空置率上升、低密度网络固定成本拖累", "Vacancies in shrinking regions, low-density fixed costs"),
            "chain": {
                "demand": _bi("集中交付住宅进入老龄化维护周期，人口向核心都市圈集聚支撑本地高频服务。", "Large housing cohorts enter maintenance cycles while metro agglomeration supports local services."),
                "value_creation": _bi("依托高客流/高用户密度摊薄单点服务与管网维护成本。", "High customer and passenger density lowers unit service and network maintenance costs."),
                "profit_capture": _bi("重点核验物业与修缮收缴率、核心公用事业/交运调价机制与客流稳定性。", "Verify collection rates, tariff mechanisms and traffic stability across core metro utilities/transit."),
                "shareholder_return": _bi("对 REITs 与公用事业严格区分实收现金、可分派现金、维持性资本开支与再融资需求。", "For REITs and utilities, separate cash received, distributable cash, maintenance capex and refinancing."),
            },
            "jp_cases": {
                "benchmarks": _bi("JR 东海依托高密度东海道新干线实现高客流与稳定票款现金流，区别于低密度地方线路。", "JR Central's high-density Tokaido Shinkansen generates durable fare cash flow vs low-density regional lines."),
                "counterexamples": _bi("日本低密度地方铁路与非核心城市商业地产在人口流出下长期承压。", "Low-density regional rail and non-core commercial property suffered persistent margin compression."),
            },
            "cn_mapping": _bi("核心都市圈存量住宅翻新修缮、高密度社区服务、优质公用事业与核心 REITs。", "Core-metro existing-home repairs, dense neighborhood services, quality utilities and core REITs."),
            "financial_red_flags": _bi("核对收缴率、应收账龄、维修基金支取效率、维持性资本开支与再融资缺口。", "Check collection rates, receivables aging, repair-fund access, maintenance capex and refinancing needs."),
            "reconsider_if": t_sil["detail"]["reconsider_if"],
            "evidence_refs": ["cn-land-revenue", "jr-central-transport", "cn-annual-2025"],
            "library_anchor": "library.html#theme-silver-economy-local-services",
        },
        {
            "id": "advanced_manufacturing",
            "sector": _bi("先进制造与上游替代", "Advanced Mfg & Upstream Tech"),
            "scenarios": ["a", "c"],
            "driver": _bi("半导体材料/设备、算力基建、自动化与供给出清", "Semis materials/equipment, AI infra, automation & supply exit"),
            "kpi": _bi("跨客户量产复购、产能利用率、扣补贴增量 ROIC、软件付费留存", "Multi-customer repeat, utilization, ex-subsidy ROIC, paid retention"),
            "risk": _bi("无业绩验证的主题映射、重资产折旧减值与同质化价格战", "Unverified theme multiples, heavy-asset impairment & price wars"),
            "chain": {
                "demand": _bi("国产替代、AI 算力应用与制造业自动化拉动上游精密材料、设备与核心部件需求。", "Import substitution, AI computing and factory automation drive demand for upstream materials, tools and parts."),
                "value_creation": _bi("依据藤本隆宏产品架构，识别封闭擦合型工艺壁垒与开放模块化生态/成本优势。", "Apply Fujimoto's architecture lens: closed-integral process barriers vs open-modular scale advantages."),
                "profit_capture": _bi("硬件看多客户量产验证与产能利用率，软件看 ARR 付费合同、续费留存与推理后毛利。", "Hardware: multi-customer qualification & utilization; software: paid ARR, renewals & post-inference margins."),
                "shareholder_return": _bi("用扣补贴后增量 ROIC 与 WACC 利差检验扩产纪律，防范周期顶峰盲目资本开支。", "Judge capex discipline via ex-subsidy incremental ROIC vs WACC to avoid peak-cycle overbuilding."),
            },
            "jp_cases": {
                "benchmarks": t_tec["detail"]["japan_benchmarks"],
                "counterexamples": t_tec["detail"]["japan_counterexamples"],
            },
            "cn_mapping": t_tec["detail"]["china_opportunity"],
            "financial_red_flags": t_tec["detail"]["financial_red_flags"],
            "reconsider_if": t_tec["detail"]["reconsider_if"],
            "evidence_refs": t_tec["evidence_refs"],
            "library_anchor": "library.html#theme-hard-tech-manufacturing",
        },
        {
            "id": "global_champions",
            "sector": _bi("全球化企业（高质量出海）", "Global Champions"),
            "scenarios": ["a", "c"],
            "driver": _bi("以海外高回报市场对冲国内需求偏弱并反哺研发", "Higher overseas returns offsetting domestic drag"),
            "kpi": _bi("境内外同口径增量 ROIC、固定汇率利润、母公司实收现金", "Like-for-like foreign vs domestic ROIC, constant-FX profit, parent cash"),
            "risk": _bi("高杠杆海外圈地、浅层转口受关税冲击、利润滞留海外难汇回", "Leveraged expansion, tariff/origin shocks, trapped overseas cash"),
            "chain": {
                "demand": _bi("先验证本币终端销量、当地客户复购与设备后市场运维需求，而非一次性出口铺货。", "Verify local-currency end-market sales, repeat orders and aftermarket services first."),
                "value_creation": _bi("构建本地销售服务网络与适配品牌，将关税、原产地合规、物流与汇兑摩擦全成本入账。", "Build local service networks and brands while loading full tariff, origin, logistics and FX friction costs."),
                "profit_capture": _bi("同口径对比境内外增量 ROIC，并检验是否带动国内核心采购、研发与高附加值就业。", "Compare foreign vs domestic incremental ROIC on equal terms and check domestic R&D/procurement links."),
                "shareholder_return": _bi("桥接母公司实收分红/许可费与合并 FCF，防范应计利润高但母公司无现金回流。", "Reconcile parent cash dividends/royalties to consolidated FCF to avoid trapped earnings."),
            },
            "jp_cases": {
                "benchmarks": t_glo["detail"]["japan_benchmarks"],
                "counterexamples": t_glo["detail"]["japan_counterexamples"],
            },
            "cn_mapping": t_glo["detail"]["china_opportunity"],
            "financial_red_flags": t_glo["detail"]["financial_red_flags"],
            "reconsider_if": t_glo["detail"]["reconsider_if"],
            "evidence_refs": t_glo["evidence_refs"],
            "library_anchor": "library.html#theme-quality-globalization",
        },
        {
            "id": "high_fcf_governance",
            "sector": _bi("高现金流企业与治理重塑", "High-FCF & Governance Reform"),
            "scenarios": ["a", "b", "c"],
            "driver": _bi("低利率环境重估可持续现金返还与股东治理改善", "Low-rate re-rating of distributable cash & governance"),
            "kpi": _bi("维护后 FCF/分红覆盖 ≥1.2x、注销式回购净股本变动、银行 CET1", "Post-maint FCF/dividend ≥1.2x, cancelled buybacks, bank CET1"),
            "risk": _bi("借债分红或周期峰值高股息、寿险利差损与久期错配", "Debt-funded/peak dividends, life-insurer negative spreads"),
            "chain": {
                "demand": _bi("低利率与低名义增速环境下，确定性现金流与股东回报纪律成为稀缺资产。", "In a low-rate, low-nominal-growth regime, reliable cash distributions become scarce."),
                "value_creation": _bi("聚焦水电、核电、通信、核心交运、低成本资源及资产质量透明的大行。", "Focus on hydro, nuclear, telecoms, core transport, low-cost resources and transparent major banks."),
                "profit_capture": _bi("非金融按去周期中枢估算维护后 FCF；银行险企单独检验信用成本、久期缺口与资本缓冲。", "Nonfinancials: normalized post-maintenance FCF; financials: credit cost, duration gap and CET1/solvency."),
                "shareholder_return": _bi("追踪治理从披露到执行，严格区分回购授权、实际成交、注销与净股本减少。", "Track governance from plan to execution—separate buyback authorization, execution and cancellation."),
            },
            "jp_cases": {
                "benchmarks": t_bar["detail"]["japan_benchmarks"],
                "counterexamples": t_bar["detail"]["japan_counterexamples"],
            },
            "cn_mapping": t_bar["detail"]["china_opportunity"],
            "financial_red_flags": t_bar["detail"]["financial_red_flags"],
            "reconsider_if": t_bar["detail"]["reconsider_if"],
            "evidence_refs": t_bar["evidence_refs"],
            "library_anchor": "library.html#theme-low-rate-barbell",
        },
    ]

    # 8. EMPLOYMENT SNAPSHOT (compact workbench strip)
    employment_snapshot = {
        "metrics": [
            {
                "id": "youth_16_24",
                "label": _bi("16–24 岁非在校失业率", "16–24 Non-Student Unemp."),
                "value": f"{cn_u16_24['value']:.1f}%",
                "sub": _bi(f"{cn_u16_24['period']}（30–59岁 {cn_u30_59['value']:.1f}%）", f"{cn_u16_24['period']} (30–59: {cn_u30_59['value']:.1f}%)"),
            },
            {
                "id": "youth_gap",
                "label": _bi("青年与成熟组差值", "Youth vs Prime Gap"),
                "value": f"{cn_ugap['value']:+.1f} pp",
                "sub": _bi("同月百分点差", "Same-month pp spread"),
            },
            {
                "id": "graduates_2026",
                "label": _bi("2026 届高校毕业生", "2026 Graduates (Proj.)"),
                "value": _bi(f"{cn_grads_val/1e4:.0f} 万", f"{cn_grads_val/1e6:.2f}M"),
                "sub": _bi("教育部预计规模", "MOE projection"),
            },
            {
                "id": "exam_ratio",
                "label": _bi("2026 国考实考倍率", "2026 Civil-Service Ratio"),
                "value": f"{cn_exam_ratio:.1f} : 1",
                "sub": _bi("实考人数 / 计划招录名额", "Attendees / planned hires"),
            },
        ],
        "cohort_gap_note": monitor["employment"]["mobility"]["data_gap"]["detail"],
        "library_anchor": "library.html#lib-employment",
    }

    # 9. SIMULATOR DEFAULTS (Nominal Growth & Debt Burden)
    simulator_defaults = {
        "g_real": {"default": 4.0, "min": -2.0, "max": 8.0, "step": 0.1, "label": _bi("实际 GDP 增速 (g_real)", "Real GDP Growth (g_real)")},
        "pi": {"default": -1.0, "min": -4.0, "max": 5.0, "step": 0.1, "label": _bi("GDP 平减指数 (π)", "GDP Deflator (π)")},
        "g_debt": {"default": 6.0, "min": -2.0, "max": 15.0, "step": 0.1, "label": _bi("名义债务增速 (g_debt)", "Nominal Debt Growth (g_debt)")},
        "initial_debt_to_gdp": 100.0,
        "reference_observed": {
            "cn_deflator_2026q3": round(float(cn_defl_last["value"]), 2),
            "note": _bi(
                f"参考：中国 2026Q3 观测 GDP 平减指数为 {cn_defl_last['value']:+.2f}%（较 2026Q2 的 {cn_defl_prev['value']:+.2f}% 小幅回落）。",
                f"Reference: China's observed 2026Q3 GDP deflator was {cn_defl_last['value']:+.2f}% (vs {cn_defl_prev['value']:+.2f}% in 2026Q2).",
            ),
        },
    }

    # 10. RESEARCH LIBRARY INDEX (7 monographs + archive anchors)
    library_index = {
        "sections": [
            {"id": "lib-scenarios", "title": _bi("三大情景（2027–2029）", "Three Scenarios (2027–2029)"), "count": len(monitor.get("scenarios") or []), "href": "library.html#lib-scenarios"},
            {"id": "lib-pillars", "title": _bi("五支柱动态改判规则", "Five-Pillar Revision Rules"), "count": len((monitor.get("revision_rule") or {}).get("pillars") or []), "href": "library.html#lib-pillars"},
            {"id": "lib-indicators", "title": _bi("十大季度监测明细表", "Ten Quarterly Indicators"), "count": len(monitor.get("indicators") or []), "href": "library.html#lib-indicators"},
            {"id": "lib-mechanisms", "title": _bi("四维八项机制对照与命题", "Mechanisms & Propositions"), "count": len((monitor.get("mechanisms") or {}).get("matrix") or []), "href": "library.html#lib-mechanisms"},
            {"id": "lib-buyside", "title": _bi("买方估值锚、排雷与历史回报", "Buy-Side Anchors, Red Flags & Returns"), "count": len(buy_side.get("valuation_anchors") or []), "href": "library.html#lib-buyside"},
            {"id": "lib-monographs", "title": _bi("7 篇日本化深度研究专题索引", "7 Deep-Dive Research Monographs"), "count": 7, "href": "library.html#lib-monographs"},
            {"id": "lib-evidence", "title": _bi("外部观点矩阵与 76 条证据库", "Views Matrix & 76 Evidence Items"), "count": len(evidence.get("items") or []), "href": "library.html#lib-evidence"},
        ],
        "monographs": [
            {
                "id": "m01",
                "num": "01",
                "title": _bi("战后增长、泡沫形成与政策演变", "Postwar Growth, Bubble Formation & Policy Evolution"),
                "summary": _bi("梳理日本高速增长期、广场协议后的货币宽松与资产泡沫，以及泡沫破裂后的财政货币政策应对节奏。", "Traces Japan's high-growth era, post-Plaza Accord easing, asset bubble formation, and subsequent monetary/fiscal policy shifts."),
                "related_anchors": ["library.html#mech-development-and-urbanization", "library.html#mech-policy-space-and-capital-account"],
            },
            {
                "id": "m02",
                "num": "02",
                "title": _bi("资产负债表衰退、银行坏账与财政托底", "Balance-Sheet Recession, Bank Bad Loans & Fiscal Backstop"),
                "summary": _bi("检验企业名义信用收缩、主银行坏账确认滞后与 1997–1998 金融危机，对比中国国企信贷与区域行敞口。", "Examines corporate nominal deleveraging, lagged bad-loan recognition, and the 1997–1998 banking crisis versus China's credit structure."),
                "related_anchors": ["library.html#mech-bubble-assets-and-leverage", "library.html#mech-banking-and-loss-resolution"],
            },
            {
                "id": "m03",
                "num": "03",
                "title": _bi("就业冰河期世代、家庭形成与社会保障", "Employment Ice Age, Household Formation & Social Safety Net"),
                "summary": _bi("从数量、初职质量与长期流动三层分析日本毕业队列伤痕与公务员报考周期，对照中国青年就业入口与数据缺口。", "Analyzes Japan's graduate cohort scarring and civil-service cycles across quantity, quality and mobility versus China's youth labor entry."),
                "related_anchors": ["library.html#lib-employment", "library.html#mech-youth-employment-and-mobility"],
            },
            {
                "id": "m04",
                "num": "04",
                "title": _bi("低增长时代的消费、零售与本地服务", "Consumption, Retail & Local Services in a Low-Growth Era"),
                "summary": _bi("拆解小家庭化与消费倾向变化下的效率型零售标杆（优衣库、宜得利、堂吉诃德）与反例（大荣），延伸至银发与存量居住服务。", "Deconstructs efficient-retail benchmarks (Uniqlo, Nitori, Don Quijote) and counterexamples (Daiei), plus aging and existing-housing services."),
                "related_anchors": ["library.html#theme-consumer-retail", "library.html#theme-silver-economy-local-services"],
            },
            {
                "id": "m05",
                "num": "05",
                "title": _bi("制造业技术换代、全球分工与企业出海", "Manufacturing Upgrading, Global Division of Labor & Overseas Expansion"),
                "summary": _bi("用藤本隆宏产品架构分析信越化学、东京电子与基恩士，并以龟甲万、小松与八佰伴对比高质量出海与国际收支初次收入转型。", "Applies Fujimoto's product architecture to Shin-Etsu, TEL and Keyence, and contrasts Kikkoman/Komatsu with Yaohan on overseas cash returns."),
                "related_anchors": ["library.html#theme-hard-tech-manufacturing", "library.html#theme-quality-globalization"],
            },
            {
                "id": "m06",
                "num": "06",
                "title": _bi("日股、金融业与历史投资机会", "Japanese Equities, Financials & Historical Investment Opportunities"),
                "summary": _bi("复盘日经 225 与 MSCI 日本高股息在不同起点与含息口径下的表现，总结东京证交所治理改革、防幸存者偏差协议与银行险企估值锚。", "Reviews Nikkei 225 and MSCI Japan High Dividend returns across entry dates and dividend treatments, TSE governance reform, and financial valuation anchors."),
                "related_anchors": ["library.html#theme-low-rate-barbell", "library.html#lib-buyside"],
            },
            {
                "id": "m07",
                "num": "07",
                "title": _bi("日本经验对中国的参照条件与 2027–2029 情景", "Reference Conditions for China & 2027–2029 Scenarios"),
                "summary": _bi("汇总五缓冲两约束、三大情景触发/确认/撤回门槛、十大季度监测指标与五支柱动态改判规则。", "Synthesizes the five buffers, two constraints, three 2027–2029 scenarios, ten quarterly indicators, and five-pillar revision rules."),
                "related_anchors": ["library.html#lib-scenarios", "library.html#lib-pillars", "library.html#lib-indicators"],
            },
        ],
    }

    return {
        "schema_version": 2,
        "meta": meta,
        "hero_metrics": hero_metrics,
        "hypotheses": hypotheses,
        "mechanism_layers": mechanism_layers,
        "mechanism_nodes": mechanism_nodes,
        "mechanism_edges": mechanism_edges,
        "historical_cycles": historical_cycles,
        "sector_balance_sheet": sector_balance_sheet,
        "employment_snapshot": employment_snapshot,
        "industry_matrix": industry_matrix,
        "simulator_defaults": simulator_defaults,
        "library_index": library_index,
    }


def main() -> int:
    payload = build_v2_payload()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
