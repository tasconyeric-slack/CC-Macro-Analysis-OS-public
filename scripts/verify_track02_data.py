"""Rebuild and verify the six chart payloads and the Section 04 return anchors."""

import argparse
import json
from math import prod
from pathlib import Path

import yaml

from build_track02_data import APC, AS_OF, DATA, JP, ROOT, build, read_csv

PRIVATE_RETURNS = ROOT / ".local_workspace/track02_sources/returns_inputs.json"


def check(condition, message):
    if not condition:
        raise ValueError(message)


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
    parser.add_argument("--charts", type=Path, default=DATA / "charts")
    parser.add_argument("--as-of", default=AS_OF)
    parser.add_argument("--returns-input", type=Path, default=PRIVATE_RETURNS)
    parser.add_argument("--require-returns", action="store_true")
    args = parser.parse_args()
    try:
        verify_sources()
        verify_charts(build(args.as_of), args.charts)
        if args.require_returns or args.returns_input.exists():
            verify_returns(json.loads(args.returns_input.read_text(encoding="utf-8")))
        else:
            print("SKIP Section 04 return anchors: supply local licensed inputs with --returns-input")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"FAIL {error}\n")


if __name__ == "__main__":
    main()
