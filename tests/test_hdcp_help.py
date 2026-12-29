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


def test_the_step_by_step_guide_is_linked_and_its_links_work():
    guide = (ROOT / "docs/console-setup-guide.md").read_text(encoding="utf-8")
    for f in ("README.md", "tauri-ui/index.html", "docs/ps5-gamepad.md"):
        assert "console-setup-guide.md" in (ROOT / f).read_text(encoding="utf-8")
    for link in re.findall(r"\]\(([^)]+)\)", guide):
        if link.startswith("http"):
            assert link.startswith("https://remoteplay.dl.playstation.net/")
        else:
            assert (ROOT / "docs" / link).is_file(), link
    assert "⏳ Not yet" in guide and "never share your password" in guide


def test_claude_code_gets_the_card_picture_from_the_connector(tmp_path, monkeypatch):
    import json
    import subprocess
    import sys

    sys.path.insert(0, str(ROOT / "devtools" / "claude_connector"))
    import server

    png = tmp_path / "card.png"
    png.write_bytes(b"png")
    ran = []

    def run(cmd, **kw):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, code[0], json.dumps({"file": str(png)}), "No capture card found.")  # fmt: skip

    code = [0]
    monkeypatch.setattr(server.subprocess, "run", run)
    assert server.t_card_screenshot({})["_image_png"] == str(png)
    assert ran[0][-1] == "shot" and Path(ran[0][1]).is_file()
    code[0] = 1
    try:
        server.t_card_screenshot({})
    except server.ToolError as e:
        assert "No capture card" in str(e)
    else:
        raise AssertionError("a failed picture must be reported")
