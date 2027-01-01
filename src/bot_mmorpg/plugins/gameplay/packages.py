"""Runnable play packages downloaded from the Model Store (docs/play-runtime-design.md).

A downloaded model is playable only if ALL of these hold:

* the store folder has a ``play_manifest.json`` (``play-package.v1``, ``kind`` "runnable") whose closed-loop
  evidence says ``PASS``;
* the model came from the approved list with ``kind`` "runnable" (recorded in ``store_source.json``);
* the game is on :data:`~.adapter.ALLOWED_OFFLINE_GAMES` and this app version has a player for it;
* the game itself is installed on this PC (otherwise the package is listed with "Get the game first" and the
  game's official website; the app itself never installs games).

Everything else stays a watch model. Nothing here changes how watch models are stored or used.
"""

from __future__ import annotations

import dataclasses
import importlib
import importlib.util
import json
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


def _crafter_ready() -> Tuple[bool, str]:
    return (True, "") if _have("crafter", "pygame") else (False, GET_FIRST)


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


def _crafter_policy(folder: Path, manifest: Dict[str, Any]) -> PlayPolicy:
    from .games import crafter

    return PlayPolicy(
        policy_id=f"store:{folder.name}",
        game_id="crafter",
        title="Crafter · Make a wooden pickaxe",
        source="hybrid",
        evidence=str(folder / "play_manifest.json"),
        adapter_factory=crafter.CrafterAdapter,
        policy_factory=crafter.make_policy(folder),
        max_steps=crafter.MAX_STEPS,
        notes="The AI uses the picture and inventory to collect wood and craft a pickaxe.",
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


def _supertuxkart_ready() -> Tuple[bool, str]:
    return (True, "") if _have("pystk2", "torch", "torchvision") else (False, GET_FIRST)


def _supertuxkart_policy(folder: Path, manifest: Dict[str, Any]) -> PlayPolicy:
    from .games import supertuxkart

    return PlayPolicy(
        policy_id=f"store:{folder.name}",
        game_id="supertuxkart",
        title="SuperTuxKart: the AI drives",
        source="policy",
        evidence=str(folder / "play_manifest.json"),
        adapter_factory=supertuxkart.SuperTuxKartAdapter,
        policy_factory=supertuxkart.make_policy(folder, manifest),
        max_steps=supertuxkart.MAX_STEPS + 5,
        max_decision_s=1.0,
        notes="the Kart Pilot steers from the picture and the minimap; speed follows a simple shared rule",
    )


def _explorer_ready() -> Tuple[bool, str]:
    from ..explorer import luanti

    ok, why = luanti.ready()
    if ok and not _have("torch", "mss"):
        return False, "🔄 Restart the app to finish"
    return ok, why


def _explorer_policy(folder: Path, manifest: Dict[str, Any]) -> PlayPolicy:
    from ..explorer import luanti

    return PlayPolicy(
        policy_id=f"store:{folder.name}",
        game_id="luanti-maze",
        title="Luanti maze: the AI finds its own way",
        source="hybrid",
        evidence=str(folder / "play_manifest.json"),
        adapter_factory=luanti.LuantiMazeAdapter,
        policy_factory=luanti.make_policy(folder, manifest),
        max_steps=luanti.MAX_STEPS,
        notes="its eyes and legs are learned from pictures; it draws a map while it walks and plans on it",
    )


BOT_REASON = "This AI is a bot program: it plays next to the game, with the game's own engine (see its page)."

# game_id -> (is the game installed here?, how to build its play policy)
PLAYERS: Dict[
    str,
    Tuple[Callable[[], Tuple[bool, str]], Callable[[Path, Dict[str, Any]], PlayPolicy]],
] = {
    "carracing": (_carracing_ready, _carracing_policy),
    "crafter": (_crafter_ready, _crafter_policy),
    "miniworld": (_miniworld_ready, _miniworld_policy),
    "flightgear": (_flightgear_ready, _flightgear_policy),
    "supertuxkart": (_supertuxkart_ready, _supertuxkart_policy),
    "luanti-maze": (_explorer_ready, _explorer_policy),
}

# Where each game comes from. The app never installs games: the player gets them from the official site.
# (The AI developer agent installs approved games into isolated folders with devtools/play/install_game.py.)
GAMES: Dict[str, Dict[str, Any]] = {
    "carracing": {"title": "CarRacing", "licence": "MIT",
                  "site": "https://gymnasium.farama.org/environments/box2d/car_racing/"},
    "crafter": {"title": "Crafter", "licence": "MIT", "site": "https://github.com/danijar/crafter"},
    "miniworld": {"title": "Miniworld", "licence": "Apache-2.0", "site": "https://miniworld.farama.org/"},
    "flightgear": {"title": "FlightGear", "licence": "GPL-2.0", "site": "https://www.flightgear.org/download/"},
    "luanti-maze": {"title": "Luanti", "licence": "LGPL-2.1", "site": "https://www.luanti.org/downloads/"},
    "supertuxkart": {"title": "SuperTuxKart", "licence": "GPL-3.0", "site": "https://github.com/bpiwowar/pystk2-gymnasium"},  # played through pystk2
}  # fmt: skip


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
    from ..ai_training import store_index

    taken_back = store_index.blocked(data_root)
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
            "revision": src.get("revision"),
            "playable": False,
            "reason": "",
            "install": None,
        }
        if src.get("repo_id") in taken_back:
            why = taken_back[src["repo_id"]]
            row["reason"] = "⚠️ We took this AI back" + (f": {why}" if why else ".")
        elif man.get("schema") != "play-package.v1" or man.get("kind") != "runnable":
            row["reason"] = "not a play package"
        elif (man.get("evidence") or {}).get("verdict") != "PASS":
            row["reason"] = "its playing test did not pass"
        elif not (src.get("approved") and src.get("kind") == "runnable"):
            row["reason"] = "not on the approved list as runnable"
        elif man.get("package") == "bot":
            # a hand-written bot runs next to its game (with the game's own engine), never inside this app
            row["package"] = "bot"
            row["reason"] = BOT_REASON
            row["install"] = {
                "how": "bot",
                "url": man.get("game_site"),
                "run": man.get("rerun"),
            }
        elif game not in ALLOWED_OFFLINE_GAMES:
            row["reason"] = "this game is not on the free offline allowlist"
        elif game not in PLAYERS:
            row["reason"] = COMING_SOON
        else:
            ok, why = PLAYERS[game][0]()
            row["playable"], row["reason"] = ok, why
            if not ok and why == GET_FIRST:
                row["install"] = {
                    "how": "site",
                    "url": (GAMES.get(game) or {}).get("site"),
                }
        out.append(row)
    return out


def register_installed(manager: PlayManager, data_root: Path) -> List[Dict[str, Any]]:
    """Register every playable package with the Play manager; return the scan (playable or not, with reasons)."""
    from . import factory_preview

    rows = scan(data_root)
    known = {p["policy_id"] for p in manager.policies()}
    for r in rows:
        if r["reason"].startswith("⚠️"):
            manager.unregister(r["policy_id"])
        # after an update the same AI has new files: play those, not the ones from before
        new = (r["policy_id"], r["revision"]) not in manager.store_versions
        if r["playable"] and (r["policy_id"] not in known or new):
            manager.store_versions.add((r["policy_id"], r["revision"]))
            folder = _store_dir(data_root) / r["folder"]
            man = _read(folder / "play_manifest.json") or {}
            manager.register(PLAYERS[r["game_id"]][1](folder, man))
    register_mine(manager, data_root, known)
    # Private previews have no repo_id and never appear in store search or downloads.
    rows.extend(factory_preview.register(manager, data_root))
    return rows


def register_mine(
    manager: PlayManager, data_root: Path, known: Optional[set] = None
) -> List[Dict[str, Any]]:
    """The user's own models that passed their play test (Teach it to play, ``origin: mine``) join ▶ Play.

    Only CarRacing for now, only with a PASS verdict written by the app's own play test, and only if the game is
    installed. Downloaded packages are unaffected (they still need the approved list)."""
    from . import teach_play

    known = known if known is not None else {p["policy_id"] for p in manager.policies()}
    rows = teach_play.scan_mine(data_root)
    for r in rows:
        r["playable"] = False
        if r["verdict"] != "PASS":
            r["reason"] = "its play test did not pass"
        elif (
            r["game_id"] != teach_play.GAME_ID
            or r["game_id"] not in ALLOWED_OFFLINE_GAMES
        ):
            r["reason"] = COMING_SOON
        else:
            ok, why = PLAYERS[r["game_id"]][0]()
            r["playable"], r["reason"] = ok, why
            if ok and r["policy_id"] not in known:
                folder = Path(r["folder"])
                pol = _carracing_policy(
                    folder, _read(folder / "play_manifest.json") or {}
                )
                manager.register(
                    dataclasses.replace(
                        pol,
                        policy_id=r["policy_id"],
                        title="CarRacing: my own AI drives",
                    )
                )
    return rows
