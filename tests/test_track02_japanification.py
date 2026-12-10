"""Track 02 v3.2 public datasets, data contracts and site integration."""
import csv
import importlib.util
import json
import re
import subprocess
import sys

import pytest

from conftest import LOCALES, ROOT


TRACK02_PAGES = (
    "japanification.html",
    "japanification-research.html",
    "japanification-alpha.html",
    "library.html",
)
VERIFY_V3 = [sys.executable, "-X", "utf8", str(ROOT / "scripts/verify_track02_data.py"), "--v3-dir"]
DATA = ROOT / "data/demo/cn-japanification"


def test_track02_all_views_render_real_marks_and_category_ids():
    spec = importlib.util.spec_from_file_location("track02_site_charts", ROOT / "site/japanification.py")
    charts = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "site"))
    try:
        spec.loader.exec_module(charts)
    finally:
        sys.path.pop(0)
    bundle = json.loads((DATA / "v3/v3_bundle.json").read_text(encoding="utf-8"))
    marks = re.compile(r'class="(?:jp-line|jp-bar|jp-dot)\b')
    for chart in bundle["charts"]:
        for view in chart["views"]:
            for loc in LOCALES:
                svg = str(charts._render_view_svg(view, chart["id"], loc))
                context = (chart["id"], view["id"], loc)
                assert marks.search(svg), context
                assert not re.search(r"\[object Object\]|\{'id':|(?:NaN|Infinity)", svg), context
            if view["x_mode"] == "category":
                categories, _, _, _ = charts._resolve_categories(view)
                assert categories == [item["id"] for item in view["categories"]]


def test_track02_four_layers_exist_and_link_cleanly(built):
    for loc in LOCALES:
        research = (built / loc / "research.html").read_text(encoding="utf-8")
        assert "japanification.html" in research
        assert "memo.html" in research

        for page in TRACK02_PAGES:
            p = built / loc / page
            assert p.is_file(), f"{loc}: missing {page}"
            html = p.read_text(encoding="utf-8")
            for target in TRACK02_PAGES:
                assert f'href="{target}"' in html, f"{loc}/{page}: missing subnav link to {target}"
            # Zero simulators, zero defensive draft disclaimers, zero empty cohort tracker / micro occupation tables
            assert "wb-debt-simulator" not in html
            assert "研究草案，待 Owner 确认" not in html
            assert 'id="cohort-tracker"' not in html
            assert 'id="occ-tbody"' not in html

        # 01 / Monitor assertions (Japan 5-phase anatomy, CN-JP scorecard, 5-node connected flow, 3x3 scenario matrix)
        mon = (built / loc / "japanification.html").read_text(encoding="utf-8")
        assert 'id="japan-anatomy"' in mon
        assert mon.count('class="jp-phase-step') == 5
        assert 'id="cn-jp-scorecard"' in mon
        assert 'id="monitor-explorer"' in mon
        assert mon.count('class="jp-flow-node') == 5
        assert 'class="jp-table jp-scenario-matrix"' in mon
        assert 'id="chart-05-employment"' in mon

        # 02 / Research assertions (Japan macro anatomy + CN-JP comparison + concise youth & automation)
        res = (built / loc / "japanification-research.html").read_text(encoding="utf-8")
        assert 'id="res-japan"' in res
        assert 'id="res-cn-jp"' in res
        assert 'id="chart-05-employment"' in res
        assert ('关键证据锚点' if loc == 'zh' else 'Key Evidence Anchors') in res
        assert ('中日 GDP 平减指数与名义/实际增速' if loc == 'zh' else 'CN–JP GDP Deflator &amp; Real/Nominal Growth') in res
        assert ('H4 · 外部需求' if loc == 'zh' else 'H4 · External Demand') in res
        assert '2027Q1 GDP deflator ≥ 0%' not in res
        for cid in ("c01-gdp-deflator", "c02-housing", "c03-credit", "c04-flow-of-funds",
                    "c05-profit-wages", "c06-households", "c07-youth-unemployment", "c08-cohorts-ai"):
            assert f'data-jp-chart="{cid}"' in res, f"{loc}: missing chart {cid}"

        # 03 / Structural Alpha assertions (hard data only)
        alp = (built / loc / "japanification-alpha.html").read_text(encoding="utf-8")
        assert 'data-jp-chart="c09-industry-growth"' in alp
        assert 'data-jp-chart="c10-alpha-returns"' in alp
        assert len(re.findall(r'id="rf\d+"', alp)) == 6

        # 04 / Research Framework Library (unnumbered 4 thematic pillars, no 01-13 file IDs)
        lib = (built / loc / "library.html").read_text(encoding="utf-8")
        assert lib.count('class="card jp-pillar-card') == 4
        assert 'id="report-01"' not in lib
        assert 'id="report-13"' not in lib
        for chart_id in ("c11-rates-dsr", "c12-demographics"):
            assert f'href="japanification-research.html#chart-{chart_id}"' in lib
        assert '../data/japanification/v3/charts/' not in lib


def test_track02_v3_datasets_integrity_and_no_private_leaks(built):
    v3_dir = built / "data/japanification/v3"
    verified = subprocess.run(
        [*VERIFY_V3, str(v3_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert verified.returncode == 0, verified.stdout + verified.stderr
    bundle_path = v3_dir / "v3_bundle.json"
    assert bundle_path.is_file()
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert bundle["schema_version"] == "track02-v3.2"
    assert bundle["signoff"]["status"] == "pending"
    assert len(bundle["library"]["pillars"]) == 4
    assert len(bundle["charts"]) == 12
    page = bundle["research_page"]
    assert len(page["scorecard"]) == 7
    assert [row["id"] for row in page["thesis_bridge"]] == ["H0", "H1", "H2", "H3", "H4"]
    assert len(page["chapter_counter_cases"]) == 4

    forbidden = (".local_workspace", "C:\\Users", "D:\\AAAMyDesktopFiles", "returns_inputs.json")
    check_files = [
        *[built / loc / p for loc in LOCALES for p in TRACK02_PAGES],
    ]
    for f in check_files:
        txt = f.read_text(encoding="utf-8")
        for bad in forbidden:
            assert bad not in txt, f"{f.name} leaked {bad}"


def series(bundle, chart_id, view_id, series_id):
    chart = next(c for c in bundle["charts"] if c["id"] == chart_id)
    view = next(v for v in chart["views"] if v["id"] == view_id)
    return next(s["points"] for s in view["series"] if s["id"] == series_id)


def test_track02_same_period_apc_and_youth_anchors():
    bundle = json.loads((DATA / "v3/v3_bundle.json").read_text(encoding="utf-8"))
    values = {}
    with (DATA / "households.csv").open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            if row["period"].endswith("Q3") and row["series_id"].endswith("_pc_ytd"):
                key = row["period"], row["series_id"]
                vintage = row["vintage"][:10]
                if vintage <= bundle["as_of"] and (key not in values or vintage >= values[key][0]):
                    values[key] = (vintage, float(row["value"]))
    levels = series(bundle, "c06-households", "cn_apc_q3", "cn_apc")
    for point in levels:
        spending = values[point["x"], "cn_household_consumption_pc_ytd"][1]
        income = values[point["x"], "cn_household_disposable_income_pc_ytd"][1]
        assert point["is_ytd"] is True
        assert point["y"] == round(100 * spending / income, 2)
    assert {p["x"]: p["y"] for p in levels}["2019Q3"] == 67.58
    for series_id in ("cn_apc_e", "jp_apc_e"):
        points = series(bundle, "c06-households", "event_apc", series_id)
        assert next(p["y"] for p in points if p["x"] == 0) == 0
    for age, values in (("1624", [15.79, 16.64, 16.81]), ("2529", [6.68, 7.07, 7.28])):
        points = series(bundle, "c07-youth-unemployment", "cn_jan_oct", f"avg_{age}")
        assert [p["y"] for p in points] == values
    card = bundle["library"]["evidence_cards"]["ev_youth_break_2022"]
    for loc in LOCALES:
        assert card["robustness"][loc] in card["definition"][loc]
        assert card["june_comparison"][loc] in card["definition"][loc]


@pytest.mark.parametrize(("field", "value", "error"), [
    ("y", float("nan"), "non-finite"),
    ("y", float("inf"), "non-finite"),
    ("note", r"D:\another-workspace\input.csv", "local path"),
    ("x", 1, "must be T"),
    ("month", {"x": 2023.5, "y": 20.1, "cal": "2023-07"}, "methodology splice"),
    ("deflator_vintage", 999, "Event Time and calendar deflators differ"),
    ("apc_delta", 65.31, "matched Q1–Q3 changes from T0"),
    ("reversed_timeline", None, "axis must be strictly increasing"),
    ("bare_category", "unlocalized_category", "bare category key"),
    ("bare_evidence_value", "unlocalized_value", "expected bilingual text"),
    ("missing_demographics", None, "expected twelve V3 chart groups"),
])
def test_track02_verifier_rejects_invalid_bundle(tmp_path, field, value, error):
    data = DATA / "v3/v3_bundle.json"
    bundle = json.loads(data.read_text(encoding="utf-8"))
    if field == "month":
        monthly = next(v for v in bundle["charts"][6]["views"] if v["id"] == "cn_monthly")
        next(s for s in monthly["series"] if s["id"] == "old_1624")["points"].append(value)
    elif field == "deflator_vintage":
        series(bundle, "c01-gdp-deflator", "jp_calendar", "jp_defl_c")[5]["y"] = value
    elif field == "apc_delta":
        series(bundle, "c06-households", "event_apc", "cn_apc_e")[-1]["y"] = value
    elif field == "reversed_timeline":
        series(bundle, "c11-rates-dsr", "private_dsr", "cn_dsr").reverse()
    elif field == "bare_category":
        series(bundle, "c12-demographics", "older_share", "cn_older_share")[0]["x"] = value
    elif field == "bare_evidence_value":
        bundle["library"]["evidence_cards"]["ev_demographics"]["value"] = value
    elif field == "missing_demographics":
        bundle["charts"].pop()
    else:
        points = bundle["charts"][0]["views"][0]["series"][0]["points"]
        next(p for p in points if p["x"] == 0)[field] = value
    (tmp_path / "v3_bundle.json").write_text(json.dumps(bundle), encoding="utf-8")
    result = subprocess.run([*VERIFY_V3, str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1 and error in result.stderr, result.stderr
