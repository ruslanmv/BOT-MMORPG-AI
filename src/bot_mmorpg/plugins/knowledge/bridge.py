"""Finds WebClone on this PC and asks it questions in a process of its own: it needs a newer Python than the app, and a crash there
must never reach the app. Nothing is installed here, and the wiki files stay where WebClone keeps them (~/.webclone/kb)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

WORKER = Path(__file__).with_name("worker.py")
LOOK_AGAIN_S = 20.0
# What a new player and a first bot need to know. The answers are the wiki's own words, never made up.
IDEAS = (
    ("🎮 Controls", "controls keyboard mouse keys"),
    ("🧭 Travel", "map travel waypoint fast travel"),
    ("🌿 Gathering", "gathering resources materials where to find"),
    ("⚔️ Enemies", "enemies weakness level common enemies"),
    ("🛡️ Staying alive", "healing food health damage"),
    ("📜 First quests", "beginner first quest tutorial"),
)

# Talk and tales use the same words as facts but answer nothing: they come last.
TALES = re.compile(r"\b(dialogue|story|stories|lore|voice-?overs?|voicelines?|gifts|trivia|gallery|change history|soundtrack|namecard|version/)", re.I)  # fmt: skip

SOUND = re.compile(r"\bvo [\w ]{1,60}?\.ogg ?", re.I)  # file names of spoken lines


class KnowledgeError(RuntimeError):
    """Plain words for the player."""


def _pythons() -> List[Path]:
    """Where WebClone's Python can be: named by hand, next to the ``webclone`` command, or in a uv or pipx tool folder."""
    win = os.name == "nt"
    inside = Path("Scripts/python.exe") if win else Path("bin/python")
    home, out = Path.home(), []
    if os.environ.get("BOTMMO_WEBCLONE_PYTHON"):
        out.append(Path(os.environ["BOTMMO_WEBCLONE_PYTHON"]))
    command = shutil.which("webclone")
    if command:
        out.append(Path(command).resolve().parent / inside.name)
    tools = [home / ".local/share/uv/tools", home / ".local/share/pipx/venvs", home / ".local/pipx/venvs", home / "pipx/venvs"]  # fmt: skip
    for name, tail in (("APPDATA", "uv/tools"), ("LOCALAPPDATA", "pipx/pipx/venvs"), ("UV_TOOL_DIR", "")):  # fmt: skip
        if os.environ.get(name):
            tools.append(Path(os.environ[name]) / tail)
    out += [t / "webclone" / inside for t in tools]
    return [p for p in dict.fromkeys(out) if p.is_file()]


def _env() -> Dict[str, str]:
    """The app's keys and tokens are none of WebClone's business."""
    secret = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|^BOTMMO_|^PYTHON", re.I)
    return {k: v for k, v in os.environ.items() if not secret.search(k)} | {"PYTHONIOENCODING": "utf-8"}  # fmt: skip


class Knowledge:
    def __init__(self, python: Optional[Path] = None) -> None:
        self._fixed, self._found, self._looked = python, None, -1e9
        self._lock, self._job = threading.Lock(), None
        self.build_state: Dict[str, Any] = {"state": "idle"}

    # -- asking ---------------------------------------------------------------

    def _start(self, python: Path, question: Dict[str, Any]) -> subprocess.Popen:
        p = subprocess.Popen(
            [str(python), str(WORKER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=_env(),
            encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            p.stdin.write(json.dumps(question) + "\n")
            p.stdin.close()
        except OSError:
            pass  # it ended already; the missing answer says so
        return p

    def _ask(self, question: Dict[str, Any], seconds: float = 30, python: Optional[Path] = None) -> Any:  # fmt: skip
        python = python or self.python()
        if python is None:
            raise KnowledgeError("WebClone is not on this PC.")
        p = self._start(python, question)
        watch = threading.Timer(seconds, p.kill)
        watch.start()
        try:
            lines = p.stdout.read().splitlines()
            p.wait()
        finally:
            watch.cancel()
            p.stdout.close()
        return _answer(lines)

    def python(self) -> Optional[Path]:
        """WebClone's Python, once it has really answered. Looked for again after a while, so no restart is needed."""
        if self._found or time.monotonic() - self._looked < LOOK_AGAIN_S:
            return self._found
        for p in [self._fixed] if self._fixed else _pythons():
            try:
                self._ask({"do": "list"}, python=p)
                self._found = p
                break
            except (KnowledgeError, OSError):
                continue
        self._looked = time.monotonic()
        return self._found

    # -- what the app uses ------------------------------------------------------

    def status(self) -> Dict[str, Any]:
        if self.python() is None:
            return {"installed": False}
        try:
            wikis = self._ask({"do": "list"})
        except (KnowledgeError, OSError):  # removed meanwhile
            self._found, self._looked = None, -1e9
            return {"installed": False}
        return {"installed": True, "wikis": wikis, "build": dict(self.build_state)}

    def find(self, text: str) -> List[Dict[str, Any]]:
        return self._ask({"do": "find", "text": _text(text)}, 60)

    def search(self, name: str, text: str, limit: int = 4) -> List[Dict[str, Any]]:
        return self._search(name, [_text(text)], limit)[0]

    def _search(self, name: str, texts: List[str], limit: int, max_chars: int = 4000) -> List[List[Dict[str, Any]]]:  # fmt: skip
        limit = max(1, min(int(limit), 8))
        found = self._ask({"do": "search", "name": _text(name), "texts": texts, "limit": limit * 4, "max_chars": max_chars * 4})  # fmt: skip
        for hits in found:
            for h in hits:  # only a normal web address may become a link
                if not re.match(r"https?://", str(h.get("url", ""))):
                    h["url"] = ""
            for h in hits:
                spoken = SOUND.search(h.get("text", ""))
                h["text"] = SOUND.sub("", h.get("text", "")).strip()
                h["tale"] = bool(spoken or TALES.search(f"{h.get('title')}\n{h.get('heading')}"))  # fmt: skip
            hits.sort(key=lambda h: h.pop("tale"))
        return [hits[:limit] for hits in found]

    def ideas(self, name: str) -> List[Dict[str, Any]]:
        """For planning a new AI: the best passages on six things every first bot needs."""
        found = self._search(name, [q for _, q in IDEAS], 2, 1200)
        return [{"topic": t, "hits": hits} for (t, _), hits in zip(IDEAS, found) if hits]  # fmt: skip

    def for_bots(self, name: str, text: str, limit: int = 3) -> List[Dict[str, Any]]:
        """The same search for a program instead of a person. A site that says "not for AI" (ai-input=no) is not used here."""
        info = next((k for k in self._ask({"do": "list"}) if k["name"] == name), None)
        if info is None or "ai-input=no" in str(info.get("content_signals", "")).replace(" ", ""):  # fmt: skip
            return []
        return self.search(name, text, limit)

    # -- saving a wiki --------------------------------------------------------------

    def build(self, game: str, max_pages: Optional[int] = None) -> Dict[str, Any]:
        """Saves the game's wiki, or only what changed since last time. In the background; a stopped one goes on next time."""
        question = {"do": "build", "game": _text(game), "max_pages": max_pages}
        python = self.python()
        if python is None:
            raise KnowledgeError("WebClone is not on this PC.")
        with self._lock:
            if self._job is not None and self._job.poll() is None:
                raise KnowledgeError("It is still saving a wiki. Wait or press Stop first.")  # fmt: skip
            self._job = p = self._start(python, question)
            self.build_state = {"state": "running", "game": question["game"], "phase": "connecting", "done": 0, "total": 0}  # fmt: skip
        threading.Thread(target=self._follow, args=(p, self.build_state), daemon=True).start()  # fmt: skip
        return dict(self.build_state)

    def _follow(self, p: subprocess.Popen, state: Dict[str, Any]) -> None:
        last: List[str] = []
        for line in p.stdout:
            last = [line]
            try:
                state.update(json.loads(line).get("progress") or {})
            except (ValueError, AttributeError):
                continue
        p.wait()
        p.stdout.close()
        if state["state"] == "stopping":
            state["state"] = "stopped"
            return
        try:
            state.update(state="done", result=_answer(last))
        except KnowledgeError as e:
            state.update(state="error", why=str(e))

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            if self._job is not None and self._job.poll() is None:
                self.build_state["state"] = "stopping"
                self._job.kill()  # only the program started above; what is saved already stays
        return dict(self.build_state)


def _text(value: str) -> str:
    value = " ".join(str(value or "").split())[:200]
    if len(value) < 2:
        raise KnowledgeError("Type at least two letters.")
    return value


def _answer(lines: List[str]) -> Any:
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict) and "result" in d:
            return d["result"]
        if isinstance(d, dict) and "error" in d:
            why = str(d["error"])
            if "HTTP 429" in why:
                why = "The wiki asks us to slow down. What was saved stays: wait ten minutes, then press the button again to go on."
            raise KnowledgeError(why[:300])
    raise KnowledgeError("WebClone did not answer.")


if (
    __name__ == "__main__"
):  # python -m bot_mmorpg.plugins.knowledge.bridge "genshin-impact" "where do windwheel asters grow"
    print(json.dumps(Knowledge().search(sys.argv[1], sys.argv[2]), indent=1))
