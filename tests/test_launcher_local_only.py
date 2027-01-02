"""Issue #97: another web page must never reach the launcher or the saved API keys."""

import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = (ROOT / "launcher" / "launcher.py").read_text(encoding="utf-8")
PAGE = (ROOT / "launcher" / "web" / "main.html").read_text(encoding="utf-8")


def _guard():
    spec = importlib.util.spec_from_file_location(
        "local_only", ROOT / "launcher" / "local_only.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize(
    "path, host, origin, ok",
    [
        ("/eel", "localhost:8080", "http://localhost:8080", True),
        ("/eel", "127.0.0.1:8081", "http://127.0.0.1:8081", True),
        ("/main.html", "localhost:8080", None, True),
        ("/eel", "localhost:8080", "https://attacker.example", False),
        ("/eel/", "localhost:8080", "https://attacker.example", False),
        ("/eel", "localhost:8080", None, False),
        ("/eel", "localhost:8080", "null", False),
        ("/eel", "localhost:8080", "http://localhost:9999", False),
        ("/eel", "attacker.example:8080", "http://attacker.example:8080", False),
        (
            "/eel",
            "localhost.attacker.example",
            "http://localhost.attacker.example",
            False,
        ),
        ("/main.html", "attacker.example:8080", None, False),
        ("/main.html", "", None, False),
    ],
)
def test_only_the_launchers_own_page(path, host, origin, ok):
    assert _guard().allowed(path, host, origin) is ok


def test_the_guard_is_installed_and_keys_stay_in_python():
    assert LAUNCHER.index("local_only.install(bottle)") < LAUNCHER.index("def main()")
    assert "def get_api_key" not in LAUNCHER
    config = LAUNCHER[
        LAUNCHER.index("def get_ai_config") : LAUNCHER.index("def _ai_request")
    ]
    assert config.count("_API_KEY") == config.count("bool(os.environ.get(") == 2
    assert (
        "gemini_key" not in PAGE
        and "openai_key" not in PAGE
        and "get_api_key" not in PAGE
    )


def test_real_launcher_refuses_another_page(tmp_path):
    """The reporter's proof of concept against the real launcher, with a made-up key."""
    pytest.importorskip("eel")
    pytest.importorskip("dotenv")
    websocket = pytest.importorskip("websocket")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    # Its own project folder, so the developer's .env is never read or written.
    code = (
        "import pathlib, runpy, sys, eel\n"
        "real = eel.start\n"
        f"eel.start = lambda page, **k: real(page, **dict(k, mode=None, port={port}))\n"
        f"runpy.run_path({str(tmp_path / 'launcher' / 'launcher.py')!r}, run_name='__main__')\n"
    )
    import shutil

    shutil.copytree(
        ROOT / "launcher",
        tmp_path / "launcher",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (tmp_path / ".env").write_text(
        'AI_PROVIDER="gemini"\nGEMINI_API_KEY="made-up-key"\n', encoding="utf-8"
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("GEMINI_API_KEY", "OPENAI_API_KEY", "AI_PROVIDER")
    }
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=tmp_path, env=env)
    try:
        url = f"ws://localhost:{port}/eel?page=main.html"

        def connect(origin):
            return websocket.create_connection(url, origin=origin, timeout=10)

        ws = None
        for _ in range(60):
            try:
                ws = connect(f"http://localhost:{port}")
                break
            except OSError:
                assert proc.poll() is None, "the launcher stopped"
                time.sleep(0.5)
        assert ws is not None

        def call(name, *args):
            ws.send(json.dumps({"call": 7, "name": name, "args": list(args)}))
            while True:
                d = json.loads(ws.recv())
                if d.get("return") == 7:
                    return d

        got = call("get_ai_config")
        assert got["value"] == {
            "provider": "gemini",
            "gemini_set": True,
            "openai_set": False,
        }
        assert (
            "made-up-key" not in json.dumps(got)
            and call("get_api_key")["status"] == "error"
        )
        assert (
            call("save_configuration", "gemini", "")["value"] is True
        )  # keeps the saved key
        assert call("save_configuration", "gemini", 'x\nOTHER="1"')["value"] is False
        assert "made-up-key" in (tmp_path / ".env").read_text(encoding="utf-8")
        # Refused during the handshake or closed right after it, depending on the server: never an answer.
        answers = []
        try:
            other = connect("https://attacker.example")
            other.send(json.dumps({"call": 7, "name": "get_ai_config", "args": []}))
            while True:
                text = other.recv()
                if not text:
                    break
                answers.append(text)
        except (websocket.WebSocketException, OSError):
            pass
        assert not [a for a in answers if '"return"' in a or "provider" in a]
        assert call("get_ai_config")["status"] == "ok"  # our own page still works
    finally:
        proc.terminate()
        proc.wait(timeout=20)


@pytest.mark.parametrize(
    "path", ["versions/0.01/2-train_model.py", "src/bot_mmorpg/scripts/train_model.py"]
)
def test_an_8_gb_card_counts_as_8_gb(path):
    """Issue #27: 8 GiB read as 8.59 GB, so an 8 GB card kept a batch size it cannot hold."""
    src = (ROOT / path).read_text(encoding="utf-8")
    body = src[src.index("def _safe_total_vram_gb") :]
    assert (
        "2**30" in body[: body.index("\ndef ")]
        and "1e9" not in body[: body.index("\ndef ")]
    )


def test_ai_chat_has_no_fixed_model_versions():
    """Owner 2026-12-26: no hard-coded chat models. gpt-4o / gpt-4o-mini shut down 2027-01-14 and gemini-1.5/2.0-flash
    are already shut down: the chat now asks the provider for its newest model (Gemini: Google's moving alias)."""
    import re

    rust = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    # the app code, not its unit tests (they use old names as test data)
    rust = rust.split("#[cfg(test)]")[0]
    for src in (LAUNCHER, rust):
        assert not re.search(
            r'"(gpt-4o(-mini)?|gemini-1\.5-flash|gemini-2\.0-flash)"', src
        )
        assert (
            "gemini-1.5-flash:generateContent" not in src
            and "gemini-2.0-flash:generateContent" not in src
        )
        assert (
            "https://api.openai.com/v1/models" in src and "gemini-flash-latest" in src
        )
    assert '"temperature": 0.7' not in rust  # newer models refuse it
    assert (
        "generateContent?key=" not in rust
    )  # the Gemini key goes in a header, never the URL
    assert 'header("x-goog-api-key"' in rust


def _launcher_ai():
    """Only the chat helpers of the launcher (the launcher itself needs eel, which the test machine may not have)."""
    import types
    import urllib.request

    start = LAUNCHER.index("# AI chat models are not fixed in the code")
    end = LAUNCHER.index("\n\n\ndef ", LAUNCHER.index("def _ai_request"))
    ns = {"os": os, "json": json, "urllib": urllib}
    exec(LAUNCHER[start:end], ns)  # noqa: S102 - our own source file
    return types.SimpleNamespace(**ns)


def test_newest_openai_chat_model_is_picked_from_the_list(monkeypatch):
    m = _launcher_ai()
    listing = {"data": [{"id": "gpt-4o-mini", "created": 100}, {"id": "gpt-6-luna", "created": 300},
                        {"id": "gpt-7-realtime", "created": 900}, {"id": "gpt-7-audio-preview", "created": 950},
                        {"id": "dall-e-3", "created": 990}, {"id": "gpt-7", "created": 800}]}  # fmt: skip
    assert m.pick_newest_openai_chat(listing) == "gpt-7"
    assert (
        m.pick_newest_openai_chat({"data": []}) is None
        and m.pick_newest_openai_chat({"error": "x"}) is None
    )
    m._latest["openai"] = "gpt-7"  # what the provider listed (asked once per run)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    body = json.loads(m._ai_request("openai", "k", "hi", "sys").data)
    assert (
        body["model"] == "gpt-7"
        and body["reasoning_effort"] == "none"
        and "temperature" not in body
    )
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6-luna")  # Settings choose one
    assert (
        json.loads(m._ai_request("openai", "k", "hi", "sys").data)["model"]
        == "gpt-6-luna"
    )
    m._latest["openai"] = None  # the list could not be read
    monkeypatch.delenv("OPENAI_MODEL")
    assert (
        json.loads(m._ai_request("openai", "k", "hi", "sys").data)["model"]
        == m.OPENAI_FALLBACK
    )


def test_gemini_uses_the_moving_latest_alias_and_a_safe_override(monkeypatch):
    m = _launcher_ai()
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    g = m._ai_request("gemini", "k", "hi", "sys")
    assert (
        "/models/gemini-flash-latest:generateContent" in g.full_url
        and "key=" not in g.full_url
    )
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    assert (
        "/models/gemini-3.8-flash:"
        in m._ai_request("gemini", "k", "hi", "sys").full_url
    )
    monkeypatch.setenv("GEMINI_MODEL", "../x?key=1")
    assert (
        "/models/gemini-flash-latest:"
        in m._ai_request("gemini", "k", "hi", "sys").full_url
    )


def test_ollabridge_local_and_cloud_in_the_chat(monkeypatch, tmp_path):
    """Owner 2026-12-26: OllaBridge in the AI chat. Local: this PC only, no key; Cloud: key or the Premium sign-in."""
    m = _launcher_ai()
    for k in (
        "OLLABRIDGE_URL",
        "BOTMMO_OLLABRIDGE_LOCAL_URL",
        "OLLABRIDGE_CLOUD_KEY",
        "BOTMMO_OLLABRIDGE_CLOUD_KEY",
    ):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("OLLABRIDGE_MODEL", "llama3.2:3b")
    r = m._ai_request("ollabridge", "local", "hi", "sys")
    assert (
        r.full_url == "http://localhost:11435/v1/chat/completions"
        and "Authorization" not in dict(r.header_items())
    )
    assert json.loads(r.data)["model"] == "llama3.2:3b"
    monkeypatch.setenv(
        "OLLABRIDGE_URL", "http://192.168.1.5:11435/v1"
    )  # not this PC: refused
    import pytest

    with pytest.raises(m._SetupError):
        m._ai_request("ollabridge", "local", "hi", "sys")
    monkeypatch.delenv("OLLABRIDGE_URL")
    pair = tmp_path / "pair.json"
    pair.write_text(json.dumps({"device_token": "dev-token"}), encoding="utf-8")
    monkeypatch.setenv("BOTMMO_PAIR_FILE", str(pair))
    assert (
        m._ollabridge_cloud_key() == "dev-token"
    )  # the Premium "Sign in with OllaBridge"
    c = m._ai_request("ollabridge_cloud", m._ollabridge_cloud_key(), "hi", "sys")
    assert c.full_url == "https://app.ollabridge.com/v1/chat/completions"
    assert dict(c.header_items())["Authorization"] == "Bearer dev-token"
    rust = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert '"ollabridge" => "ollabridge"' in rust and "fn is_loopback_url" in rust
    for page in (
        ROOT / "tauri-ui" / "js" / "aiprovider.js",
        ROOT / "launcher" / "web" / "main.html",
    ):
        cards = page.read_text(encoding="utf-8")
        cards = cards[cards.index("CARDS = [") if page.suffix == ".js" else 0 :]
        assert cards.index('"ollabridge"') < cards.index('"gemini"')  # suggested first


def test_ollabridge_cloud_is_set_up_with_a_pairing_code_not_a_key(
    monkeypatch, tmp_path
):
    """Owner 2026-12-26: the simplest way for players: paste the code from app.ollabridge.com, no API key."""
    import io
    import urllib.request

    m = _launcher_ai()
    start = LAUNCHER.index("def _pair_ollabridge")
    end = LAUNCHER.index("\n\n\n@eel.expose", start)
    ns = vars(m)
    ns["time"] = __import__("time")
    exec(LAUNCHER[start:end], ns)  # noqa: S102 - our own source file
    sent = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=0):
        sent.append((req.full_url, json.loads(req.data), dict(req.header_items())))
        return Resp(
            json.dumps(
                {"status": "ok", "device_token": "tok-1", "device_id": "dev-9"}
            ).encode()
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("BOTMMO_PAIR_FILE", str(tmp_path / "pair.json"))
    assert (
        ns["_pair_ollabridge"]("abc")["ok"] is False
    )  # not 8 letters/digits: nothing sent
    assert sent == []
    r = ns["_pair_ollabridge"](" apgb-5775 ")
    url, body, headers = sent[0]
    assert (
        r == {"ok": True, "device_id": "dev-9"}
        and url.endswith("/device/pair-simple")
        and body["code"] == "APGB5775"
    )
    assert headers["User-agent"].startswith(
        "bot-mmorpg-ai"
    )  # Cloudflare refuses Python's default
    assert (
        m._ollabridge_cloud_key() == "tok-1"
    )  # the chat's OllaBridge Cloud now works without a key
    for page in (
        ROOT / "tauri-ui" / "js" / "aiprovider.js",
        ROOT / "launcher" / "web" / "main.html",
    ):
        assert "app.ollabridge.com" in page.read_text(encoding="utf-8")
    html = (ROOT / "tauri-ui" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "tauri-ui" / "js" / "aiprovider.js").read_text(encoding="utf-8")
    assert 'id="ap-root"' in html and 'src="./js/aiprovider.js"' in html
    assert 'id: "settings-pair-code"' in js and 'call("ollabridge_pair"' in js
    box = js.split("function bridgeBox()", 1)[1].split("function moreBox", 1)[0]
    assert (
        "API key" not in box.split("function keyBox", 1)[0]
    )  # no key box for OllaBridge
    rust = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert (
        "async fn ollabridge_pair(" in rust
        and "ollabridge_pair," in rust
        and "/device/pair-simple" in rust
    )


def test_after_pairing_the_player_can_choose_an_ollabridge_model():
    """Owner 2026-12-26: once paired, fetch the models so a special model can be chosen (Automatic stays default)."""
    html = (ROOT / "tauri-ui" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "tauri-ui" / "js" / "aiprovider.js").read_text(encoding="utf-8")
    rust = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert (
        'id: "settings-ob-model"' in js
        and "Automatic (best for most people)" in js
        and 'id="ap-root"' in html
    )
    assert (
        'call("ollabridge_models", { provider: p' in js
        and 'call("save_ollabridge_model", { model: st.model })' in js
    )
    assert (
        "if (!online || paired()) box.append(modelRow(), testRow())" in js
    )  # Cloud: the list appears once paired
    for name in (
        "async fn ollabridge_models(",
        "fn save_ollabridge_model(",
        "ollabridge_models,",
        "save_ollabridge_model,",
    ):
        assert name in rust
    assert '"OLLABRIDGE_MODEL"' in rust and "fn is_ollabridge_model_name" in rust


def test_ollabridge_is_the_default_ai_and_a_real_gemini_choice_is_kept(monkeypatch):
    """Owner 2027-01-01. Older versions wrote "gemini" into every new settings file, also when nobody chose it."""
    start = LAUNCHER.index("def _chosen_provider")
    ns = {"os": __import__("os")}
    exec(LAUNCHER[start : LAUNCHER.index("\n\n\n", start)], ns)  # noqa: S102 - our own source file
    for saved, key, want in (
        ("", "", "ollabridge_cloud"),
        ("gemini", "", "ollabridge_cloud"),
        ("gemini", "made-up", "gemini"),
        ("ollabridge", "", "ollabridge"),
        ("openai", "", "openai"),
    ):
        monkeypatch.setenv("AI_PROVIDER", saved)
        monkeypatch.setenv("GEMINI_API_KEY", key)
        assert ns["_chosen_provider"]() == want
    rust = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert "fn chosen_provider" in rust and 'AI_PROVIDER=\\"ollabridge_cloud\\"' in rust
    for command in ("ollabridge_unpair,", "ai_test,"):
        assert command in rust.split("generate_handler!", 1)[1]


def test_ai_settings_start_with_default_values():
    """Owner 2027-01-01: for teenagers. No empty technical field, one Save button, the token never on the page."""
    ui = ROOT / "tauri-ui"
    provider = (ui / "js" / "aiprovider.js").read_text(encoding="utf-8")
    teacher = (ui / "js" / "teacher-settings.js").read_text(encoding="utf-8")
    html = (ui / "index.html").read_text(encoding="utf-8")
    for js in (provider, teacher):
        assert 'LOCAL_URL = "http://localhost:11435/v1"' in js
        assert "innerHTML" not in js and "device_token" not in js
        assert "BOTMMO_" not in js  # no system variable names for players
    assert (
        "Save preferences" not in teacher
        and html.count('onclick="saveSettings()"') == 1
    )
    assert "await teacher.save()" in provider and "save, changed:" in teacher


def test_dashboard_chat_button_names_the_robot_not_a_provider():
    """Owner, 2027-01-02: OllaBridge is the default, so the button no longer says Gemini/OpenAI."""
    page = (Path(__file__).resolve().parents[1] / "tauri-ui/index.html").read_text(
        encoding="utf-8"
    )
    assert "Chat with your robot" in page and "Cloud chat (Gemini" not in page
