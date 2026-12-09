"""Replay a saved NBS household-income or age-group unemployment CSV."""

import argparse
import csv
import io
import re
import unicodedata
from calendar import monthrange
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlparse

from build_track02_data import AGE_BREAK, AGE_PREFIX, DATA, INCOME, SPENDING, append_csv

NBS = "https://data.stats.gov.cn/"
HOUSEHOLD = (INCOME, SPENDING)
NEW_AGE = tuple(AGE_PREFIX + age for age in ("16_24", "25_29", "30_59"))
OLD_AGE = AGE_PREFIX + "16_24_legacy"
MISSING = {"", "-", "--", "…", "—", ".."}


def metric_id(label, dataset):
    if dataset == "households":
        if label in HOUSEHOLD:
            return label
        # Median, rural, urban and year-on-year rows have different meanings.
        household_labels = {
            "全国居民人均可支配收入": INCOME,
            "全国居民人均消费支出": SPENDING,
            "居民人均可支配收入累计值": INCOME,
            "居民人均消费支出累计值": SPENDING,
        }
        return household_labels.get(label.removesuffix("(元)").rstrip())
    if label in (*NEW_AGE, OLD_AGE):
        return label
    if "失业率" not in label:
        return None
    excludes_students = any(marker in label for marker in (
        "不含在校生", "不包括在校生", "不包含在校生", "不包括在校学生", "不包含在校学生",
    ))
    for age, series_id in zip(("16-24", "25-29", "30-59"), NEW_AGE):
        if age in re.sub("[—–－至]", "-", label):
            if excludes_students:
                return series_id
            if age == "16-24" and "城镇" in label:
                return OLD_AGE
    return None


def normalize_period(text, freq):
    pattern = r"(\d{4})(?:-?Q|年?第?)([1-4])(?:季度|季|SS)?" if freq == "Q" else r"(\d{4})[-年]?(0?[1-9]|1[012])(?:月|MM)?"
    if freq == "Q" and re.fullmatch(r"\d{4}0[1-4]SS", text):
        return f"{text[:4]}Q{text[5]}"
    match = re.fullmatch(pattern, text, re.IGNORECASE)
    if match is None:
        return None
    year, part = match.groups()
    return f"{year}Q{part}" if freq == "Q" else f"{year}-{int(part):02d}"


def cells(table, dataset, freq):
    for index, row in enumerate(table):
        if not row or row[0] not in ("period", "时间", "日期", "指标", "指标名称"):
            continue
        periods = [normalize_period(column, freq) for column in row[1:]]
        if row[0] in ("指标", "指标名称"):
            for record in table[index + 1:]:
                series_id = metric_id(record[0], dataset)
                if series_id:
                    yield from (
                        (period, series_id, value) for period, value in zip(periods, record[1:]) if period
                    )
        else:
            labels = [metric_id(column, dataset) for column in row[1:]]
            for record in table[index + 1:]:
                period = normalize_period(record[0], freq)
                if period is None:
                    raise ValueError(f"invalid period {record[0]!r}")
                yield from ((period, series_id, val) for series_id, val in zip(labels, record[1:]) if series_id)
        return
    raise ValueError("missing NBS period or indicator header")


def parse(text, dataset, vintage, release_date, source_url):
    table = [
        [unicodedata.normalize("NFKC", cell).strip() for cell in row]
        for row in csv.reader(io.StringIO(text)) if any(cell.strip() for cell in row)
    ]
    freq = "Q" if dataset == "households" else "M"
    observations = {}
    for period, series_id, text in cells(table, dataset, freq):
        if text in MISSING:
            continue
        value = Decimal(text.replace(",", "").removesuffix("%"))
        if not value.is_finite() or value < 0 or (freq == "M" and value > 100):
            raise ValueError(f"{period} {series_id}: invalid value {text!r}")
        if series_id == INCOME and value == 0:
            raise ValueError(f"{period}: disposable income must be positive")
        month = int(period[-1]) * 3 if freq == "Q" else int(period[-2:])
        year = int(period[:4])
        period_end = date(year, month, monthrange(year, month)[1])
        if not period_end <= (release_date or vintage) <= vintage:
            raise ValueError(f"{period}: observation, release and vintage dates are out of order")
        values = observations.setdefault(period, {})
        if series_id in values and values[series_id] != value:
            raise ValueError(f"{period} {series_id}: conflicting values")
        values[series_id] = value
    if not observations:
        raise ValueError("no supported observations")
    result = []
    for period, values in sorted(observations.items()):
        if dataset == "employment" and "2023-07" <= period < AGE_BREAK:
            raise ValueError(f"{period}: age-group unemployment publication was suspended")
        expected = HOUSEHOLD if freq == "Q" else ((OLD_AGE,) if period < AGE_BREAK else NEW_AGE)
        if values.keys() != set(expected):
            raise ValueError(f"{period}: expected exactly {', '.join(expected)}")
        for series_id, value in values.items():
            result.append(dict(
                series_id=series_id, period=period, value=format(value.normalize(), "f"),
                unit="CNY_per_person" if freq == "Q" else "percent",
                geography="CN", frequency=freq, vintage=vintage.isoformat(),
                release_date=release_date.isoformat() if release_date else "",
                source_id="NBS", source_url=source_url,
            ))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=["households", "employment"])
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--vintage", type=date.fromisoformat, required=True)
    parser.add_argument("--release-date", type=date.fromisoformat)
    parser.add_argument("--source-url", default=NBS)
    parser.add_argument("--encoding", default="utf-8-sig")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    source = urlparse(args.source_url)
    if source.scheme != "https" or source.netloc not in {"data.stats.gov.cn", "www.stats.gov.cn"}:
        parser.error("--source-url must point to an HTTPS NBS source")
    path = args.out or (DATA / f"{args.dataset}.csv")
    try:
        incoming = parse(
            args.csv.read_text(encoding=args.encoding), args.dataset, args.vintage, args.release_date, args.source_url
        )
        count = append_csv(path, incoming)
    except (OSError, ValueError, InvalidOperation) as error:
        parser.exit(1, f"NBS import failed: {error}\n")
    print(f"{path.name}: {count} new observations")


if __name__ == "__main__":
    main()
