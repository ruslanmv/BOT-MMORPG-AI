"""Premium AutoTeach launcher wiring (static checks; the interactive flow is
exercised with Playwright in docs/premium-autoteach-m0-m1-evidence.md)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tauri-ui" / "index.html").read_text(encoding="utf-8")
MAIN_JS = (ROOT / "tauri-ui" / "main.js").read_text(encoding="utf-8")
PREMIUM_JS = (ROOT / "tauri-ui" / "js" / "premium.js").read_text(encoding="utf-8")
TEACHER_JS = (ROOT / "tauri-ui" / "js" / "teacher-settings.js").read_text(
    encoding="utf-8"
)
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
    assert "Approve & start training" in PREMIUM_JS
    assert "innerHTML" not in TEACHER_JS and "insertAdjacentHTML" not in TEACHER_JS
    assert set(re.findall(r'invoke\("([a-z_]+)"', TEACHER_JS)) == {"premium_api"}


def test_rust_command_registered_with_allowlist():
    assert "async fn premium_api(" in MAIN_RS
    assert re.search(r"generate_handler!\[[^\]]*\bpremium_api\b", MAIN_RS, re.DOTALL)
    assert "premium_route_allowed(&m, &path)" in MAIN_RS


def test_no_billing_wording():
    for word in ("subscribe", "checkout", "payment", "price"):
        assert word not in PREMIUM_JS.lower()


def test_redesign_views_and_safety_rules():
    """PR #96: Welcome -> Game -> Setup -> Train -> Review, with the old safety rules."""
    for text in (
        "Meet your AI gaming companion",
        "Choose your game",
        "Let's train your AI",
        "Your AI is learning!",
        "Your AI is ready to review!",
        "Review AI in ModelHub",
        "Train another AI",
        "Restore previous AI",
        "Manage teacher",
    ):
        assert text in PREMIUM_JS, text
    # the start button only works for the current plan and its hash
    assert "state.planKey !== JSON.stringify(s)" in PREMIUM_JS
    assert "{ plan: state.plan, approved_hash: state.planHash }" in PREMIUM_JS
    # consent is per plan: cleared whenever the plan is invalidated, required before cloud plans
    assert "state.sel.cloud_consent = false" in PREMIUM_JS
    assert "Tick the box below to allow OllaBridge Cloud for this plan" in PREMIUM_JS
    # cloud is never picked for you; a saved Local preference may be
    assert (
        'if (pref === "ollabridge_local" && allowed.includes(pref)) return pref;'
        in PREMIUM_JS
    )
    # metrics are labeled honestly
    assert "Macro F1 score, not gameplay success rate." in PREMIUM_JS
    for word in ("subscribe", "checkout", "payment", "price"):
        assert word not in TEACHER_JS.lower()


def test_ai_teacher_settings_pane_is_wired():
    assert (
        'data-settings-tab="ai-teacher"' in HTML
        and 'data-settings-pane="ai-teacher"' in HTML
    )
    assert 'id="tt-root"' in HTML and 'src="./js/teacher-settings.js"' in HTML
    assert "window.teacherSettings.open()" in HTML
    # a cloud vision test needs its own tick; saving never starts cloud activity
    assert "OK to send one made-up test picture" in TEACHER_JS
    assert (
        "disabled: st.testing || !st.cloudModel || !st.cloudTestConsent" in TEACHER_JS
    )
    for route in (
        "/premium/teacher/settings",
        "/premium/teacher/local/models",
        "/premium/gateway/preflight",
    ):
        assert route in TEACHER_JS


def test_compact_setup_panel_reuses_existing_data_and_keeps_safety():
    """Compact Setup panel (frontend only): presets, recordings and plan summary come
    from the existing APIs; consent, blockers and approval stay visible and required."""
    js = PREMIUM_JS
    # recordings come from the label panel's endpoint and its real fields, per game
    assert '"/premium/label/datasets"' in js
    for field in ("human_labeled", "min_needed", "train_frames", "ready_for_training"):
        assert "d." + field in js, field
    assert "d.game_id === s.game_id" in js
    assert "disabled: !ready" in js  # incomplete recordings are not selectable
    # presets are read from the catalog, never hardcoded
    assert "Object.entries(state.catalog.efforts)" in js
    assert "Up to 15" not in js and "Up to 30" not in js and "Up to 60" not in js
    assert "Other training options" not in js
    # manual dataset entry is kept under Advanced settings
    adv = js[
        js.index("  function advanced() {") : js.index("  async function startJob() {")
    ]
    assert 'id: "pm-dataset"' in adv and "teacherBox()" in adv
    # consent and plan status are rendered outside the collapsed section
    setup = js[
        js.index("  function renderSetup() {") : js.index("  // Tips per type of game")
    ]
    assert "consentBox()" in setup and "planStatus()" in setup
    assert "consentBox()" not in adv and "planStatus()" not in adv
    # the summary shows the server plan's real limits
    for key in (
        "p.max_wall_time_s",
        "p.max_storage_mb",
        "p.max_cost_usd",
        "p.max_teacher_requests",
    ):
        assert key in setup, key
    assert "disabled: !ready || cloudNeedsConsent" in setup
