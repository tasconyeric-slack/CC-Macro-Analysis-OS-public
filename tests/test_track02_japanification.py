"""Track 02 — China Japanification Observatory Workbench, Research Library, v2 JSON & privacy checks."""
import json
import re

from conftest import LOCALES


def test_japanification_workbench_and_library_zero_loss(built):
    for loc in LOCALES:
        # Navigation alignment across Track 01 (index), Track 02 (japanification), and Library
        for page in ("index.html", "japanification.html", "library.html", "research.html"):
            p_html = (built / loc / page).read_text(encoding="utf-8")
            assert 'href="index.html"' in p_html, f"{loc}/{page}: missing index link"
            assert 'href="japanification.html"' in p_html, f"{loc}/{page}: missing japanification link"
            assert 'href="library.html"' in p_html, f"{loc}/{page}: missing library link"

        # 1. Track 02 Workbench (japanification.html)
        wb_path = built / loc / "japanification.html"
        assert wb_path.is_file()
        wb = wb_path.read_text(encoding="utf-8")
        for sid in ("workbench-hero", "workbench-mechanism", "workbench-cycles",
                    "workbench-models", "workbench-return", "workbench-library-cta", "jp-evidence-drawer"):
            assert f'id="{sid}"' in wb, f"{loc}: missing workbench section {sid}"
        # 5 Hero KPI cards, 4 Hypotheses, 5 layers / 8 mechanism nodes, 5 cycle tabs, 6 industry matrix rows
        assert len(re.findall(r'data-drawer-kind="metric"', wb)) == 5
        assert len(re.findall(r'data-drawer-kind="hypothesis"', wb)) == 4
        assert len(re.findall(r'data-drawer-kind="node"', wb)) == 8
        assert len(re.findall(r'data-cycle-tab="[^"]+"', wb)) == 5
        assert len(re.findall(r'data-drawer-kind="industry"', wb)) == 6
        # Charts 1-4 embedded in unified explorer + simulator + (S-I)+(T-G)=CA identity
        for cid in ("chart-01-credit", "chart-02-housing", "chart-03-prices", "chart-04-households"):
            assert f'id="{cid}"' in wb, f"{loc}: missing {cid} in workbench"
        assert 'data-credit-panel="nominal"' in wb
        assert 'data-credit-panel="percent_gdp"' in wb
        assert 'data-cycle-align="calendar"' in wb
        assert 'data-cycle-align="post_peak"' in wb
        assert 'id="wb-debt-simulator"' in wb
        assert "(S - I) + (T - G) = CA" in wb
        assert 'data-v2-url="../data/japanification/japanification_v2.json"' in wb
        if loc == "zh":
            assert "草案" in wb
        else:
            assert "draft" in wb.lower()

        # 2. Research Library (library.html) — 100% zero-loss archive
        lib_path = built / loc / "library.html"
        assert lib_path.is_file()
        lib = lib_path.read_text(encoding="utf-8")
        for sid in ("lib-scenarios", "lib-pillars", "lib-indicators", "lib-mechanisms",
                    "lib-employment", "lib-buyside", "lib-monographs", "lib-evidence"):
            assert f'id="{sid}"' in lib, f"{loc}: missing library section {sid}"
        assert lib.count('class="card jp-scenario-card') == 3
        assert len(re.findall(r'id="pillar-[^"]+"', lib)) == 5
        assert len(re.findall(r'id="ind-[^"]+"', lib)) == 10
        assert len(re.findall(r'id="mech-[^"]+"', lib)) == 8
        assert len(re.findall(r'id="prop-[^"]+"', lib)) == 4
        assert len(re.findall(r'id="theme-[^"]+"', lib)) == 5
        assert len(re.findall(r'id="rf-[^"]+"', lib)) == 6
        assert len(re.findall(r'id="monograph-m0[1-7]"', lib)) == 7
        assert len(re.findall(r'id="view-[^"]+"', lib)) == 8
        for cid in ("chart-05-employment", "chart-06-bop"):
            assert f'id="{cid}"' in lib, f"{loc}: missing {cid} in library"
        assert "NIKKEI" in lib and "MSCI" in lib


def test_japanification_v2_json_and_no_private_leaks(built):
    dl_dir = built / "data/japanification"
    for fname in ("01-credit.json", "02-housing.json", "03-prices.json",
                  "04-households.json", "05-employment.json", "06-bop.json",
                  "japanification_v2.json"):
        assert (dl_dir / fname).is_file(), f"missing public snapshot {fname}"

    v2 = json.loads((dl_dir / "japanification_v2.json").read_text(encoding="utf-8"))
    for key in ("meta", "hero_metrics", "hypotheses", "mechanism_layers", "mechanism_nodes",
                "mechanism_edges", "historical_cycles", "sector_balance_sheet",
                "employment_snapshot", "industry_matrix", "simulator_defaults", "library_index"):
        assert key in v2, f"japanification_v2.json missing {key}"
    assert len(v2["hero_metrics"]) == 5
    assert len(v2["hypotheses"]) == 4
    assert len(v2["mechanism_nodes"]) == 8
    assert len(v2["industry_matrix"]) == 6
    assert len(v2["sector_balance_sheet"]["sectors"]) == 5
    # Missing balance-sheet fields must remain explicitly null (zero fabricated data)
    gov = next(s for s in v2["sector_balance_sheet"]["sectors"] if s["id"] == "government")
    assert gov["stock"]["value"] is None and gov["stock"]["gap_note"]

    # No private returns or local paths in built pages or snapshots
    forbidden = ("returns_inputs.json", ".local_workspace", "Japan_Lost_Generations", "C:\\Users", "D:\\AAAMyDesktopFiles")
    for p in [built / "zh/japanification.html", built / "en/japanification.html",
              built / "zh/library.html", built / "en/library.html", *dl_dir.glob("*.json")]:
        txt = p.read_text(encoding="utf-8")
        for bad in forbidden:
            assert bad not in txt, f"{p.name} leaked {bad}"
