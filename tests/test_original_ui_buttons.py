"""The original launcher screens keep every button and its click action.

`tests/fixtures/original_ui_buttons.json` lists every button outside the
Premium tab as it was on `ultimate` before the Premium redesign (PR #96). A
change to Premium must not remove one of them, change what it calls, or leave
it without code behind it. The click-through test that actually presses each
button lives in tests/test_ui_click_all_buttons.py (needs a browser).
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "tauri-ui"
HTML = (UI / "index.html").read_text(encoding="utf-8")
BASELINE = json.loads(
    (ROOT / "tests" / "fixtures" / "original_ui_buttons.json").read_text()
)["buttons"]
ALL_JS = HTML + "".join(p.read_text(encoding="utf-8") for p in sorted(UI.rglob("*.js")))


class _Buttons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buttons = []

    def handle_starttag(self, tag, attrs):
        if tag == "button":
            self.buttons.append(dict(attrs))


def _current():
    p = _Buttons()
    p.feed(HTML)
    return p.buttons


def _find(cur, want):
    for key in ("id", "data-tab", "data-settings-tab", "onclick"):
        if key in want:
            return next((b for b in cur if b.get(key) == want[key]), None)
    return None


def test_every_original_button_is_still_there_with_the_same_action():
    cur = _current()
    missing, changed = [], []
    for want in BASELINE:
        got = _find(cur, want)
        if got is None:
            missing.append(want)
            continue
        for key in ("onclick", "data-tab", "data-settings-tab"):
            if want.get(key) != got.get(key):
                changed.append((want, got))
    assert not missing, f"original buttons removed: {missing}"
    assert not changed, f"original buttons now do something else: {changed}"
    assert len(BASELINE) >= 60  # the baseline really covers the app


def test_every_original_click_action_still_has_code_behind_it():
    undefined = []
    for b in BASELINE:
        m = re.match(r"\s*([A-Za-z_$][\w$.]*)\s*\(", b.get("onclick", ""))
        if not m:
            continue
        name = m.group(1).split(".")[-1]
        defined = re.search(
            rf"(function\s+{re.escape(name)}\s*\(|\b{re.escape(name)}\s*[:=]\s*(async\s*)?(function|\(|[A-Za-z_$]))",
            ALL_JS,
        )
        if not defined:
            undefined.append(b["onclick"])
    assert not undefined, f"click actions with no code: {undefined}"


def test_buttons_without_inline_action_are_still_wired_by_id():
    unwired = []
    for b in BASELINE:
        if "onclick" in b or "id" not in b:
            continue
        i = re.escape(b["id"])
        # bind("id", ...), getEl("id"), getElementById("id"), "#id" selectors...
        if not re.search(rf"""['"`]#?{i}['"`]""", ALL_JS):
            unwired.append(b["id"])
    # Baseline had none unwired; a Premium change must not orphan one.
    assert not unwired, f"buttons no longer wired to any code: {unwired}"


def test_original_tabs_and_settings_tabs_kept():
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
    for tab in ("general", "ai-provider", "capture", "runtime", "system-tools"):
        assert f'data-settings-tab="{tab}"' in HTML
