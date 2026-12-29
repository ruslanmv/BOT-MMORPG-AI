"""Build the Runnable package of the Veloren picture walker (longer route, lesson 5) from its frozen network and
its one final test (dev only; docs/veloren-picture-walk-task.md).

    .venv/bin/python devtools/veloren/package_walker.py --weights .dev-data/veloren-long5b/patch0.pt \
        --video <walk-1.mp4> --out .dev-data/sims/hf/autoteach-veloren-long-walk

The verdict is recomputed from docs/veloren-results/long5b/final.jsonl with the rule written before the final: at
least 8 of 12 starts reach the goal AND at least 4 more than the better simple player. A walk that a fault cut off and
that was played again counts once, by its last row (rule written before it went on). Refuses to package if the
weights are not the frozen ones or the final does not pass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "play"))
FINAL = REPO / "docs/veloren-results/long5b"
FROZEN = "faae875a511ebebb"
RULE_MIN, RULE_MARGIN = 8, 4
REPO_NAME = "autoteach-veloren-long-walk"
# the walker, the code it imports, and the patched-client build it runs in (Veloren is GPL-3.0)
FILES = (
    "devtools/veloren/picture_film.py",
    "devtools/veloren/picture_lesson.py",
    "devtools/veloren/picture_env.py",
    "devtools/veloren/quest_env.py",
    "devtools/windows_pc/gentle.py",
    "devtools/windows_pc/game_record.py",
    "devtools/windows_pc/zad_windows.py",
    "devtools/veloren/pilot/build.sh",
    "devtools/veloren/pilot/build_pilot.py",
    "devtools/veloren/pilot/patch_client.py",
    "devtools/veloren/pilot/pilot.rs",
    "devtools/veloren/server_settings.ron",
    "devtools/veloren/setup_and_check.sh",
)


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def count(rows: list) -> dict:
    """Per player: starts and arrivals; a replayed start counts once, by its last row."""
    last = {}
    for r in rows:
        last[(r["player"], r["start"])] = r
    out = {}
    for (player, start), r in sorted(last.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        o = out.setdefault(player, {"starts": 0, "arrived": 0, "per_start": {}})
        o["starts"] += 1
        o["arrived"] += int(bool(r["arrived"]))
        o["per_start"][str(start)] = 1.0 if r["arrived"] else 0.0
    return out


def verdict(c: dict) -> str:
    best_simple = max(v["arrived"] for k, v in c.items() if k != "net")
    net = c["net"]["arrived"]
    return "PASS" if net >= RULE_MIN and net >= best_simple + RULE_MARGIN else "FAIL"


def card(c: dict, v: str) -> str:
    n, hw, ft = c["net"], c["hold W"], c["fixed turn"]
    return f"""---
license: gpl-3.0
library_name: pytorch
tags:
  - bot-mmorpg-ai
  - autoteach
  - runnable
  - veloren
  - open-world
---
# Veloren: the picture walker (one learned route)

A small network that **walks a route in Veloren from the game picture alone**: it sees two small pictures (now and half a
second ago) and answers hold W, jump and how far to turn the mouse. It learned this one route of about 73 seconds from
**eight teacher walks**, then from its own corrected mistakes.

## Honest test (run once, network frozen: sha256 `{FROZEN}…`)

| Player | Reached the goal from 12 new starts |
|---|---|
| **This network** | **{n["arrived"]} of {n["starts"]}** |
| Hold W (simple player) | {hw["arrived"]} of {hw["starts"]} |
| Fixed turn (simple player) | {ft["arrived"]} of {ft["starts"]} |

Rule written before the final: at least {RULE_MIN} of 12 and at least {RULE_MARGIN} more than the better simple player.
Verdict: **{v}**. The game window stopped once during the final; it went on by a rule written before (a cut-off walk of
ours stays "not arrived", a cut-off walk of a simple player is played again, so a fault never helps us).

## ▶ Watch it work
[Evidence video](evidence.mp4): one of two walks filmed afterwards from new starts (demonstrations, not the final).
**Honestly: of the two filmed walks, walk 1 arrived (77.8 s) and walk 2 did not** (it left the way after about 80 s).

## What it cannot do
- Only this one route in our own offline world. Not other routes, not new places.
- Nothing in its world fights back (no enemies).
- A route that turns back over itself failed earlier (lessons 2 to 4).

## How to run it (advanced, Windows PC)
It runs inside our slightly patched Veloren client on your own offline server (Veloren is free, GPL-3.0: https://veloren.net).
`bot.zip` has the walker, the code it needs, the patch and the server settings; see `setup_and_check.sh` and
`docs/veloren-picture-walk-task.md` in https://github.com/ruslanmv/BOT-MMORPG-AI. Then:
`python picture_film.py --route route.json --model patch0.pt --out out --clips 1 --seconds 90`

Made with BOT-MMORPG-AI by Ruslan Magana Vsevolodovna. Model licence GPL-3.0, like the game.
"""


def main(argv=None) -> int:
    from package import build_package

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--weights", required=True)
    ap.add_argument(
        "--video", required=True, help="the PC's clean film of walk 1 (it arrived)"
    )
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if not sha256(a.weights).startswith(FROZEN):
        raise SystemExit(
            "these weights are not the frozen network of the final; not packaged"
        )
    rows = [
        json.loads(x)
        for x in (FINAL / "final.jsonl").read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    c = count(rows)
    v = verdict(c)
    if v != "PASS":
        raise SystemExit(
            f"the saved final does not pass its own rule ({v}); not packaged"
        )
    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with zipfile.ZipFile(out / "bot.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for rel in FILES:
            z.write(REPO / rel, arcname=Path(rel).name)
        z.write(a.weights, arcname="patch0.pt")
        for f in ("route.json", "state.json"):
            z.write(FINAL / f, arcname=f)
    (out / "final-test").mkdir()
    shutil.copyfile(FINAL / "final.jsonl", out / "final-test" / "final.jsonl")
    # 60 s of walk 1 around its arrival (77.8 s), small enough for the card
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "20", "-t", "60", "-i", a.video, "-vf", "scale=1280:-2",
                    "-c:v", "libx264", "-crf", "26", "-preset", "veryfast", "-an", "-movflags", "+faststart",
                    str(out / "evidence.mp4")], check=True)  # fmt: skip
    man = build_package(
        out, bundle=None, game_id="veloren", game="Veloren (free, GPL-3.0), our own offline server, our patched client",
        controller_kind="learned",
        controller_note="a small network that sees only two game pictures (now and 0.5 s ago) and answers hold W, jump and a mouse turn; learned from 8 teacher walks plus corrected mistakes",
        metric="reached the goal of the route from a new start (the game's own position, judged by the test harness)",
        pass_rule=f"at least {RULE_MIN} of 12 new starts reach the goal AND at least {RULE_MARGIN} more than the better simple player (docs/veloren-picture-walk-task.md, written before the final)",
        verdict=v, results={k: x["per_start"] for k, x in c.items()}, seeds=sorted(int(s) for s in c["net"]["per_start"]),
        logs_dir=None, observation={"image": "two small game pictures (90x160), now and 0.5 s ago"},
        action_space=[{"name": "keys", "values": ["w", "space"]}, {"name": "mouse", "values": "turn, degrees"}],
        safety={"local_only": True, "own_world": True, "reads_game_memory": False, "max_seconds": 120},
        rerun="python picture_film.py --route route.json --model patch0.pt --out out --clips 1 --seconds 90",
        requirements={"os": "Windows PC with a GPU", "game": "Veloren built with our pilot patch (pilot/build.sh)", "pip": ["torch", "numpy", "opencv-python"]},
        extra_evidence={"arrived": {k: f"{x['arrived']}/{x['starts']}" for k, x in c.items()}, "frozen_sha256_prefix": FROZEN,
                        "filmed_walks": "walk 1 arrived in 77.8 s, walk 2 did not (demonstrations, not the final)"},
        doc="docs/veloren-picture-walk-task.md",
    )  # fmt: skip
    man["rights"] = "distribution_eligible"
    man.update(package="bot", game_site="https://veloren.net",
               bot={"file": "bot.zip", "sha256": sha256(out / "bot.zip"), "files": [Path(f).name for f in FILES] + ["patch0.pt", "route.json", "state.json"],
                    "language": "python", "entry": "picture_film.py"})  # fmt: skip
    (out / "play_manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    (out / "README.md").write_text(card(c, v), encoding="utf-8")
    print(
        json.dumps(
            {
                "verdict": v,
                "arrived": {k: x["arrived"] for k, x in c.items()},
                "bot_sha256": man["bot"]["sha256"][:16],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
