"""The PS5 gamepad help: official links only, and it never says something works that was not tested."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OFFICIAL = ("https://www.playstation.com/", "https://blog.playstation.com/", "https://github.com/ruslanmv/")  # fmt: skip
MUST = ("https://www.playstation.com/en-us/remote-play/", "https://www.playstation.com/en-us/support/hardware/access-expansion/")  # fmt: skip


def test_the_app_and_the_page_link_to_sony_and_say_it_is_not_ready():
    html = (ROOT / "tauri-ui/index.html").read_text(encoding="utf-8")
    box = html.split('id="cap-help-gamepad"')[1].split("</details>")[0]
    page = (ROOT / "docs/ps5-gamepad.md").read_text(encoding="utf-8")
    for text, links in (
        (box, re.findall(r'href="([^"]+)"', box)),
        (page, re.findall(r"\]\((http[^)]+)\)", page)),
    ):
        assert all(u.startswith(OFFICIAL) for u in links) and set(MUST) <= set(links)
        assert "Neither is ready yet" in text or "**Not yet.**" in text
    assert box.count('target="_blank"') == box.count("<a ")  # opens in the player's own browser  # fmt: skip
    assert "docs/ps5-gamepad.md" in (ROOT / "README.md").read_text(encoding="utf-8")
