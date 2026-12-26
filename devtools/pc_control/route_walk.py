"""Walk a route in a game on the owner's PC and film it smoothly: the AI-made teacher recording (owner, 2026-12-26).

The owner's idea: "open the game, walk from point A to point B, record the video, and make our model from it".
An AI coder (Claude via the pc_* tools, or any vision model) first works out the route by looking at screenshots,
step by step and slowly. That slow trial is NOT the training video. Once the route is known, this script plays it
again in one go with steady key holds and camera turns while the game window is filmed at 30 fps and every key and
mouse move is recorded (the same files as the owner's own play: <out>.mp4 + <out>.inputs.npz), so the recording is
smooth and its labels are exact. --vary makes each take a little different (longer or shorter holds, wider or
narrower turns, a wrong start that is corrected), which teaches the model to recover.

  python devtools/pc_control/route_walk.py --exe GenshinImpact.exe --route devtools/pc_control/routes/example_walk.json \
      --out E:/rec/genshin/walk01.mp4 --vary 1
  then: devtools/pc_control/recording_to_dataset.py E:/rec/genshin/walk01.mp4 --dataset genshin-walk ...

Rules: the game must be allowed on that PC (policy.json, BOTMMO_PC_GAMES, BOTMMO_PC_CONTROL=1, see control.py); for
games whose rules forbid bots only on the owner's own account and at their risk, single player, never working around
the game's protection (if the game ignores the keys, stop). Never Alt or the Windows key. Everything is logged.
Route file: {"game": ..., "start": "how the start is reached", "goal": "what the end looks like", "steps": [
  {"hold": "w", "seconds": 3.0}, {"look": [400, 0]}, {"key": "f"}, {"click": [640, 360], "button": "left"},
  {"wait": 1.5}, ...]}  (look = relative mouse counts, + = right/down; click = pixels of a 1280-wide screenshot)
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import control  # noqa: E402

KINDS = ("hold", "look", "key", "click", "wait", "scroll")


def load_route(path) -> dict:
    r = json.loads(Path(path).read_text(encoding="utf-8"))
    steps = r.get("steps") or []
    if not steps:
        raise SystemExit("the route has no steps")
    for i, s in enumerate(steps):
        kind = [k for k in KINDS if k in s]
        if len(kind) != 1:
            raise SystemExit(f"step {i}: needs exactly one of {KINDS}: {s}")
        if "hold" in s:
            for k in s["hold"].split("+"):
                control.vk_of(k)  # refuses Alt / Windows key before anything starts
            if not 0 < float(s.get("seconds", 0)) <= control.MAX_HOLD:
                raise SystemExit(f"step {i}: hold seconds must be 0-{control.MAX_HOLD}")
        if "key" in s:
            control.vk_of(s["key"])
    return r


def varied(steps: list, rnd: random.Random, amount: float) -> list:
    """A take that is a little different every time, so the model learns more than one exact path."""
    if amount <= 0:
        return [dict(s) for s in steps]
    out = []
    if (
        rnd.random() < 0.3 * amount
    ):  # start looking the wrong way, then turn back: teaches recovery
        dx = rnd.choice((-1, 1)) * rnd.randint(150, 500)
        out += [{"look": [dx, 0]}, {"wait": 0.4}, {"look": [-dx, 0]}]
    for s in steps:
        s = dict(s)
        if "hold" in s:
            s["seconds"] = round(min(control.MAX_HOLD, max(0.1, s["seconds"] * rnd.uniform(1 - 0.12 * amount, 1 + 0.12 * amount))), 2)  # fmt: skip
        if "look" in s:
            k = rnd.uniform(1 - 0.15 * amount, 1 + 0.15 * amount)
            s["look"] = [round(s["look"][0] * k), round(s["look"][1] * k)]
        out.append(s)
    return out


def length(steps: list) -> float:
    return sum(
        float(s.get("seconds", 0)) + 0.35
        if "hold" in s
        else float(s.get("wait", 0)) + 0.4
        for s in steps
    )


def play(exe: str, steps: list, why: str, width: int = 1280) -> list:
    done = []
    for s in steps:
        t = time.time()
        if "hold" in s:
            control.hold(exe, s["hold"], float(s["seconds"]), why=why)
        elif "look" in s:
            control.mouse(
                exe,
                int(s["look"][0]),
                int(s["look"][1]),
                seconds=float(s.get("seconds", 0.3)),
                why=why,
            )
        elif "key" in s:
            control.key(exe, s["key"], why=why)
        elif "click" in s:
            control.click(exe, float(s["click"][0]), float(s["click"][1]), width, why=why, button=s.get("button", "left"))  # fmt: skip
        elif "scroll" in s:
            control.scroll(exe, int(s["scroll"]), why=why)
        else:
            time.sleep(min(30.0, float(s["wait"])))
        done.append({**s, "t": round(t, 3)})
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", required=True)
    ap.add_argument("--route", required=True)
    ap.add_argument(
        "--out", required=True, help="the video, e.g. E:/rec/genshin/walk01.mp4"
    )
    ap.add_argument(
        "--vary",
        type=float,
        default=0.0,
        help="0 = exactly the route; 1 = normal variety between takes",
    )
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument(
        "--no-record",
        action="store_true",
        help="only play the route (to try it), no video",
    )
    ap.add_argument(
        "--dry-run", action="store_true", help="print the take, send nothing"
    )
    a = ap.parse_args(argv)
    route = load_route(a.route)
    rnd = random.Random(a.seed if a.seed is not None else time.time_ns())
    steps = varied(route["steps"], rnd, a.vary)
    out = Path(a.out)
    plan = {"route": str(a.route), "game": route.get("game"), "exe": a.exe, "vary": a.vary, "steps": steps,
            "seconds": round(length(steps), 1)}  # fmt: skip
    if a.dry_run:
        print(json.dumps(plan, indent=1))
        return 0
    control.check(a.exe, "input")
    control.check(a.exe, "capture")
    rec = None
    if not a.no_record:
        out.parent.mkdir(parents=True, exist_ok=True)
        rec = subprocess.Popen([sys.executable, str(REPO / "devtools/windows_pc/game_record.py"), "--title", a.exe,
                                "--exe", a.exe, "--seconds", str(round(length(steps) + 4, 1)), "--inputs",
                                "--out", str(out), "--wait", "30"])  # fmt: skip
        time.sleep(2.5)  # the recorder is filming before the first step
    try:
        plan["done"] = play(a.exe, steps, why=f"route_walk {Path(a.route).name}")
    finally:
        if rec is not None:
            rec.wait(timeout=length(steps) + 180)
    try:
        plan["end_png"] = control.screenshot(a.exe, str(out.with_suffix(".end.png")))[
            "png"
        ]
    except control.ControlError as e:
        plan["end_png_error"] = str(e)
    if not a.no_record:
        out.with_suffix(".route.json").write_text(
            json.dumps(plan, indent=1), encoding="utf-8"
        )
    print(json.dumps({"video": None if a.no_record else str(out), "seconds": plan["seconds"],
                      "end_png": plan.get("end_png"), "check": "look at end_png: is it the goal? " + str(route.get("goal", ""))}))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
