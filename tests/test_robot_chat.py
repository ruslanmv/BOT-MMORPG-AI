"""The chat with our robot: one official robot, a memory, and nothing from the AI runs as HTML."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "tauri-ui"


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_the_chat_is_wired_once():
    page, main = read("tauri-ui/index.html"), read("tauri-ui/main.js")
    assert "UI placeholder" not in page
    assert page.count('src="./js/robotchat.js"') == 1
    assert page.count('href="./styles/robotchat.css"') == 1
    for name in ("chat-history", "chat-input", "btnSendChat", "rc-bot"):
        assert page.count(f'id="{name}"') == 1
    assert "ai_chat" not in main and "handleChatEnter" not in page


def test_the_animated_robot_is_the_official_logo():
    logo, page = read("assets/images/brand/logo-a.svg"), read("tauri-ui/index.html")
    stage = page.split('id="robot-chat"', 1)[1].split("</button>\n          <p", 1)[0]
    shapes = re.findall(r' d="([^"]+)"', logo)
    missing = [d for d in shapes if d not in stage]
    assert len(shapes) > 10 and not missing


def test_answers_are_text_and_the_chat_has_a_memory():
    js, rust = read("tauri-ui/js/robotchat.js"), read("src-tauri/src/main.rs")
    assert not re.search(r"innerHTML|insertAdjacentHTML|document\.write", js)
    assert "history: st.turns.slice(-KEEP)" in js and "game: game()" in js
    assert "history: Option<Vec<ChatTurn>>" in rust
    assert rust.count("chat_messages(&system, &turns)") == 2  # OllaBridge, OpenAI
    assert '"systemInstruction"' in rust  # Gemini
    assert "prefers-reduced-motion" in read("tauri-ui/styles/robotchat.css")
