"""Runnable play packages downloaded from the Model Store (docs/play-runtime-design.md).

A downloaded model is playable only if ALL of these hold:

* the store folder has a ``play_manifest.json`` (``play-package.v1``, ``kind`` "runnable") whose closed-loop
  evidence says ``PASS``;
* the model came from the approved list with ``kind`` "runnable" (recorded in ``store_source.json``);
* the game is on :data:`~.adapter.ALLOWED_OFFLINE_GAMES` and this app version has a player for it;
* the game itself is installed on this PC (otherwise the package is listed with "install the game first").

Everything else stays a watch model. Nothing here changes how watch models are stored or used.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .adapter import ALLOWED_OFFLINE_GAMES
from .play import PlayManager, PlayPolicy


def _store_dir(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "store"


def _carracing_ready() -> Tuple[bool, str]:
    for mod in ("gymnasium", "Box2D", "torch"):
        if importlib.util.find_spec(mod) is None:
            return (
                False,
                'install the game first: pip install "gymnasium[box2d]" (CarRacing is free, MIT)',
            )
    return True, ""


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


# game_id -> (is the game installed here?, how to build its play policy)
PLAYERS: Dict[
    str,
    Tuple[Callable[[], Tuple[bool, str]], Callable[[Path, Dict[str, Any]], PlayPolicy]],
] = {
    "carracing": (_carracing_ready, _carracing_policy),
}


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
            row["reason"] = "this app version cannot play this game yet"
        else:
            ok, why = PLAYERS[game][0]()
            row["playable"], row["reason"] = ok, why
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
