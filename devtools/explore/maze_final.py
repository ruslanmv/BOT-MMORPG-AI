"""The explore engine's one final test (docs/explore-engine.md, pass rule). Freeze first, then every maze once.

    python devtools/explore/maze_final.py freeze --eyes eyes.pt --legs steer.pt --route route.pt
    python devtools/explore/maze_final.py run --player map --part nav --eyes … --legs … --route … --display :93
    python devtools/explore/maze_final.py verdict

``freeze`` writes the sha256 of the code and the networks; ``run`` refuses to start when anything differs, and never plays
a maze that already has a result. A run the machine broke off (no result) is played again from the start and noted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "veloren"))
from maze import Maze  # noqa: E402

RESULTS = HERE.parents[1] / "docs" / "explore-results"
CODE = [
    *(f"explore/{n}.py" for n in ("maze", "maze_eyes", "maze_final", "maze_memory", "maze_play", "maze_route", "maze_steer", "maze_world")),
    "explore/aimaze/init.lua",
    "luanti_wood/game.py",
    "veloren/picture_env.py",
    "veloren/picture_lesson.py",
]  # fmt: skip
NAV = list(range(37001, 37021))
NAV_SECONDS, EXPLORE, BLOCKED_SECONDS = 300.0, 120.0, 480.0


def blocked_mazes() -> list:
    """The first ten from 37101 up with a second way to the destination; decided by the layout alone."""
    out, s = [], 37101
    while len(out) < 10:
        if Maze(s).reroute_edge() is not None:
            out.append(s)
        s += 1
    return out


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def prints(a) -> dict:
    nets = {k: sha(Path(getattr(a, k))) for k in ("eyes", "legs", "route")}
    return {"code": {c: sha(HERE.parent / c) for c in CODE}, "networks": nets}


def freeze(a) -> int:
    f = RESULTS / "frozen.json"
    if f.exists():
        raise SystemExit("already frozen")
    RESULTS.mkdir(parents=True, exist_ok=True)
    d = {**prints(a), "nav": NAV, "blocked": blocked_mazes(), "frozen_at": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())}  # fmt: skip
    f.write_text(json.dumps(d, indent=1) + "\n")
    print(json.dumps(d["networks"]), d["blocked"])
    return 0


def rows(player: str, part: str) -> list:
    f = RESULTS / f"final-{part}-{player}.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def run(a) -> int:
    import numpy as np
    import torch
    from maze_eyes import Eyes
    from maze_play import referee
    from maze_steer import Steer
    from maze_world import MazeWorld

    frozen = json.loads((RESULTS / "frozen.json").read_text())
    if prints(a) != {k: frozen[k] for k in ("code", "networks")}:
        raise SystemExit("code or networks differ from the frozen ones: no run")
    if a.player == "route" and a.part == "blocked":
        raise SystemExit("the old method plays navigation only")
    done = {r["maze"] for r in rows(a.player, a.part)}
    todo = [s for s in frozen[a.part] if s not in done]
    todo = todo[a.start :: a.step]
    if not todo:
        return 0
    torch.set_num_threads(1)
    eyes, legs = Eyes().eval(), Steer()
    eyes.load_state_dict(torch.load(a.eyes, weights_only=True))
    legs.load_state_dict(torch.load(a.legs, weights_only=True))
    logs = Path(a.logs) / f"{a.part}-{a.player}"
    logs.mkdir(parents=True, exist_ok=True)
    if a.player == "route":
        import picture_env as pe
        import picture_lesson as le
        from maze_route import TURN_MAX, judge

        net = le.NetPlayer(Path(a.route))

        def old(past):
            w, j, turn = net(past)
            return w, j, turn / pe.TURN_MAX * TURN_MAX

    with tempfile.TemporaryDirectory(prefix="explore-final-") as tmp:
        with MazeWorld(
            tmp, Maze(todo[0]), display=a.display, port=30000 + int(a.display[1:])
        ) as w:
            for s in todo:
                begun = logs / f"{s}.begun"
                broken_off = begun.exists()  # an earlier try without a result
                begun.write_text("")
                w.build(Maze(s))
                time.sleep(3)
                if a.player == "route":
                    r = judge(w, old, w.maze, NAV_SECONDS, EXPLORE)
                else:
                    blocked = a.part == "blocked"
                    r = referee(w, eyes, w.maze, a.player == "map", BLOCKED_SECONDS if blocked else NAV_SECONDS, EXPLORE, logs, legs, blocked)  # fmt: skip
                r["again_after_a_broken_run"] = broken_off
                with open(RESULTS / f"final-{a.part}-{a.player}.jsonl", "a") as f:
                    f.write(json.dumps(r, default=lambda v: v.item() if isinstance(v, np.generic) else list(v)) + "\n")  # fmt: skip
                print(json.dumps({k: r[k] for k in ("maze", "end", "reached_after_s", "ms_between_decisions")}), flush=True)  # fmt: skip
    return 0


def judge_all(nav: dict, blocked: list, saved_map: bool) -> dict:
    """The rule as written before any run. nav: rows of map / nomap / route, blocked: rows of the engine."""

    def won(rs):
        return sum(r["end"] == "reached" for r in rs)

    n = {k: won(v) for k, v in nav.items()}
    engine = nav["map"] + blocked
    rate = max(r["ms_between_decisions"] or 1e9 for r in engine)
    ok = {
        "navigation at least 15 of 20": len(nav["map"]) == 20 and n["map"] >= 15,
        "blocked way at least 8 of 10": len(blocked) == 10 and won(blocked) >= 8,
        "at least 10 decisions a second": rate <= 100,
        "map saved": saved_map,
        "5 more than without a map": len(nav["nomap"]) == 20
        and n["map"] - n["nomap"] >= 5,
        "5 more than the old method": len(nav["route"]) == 20
        and n["map"] - n["route"] >= 5,
    }
    return {"verdict": "PASS" if all(ok.values()) else "FAIL", "navigation": n, "blocked": won(blocked), "slowest_ms_between_decisions": rate, "rules": ok}  # fmt: skip


def verdict(a) -> int:
    nav = {p: rows(p, "nav") for p in ("map", "nomap", "route")}
    blocked = rows("map", "blocked")
    if [len(v) for v in nav.values()] != [20, 20, 20] or len(blocked) != 10:
        raise SystemExit("not all runs are played yet")
    maps = [Path(a.logs) / f"{part}-map" / f"{r['maze']}-map-film.jsonl" for part, rs in (("nav", nav["map"]), ("blocked", blocked)) for r in rs]  # fmt: skip
    d = judge_all(nav, blocked, all(p.exists() for p in maps))
    (RESULTS / "final.json").write_text(json.dumps(d, indent=1) + "\n")
    print(json.dumps(d, indent=1))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["freeze", "run", "verdict"])
    ap.add_argument("--player", choices=["map", "nomap", "route"], default="map")
    ap.add_argument("--part", choices=["nav", "blocked"], default="nav")
    for n in ("eyes", "legs", "route"):
        ap.add_argument(f"--{n}")
    ap.add_argument("--logs", default=".dev-data/explore/final")
    ap.add_argument("--display", default=":93")
    ap.add_argument("--start", type=int, default=0, help="share the list: every")
    ap.add_argument("--step", type=int, default=1, help="step-th maze from start")
    a = ap.parse_args(argv)
    return {"freeze": freeze, "run": run, "verdict": verdict}[a.what](a)


if __name__ == "__main__":
    raise SystemExit(main())
