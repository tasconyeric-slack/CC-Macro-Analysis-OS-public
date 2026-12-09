"""Track 02 v3.1 — Macro-first China Japanification Monitor, Deep Research, Alpha & Thematic Framework checks."""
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
    assert len(bundle["library"]["pillars"]) == 4

    forbidden = (".local_workspace", "C:\\Users", "D:\\AAAMyDesktopFiles", "returns_inputs.json")
    check_files = [
        *[built / loc / p for loc in LOCALES for p in TRACK02_PAGES],
    ]
    for f in check_files:
        txt = f.read_text(encoding="utf-8")
        for bad in forbidden:
            assert bad not in txt, f"{f.name} leaked {bad}"


@pytest.mark.parametrize(("field", "value", "error"), [
    ("y", float("nan"), "non-finite"),
    ("y", float("inf"), "non-finite"),
    ("note", r"D:\another-workspace\input.csv", "local path"),
    ("x", 1, "must be T"),
    ("month", {"x": 2023.5, "y": 20.1, "cal": "2023-07"}, "methodology splice"),
])
def test_track02_verifier_rejects_invalid_bundle(tmp_path, field, value, error):
    data = ROOT / "data/demo/cn-japanification/v3/v3_bundle.json"
    bundle = json.loads(data.read_text(encoding="utf-8"))
    if field == "month":
        monthly = next(v for v in bundle["charts"][6]["views"] if v["id"] == "cn_monthly")
        next(s for s in monthly["series"] if s["id"] == "old_1624")["points"].append(value)
    else:
        points = bundle["charts"][0]["views"][0]["series"][0]["points"]
        next(p for p in points if p["x"] == 0)[field] = value
    (tmp_path / "v3_bundle.json").write_text(json.dumps(bundle), encoding="utf-8")
    result = subprocess.run([*VERIFY_V3, str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 1 and error in result.stderr, result.stderr
