"""Runnable play packages downloaded from the Model Store (docs/play-runtime-design.md).

A downloaded model is playable only if ALL of these hold:

* the store folder has a ``play_manifest.json`` (``play-package.v1``, ``kind`` "runnable") whose closed-loop
  evidence says ``PASS``;
* the model came from the approved list with ``kind`` "runnable" (recorded in ``store_source.json``);
* the game is on :data:`~.adapter.ALLOWED_OFFLINE_GAMES` and this app version has a player for it;
* the game itself is installed on this PC (otherwise the package is listed with "Get the game first" and, for
  games that come from the Python package index, an Install button: :func:`start_install`).

Everything else stays a watch model. Nothing here changes how watch models are stored or used.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .adapter import ALLOWED_OFFLINE_GAMES
from .play import PlayManager, PlayPolicy


def _store_dir(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "store"


GET_FIRST = "🎮 Get the game first"
COMING_SOON = "⏳ Play is coming soon for this game"


def _have(*modules: str) -> bool:
    importlib.invalidate_caches()  # a game installed a moment ago counts
    return all(importlib.util.find_spec(m) is not None for m in modules)


def _carracing_ready() -> Tuple[bool, str]:
    return (True, "") if _have("gymnasium", "Box2D", "torch") else (False, GET_FIRST)


def _miniworld_ready() -> Tuple[bool, str]:
    return (
        (True, "") if _have("gymnasium", "miniworld", "torch") else (False, GET_FIRST)
    )


def _flightgear_ready() -> Tuple[bool, str]:
    from .games import flightgear

    return (
        (True, "") if flightgear.find_fgfs() and _have("torch") else (False, GET_FIRST)
    )


def _carracing_policy(folder: Path, manifest: Dict[str, Any]) -> PlayPolicy:
    from .games import carracing

    return PlayPolicy(
        policy_id=f"store:{folder.name}",
        game_id="carracing",
        title="CarRacing: the AI drives",
        source="hybrid",
        evidence=str(folder / "play_manifest.json"),
        adapter_factory=carracing.CarRacingAdapter,
        policy_factory=carracing.make_policy(folder, manifest),
        max_steps=carracing.STEPS + 5,
        notes="the model steers from the picture; gas and brake follow a simple shared speed rule",
    )


def _miniworld_policy(folder: Path, manifest: Dict[str, Any]) -> PlayPolicy:
    from .games import miniworld

    return PlayPolicy(
        policy_id=f"store:{folder.name}",
        game_id="miniworld",
        title="Miniworld: the AI walks to the red box",
        source="hybrid",
        evidence=str(folder / "play_manifest.json"),
        adapter_factory=miniworld.MiniworldAdapter,
        policy_factory=miniworld.make_policy(folder, manifest),
        max_steps=miniworld.MAX_STEPS + 5,
        notes="the model says where the red box is; a fixed rule turns that into a move",
    )


def _flightgear_policy(folder: Path, manifest: Dict[str, Any]) -> PlayPolicy:
    from .games import flightgear

    return PlayPolicy(
        policy_id=f"store:{folder.name}",
        game_id="flightgear",
        title="FlightGear: the AI keeps the wings level",
        source="hybrid",
        evidence=str(folder / "play_manifest.json"),
        adapter_factory=flightgear.FlightGearAdapter,
        policy_factory=flightgear.make_policy(folder, manifest),
        max_steps=3000,
        max_decision_s=2.0,  # FlightGear draws slowly on PCs without a graphics card; the test had no limit
        notes="the model moves the ailerons from the picture; the elevator is a simple height hold",
    )


# game_id -> (is the game installed here?, how to build its play policy)
PLAYERS: Dict[
    str,
    Tuple[Callable[[], Tuple[bool, str]], Callable[[Path, Dict[str, Any]], PlayPolicy]],
] = {
    "carracing": (_carracing_ready, _carracing_policy),
    "miniworld": (_miniworld_ready, _miniworld_policy),
    "flightgear": (_flightgear_ready, _flightgear_policy),
}

# How each game is installed. "pip": free packages from the Python package index, installed into the app's own
# Python by the Install button (fixed list, nothing typed by the player). "site": the player downloads the game
# from its official website (the button opens it).
GAMES: Dict[str, Dict[str, Any]] = {
    "carracing": {
        "title": "CarRacing",
        "pip": ["gymnasium[box2d]"],
        "licence": "MIT",
        "site": "https://gymnasium.farama.org/environments/box2d/car_racing/",
    },
    "miniworld": {
        "title": "Miniworld",
        "pip": ["miniworld"],
        "licence": "Apache-2.0",
        "site": "https://miniworld.farama.org/",
    },
    "flightgear": {
        "title": "FlightGear",
        "site": "https://www.flightgear.org/download/",
        "licence": "GPL-2.0",
    },
}

_installs: Dict[str, Dict[str, Any]] = {}
_install_lock = threading.Lock()


def install_state(game_id: str) -> Dict[str, Any]:
    return dict(_installs.get(game_id) or {"state": "idle"})


def start_install(
    game_id: str, runner: Optional[Callable[[List[str]], Tuple[int, str]]] = None
) -> Dict[str, Any]:
    """Install a free game from the fixed list into the app's own Python, in the background."""
    g = GAMES.get(game_id)
    if not g or not g.get("pip"):
        raise ValueError(f"{game_id!r} cannot be installed from the app")
    with _install_lock:
        if install_state(game_id).get("state") == "installing":
            return install_state(game_id)
        _installs[game_id] = {"state": "installing", "game_id": game_id}

    def run(cmd: List[str]) -> Tuple[int, str]:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        return p.returncode, (p.stderr or p.stdout or "")[-400:]

    def work() -> None:
        cmd = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            *g["pip"],
        ]
        try:
            code, tail = (runner or run)(cmd)
        except Exception as e:  # noqa: BLE001 -- reported to the player, never raised
            code, tail = 1, f"{type(e).__name__}: {e}"
        _installs[game_id] = (
            {"state": "done", "game_id": game_id}
            if code == 0
            else {
                "state": "error",
                "game_id": game_id,
                "error": tail.strip()[-300:] or "install failed",
            }
        )

    t = threading.Thread(target=work, name=f"install-{game_id}", daemon=True)
    t.start()
    if runner is not None:
        t.join(30)  # tests pass a fake runner and want the result
    return install_state(game_id)


def _read(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def scan(data_root: Path) -> List[Dict[str, Any]]:
    """Every downloaded runnable package, with whether it can be played on this PC and why not."""
    out: List[Dict[str, Any]] = []
    store = _store_dir(data_root)
    if not store.is_dir():
        return out
    for d in sorted(p for p in store.iterdir() if p.is_dir()):
        man = _read(d / "play_manifest.json")
        if man is None:
            continue  # a watch model: nothing to do here
        src = _read(d / "store_source.json") or {}
        game = str(man.get("game_id") or "")
        row: Dict[str, Any] = {
            "folder": d.name,
            "repo_id": src.get("repo_id"),
            "game_id": game,
            "policy_id": f"store:{d.name}",
            "controller": (man.get("controller") or {}).get("kind")
            if isinstance(man.get("controller"), dict)
            else man.get("controller"),
            "evidence": {
                k: (man.get("evidence") or {}).get(k)
                for k in ("metric", "verdict", "pass_rule")
            },
            "playable": False,
            "reason": "",
            "install": None,
        }
        if man.get("schema") != "play-package.v1" or man.get("kind") != "runnable":
            row["reason"] = "not a play package"
        elif (man.get("evidence") or {}).get("verdict") != "PASS":
            row["reason"] = "its playing test did not pass"
        elif not (src.get("approved") and src.get("kind") == "runnable"):
            row["reason"] = "not on the approved list as runnable"
        elif game not in ALLOWED_OFFLINE_GAMES:
            row["reason"] = "this game is not on the free offline allowlist"
        elif game not in PLAYERS:
            row["reason"] = COMING_SOON
        else:
            ok, why = PLAYERS[game][0]()
            row["playable"], row["reason"] = ok, why
            if not ok:
                g = GAMES.get(game) or {}
                row["install"] = {"how": "pip" if g.get("pip") else "site", "url": g.get("site"),
                                  **install_state(game)}  # fmt: skip
        out.append(row)
    return out


def register_installed(manager: PlayManager, data_root: Path) -> List[Dict[str, Any]]:
    """Register every playable package with the Play manager; return the scan (playable or not, with reasons)."""
    rows = scan(data_root)
    known = {p["policy_id"] for p in manager.policies()}
    for r in rows:
        if r["playable"] and r["policy_id"] not in known:
            folder = _store_dir(data_root) / r["folder"]
            man = _read(folder / "play_manifest.json") or {}
            manager.register(PLAYERS[r["game_id"]][1](folder, man))
    return rows
