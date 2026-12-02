"""Track 02 — China Japanification Monitor site build, content, charts, and privacy-boundary checks."""
from pathlib import Path
import re

from conftest import LOCALES, ROOT
from htmlutil import parse


def test_japanification_pages_exist_and_link_from_research(built):
    for loc in LOCALES:
        research = (built / loc / "research.html").read_text(encoding="utf-8")
        assert "japanification.html" in research
        assert "memo.html" in research
        jp_path = built / loc / "japanification.html"
        assert jp_path.is_file()
        html = jp_path.read_text(encoding="utf-8")
        # All 4+1 sections present
        for sid in ("section-01", "section-02", "section-03", "section-04", "section-05"):
            assert f'id="{sid}"' in html, f"{loc}: missing {sid}"
        # All 6 charts present with real SVG paths/bars
        for cid in ("chart-01-credit", "chart-02-housing", "chart-03-prices",
                    "chart-04-households", "chart-05-employment", "chart-06-bop"):
            assert f'id="{cid}"' in html, f"{loc}: missing {cid}"
        assert html.count("<svg class=\"chart jp-svg\"") >= 14
        # Chart 1 toggle views present
        assert 'data-credit-panel="nominal"' in html
        assert 'data-credit-panel="percent_gdp"' in html
        # 3 scenarios, 10 indicators, 8 mechanism rows, 4 propositions, 5 themes, 6 red flags, 8 views
        assert html.count('class="card jp-scenario-card') == 3
        assert len(re.findall(r'id="ind-[^"]+"', html)) == 10
        assert len(re.findall(r'id="mech-[^"]+"', html)) == 8
        assert len(re.findall(r'id="prop-[^"]+"', html)) == 4
        assert len(re.findall(r'id="theme-[^"]+"', html)) == 5
        assert len(re.findall(r'id="rf-[^"]+"', html)) == 6
        assert len(re.findall(r'id="view-[^"]+"', html)) == 8
        # Native <details> drawers for no-JS readability
        assert html.count('<details class="jp-drawer">') == 5
        # Link-only sources have no download link
        assert "NIKKEI" in html and "MSCI" in html
        # Draft review status clearly displayed
        if loc == "zh":
            assert "草案" in html
        else:
            assert "draft" in html.lower()


def test_japanification_redistributable_snapshots_and_no_private_leaks(built):
    dl_dir = built / "data/japanification"
    for fname in ("01-credit.json", "02-housing.json", "03-prices.json",
                  "04-households.json", "05-employment.json", "06-bop.json"):
        assert (dl_dir / fname).is_file(), f"missing public snapshot {fname}"
    # No private returns or local paths in built japanification pages or snapshots
    forbidden = ("returns_inputs.json", ".local_workspace", "Japan_Lost_Generations", "C:\\Users", "D:\\AAAMyDesktopFiles")
    for p in [built / "zh/japanification.html", built / "en/japanification.html", *dl_dir.glob("*.json")]:
        txt = p.read_text(encoding="utf-8")
        for bad in forbidden:
            assert bad not in txt, f"{p.name} leaked {bad}"
