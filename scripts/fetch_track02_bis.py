"""Import BIS credit and selected residential prices from downloaded CSV or ZIP."""

import argparse
import csv
import io
import math
import re
from calendar import monthrange
from collections import defaultdict
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from build_track02_data import DATA, ROOT, append_csv

BIS = "https://data.bis.org/bulkdownload"
CREDIT_DIMS = ("FREQ", "BORROWERS_CTY", "TC_BORROWERS", "TC_LENDERS", "VALUATION", "UNIT_TYPE", "TC_ADJUST")
HOUSING_DIMS = ("FREQ", "REF_AREA", "VALUE", "UNIT_MEASURE")
QUARTER = re.compile(r"\d{4}-?Q[1-4]")
CURRENCIES = {"CN": "CNY", "JP": "JPY"}
JP = ROOT / "data/static/jp_baseline"


@contextmanager
def open_csv(path):
    if path.suffix.lower() == ".zip":
        with ZipFile(path) as archive:
            csv_members = [name for name in archive.namelist() if name.lower().endswith(".csv")]
            if len(csv_members) != 1:
                raise ValueError(f"{path.name}: expected one CSV in archive")
            with io.TextIOWrapper(archive.open(csv_members[0]), encoding="utf-8-sig", newline="") as file:
                yield file
    else:
        with path.open(encoding="utf-8-sig", newline="") as file:
            yield file


def observations(path, dimensions, keys):
    with open_csv(path) as file:
        reader = csv.DictReader(file)
        columns = {header.split(":", 1)[0]: header for header in reader.fieldnames or ()}
        if not {*dimensions, "UNIT_MULT", "UNIT_MEASURE"}.issubset(columns):
            raise ValueError(f"{path.name}: missing BIS dimensions or unit multiplier")
        flat = {"TIME_PERIOD", "OBS_VALUE"}.issubset(columns)
        periods = [header for header in columns if QUARTER.fullmatch(header)]
        if not flat and not periods:
            raise ValueError(f"{path.name}: no observation columns")
        for row in reader:
            code = lambda field: row[columns[field]].split(":", 1)[0].strip()
            key = tuple(code(dim) for dim in dimensions)
            if key not in keys:
                continue
            expected_unit, multiplier = keys[key]
            if code("UNIT_MEASURE") != expected_unit or code("UNIT_MULT") != multiplier:
                raise ValueError(f"{path.name}: unexpected unit for {':'.join(key)}")
            pairs = (
                [(row[columns["TIME_PERIOD"]], row[columns["OBS_VALUE"]])]
                if flat else [(period, row[period]) for period in periods]
            )
            for period, value in pairs:
                if value in ("", "-", "…"):
                    continue
                if not QUARTER.fullmatch(period):
                    raise ValueError(f"{path.name}: invalid BIS quarter {period}")
                number = float(value)
                if not math.isfinite(number) or number < 0:
                    raise ValueError(f"{path.name}: invalid observation {value}")
                yield key, period.replace("-", ""), value


def parse(path, kind, countries, release_date, first, last):
    published = date.fromisoformat(release_date)
    if kind == "credit":
        keys = {
            ("Q", country, sector, "A", "M", unit, "A"): (measure, multiplier)
            for country in countries for sector in ("N", "H")
            for unit, measure, multiplier in (("XDC", CURRENCIES[country], "9"), ("770", "367", "0"))
        }
        dimensions = CREDIT_DIMS
    else:
        keys = {("Q", country, "R", "628"): ("628", "0") for country in countries}
        dimensions = HOUSING_DIMS

    rows = defaultdict(dict)
    for key, period, value in observations(path, dimensions, keys):
        if first <= period[:4] <= last:
            year = int(period[:4])
            month = int(period[-1]) * 3
            if date(year, month, monthrange(year, month)[1]) > published or (kind == "housing" and float(value) == 0):
                raise ValueError(f"{path.name}: invalid observation for {key} in {period}")
            if period in rows[key] and rows[key][period] != value:
                raise ValueError(f"{path.name}: conflicting value for {key} in {period}")
            rows[key][period] = value
    missing = keys.keys() - rows.keys()
    if missing:
        raise ValueError(f"{path.name}: missing BIS series {sorted(missing)}")

    records = []
    for key, values in sorted(rows.items()):
        country = key[1]
        if kind == "credit":
            sector = {"N": "nfc", "H": "household"}[key[2]]
            suffix, unit = ("nominal", CURRENCIES[country] + "_billion") if key[5] == "XDC" else ("gdp", "percent_gdp")
            series_id = f"{country.lower()}_bis_{sector}_credit_{suffix}"
        else:
            series_id, unit = f"{country.lower()}_bis_real_house_prices", "index_2010_100"
        for period, value in sorted(values.items()):
            records.append(dict(
                series_id=series_id, period=period, value=value, unit=unit, geography=country,
                release_date=release_date, vintage=release_date, frequency="Q",
                source_id="BIS", source_url=BIS,
            ))
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credit", type=Path, required=True)
    parser.add_argument("--housing", type=Path, required=True)
    parser.add_argument("--credit-vintage", type=date.fromisoformat, required=True)
    parser.add_argument("--housing-vintage", type=date.fromisoformat, required=True)
    parser.add_argument("--country", choices=["CN", "JP"], default="CN")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    first, last = ("1985", "2025") if args.country == "JP" else ("1985", "9999")
    args.out = args.out or ((JP if args.country == "JP" else DATA) / "bis.csv")
    try:
        rows = (
            parse(args.credit, "credit", [args.country], args.credit_vintage.isoformat(), first, last)
            + parse(args.housing, "housing", [args.country], args.housing_vintage.isoformat(), first, last)
        )
        count = append_csv(args.out, rows)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"BIS import failed: {error}\n")
    print(f"{args.out.name}: {count} new observations")


if __name__ == "__main__":
    main()
