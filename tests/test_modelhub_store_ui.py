"""ModelHub -> Download models sub-tab: wiring and safety rules (static checks).

The interactive flow (browse, details, download, Try it, community confirmation)
is exercised in a browser against the real sidecar; see docs/model-store.md.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tauri-ui" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "tauri-ui" / "js" / "modelstore.js").read_text(encoding="utf-8")
CSS = (ROOT / "tauri-ui" / "styles" / "premium.css").read_text(encoding="utf-8")


def test_subtabs_wrap_modelhub_without_moving_it():
    tab = HTML[HTML.index('id="tab-models"') : HTML.index('id="tab-wizard"')]
    assert (
        'id="mh-subtabs"' in tab
        and 'data-sub="mine"' in tab
        and 'data-sub="store"' in tab
    )
    assert 'id="mh-store-view"' in tab
    # the existing ModelHub elements and their ids are still inside the tab
    for el in (
        "game-select",
        "btnSetActiveModel",
        "btnDeleteModel",
        "mh-refresh",
        "active-model",
    ):
        assert f'id="{el}"' in tab, el
    assert 'src="./js/modelstore.js"' in HTML
    # "My models" parts are only hidden by a class while the store is shown
    assert (
        "#tab-models.mh-store-on > :not(.hero-status):not(.mh-subtabs):not(#mh-store-view)"
        in CSS
    )


def test_only_premium_api_and_no_html_injection():
    assert "innerHTML" not in JS and "insertAdjacentHTML" not in JS
    assert set(re.findall(r'invoke\("([a-z_]+)"', JS)) == {"premium_api"}
    for route in (
        "/premium/store/search",
        "/premium/store/download",
        "/premium/store/details",
        "/premium/store/try",
        "/premium/store/installed",
    ):
        assert route in JS


def test_official_vs_community_and_no_upload_in_the_app():
    assert "✓ Official" in JS and "Community" in JS
    # community installs need an explicit OK, sent to the backend
    assert (
        "accept_community: !!accepted" in JS and "I understand, install it anyway" in JS
    )
    assert "disabled: !st.accept" in JS
    # only the admin publishes: the app has no upload
    for word in (
        "upload_folder",
        "create_repo",
        "/premium/store/publish",
        "/premium/store/approve",
    ):
        assert word not in JS
    for word in ("subscribe", "checkout", "payment", "price"):
        assert word not in JS.lower()


def test_test_worlds_are_visible_but_not_recommended():
    assert '["dev", "🧪 Test worlds"]' in JS  # visible under their own filter
    assert 'm.audience === "dev" ? false' in JS  # never among the recommended ones
    assert "🧪 Test world" in JS


def test_details_drawer_shows_macro_f1_as_a_0_to_1_test_score_not_a_percentage():
    # AI Video Studio handoff 6.1: held-out macro-F1 was shown as "Learning score on new
    # pictures 90%"; held-out test pictures are not "new", and macro-F1 is not a percentage
    assert "Learning score on new pictures" not in JS
    # Studio note 2026-12-21: say it is the held-out pictures, not the card's fresh-world score
    assert (
        '"Held-out pictures (macro-F1)"' in JS
        and "The honest test on new levels (model page)" in JS
    )
    assert "x.toFixed(2)" in JS  # 0.90, not 90%
    assert 'bar("Guessing", t.baseline, "base", f1)' in JS
    assert (
        "pictures not used for training" in JS
        and 'it never saw. ` : "") + (m.score' not in JS
    )
    # success rate (a share of runs) still reads as a percentage
    assert '"Success on test runs"' in JS and 'pct + "%"' in JS


def test_the_app_ships_no_game_list_and_gets_covers_from_the_sidecar():
    """docs/online-store-design.md: new games need no new app version, and the window itself loads nothing from the
    internet (the sidecar fetches and checks covers)."""
    assert not (ROOT / "tauri-ui" / "js" / "store-meta.js").exists()
    assert not (ROOT / "tauri-ui" / "images" / "store").exists()
    assert "store-meta" not in HTML and "STORE_META" not in JS
    assert '"/premium/store/list"' in JS and '"/premium/store/cover"' in JS
    conf = json.loads(
        (ROOT / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8")
    )
    assert "img-src 'self' data: blob:;" in conf["tauri"]["security"]["csp"]
    assert '"🤖 Bot"' in JS and '"🧠 Learned AI"' in JS  # honest label on every card
    assert "hero-status { display: none; }" in CSS  # the games come first
