"""Verify the public Track 02 v3.2 bundle and its twelve chart downloads."""

import argparse
import json
import re
from math import isfinite, prod
from pathlib import Path
from statistics import mean
from urllib.parse import unquote

import yaml

from build_track02_data import APC, AS_OF, DATA, JP, ROOT, build, read_csv

PRIVATE_RETURNS = ROOT / ".local_workspace/track02_sources/returns_inputs.json"
V3_DIR = DATA / "v3"
CHART_IDS = (
    "c01-gdp-deflator", "c02-housing", "c03-credit", "c04-flow-of-funds",
    "c05-profit-wages", "c06-households", "c07-youth-unemployment",
    "c08-cohorts-ai", "c09-industry-growth", "c10-alpha-returns",
    "c11-rates-dsr", "c12-demographics",
)
REQUIRED_VIEWS = (
    {"event_time", "cn_calendar", "jp_calendar", "cn_margin"},
    {"event_real", "event_nominal", "cn_land_fiscal"},
    {"event_index", "event_gdp", "cn_tsf_shift", "cn_corp_k", "cn_fiscal_hoard", "calendar_bis"},
    {"jp_fof"},
    {"jp_mfg_paradox", "jp_corp_share"},
    {"event_apc", "cn_apc_q3", "jp_apc_q3", "cn_dep_loan", "cn_median_gap"},
    {"event_time_dual", "cn_monthly", "cn_jan_oct", "supply_cier", "civil_service"},
    {"robots_cn_jp", "robot_density", "real_pay", "ai_individual", "ai_enterprise"},
    {"cn_quadrants", "jp_mfg_7", "cn_engines"},
    {"cashflow_exp", "career_wages"},
    {"private_dsr", "sovereign_10y", "cn_growth_and_loan_rates"},
    {"working_share", "older_share", "working_population"},
)
QUARTER = re.compile(r"(\d{4})-?Q([1-4])")
MONTH = re.compile(r"(\d{4})-(0[1-9]|1[0-2])")
LOCAL_PATH = re.compile(
    r"\.local_workspace|returns_inputs\.json|file:/{1,3}|"
    r"(?<!\w)[a-z]:[/\\]|\\\\|(?<![\w/])/(?:[\w.-]+/)+[\w.-]+",
    re.IGNORECASE,
)
PUBLIC_CHART_PATHS = {f"../data/japanification/v3/charts/{chart_id}.json" for chart_id in CHART_IDS}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def finite_number(value):
    return type(value) in (int, float) and isfinite(value)


def verify_public_values(value, location):
    if isinstance(value, dict):
        for key, child in value.items():
            verify_public_values(key, location)
            verify_public_values(child, f"{location}/{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            verify_public_values(child, f"{location}/{index}")
    elif type(value) in (int, float):
        check(finite_number(value), f"{location}: non-finite number")
    elif isinstance(value, str):
        check(value in PUBLIC_CHART_PATHS or not LOCAL_PATH.search(unquote(value)), f"{location}: local path")


def views(chart):
    return {view["id"]: view for view in chart["views"]}


def series_by_id(chart, view_id):
    return {item["id"]: item for item in views(chart)[view_id]["series"]}


def period_order(key):
    """Parse the calendar and fiscal-period labels used for category timelines."""
    match = re.fullmatch(r"(?:FY)?(\d{4})(?:(?:-(\d{4}) FY)|(?:-?Q[1-4](?:-Q([1-4]))?)|"
                         r"(?:-(0[1-9]|1[0-2]))|(?:M1-M(\d{1,2}))|(?:_(\d{1,2})M(?:_Q[1-4])?)|"
                         r"(?:_Q[1-4]_Q([1-4]))|(?:_latest))?", key)
    if match is None:
        return None
    year, fiscal_end, quarter_end, month, ytd_month, tagged_month, tagged_quarter = match.groups()
    single_quarter = QUARTER.fullmatch(key)
    if single_quarter:
        quarter_end = single_quarter[2]
    month_number = int(month or ytd_month or tagged_month or (10 if key.endswith("_latest") else 12))
    if quarter_end or tagged_quarter:
        month_number = int(quarter_end or tagged_quarter) * 3
    return int(fiscal_end or year), month_number


def bilingual(value, label):
    check(isinstance(value, dict) and set(value) == {"zh", "en"}
          and all(isinstance(v, str) and v.strip() for v in value.values()),
          f"{label}: expected bilingual text, found a bare key or missing translation")


def verify_labels(data, path):
    if isinstance(data, dict):
        if {"zh", "en"} & data.keys():
            bilingual(data, path)
        for key, value in data.items():
            field = f"{path}/{key}"
            if key == "label":
                # The existing scatter renderer uses paired label/label_en fields.
                label = {"zh": value, "en": data["label_en"]} if "label_en" in data else value
                bilingual(label, field)
            else:
                verify_labels(value, field)
    elif isinstance(data, list):
        for idx, value in enumerate(data):
            verify_labels(value, f"{path}/{idx}")


def verify_employment(chart):
    chart_views = views(chart)
    monthly = chart_views["cn_monthly"]
    boundaries = {
        "old_1624": "2023-06", "old_2559": "2023-06",
        "new_1624": "2023-12", "new_2529": "2023-12", "new_3059": "2023-12",
    }
    check({s["id"] for s in monthly["series"]} == boundaries.keys(), "C07: missing or merged age series")
    check(monthly["x_mode"] == "numeric" and monthly["chart_type"] == "line", "C07: monthly axis")
    gap = monthly["gap_band"]
    check(gap["x1"] == 2023.5 and gap["x2"] == 2023.9167, "C07: gap band shifted")
    for series in monthly["series"]:
        series_id = series["id"]
        months = []
        for point in series["points"]:
            match = MONTH.fullmatch(point.get("cal", ""))
            check(match is not None, f"C07/{series_id}: invalid month")
            year, month = map(int, match.groups())
            check(point["x"] == round(year + (month - 1) / 12, 4), f"C07/{series_id}: month offset")
            check(0 <= point["y"] <= 100, f"C07/{series_id}: invalid rate")
            months.append(point["cal"])
        check(months == sorted(set(months)), f"C07/{series_id}: duplicate or unordered months")
        endpoint = months[-1] if series_id.startswith("old_") else months[0]
        check(endpoint == boundaries[series_id], f"C07/{series_id}: July–November 2023 gap or methodology splice")

    annual = {s["id"]: s["points"] for s in chart_views["event_time_dual"]["series"]}
    check(max(p["cal"] for p in annual["cn_gap_o"]) == "2023"
          and min(p["cal"] for p in annual["cn_gap_n"]) == "2024",
          "C07: June age gaps must use separate methodology segments")
    matched = series_by_id(chart, "cn_jan_oct")
    for avg_id, monthly_id in (("avg_1624", "new_1624"), ("avg_2529", "new_2529")):
        points = matched[avg_id]["points"]
        check([point["x"] for point in points] == ["2024", "2025", "2026"], "C07: missing matched annual averages")
        months = {p["cal"]: p["y"] for p in series_by_id(chart, "cn_monthly")[monthly_id]["points"]}
        for point in points:
            values = [months[f"{point['x']}-{month:02d}"] for month in range(1, 11)]
            check(point.get("is_ytd") is True and point["y"] == round(mean(values), 2),
                  f"C07/{avg_id}: invalid January–October mean")


def quarter_number(period):
    match = QUARTER.fullmatch(period)
    check(match is not None, "invalid Event Time quarter")
    year, quarter = map(int, match.groups())
    return year * 4 + quarter


def verify_event_time(charts):
    annual = {
        ("c01-gdp-deflator", "event_time"): {"cn_defl": 2021, "jp91_defl": 1991, "jp97_defl": 1997},
        ("c06-households", "event_apc"): {"cn_apc_e": 2021, "jp_apc_e": 1991},
        ("c07-youth-unemployment", "event_time_dual"): {"cn_gap_o": 2022, "cn_gap_n": 2022, "jp_vac": 1993},
    }
    quarterly = {
        ("c02-housing", "event_real"): ("cn_hp_r", "jp_hp_r"),
        ("c02-housing", "event_nominal"): ("cn_hp_n", "jp_hp_n"),
        ("c03-credit", "event_index"): ("cn_nfc", "cn_hh", "jp_nfc", "jp_hh"),
        ("c03-credit", "event_gdp"): ("cn_nfc_g", "jp_nfc_g", "cn_hh_g", "jp_hh_g"),
    }
    for (chart_id, view_id), anchors in (annual | quarterly).items():
        label = f"{chart_id}/{view_id}"
        view = views(charts[chart_id])[view_id]
        check(view["x_mode"] == "numeric" and any(line["x"] == 0 for line in view["v_lines"]),
              f"{label}: missing Event Time origin")
        check({s["id"] for s in view["series"]} == set(anchors), f"{label}: Event Time series changed")
        for series in view["series"]:
            series_id = series["id"]
            offsets = []
            for point in series["points"]:
                period = point["cal"]
                if isinstance(anchors, tuple):
                    anchor = "2021Q3" if series_id.startswith("cn_") else "1991Q1"
                    expected = quarter_number(period) - quarter_number(anchor)
                else:
                    check(re.fullmatch(r"\d{4}(?:Q[1-4](?:-Q[1-4])?)?", period), f"{label}: invalid calendar year")
                    expected = int(period[:4]) - anchors[series_id]
                check(point["x"] == expected, f"{label}/{series_id}: {period} must be T{expected:+d}")
                if expected == 0 and view_id in {"event_real", "event_nominal", "event_index"}:
                    check(point["y"] == 100, f"{label}/{series_id}: T0 must equal 100")
                offsets.append(expected)
            check(offsets == sorted(set(offsets)), f"{label}/{series_id}: unordered or repeated offsets")
            check(series_id == "cn_gap_n" or 0 in offsets, f"{label}/{series_id}: missing T0")


def verify_cross_view_consistency(charts):
    gdp = charts["c01-gdp-deflator"]
    event = series_by_id(gdp, "event_time")
    for series_id, view_id, calendar_id, anchor in (
        ("cn_defl", "cn_calendar", "cn_defl_c", 2021),
        ("jp91_defl", "jp_calendar", "jp_defl_c", 1991),
        ("jp97_defl", "jp_calendar", "jp_defl_c", 1997),
    ):
        calendar = series_by_id(gdp, view_id)[calendar_id]["points"]
        expected = {p["x"]: p["y"] for p in calendar if -5 <= int(p["x"][:4]) - anchor <= 10}
        actual = {p["cal"]: p["y"] for p in event[series_id]["points"]}
        check(actual == expected, f"C01/{series_id}: Event Time and calendar deflators differ")
    japan = series_by_id(gdp, "jp_calendar")
    for item in japan.values():
        check([p["x"] for p in item["points"]] == [str(year) for year in range(1990, 2027)],
              "C01: Japan must use a single continuous 1990–2026 calendar vintage")
        check(item["points"][-1].get("is_estimate") is True, "C01: label the 2026 Japan estimate")
    check(re.fullmatch(r"\d{4}-\d{2}", gdp.get("jp_vintage", "")), "C01: missing Japan source vintage")
    nominal_gdp = series_by_id(gdp, "cn_calendar")["cn_nom"]["points"]
    nominal_rates = series_by_id(charts["c11-rates-dsr"], "cn_growth_and_loan_rates")["cn_nominal_growth"]["points"]
    check(nominal_rates == [p for p in nominal_gdp if int(p["x"][:4]) >= 2015],
          "C01/C11: China nominal GDP must use the same vintage")

    households = charts["c06-households"]
    check(views(households)["event_apc"]["y_unit"] == "pp", "C06: Event Time APC must use percentage points")
    for country, anchor in (("cn", 2021), ("jp", 1991)):
        cal = series_by_id(households, f"{country}_apc_q3")[f"{country}_apc"]["points"]
        event_points = series_by_id(households, "event_apc")[f"{country}_apc_e"]["points"]
        check(all(p.get("is_ytd") is True and re.fullmatch(r"\d{4}Q3", p["x"]) for p in cal),
              f"C06/{country}: APC calendar must contain only Q1–Q3 YTD points")
        if country == "cn":
            check({p["x"] for p in cal} >= {f"{year}Q3" for year in range(2013, 2027)},
                  "C06: missing matched Chinese quarters from 2013–2026")
        levels = {p["x"]: p["y"] for p in cal}
        base = levels[f"{anchor}Q3"]
        limit = max(10, int(cal[-1]["x"][:4]) - anchor) if country == "cn" else 10
        expected = {period: round(value - base, 2) for period, value in levels.items()
                    if -5 <= int(period[:4]) - anchor <= limit}
        check({p["cal"]: p["y"] for p in event_points} == expected
              and all(p.get("is_ytd") is True for p in event_points),
              f"C06/{country}: Event Time APC must equal matched Q1–Q3 changes from T0")


def strictly_increasing(values, location):
    check(all(left < right for left, right in zip(values, values[1:])),
          f"{location}: axis must be strictly increasing")


def verify_view(view, location):
    chart_series = view["series"]
    check(chart_series and len({s["id"] for s in chart_series}) == len(chart_series),
          f"{location}: empty or duplicate series")
    check(view["x_mode"] in {"numeric", "category"}, f"{location}: invalid axis mode")
    bilingual(view["label"], f"{location}/label")
    bilingual(view["x_label"], f"{location}/x_label")
    numeric = view["x_mode"] == "numeric"
    categories = view.get("categories", [])
    category_index = {c["id"]: idx for idx, c in enumerate(categories)}
    check(len(category_index) == len(categories) and bool(categories) != numeric,
          f"{location}: missing or repeated category")
    periods = [period_order(c["id"]) for c in categories]
    if not numeric and view["chart_type"] in {"line", "dual_line", "bar_line"}:
        check(all(p is not None for p in periods), f"{location}: invalid timeline category")
        strictly_increasing(periods, location)
    used = set()
    for item in chart_series:
        label = f"{location}/{item['id']}"
        bilingual(item["name"], f"{label}/name")
        points = item["points"]
        alternate = item.get("points_en")
        check(points and (alternate is None or len(alternate) == len(points)), f"{label}: missing points")
        axis = []
        for point in points:
            x = point["x"]
            check(finite_number(point["y"]), f"{label}: invalid y")
            if numeric:
                check(finite_number(x), f"{label}: invalid numeric x")
                axis.append(x)
            else:
                check(isinstance(x, str) and x in category_index, f"{label}: bare category key {x}")
                axis.append(category_index[x])
                used.add(x)
        if view["chart_type"] != "scatter":
            strictly_increasing(axis, label)
        if alternate is not None:
            for point, en in zip(points, alternate):
                category = categories[category_index[point["x"]]]
                check(en["x"] == category["label"]["en"] and en["y"] == point["y"],
                      f"{label}: different points across locales")
    check(used == set(category_index), f"{location}: unused categories")
    if "gap_band" in view:
        band = view["gap_band"]
        valid = (finite_number(band["x1"]) and finite_number(band["x2"]) and band["x1"] < band["x2"]) if numeric else (
            band["x1"] in category_index and band["x2"] in category_index
            and category_index[band["x1"]] <= category_index[band["x2"]]
        )
        check(valid, f"{location}: invalid gap band bounds")


def verify_research_page(bundle, charts):
    check(bundle["schema_version"] == "track02-v3.2", "expected Track 02 v3.2 schema")
    signoff = bundle["signoff"]
    check(signoff["status"] == "approved" and signoff["signed_by"] == "Owner"
          and re.fullmatch(r"\d{4}-\d{2}-\d{2}", signoff["signed_at"]), "missing Owner data/compliance approval")
    bilingual(signoff["scope"], "signoff scope")
    evidence = bundle["library"]["evidence_cards"]
    for key, card in evidence.items():
        for field in ("title", "value", "definition"):
            bilingual(card[field], f"{key}/{field}")
        check(card["sources"] and all(source["url"].startswith(("https://", "http://")) for source in card["sources"]),
              f"{key}: missing source links")
    page = bundle["research_page"]
    bilingual(page["bluf"], "research_page/bluf")
    check(len(page["scorecard"]) == len({row["id"] for row in page["scorecard"]}) == 7, "expected seven scorecard dimensions")
    check([row["id"] for row in page["thesis_bridge"]] == ["H0", "H1", "H2", "H3", "H4"],
          "thesis bridge must cover H0–H4")
    check(len(page["chapter_counter_cases"]) == len({row["id"] for row in page["chapter_counter_cases"]}) == 4,
          "expected four chapter counter-cases")
    linked_charts = [key for row in page["chapter_counter_cases"] for key in row["chart_ids"]]
    check(sorted(linked_charts) == sorted(charts), "research chapters must reference all twelve charts once")
    check(all(item["country"] == "JP" for key in ("c04-flow-of-funds", "c05-profit-wages")
              for view in charts[key]["views"] for item in view["series"]), "chapter one must use Japan-only series")
    check(page["anchor_table"], "missing research anchors")
    for anchor in page["anchor_table"]:
        card = evidence[anchor["id"]]
        check(anchor["value"] == card["value"] and anchor["period"] == card["period"], "research anchor differs from evidence")
    for row in page["scorecard"]:
        for field in ("dim", "cn", "jp", "verdict"):
            bilingual(row[field], f"scorecard/{row['id']}/{field}")
    for row in page["thesis_bridge"]:
        bilingual(row["assessment"], f"thesis_bridge/{row['id']}")
    for row in page["chapter_counter_cases"]:
        bilingual(row["counter_case"], f"chapter_counter_cases/{row['id']}")
    for item in [*charts.values(), *page["scorecard"], *page["thesis_bridge"], *page["anchor_table"]]:
        refs = item["evidence_ids"]
        check(refs and set(refs) <= evidence.keys(), "research contains a bare evidence key")
    for item in [*bundle["monitor"]["kpis"], *bundle["monitor"]["transmission_chain"]]:
        check(item["drawer_id"] in evidence, "monitor contains a bare evidence key")


def verify_new_comparisons(charts):
    rates = charts["c11-rates-dsr"]
    for view_id, suffix, axis_pattern in (
        ("private_dsr", "dsr", QUARTER),
        ("sovereign_10y", "10y", MONTH),
    ):
        items = series_by_id(rates, view_id)
        check(set(items) == {f"cn_{suffix}", f"jp_{suffix}"}, f"C11/{view_id}: missing China or Japan")
        periods = [{p["x"] for p in item["points"] if axis_pattern.fullmatch(p["x"])} for item in items.values()]
        check(all(periods) and periods[0] == periods[1]
              and all(len(p) == len(item["points"]) for p, item in zip(periods, items.values())),
              f"C11/{view_id}: missing or mismatched periods")
    population = charts["c12-demographics"]
    for view_id in ("working_share", "older_share", "working_population"):
        items = series_by_id(population, view_id)
        check(set(items) == {f"cn_{view_id}", f"jp_{view_id}"}, f"C12/{view_id}: missing China or Japan")
        for item in items.values():
            check([p["x"] for p in item["points"]] == [str(year) for year in range(1990, 2025)],
                  f"C12/{view_id}: expected matched annual WPP estimates from 1990–2024")
            ceiling = 100 if view_id.endswith("_share") else float("inf")
            check(all(0 < p["y"] <= ceiling for p in item["points"]), f"C12/{view_id}: invalid population value")


def verify_v3_bundle(bundle):
    verify_public_values(bundle, "v3_bundle")
    verify_labels(bundle, "v3_bundle")
    charts = bundle["charts"]
    check(tuple(chart["id"] for chart in charts) == CHART_IDS, "expected twelve V3 chart groups in order")
    by_id = {chart["id"]: chart for chart in charts}
    for chart, expected in zip(charts, REQUIRED_VIEWS):
        check(expected <= views(chart).keys(), f"{chart['id']}: missing required view")
    credit = by_id["c03-credit"]
    check(credit["default_view"] == "event_gdp" and views(credit)["event_gdp"]["y_unit"] == "% GDP",
          "C03: default view must show credit as percent of GDP")
    for view_id, series_id in (("event_real", "jp_hp_r"), ("event_nominal", "jp_hp_n")):
        endpoint = series_by_id(by_id["c02-housing"], view_id)[series_id]["points"][-1]
        check(endpoint["x"] == 60 and quarter_number(endpoint["cal"]) == quarter_number("2006Q1"),
              "C02: Japan housing must extend to 2006Q1")
    fof = series_by_id(by_id["c04-flow-of-funds"], "jp_fof")["jp_nfc_bor"]["points"]
    check(any(p["x"] == "2008-2010 FY" and p["y"] < 0 for p in fof), "C04: 2008–2010 net borrowing must be negative")
    check("gap_band" in views(by_id["c04-flow-of-funds"])["jp_fof"], "C04: missing category gap band")
    verify_research_page(bundle, by_id)
    verify_employment(by_id["c07-youth-unemployment"])
    verify_event_time(by_id)
    verify_cross_view_consistency(by_id)
    for number, chart in enumerate(charts, start=1):
        label = chart["id"]
        chart_views = views(chart)
        check(chart["group"] == number and chart["code"] == f"C{number:02d}", f"{label}: incorrect chart identity")
        for field in ("title", "question", "takeaway"):
            bilingual(chart[field], f"{label}/{field}")
        check(len(chart_views) == len(chart["views"]) and chart["default_view"] in chart_views,
              f"{label}: duplicate views or missing default")
        for view_id, view in chart_views.items():
            verify_view(view, f"{label}/{view_id}")
    verify_new_comparisons(by_id)
    check("jp_it_roll" not in views(by_id["c10-alpha-returns"]), "C10: MSCI series is link-only")


def verify_v3(directory):
    bundle = json.loads((directory / "v3_bundle.json").read_text(encoding="utf-8"))
    verify_v3_bundle(bundle)
    downloads = {path.stem: path for path in (directory / "charts").glob("*.json")}
    check(downloads.keys() == set(CHART_IDS), "V3 chart download inventory differs")
    for chart in bundle["charts"]:
        chart_id = chart["id"]
        download = json.loads(downloads[chart_id].read_text(encoding="utf-8"))
        verify_public_values(download, chart_id)
        check(download == chart, f"{chart_id}: download differs from bundle")
    print("PASS 12 Track 02 v3.2 chart groups and downloads: cross-view consistency, axes, bilingual labels and provenance")


def near(label, actual, expected, places=2, suffix="%"):
    check(round(actual, places) == expected,
          f"{label}: expected {expected:+.{places}f}{suffix}, got {actual:+.{places}f}{suffix}")
    print(f"PASS {label}: {actual:+.{places}f}{suffix}")


def change(first, last):
    return (last / first - 1) * 100


def verify_charts(panels, directory):
    check(len(panels) == 6, "expected six chart payloads")
    check({path.stem for path in directory.glob("*.json")} == set(panels), "chart inventory differs")
    for name, panel in panels.items():
        with (directory / f"{name}.json").open(encoding="utf-8") as file:
            check(json.load(file) == panel, f"{name}: generated file differs from source snapshots")

    credit = panels["01-credit"]
    for country, start, end, expected in (
        ("JP", "1997Q4", "2002Q4", {"nfc": -21.34, "household": -6.16}),
        ("CN", "2021Q4", "2026Q1", {"nfc": 44.74, "household": 15.97}),
    ):
        s = {item["series_id"]: item["points"] for item in credit["archived_comparison"][country]}
        for sector, anchor in expected.items():
            points = s[f"{country.lower()}_bis_{sector}_credit_nominal"]
            check((points[0]["period"], points[-1]["period"]) == (start, end), f"{country} credit window")
            near(f"{country} {sector} credit {start}..{end}", change(points[0]["value"], points[-1]["value"]), anchor)
        check(len(s) == 4 and all(s.values()), f"{country} nominal / GDP toggle is missing a series")

    housing = panels["02-housing"]
    for facet in housing["peak_adjusted"]:
        first = facet["series"][0]["points"][0]
        check(first["period"] == facet["peak"]["period"] and first["value"] == 100,
              f"{facet['geography']} housing peak")
        check(first["quarter_from_peak"] == 0, f"{facet['geography']} housing peak offset")
        print(f"PASS {facet['geography']} real house prices: {first['period']} = 100, "
              f"through {facet['source_coverage']['end']}")
    check(len(housing["china_calendar"]["series"]) == 2, "property or land revenue is missing")

    prices = panels["03-prices"]["facets"]
    check(len(prices) == 3 and all(f["CN"]["points"] and f["JP"] for f in prices), "empty price facet")

    households = panels["04-households"]
    apc = next(g["series"][0] for g in households["CN"]["groups"] if g["segment"] == "Q3")
    check(apc["series_id"] == APC, "unexpected APC metric")
    q3 = {p["period"]: p["value"] for p in apc["points"]}
    near("CN APC 2025Q3", q3["2025Q3"], 66.37)
    near("CN APC 2026Q3", q3["2026Q3"], 65.31)
    near("CN APC difference", q3["2026Q3"] - q3["2025Q3"], -1.06, suffix=" pp")
    check(len(households["JP"]["series"]) == 2, "JP household SNA segments missing")

    employment = panels["05-employment"]
    old, new = employment["JP"]["segments"]
    values = {p["period"]: p["value"] for p in old["series"][0]["points"]}
    check(len(values) == 23 and len(new["series"][0]["points"]) == 13, "JP annual exam coverage")
    check(employment["JP"]["methodology_break"] == "2012", "JP exam break missing")
    for year, anchor in (("1989", 17.27), ("1995", 25.07), ("2002", 19.28)):
        near(f"JP exam applications per 100 graduates {year}", values[year], anchor, suffix="")
    cn_employment = employment["CN"]
    check(cn_employment["methodology_break"] == "2023-12", "CN employment break missing")
    check(len(cn_employment["new_excludes_students"]) == 5
          and all(s["points"][0]["period"] == "2023-12" for s in cn_employment["new_excludes_students"])
          and all(p["period"] < "2023-12" for s in cn_employment["legacy"] for p in s["points"]),
          "CN new age series or gaps missing, or legacy age data overlap")
    check(len(employment["cn_exam_context"]) == 4, "CN exam source coverage")

    bop = panels["06-bop"]
    check(not bop["shared_axis"] and {f["currency"] for f in bop["facets"]} == {"CNY", "JPY"},
          "BoP currencies require independent axes")
    for country, anchor, suffix in (("CN", -0.4113, " trillion CNY"), ("JP", 41.5903, " trillion JPY")):
        row = bop["featured"][country]
        near(f"{country} {row['period']} primary income (preliminary)", row["breakdown"]["primary_income"],
             anchor, places=4, suffix=suffix)
    points = [row for facet in bop["facets"] for row in facet["points"]] + [bop["featured"]["JP"]]
    differences = [
        row["component_sum_minus_current_account_100_million"] for row in points if row["bpm_version"] == "BPM6"
    ]
    check(differences and max(map(abs, differences)) <= 2, "BoP four-component identity")
    print(f"PASS BoP four-component identity: {len(differences)} published totals; "
          f"max difference {max(map(abs, differences)):g} in source 100-million units")
    legacy = [row for row in points if row["bpm_version"] == "BPM5"]
    check(all(not row["goods_services_split"] for row in legacy if row["period"] < "1988")
          and all(row["goods_services_split"] for row in legacy if row["period"] >= "1988"),
          "JP BPM5 trade disaggregation coverage")
    legacy_differences = [row["component_sum_minus_current_account_100_million"] for row in legacy]
    legacy_max = max(map(abs, legacy_differences))
    check(legacy_max <= 5, "unexpected JP BPM5 historical discrepancy")
    print("INFO JP 1985–1987: goods and services combined; 1988–1995 uses the published BPM5 split; "
          f"max historical residual {legacy_max:g} in 100-million JPY units.")
    print("PASS six chart payloads match a fresh offline build")


def verify_sources():
    registry = ROOT / "research/cases/cn-japanification/evidence/sources.yaml"
    sources = yaml.safe_load(registry.read_text(encoding="utf-8"))["sources"]
    for directory, names in (
        (JP, ("bis", "prices", "households", "civil_service", "bop")),
        (DATA, ("bis", "property_fiscal", "households", "employment", "bop")),
    ):
        for name in names:
            path = directory / f"{name}.csv"
            rows = read_csv(path)
            check(bool(rows), f"{path.name}: empty snapshot")
            for row in rows:
                check(row["source_id"] in sources and row["source_url"].startswith("https://"),
                      f"{path.name}: missing public source for {row['series_id']}")
                check(sources[row["source_id"]]["redistribution"] != "link_only",
                      f"{path.name}: link-only source in public data")
                check(bool(row["unit"]), f"{path.name}: missing unit")
                check(directory != JP or "1985" <= row["period"][:4] <= "2025",
                      f"{path.name}: outside Japanese baseline")
    print("PASS all public snapshots have registered sources and units")


def verify_returns(data):
    price = data["nikkei_price_jpy"]
    total_return = data["nikkei_total_return_jpy"]
    near("Nikkei 225 JPY price 1989..2024", change(price["1989"], price["2024"]), 2.51)
    near("Nikkei 225 JPY total return 1989..2024", change(total_return["1989"], total_return["2024"]), 64.87)
    near("Nikkei 225 JPY price 2002..2024", change(price["2002"], price["2024"]), 365.03)
    msci = data["msci_annual_net_returns_usd"]
    for start, end, anchor in ((2013, 2021, -24.75), (2022, 2024, 31.52)):
        returns = [
            100 * (prod(1 + msci[str(year)][column] / 100 for year in range(start, end + 1)) - 1)
            for column in (0, 1)
        ]
        near(f"MSCI Japan HDY vs parent USD net return {start}..{end}",
             returns[0] - returns[1], anchor, suffix=" pp")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v3-dir", type=Path, default=V3_DIR)
    parser.add_argument("--legacy", action="store_true", help="also verify the legacy six chart downloads")
    parser.add_argument("--charts", type=Path, help="legacy six-chart directory")
    parser.add_argument("--as-of", help="legacy as-of date")
    parser.add_argument("--returns-input", type=Path, help="local licensed return data")
    parser.add_argument("--require-returns", action="store_true")
    args = parser.parse_args()
    try:
        verify_v3(args.v3_dir)
        if args.legacy or args.charts or args.as_of:
            verify_sources()
            verify_charts(build(args.as_of or AS_OF), args.charts or DATA / "charts")
        if args.require_returns or args.returns_input:
            returns_input = args.returns_input or PRIVATE_RETURNS
            verify_returns(json.loads(returns_input.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError) as error:
        parser.exit(1, f"FAIL {error}\n")


if __name__ == "__main__":
    main()
