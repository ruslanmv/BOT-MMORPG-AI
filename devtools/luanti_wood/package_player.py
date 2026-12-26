"""Build the Runnable Luanti package from the frozen wood player and its final test (dev only).

    .venv/bin/python devtools/luanti_wood/package_player.py --weights .dev-data/luanti-wood/frozen/eyes.pt \
        --final docs/luanti-wood-results --events .dev-data/luanti-wood/final --out .dev-data/sims/hf/autoteach-luanti-wood

Writes model.pth ({"model_state_dict": ...}, the frozen weights unchanged), student_manifest.json, play_manifest.json
(play-package.v1), play-events (play-events.v1) and the player's own code. The verdict comes from the pre-declared rule
in docs/luanti-wood-task.md (play.verdict); this script only repeats it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "play")]

CODE = ("player.py", "eyes.py", "game.py", "play.py", "record.py", "film.py")


def play_events(events: Path, result: dict, out: Path):
    """The player's log as play-events.v1: every decision, the keys it held, what it looked at; then the result."""
    with out.open("w") as f:
        for i, x in enumerate(events.read_text().splitlines()):
            e = json.loads(x)
            row = {"schema": "play-events.v1", "kind": "decision", "step": i, "t_game": e["t"],
                   "action": {"keys": e["keys"], "look": [e["yaw"], e["pitch"]]}}  # fmt: skip
            if "center" in e:
                row["decision"] = {
                    "class": e["mode"],
                    "sees_ahead": e["center"],
                    "blocks_ahead": e["center_dist"],
                    "tree": e["tree"],
                    "log": e["log"],
                }
            f.write(json.dumps(row) + "\n")
        f.write(json.dumps({"schema": "play-events.v1", "kind": "result", "seed": result["seed"], "player": result["player"], "success": result["logs"] >= 4,
                            "logs": result["logs"], "log_times": result["log_times"]}) + "\n")  # fmt: skip


def main(argv=None) -> int:
    import torch
    from package import build_package
    from play import verdict

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--weights", required=True)
    p.add_argument(
        "--final", required=True, help="folder with results-ai/punch/random.jsonl"
    )
    p.add_argument("--events", required=True, help="folder with ai-<seed>.events.jsonl")
    p.add_argument("--out", required=True)
    p.add_argument("--frozen-commit", default="")
    a = p.parse_args(argv)
    out, final = Path(a.out), Path(a.final)
    out.mkdir(parents=True, exist_ok=True)
    d = torch.load(a.weights, map_location="cpu", weights_only=True)
    torch.save({"model_state_dict": d["state"]}, out / "model.pth")
    info = Path(a.weights).with_name("train.json")
    info = json.loads(info.read_text()) if info.exists() else {}
    sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()
    rs = {
        k: [
            json.loads(x)
            for x in (final / f"results-{k}.jsonl").read_text().splitlines()
        ]
        for k in ("ai", "punch", "random")
    }
    v = verdict(rs["ai"], rs["punch"], rs["random"])
    man = {"bundle_version": 1, "architecture": "luanti_wood_eyes", "weights_file": "model.pth", "weights_sha256": sha(out / "model.pth"),
           "frozen_weights_sha256": sha(a.weights), "game_id": "luanti", "task": "find trees and punch at least 4 logs in 2 minutes",
           "preprocessing": {"input_shape": [144, 256, 3]}, "label_schema": {"type": "grid", "cells": [18, 32], "classes": ["sky", "solid", "leaves", "trunk", "water"], "also": "distance in blocks"},
           "trained_on": {k: info.get(k) for k in ("pictures", "worlds", "epochs")}, "check_in_new_worlds": d.get("check"), "label_provenance": "the game's own raycasts in training worlds 1001-1099 (development mod)",
           "intended_use": "offline play of Luanti (free, LGPL-2.1) on your own PC", "model_id": "autoteach-luanti-wood-v1", "mode": "hybrid",
           "exported_at": time.time()}  # fmt: skip
    (out / "student_manifest.json").write_text(json.dumps(man, indent=1))
    (out / "play-events").mkdir(exist_ok=True)
    for r in rs["ai"]:
        play_events(Path(a.events) / f"ai-{r['seed']}.events.jsonl", r, out / "play-events" / f"play-events-{r['seed']}.jsonl")  # fmt: skip
    (out / "code").mkdir(exist_ok=True)
    for f in CODE:
        shutil.copyfile(HERE / f, out / "code" / f)
    # the published weights keep the app's layout ("model_state_dict"); the frozen file used "state"
    eyes = (HERE / "eyes.py").read_text()
    old = 'm.load_state_dict(d["state"])'
    assert eyes.count(old) == 1
    (out / "code" / "eyes.py").write_text(
        eyes.replace(old, 'm.load_state_dict(d.get("state") or d["model_state_dict"])')
    )
    shutil.copyfile(
        HERE.parents[1] / "docs/luanti-wood-results/starts.json", out / "starts.json"
    )
    shutil.copytree(HERE / "aiwood", out / "code" / "aiwood", dirs_exist_ok=True)
    logs = {k: {str(r["seed"]): float(r["logs"]) for r in q} for k, q in rs.items()}
    build_package(
        out, bundle=None, game_id="luanti", game="Luanti 5.6.1 with Minetest Game (LGPL-2.1, art CC-BY-SA), new world, 2 minutes, empty hands",
        controller_kind="hybrid",
        controller_note="learned eyes (what is where, how far) + a fixed hand-written rule: look around, walk to the nearest trunk, punch the logs in reach",
        metric="logs in the inventory after 120 seconds, counted by the game; success = at least 4",
        pass_rule="success in at least 15 of 20 new worlds AND in at least 8 worlds more than the better baseline (docs/luanti-wood-task.md, written before training)",
        verdict=v["verdict"], results={"student": logs["ai"], "walk_and_punch": logs["punch"], "random": logs["random"]},
        seeds=sorted(r["seed"] for r in rs["ai"]), logs_dir=None,
        observation={"image": "the game picture only (640x360 window)", "input_size": [144, 256]},
        action_space=[{"name": "keys", "values": ["w", "space", "left mouse button"]}, {"name": "mouse", "values": "relative moves, 0.2 degrees per pixel"}],
        safety={"max_seconds": 120, "local_only": True, "own_world": True, "reads_game_memory": False},
        rerun="python code/play.py run --player ai --weights model.pth --starts starts.json --only 7001-7001 --film --out out/",
        requirements={"apt": ["minetest 5.6.1", "minetest-data", "xvfb", "ffmpeg"], "pip": ["torch", "torchvision", "opencv-python-headless", "mss", "python-xlib"]},
        extra_evidence={"worlds_with_4_logs": v["worlds_with_4_logs"], "frozen_in_commit": a.frozen_commit},
        doc="docs/luanti-wood-task.md",
    )  # fmt: skip
    print(
        json.dumps(
            {
                "verdict": v["verdict"],
                **v["worlds_with_4_logs"],
                "weights_sha256": man["weights_sha256"][:16],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
