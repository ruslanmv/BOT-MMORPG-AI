"""Game knowledge (optional, WebClone): a pretend WebClone, so no network and no wiki pages in the repository."""

import os
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
from bot_mmorpg.plugins.knowledge import bridge  # noqa: E402
from bot_mmorpg.plugins.knowledge.api import make_knowledge_router  # noqa: E402

FAKE = """
import os, time
from dataclasses import dataclass
SIGNALS = os.environ.get("FAKE_SIGNALS", "")
@dataclass
class Hit:
    title: str; heading: str; text: str; url: str; score: float
@dataclass
class Ref:
    url: str
@dataclass
class Game:
    name: str; wikis: list
class Progress:
    phase, done, total = "downloading", 3, 10
class Result:
    def to_dict(self): return {"name": "test-game", "added_or_changed": 10}
class KnowledgeBase:
    @classmethod
    def open(cls, name):
        if name != "test-game": raise FileNotFoundError("no knowledge base named " + name)
        return cls()
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def search(self, text, limit, max_chars):
        url = "javascript:alert(1)" if "bad link" in text else "https://wiki.example/Page"
        if "tale" in text: return [Hit("A/Story", "", text, url, 9), Hit("B", "Dialogue", text, url, 8), Hit("C", "Where", text, url, 7)][:limit]
        if "spoken" in text: return [Hit("A", "Day 1", "vo noe 1908 02.ogg Noelle: Hmm...", url, 9), Hit("C", "Where", "On cliffs.", url, 7)][:limit]
        return [] if "nothing" in text else [Hit("Röschen \\u2744", "Where", text, url, 1.0)][:limit]
def list_kbs(): return [{"name": "test-game", "pages": 10, "content_signals": SIGNALS, "env": sorted(os.environ)}]
async def find_games(text, limit): return [Game("Test Game", [Ref("https://wiki.example")])]
async def build_kb(game, categories, max_pages, on_progress):
    on_progress(Progress())
    if game == "slow": time.sleep(60)
    if game == "too fast": raise ValueError("https://wiki.example/api.php failed: HTTP 429")
    if game == "broken": raise ValueError("no wiki known for broken")
    return Result()
"""


@pytest.fixture
def know(tmp_path, monkeypatch):
    (tmp_path / "webclone").mkdir()
    (tmp_path / "webclone" / "__init__.py").write_text("")
    (tmp_path / "webclone" / "kb.py").write_text(FAKE, encoding="utf-8")
    env = bridge._env
    monkeypatch.setattr(bridge, "_env", lambda: env() | {"PYTHONPATH": str(tmp_path)})
    k = bridge.Knowledge(Path(sys.executable))
    yield k
    k.stop()


def wait(k, *states):
    for _ in range(200):
        if k.build_state["state"] in states:
            return k.build_state
        time.sleep(0.05)
    raise AssertionError(k.build_state)


def test_without_webclone_nothing_shows(monkeypatch):
    monkeypatch.setattr(bridge, "_pythons", lambda: [])
    k = bridge.Knowledge()
    assert k.status() == {"installed": False}
    with pytest.raises(bridge.KnowledgeError):
        k.build("Test Game")


def test_a_python_without_webclone_is_not_taken():
    assert bridge.Knowledge(Path(sys.executable)).status() == {"installed": False}


def test_find_search_and_ideas(know):
    assert know.status()["installed"]
    assert know.find("test")[0]["wikis"] == ["https://wiki.example"]
    (hit,) = know.search("test-game", "  where   is it ")
    assert (
        hit["title"].startswith("Röschen")
        and hit["text"] == "where is it"
        and hit["url"]
    )
    assert know.search("test-game", "bad link")[0]["url"] == ""  # never a script link
    assert know.search("test-game", "nothing") == []
    assert know.search("test-game", "tale", 1)[0]["title"] == "C"  # facts before tales
    said = know.search("test-game", "spoken")
    assert [h["text"] for h in said] == ["On cliffs.", "Noelle: Hmm..."]
    assert len(know.ideas("test-game")) == len(bridge.IDEAS)
    with pytest.raises(bridge.KnowledgeError, match="no knowledge base"):
        know.search("other", "where")
    with pytest.raises(bridge.KnowledgeError, match="two letters"):
        know.search("test-game", " ")


def test_the_apps_keys_do_not_go_to_webclone(know, monkeypatch):
    monkeypatch.setenv("BOTMMO_OLLABRIDGE_CLOUD_KEY", "x")
    monkeypatch.setenv("HF_TOKEN", "x")
    names = know.status()["wikis"][0]["env"]
    assert not [n for n in names if "TOKEN" in n or n.startswith("BOTMMO_")]
    assert "PATH" in {n.upper() for n in names}


def test_a_site_that_says_no_ai_is_only_for_people(know, monkeypatch):
    assert know.for_bots("test-game", "where")
    env = bridge._env
    monkeypatch.setattr(bridge, "_env", lambda: env() | {"FAKE_SIGNALS": "search=yes, ai-input=no"})  # fmt: skip
    assert know.for_bots("test-game", "where") == []
    assert know.search("test-game", "where")


def test_save_stop_and_errors(know):
    know.build("Test Game")
    assert wait(know, "done")["result"]["added_or_changed"] == 10
    know.build("broken")
    assert "no wiki known" in wait(know, "error")["why"]
    know.build("too fast")
    assert "slow down" in wait(know, "error")["why"]
    know.build("slow")
    for _ in range(200):
        if know.build_state["done"] == 3:
            break
        time.sleep(0.05)
    with pytest.raises(bridge.KnowledgeError, match="still saving"):
        know.build("Test Game")
    know.stop()
    assert wait(know, "stopped")["done"] == 3


def test_routes_need_the_token(know):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(make_knowledge_router(expected_token="tok", knowledge=know), prefix="/premium")  # fmt: skip
    c, head = TestClient(app), {"x-auth-token": "tok"}
    assert c.get("/premium/knowledge/status").status_code == 401
    assert c.get("/premium/knowledge/status", headers=head).json()["installed"]
    r = c.post("/premium/knowledge/search", headers=head, json={"name": "test-game", "text": "where"})  # fmt: skip
    assert r.json()["hits"][0]["url"].startswith("https://")
    r = c.post("/premium/knowledge/search", headers=head, json={"name": "nope", "text": "where"})  # fmt: skip
    assert r.status_code == 409 and "nope" in r.json()["detail"]


def test_the_tab_is_hidden_until_webclone_answers():
    html = (ROOT / "tauri-ui" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "tauri-ui" / "js" / "knowledge.js").read_text(encoding="utf-8")
    assert re.search(r'data-settings-tab="knowledge"[^>]* hidden>', html)
    assert ".settings-rail-btn[hidden]" in html and "innerHTML" not in js


def test_the_worker_is_a_file_of_its_own():
    assert (
        bridge.WORKER.is_file()
        and "bot_mmorpg"
        not in bridge.WORKER.read_text(encoding="utf-8").split('"""')[2]
    )
    assert os.path.basename(bridge.WORKER) == "worker.py"
