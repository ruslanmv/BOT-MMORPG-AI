"""Premium AutoTeach launcher wiring (static checks; the interactive flow is
exercised with Playwright in docs/premium-autoteach-m0-m1-evidence.md)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tauri-ui" / "index.html").read_text(encoding="utf-8")
MAIN_JS = (ROOT / "tauri-ui" / "main.js").read_text(encoding="utf-8")
PREMIUM_JS = (ROOT / "tauri-ui" / "js" / "premium.js").read_text(encoding="utf-8")
MAIN_RS = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")


def test_premium_tab_present_and_existing_tabs_kept():
    for tab in (
        "dashboard",
        "wizard",
        "teach",
        "train",
        "models",
        "run",
        "strategist",
        "premium",
    ):
        assert f'data-tab="{tab}"' in HTML
    assert 'id="tab-premium"' in HTML and 'id="premium-root"' in HTML
    assert HTML.index('src="./js/premium.js"') < HTML.index('src="./main.js"')


def test_main_js_routes_premium_tab():
    assert 'premium: "Premium · AutoTeach"' in MAIN_JS
    assert "window.PremiumAutoTeach.onShow()" in MAIN_JS


def test_premium_js_has_no_html_injection_or_other_commands():
    assert "innerHTML" not in PREMIUM_JS and "insertAdjacentHTML" not in PREMIUM_JS
    assert set(re.findall(r'invoke\("([a-z_]+)"', PREMIUM_JS)) == {"premium_api"}
    assert "Approve & Start AutoTeach" in PREMIUM_JS


def test_rust_command_registered_with_allowlist():
    assert "async fn premium_api(" in MAIN_RS
    assert re.search(r"generate_handler!\[[^\]]*\bpremium_api\b", MAIN_RS, re.DOTALL)
    assert "premium_route_allowed(&m, &path)" in MAIN_RS


def test_no_billing_wording():
    for word in ("subscribe", "checkout", "payment", "price"):
        assert word not in PREMIUM_JS.lower()
