"""Black picture help: Elgato's own links, the console's own switch only, and no promise about untested consoles."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ELGATO = "https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices"
OURS = "https://github.com/ruslanmv/"


def test_help_in_the_app_the_page_and_the_readme():
    html = (ROOT / "tauri-ui/index.html").read_text(encoding="utf-8")
    box = html.split('id="cap-help-hdcp"')[1].split("</details>")[0]
    page = (ROOT / "docs/capture-card-troubleshooting.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    trouble = readme.split("## Troubleshooting")[1]
    assert "docs/capture-card-troubleshooting.md" in trouble and ELGATO in trouble
    for text, links in (
        (box, re.findall(r'href="([^"]+)"', box)),
        (page, re.findall(r"\]\((http[^)]+)\)", page)),
    ):
        assert ELGATO in links and all(u.startswith((ELGATO, OURS)) for u in links)
        for word in ("What is HDCP?", "PS5", "Switch 2", "Enable HDCP", "restart"):
            assert word.lower() in text.lower()
    assert box.count('target="_blank"') == box.count("<a ")
    assert "not tested real\nconsoles yet" in page and "don't try to trick HDCP" in page


def test_the_steps_open_when_the_test_sees_black():
    js = (ROOT / "tauri-ui/js/capture-settings.js").read_text(encoding="utf-8")
    assert 'r.black && $("cap-help-hdcp")' in js
