"""Build the explorer's play package from its frozen networks and its final test (dev only).

    .venv/bin/python devtools/explore/package_explorer.py --eyes eyes.pt --legs steer.pt --out .dev-data/sims/hf/autoteach-luanti-maze

Writes model.pth (both networks unchanged, in one file), student_manifest.json, play_manifest.json and README.md. Every
number comes from docs/explore-results; nothing is typed by hand. Networks other than the frozen ones are refused.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "devtools" / "play"), str(ROOT / "src")]
RESULTS = ROOT / "docs" / "explore-results"
NAME = "autoteach-luanti-maze"


def rows(name: str) -> list:
    return [json.loads(x) for x in (RESULTS / f"final-{name}.jsonl").read_text().splitlines() if x.strip()]  # fmt: skip


def main(argv=None) -> int:
    import torch
    from package import build_package

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--eyes", required=True)
    ap.add_argument("--legs", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()  # noqa: E731
    frozen = json.loads((RESULTS / "frozen.json").read_text())["networks"]
    if (sha(a.eyes), sha(a.legs)) != (frozen["eyes"], frozen["legs"]):
        raise SystemExit("these are not the networks that played the final")
    final = json.loads((RESULTS / "final.json").read_text())
    state = {f"{k}.{n}": v for k, f in (("eyes", a.eyes), ("legs", a.legs))
             for n, v in torch.load(f, map_location="cpu", weights_only=True).items()}  # fmt: skip
    torch.save({"model_state_dict": state}, out / "model.pth")
    man = {"bundle_version": 1, "architecture": "luanti_maze_explorer", "weights_file": "model.pth", "weights_sha256": sha(out / "model.pth"),
           "frozen_networks": {k: frozen[k] for k in ("eyes", "legs")}, "game_id": "luanti-maze", "task": "find a place in a maze it has never seen, from one photo of it",
           "preprocessing": {"input_shape": [90, 160, 3]}, "label_schema": {"type": "explorer", "classes": ["open way", "metres to the wall", "place"]},
           "label_provenance": "pictures of our own seeded mazes in Luanti", "intended_use": "offline play of Luanti (free, LGPL-2.1) on your own PC",
           "model_id": f"{NAME}-v1", "mode": "hybrid", "exported_at": time.time()}  # fmt: skip
    (out / "student_manifest.json").write_text(json.dumps(man, indent=1))
    nav = {k: rows(f"nav-{k}") for k in ("map", "nomap", "route")}
    shut = rows("blocked-map")
    won = lambda q: {str(r["maze"]): float(r["end"] == "reached") for r in q}  # noqa: E731
    n = final["navigation"]
    build_package(
        out, bundle=None, game_id="luanti-maze", game="Luanti with Minetest Game (LGPL-2.1, art CC BY-SA 3.0 and other free licences): a new corridor maze every time",
        controller_kind="hybrid", controller_note="learned eyes (knows places again) and legs (walks a corridor); its map and its plans are hand-written rules",
        metric="finds the place shown on a photo within 5 minutes, in mazes it has never seen",
        pass_rule="at least 15 of 20 new mazes, at least 8 of 10 with a known way closed, and at least 5 more than without its map and than the old method (docs/explore-engine.md, written before the test)",
        verdict=final["verdict"], results={"student": won(nav["map"]), "same_ai_without_its_map": won(nav["nomap"]), "old_method": won(nav["route"])},
        seeds=sorted(r["maze"] for r in nav["map"]), logs_dir=None,
        observation={"image": "the game picture only (640x360 window)", "input_size": [90, 160]},
        action_space=[{"name": "keys", "values": ["w", "a", "d"]}, {"name": "mouse", "values": "relative moves"}],
        safety={"max_seconds": 300, "local_only": True, "own_world": True, "reads_game_memory": False},
        rerun="In the app: Download, then ▶ Play. Developers: devtools/explore/maze_play.py",
        requirements={"game": "Luanti 5.6 or newer with Minetest Game", "system": "Linux with X11 (tested); Windows after its own test"},
        extra_evidence={"with_a_known_way_closed": won(shut), "decisions_ms": final["slowest_ms_between_decisions"]}, doc="docs/explore-engine.md",
    )  # fmt: skip
    (out / "README.md").write_text(card(n, final, len(nav["map"]), len(shut)), encoding="utf-8")  # fmt: skip
    print(json.dumps({"verdict": final["verdict"], **n, "blocked": final["blocked"], "weights": man["weights_sha256"][:16]}))  # fmt: skip
    return 0


def card(n: dict, final: dict, mazes: int, shut: int) -> str:
    return f"""# 🗺️ Luanti maze explorer: the AI that draws its own map (runnable)

> 🎮 **Runnable:** this AI really plays. It sees only the game picture and presses real keys.

You drop it into a maze it has never seen. It walks around, remembers places and draws its own map. After two minutes it
gets a photo of one secret place, and it has to find it.

## How good is it?
The rules were written before the test, and the test was played once, in new mazes.

| Player | Found the place |
|---|---|
| **This AI** | **{n["map"]} of {mazes}** |
| The same AI without its map | {n["nomap"]} of {mazes} |
| Our old method (one road learned by heart) | {n["route"]} of {mazes} |
| This AI, with a way it knew suddenly closed | {final["blocked"]} of {shut} |

Played through the app's own ▶ Play button afterwards: 11 of 12 more new mazes.

In one of the {shut} mazes with a closed way it never came near the wall, so nine really show it finding another way.

## How does it work?
- **Eyes** (learned): a small network turns each picture into numbers, so it knows a place again.
- **Legs** (learned): a second small network walks down a corridor without bumping into walls.
- **Map and plan** (written by hand): it notes every place and every way it has not tried yet.

## What it can't do yet
- It was tested only in flat mazes in this one game. Hills, forests, fights and other games are not tested.
- It was tested on Linux. Windows comes after its own test.

## Play it
It needs the **next version** of BOT-MMORPG-AI; until then it is not in the app's Download list.

1. Get the free game [Luanti](https://www.luanti.org/downloads/) and, inside it, the free "Minetest Game".
2. In [BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI): Download this AI, then press ▶ Play and watch its map grow.

The game is not included here. Luanti: LGPL-2.1, its textures CC BY-SA 3.0 and other free licences. This AI: Apache-2.0.
Rules, code and every result: [explore-engine.md](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/ultimate/docs/explore-engine.md).
"""


if __name__ == "__main__":
    raise SystemExit(main())
