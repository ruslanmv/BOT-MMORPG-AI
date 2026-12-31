"""Public and desktop builds must ship the same approved robot."""

import hashlib
import json
from pathlib import Path

import pytest

from devtools.next_games import roadmap_site

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
WEB_ICON = "images/brand/logo-a.png"


def test_original_and_both_offline_copies():
    source = ROOT / "assets/images/brand/logo-a.png"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == (
        "bfc302178a4eb81664ecfd0ec50b6a2344695737e816ced669dbafd10887de19"
    )
    png = (ROOT / "src-tauri/icons/128x128.png").read_bytes()
    assert (
        png
        == (DOCS / WEB_ICON).read_bytes()
        == (ROOT / "tauri-ui/images/logo-a.png").read_bytes()
    )
    ui = (ROOT / "tauri-ui/index.html").read_text(encoding="utf-8")
    assert 'class="brand-icon" src="./images/logo-a.png"' in ui
    assert 'rel="icon" type="image/png" href="./images/logo-a.png"' in ui


@pytest.mark.parametrize(
    "name", ["index", "benchmarks", "games", "premium", "planned", "roadmap", "privacy"]
)
def test_logo_and_favicon_survive_site_build(name):
    page = (DOCS / f"{name}.html").read_text(encoding="utf-8")
    assert f'href="{WEB_ICON}"' in page.split("</head>")[0]
    assert 'href="brand.css"' in page and (DOCS / "brand.css").is_file()
    nav = page.split("<nav", 1)[1].split("</nav>", 1)[0]
    assert nav.count(f'src="{WEB_ICON}"') == 1
    assert "BOT-MMORPG-<b>AI</b>" in nav
    if name in ("planned", "roadmap"):
        generated = roadmap_site.shell("Example", "Test", "sample.html", "")
        assert f'src="{WEB_ICON}"' in generated and 'href="brand.css"' in generated


def test_bundle_icons_are_decodable_with_transparency():
    image = pytest.importorskip("PIL.Image")
    app = ROOT / "src-tauri"
    bundle = json.loads((app / "tauri.conf.json").read_bytes())["tauri"]["bundle"]
    for file in bundle["icon"]:
        with image.open(app / file) as icon:
            icon.load()
            assert icon.mode == "RGBA" and icon.getchannel("A").getextrema() == (0, 255)
            if icon.format == "ICO":
                assert icon.ico.sizes() == {
                    (n, n) for n in (16, 24, 32, 48, 64, 128, 256)
                }
            elif icon.format == "ICNS":
                assert icon.size == (1024, 1024)
            else:
                assert Path(file).stem == "%dx%d" % icon.size
    for card, size in (
        ("assets/images/brand/banner.png", (2560, 800)),
        ("docs/images/brand/share.jpg", (1200, 630)),
    ):
        with image.open(ROOT / card) as tile:
            assert tile.size == size
            tile.verify()
