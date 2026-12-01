"""Build all six Track 02 chart payloads from public, local observations."""

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/demo/cn-japanification"
JP = ROOT / "data/static/jp_baseline"
AS_OF = "2026-12-01"
BIS_CREDIT_ARCHIVE = "2026-09-14"
JP_BOP_PRELIMINARY = "2026-02-09"
CN_BOP_PRELIMINARY = "2026-11-13"
FIELDS = (
    "series_id", "period", "release_date", "vintage", "geography",
    "frequency", "value", "unit", "source_id", "source_url",
)
INCOME = "cn_household_disposable_income_pc_ytd"
SPENDING = "cn_household_consumption_pc_ytd"
APC = "cn_household_average_propensity_to_consume"
AGE_PREFIX = "cn_urban_unemployment_"
AGE_BREAK = "2023-12"
DEF = "deflator_yoy(cn_ngdp_q,cn_rgdp_yoy)"
BOP_COMPONENTS = ("goods", "services", "primary_income", "secondary_income", "current_account")


def atomic_write(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
    ) as temp:
        temp_path = Path(temp.name)
        try:
            write(temp)
            temp.close()
            temp_path.replace(path)
        finally:
            temp.close()
            temp_path.unlink(missing_ok=True)


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError(f"{path.name}: unexpected snapshot columns")
        return list(reader)


def append_csv(path, incoming):
    """Merge one validated import per file and preserve every prior vintage."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_suffix(path.suffix + ".lock")
    lock.touch(exist_ok=False)
    try:
        stored = read_csv(path) if path.exists() else []
        rows = {}
        for row in stored + incoming:
            key = tuple(row[field] for field in ("series_id", "period", "frequency", "vintage"))
            if key in rows and rows[key] != row:
                raise ValueError(f"{path.name}: conflicting rows for {key}")
            rows[key] = row
        merged = [rows[key] for key in sorted(rows)]

        def write(file):
            writer = csv.DictWriter(file, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(merged)

        atomic_write(path, write)
        return len(rows) - len(stored)
    finally:
        lock.unlink()


def snapshot(path, as_of):
    latest = {}
    for original in read_csv(path):
        row = {**original, "value": float(original["value"])}
        if not math.isfinite(row["value"]):
            raise ValueError(f"{path.name}: non-finite observation")
        date.fromisoformat(row["vintage"][:10])
        if row["release_date"]:
            date.fromisoformat(row["release_date"])
        else:
            row["release_date"] = None
        if max(row["release_date"] or "", row["vintage"][:10]) > as_of:
            continue
        key = (row["series_id"], row["frequency"], row["period"])
        if key not in latest or latest[key]["vintage"] < row["vintage"]:
            latest[key] = row
        elif latest[key]["vintage"] == row["vintage"] and latest[key] != row:
            raise ValueError(f"{path.name}: conflicting observations for {key}")
    return sorted(latest.values(), key=lambda row: (row["period"], row["series_id"], row["frequency"]))


def series(rows, **metadata):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["series_id"]].append(row)
    return [
        dict(series_id=series_id, unit=points[0]["unit"], frequency=points[0]["frequency"],
             points=points, **metadata)
        for series_id, points in grouped.items()
    ]


def grouped_series(rows, group_by, **metadata):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row[group_by]].append(row)
    return [dict(segment=key, series=series(group, **metadata)) for key, group in grouped.items()]


def by_period(rows):
    grouped = defaultdict(dict)
    for row in rows:
        grouped[row["period"]][row["series_id"]] = row
    return grouped


def track01_series(as_of):
    sys.path.insert(0, str(ROOT / "src"))
    from cnmacro.derive import Deriver
    from cnmacro.store import as_of as observations_as_of
    from cnmacro.store import load_dictionary, load_observations

    metrics = load_dictionary(ROOT / "data/dictionary/metrics.yaml")
    obs = load_observations(ROOT / "data/demo/observations")
    obs = observations_as_of(obs[obs["source_class"] == "public"], as_of + "T23:59:59Z")
    deriver = Deriver(obs, metrics)
    panels = {}
    for output_id, spec, freq in [
        ("cn_gdp_deflator_yoy", DEF, "Q"),
        ("cn_core_cpi_yoy", "cn_core_cpi_yoy", "M"),
        ("cn_ppi_yoy", "cn_ppi_yoy", "M"),
        ("cn_property_sales_area_ytd_yoy", "cn_property_sales_area_ytd_yoy", "M"),
    ]:
        points = []
        for period, value in deriver.series_for(spec).dropna().items():
            ref = deriver.ref_for(spec, period)
            point = deriver.resolve(ref)
            points.append({
                "period": str(period), "value": float(value), "ref": ref,
                "inputs": point.inputs, "source_id": "NBS",
            })
        if not points:
            raise ValueError(f"Track 01 does not contain public observations for {spec}")
        panels[output_id] = dict(series_id=output_id, unit="percent", frequency=freq, points=points)
    return panels


def household_panel(rows):
    points = []
    for period, measures in by_period(rows).items():
        income, spending = measures[INCOME], measures[SPENDING]
        if income["value"] <= 0 or spending["value"] < 0:
            raise ValueError(f"{period}: invalid household amounts")
        points.append({
            **income, "series_id": APC, "unit": "percent",
            "value": spending["value"] / income["value"] * 100,
            "inputs": [income, spending],
        })
    return {
        "basis": "national_per_capita_nominal_ytd",
        "annual_includes_own_production": True,
        "groups": grouped_series([{**p, "quarter": p["period"][-2:]} for p in points], "quarter"),
    }


def employment_panel(rows):
    revised, legacy = [], []
    for period, rates in by_period(rows).items():
        if period < AGE_BREAK:
            legacy.extend(rates.values())
            continue
        revised.extend(rates.values())
        adult = rates[AGE_PREFIX + "30_59"]
        for age in ("16_24", "25_29"):
            youth = rates[AGE_PREFIX + age]
            revised.append({
                **youth, "series_id": f"cn_unemployment_gap_{age}_vs_30_59",
                "unit": "percentage_points", "value": round(youth["value"] - adult["value"], 8),
                "inputs": [youth, adult],
            })
    return {
        "methodology_break": AGE_BREAK,
        "methodology_url": "https://www.stats.gov.cn/sj/zxfb/202401/t20240117_1946641.html",
        "new_excludes_students": series(revised, render="line", connect_gaps=False),
        "legacy": series(legacy, render="points", connect_gaps=False),
    }


def credit_series(rows, start, end):
    points = []
    for row in rows:
        if "_credit_" not in row["series_id"] or not start <= row["period"] <= end:
            continue
        if row["unit"].endswith("_billion"):
            row = {**row, "unit": row["unit"].replace("_billion", "_trillion"), "value": row["value"] / 1000}
        points.append(row)
    return series(points, connect_gaps=False)


def credit_panel(cn, jp):
    return {
        "definition": "BIS credit from all sectors, market value, adjusted for breaks; households include NPISH",
        "views": ["nominal", "percent_gdp"],
        "shared_nominal_axis": False,
        "facets": [
            {"geography": "JP", "start": "1997Q4", "end": "2002Q4", "currency": "JPY",
             "series": credit_series(jp, "1997Q4", "2002Q4")},
            {"geography": "CN", "start": "2021Q4",
             "end": max(row["period"] for row in cn if "_credit_" in row["series_id"]),
             "currency": "CNY", "series": credit_series(cn, "2021Q4", "9999Q4")},
        ],
        "archived_comparison": {
            "vintage": BIS_CREDIT_ARCHIVE,
            "JP": credit_series(snapshot(JP / "bis.csv", BIS_CREDIT_ARCHIVE), "1997Q4", "2002Q4"),
            "CN": credit_series(snapshot(DATA / "bis.csv", BIS_CREDIT_ARCHIVE), "2021Q4", "2026Q1"),
        },
    }


def quarter_number(period):
    return int(period[:4]) * 4 + int(period[-1])


def housing_panel(rows, start, end):
    prices = [row for row in rows if row["series_id"].endswith("_bis_real_house_prices")]
    peak = max((r for r in prices if start <= r["period"] <= end), key=lambda row: row["value"])
    period_zero = quarter_number(peak["period"])
    points = [
        {**r, "raw_value": r["value"], "value": r["value"] / peak["value"] * 100,
         "unit": "index_peak_100", "quarter_from_peak": quarter_number(r["period"]) - period_zero}
        for r in prices if r["period"] >= peak["period"]
    ]
    return {
        "geography": peak["geography"],
        "peak": peak, "peak_search_window": {"start": start, "end": end},
        "source_coverage": {"start": prices[0]["period"], "end": prices[-1]["period"]},
        "series": series(points, connect_gaps=False),
    }


def civil_service_panel(rows):
    groups = defaultdict(list)
    for year, measures in by_period(rows).items():
        if not "1989" <= year <= "2024":
            continue
        old = year < "2012"
        tracks = ("old_1", "old_2") if old else (
            "comprehensive_grad", "comprehensive_university", "general_university"
        )
        applications = [measures[f"jp_civil_service_{name}_applications"] for name in tracks]
        grads = measures["jp_university_undergraduate_graduates"]
        regime = "old_I_II" if old else "comprehensive_and_general"
        groups[regime].append({
            "period": year, "value": 100 * sum(row["value"] for row in applications) / grads["value"],
            "series_id": f"jp_civil_service_intensity_{regime}",
            "frequency": "A", "unit": "applications_per_100_graduates",
            "inputs": [*applications, grads],
        })
    return {
        "methodology_break": "2012",
        "applicants_may_apply_more_than_once": True,
        "segments": [
            {"regime": regime, "series": series(points, connect_gaps=False)}
            for regime, points in groups.items()
        ],
    }


def bop_panel(rows, country):
    grouped = defaultdict(dict)
    for row in rows:
        key = (row["period"], row["frequency"])
        grouped[key][row["series_id"].removeprefix(f"{country.lower()}_bop_")] = row
    points = []
    for (period, frequency), values in grouped.items():
        total = values["current_account"]
        legacy = total["source_id"] == "JP_MOF_BPM5"
        split = "goods" in values and "services" in values
        components = ("goods_services", *BOP_COMPONENTS[2:]) if legacy and not split else BOP_COMPONENTS
        breakdown = {component: values[component]["value"] for component in components}
        difference = sum(breakdown[c] for c in components[:-1]) - breakdown["current_account"]
        if not legacy and abs(difference) > 2:
            raise ValueError(f"{country} {period} {frequency}: BoP mismatch of {difference} in source units")
        preliminary = total["source_id"] == "JP_MOF_PRELIM" or (
            country == "CN" and total["release_date"] == CN_BOP_PRELIMINARY
        )
        points.append({
            "period": period, "frequency": frequency, "release_date": total["release_date"],
            "vintage": total["vintage"], "source_id": total["source_id"],
            "source_url": total["source_url"], "status": "preliminary" if preliminary else "revised",
            "bpm_version": "BPM5" if legacy else "BPM6",
            "goods_services_split": split,
            "breakdown": {name: value / 10000 for name, value in breakdown.items()},
            "component_sum_minus_current_account_100_million": difference,
            "component_source_urls": {name: values[name]["source_url"] for name in components},
        })
    currency = "CNY" if country == "CN" else "JPY"
    return dict(geography=country, currency=currency, unit=f"{currency}_trillion", points=points)


def build(as_of=AS_OF):
    date.fromisoformat(as_of)
    track01 = track01_series(as_of)
    cn_bis = snapshot(DATA / "bis.csv", as_of)
    jp_bis = snapshot(JP / "bis.csv", as_of)
    property_data = snapshot(DATA / "property_fiscal.csv", as_of)
    jp_prices = snapshot(JP / "prices.csv", as_of)
    jp_households = snapshot(JP / "households.csv", as_of)
    cn_employment = snapshot(DATA / "employment.csv", as_of)
    cn_bop = bop_panel(snapshot(DATA / "bop.csv", as_of), "CN")
    cn_initial = bop_panel(
        [r for r in snapshot(DATA / "bop.csv", CN_BOP_PRELIMINARY) if r["release_date"] == CN_BOP_PRELIMINARY],
        "CN",
    )
    jp_bop = bop_panel(snapshot(JP / "bop.csv", as_of), "JP")
    jp_initial = bop_panel(
        [r for r in snapshot(JP / "bop.csv", JP_BOP_PRELIMINARY) if r["source_id"] == "JP_MOF_PRELIM"], "JP",
    )
    panels = {
        "01-credit": credit_panel(cn_bis, jp_bis),
        "02-housing": {
            "peak_adjusted": [
                housing_panel(jp_bis, "1985Q1", "1997Q4"),
                housing_panel(cn_bis, "2005Q2", "2021Q4"),
            ],
            "china_calendar": {
                "metric": "year_to_date_yoy",
                "series": series(property_data, connect_gaps=False),
                "reused_context": track01["cn_property_sales_area_ytd_yoy"],
            },
        },
        "03-prices": {
            "facets": [
                {"metric": metric, "CN": track01[cn_key],
                 "JP": grouped_series([r for r in jp_prices if r["series_id"] == jp_key],
                                      "source_id", connect_gaps=False)}
                for metric, cn_key, jp_key in [
                    ("gdp_deflator", "cn_gdp_deflator_yoy", "jp_gdp_deflator_yoy"),
                    ("core_cpi", "cn_core_cpi_yoy", "jp_core_cpi_yoy"),
                    ("producer_prices", "cn_ppi_yoy", "jp_cgpi_yoy"),
                ]
            ],
            "core_cpi_excludes": {"CN": ["food", "energy"], "JP": ["fresh_food"]},
            "producer_price_scope": {"CN": "industrial_producer_factory_gate", "JP": "domestic_corporate_goods"},
            "jp_deflator_sna_break": "1995Q1",
        },
        "04-households": {
            "CN": household_panel(snapshot(DATA / "households.csv", as_of)),
            "JP": {
                "frequency": "A", "basis": "sna_calendar_year",
                "focus_window": {"start": "1989", "end": "2002"}, "sna_break": "1994",
                "series": grouped_series(jp_households, "source_id", connect_gaps=False),
                "saving_ratio_definition": "net saving / (net disposable income + pension adjustment)",
            },
        },
        "05-employment": {
            "JP": civil_service_panel(snapshot(JP / "civil_service.csv", as_of)),
            "CN": employment_panel([row for row in cn_employment if row["frequency"] == "M"]),
            "cn_exam_context": [row for row in cn_employment if row["frequency"] == "A"],
        },
        "06-bop": {
            "shared_axis": False, "jp_bpm_break": "1996",
            "facets": [cn_bop, jp_bop],
            "featured": {
                "CN": next(row for row in cn_initial["points"] if row["period"] == "2026Q3" and row["frequency"] == "YTD"),
                "JP": jp_initial["points"][0],
            },
        },
    }
    return {
        name: {"schema_version": 1, "as_of": as_of, **panel}
        for name, panel in panels.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", default=AS_OF)
    parser.add_argument("--out", type=Path, default=DATA / "charts")
    args = parser.parse_args()
    for name, panel in build(args.as_of).items():
        path = args.out / f"{name}.json"
        payload = json.dumps(panel, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        atomic_write(path, lambda file: file.write(payload))
        print(path.name)


if __name__ == "__main__":
    main()
