"""The Flare quest student plays alone (docs/flare-quest-v2.md): pictures only, no developer console, no positions.

Each step: grab the game window (the same small mask as the lessons), the model picks an action: a direction (keys
held a moment), "none", or a click on the 8x6 grid. Score = the save file (emp_krolan_init for M1), within a time
limit. Baselines: `replay` (a lesson's actions by its own clock, ignoring the screen) and `random` (random keys).
  DISPLAY=:96 .venv/bin/python devtools/flare_quest/student.py --policy student --bundle <bundle> --runs 10 --out <dir>
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import teacher as T  # noqa: E402
from game import QuestFlare, save_and_exit  # noqa: E402
from lesson import DIRS, SIZE, cell_center, converse, grab, interact  # noqa: E402

HOLD = 0.45


def load_model(bundle: Path):
    import numpy as np
    import torch

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    from bot_mmorpg.plugins.ai_training import export as ex

    model, man = ex.load_bundle(bundle)
    model.eval()
    classes = man["label_schema"]["classes"]
    h, w = man["preprocessing"]["input_shape"][:2]

    def act(img):
        x = np.asarray(img.resize((w, h)).convert("RGB"))
        with torch.no_grad():
            t = torch.from_numpy(x.copy()[None]).permute(0, 3, 1, 2).float().div(255)
            return classes[int(model(t)[0].argmax())]

    return act


def do(fl, action: str) -> None:
    if action in DIRS:
        keys = action.split("+")
        for k in keys:
            fl._x("keydown", k)
        time.sleep(HOLD)
        for k in keys:
            fl._x("keyup", k)
    elif action == "interact":
        interact(fl)
    elif action == "converse":
        converse(fl)
    elif action.startswith("click_"):
        x, y = cell_center(action)
        fl._x("mousemove", str(fl.origin[0] + x), str(fl.origin[1] + y), "click", "1")
        time.sleep(0.9)
    else:
        time.sleep(0.2)


def run(
    policy: str, display: str, out: Path, limit_s: float, act=None, lesson=None, seed=0
) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(seed)
    fl = QuestFlare(
        display, out / "home", {"dev_mode": 1, "dev_hud": 1}
    )  # same screen as the lessons (crosshair masked)
    res = {"policy": policy, "seed": seed}
    ev = open(out / "events.jsonl", "w")
    t0 = time.time()
    try:
        fl.start()
        fl.load_character()
        fl._x("windowfocus", fl.wid)
        steps, maps = 0, [T.spawn_map(fl)]
        replay = list(lesson) if lesson else []
        while time.time() - t0 < limit_s:
            if policy == "student":
                a = act(grab(fl).resize(SIZE))
            elif policy == "replay":
                if not replay:
                    break
                a = replay.pop(0)
            else:
                a = rnd.choice(DIRS + ["none"])
            do(fl, a)
            steps += 1
            m = T.spawn_map(fl)
            if m != maps[-1]:
                maps.append(m)
                ev.write(
                    json.dumps(
                        {"t": round(time.time() - t0, 1), "step": "map", "reached": m}
                    )
                    + "\n"
                )
        save_and_exit(
            fl
        )  # the harness saves the game the normal way at the end of the run; then the save is read
        flags = fl.campaign()
        if "emp_krolan_init" in flags:
            ev.write(
                json.dumps({"t": round(time.time() - t0, 1), "step": "accepted"}) + "\n"
            )
        res.update(accepted="emp_krolan_init" in flags, maps=maps, steps=steps)
    except Exception as e:  # noqa: BLE001
        res.update(accepted=False, error=f"{type(e).__name__}: {e}")
    finally:
        for p in (fl.game, fl.xvfb):
            if p:
                p.kill()
                try:
                    p.wait(timeout=10)
                except Exception:  # noqa: BLE001
                    pass
        ev.close()
    res["seconds"] = round(time.time() - t0)
    (out / "result.json").write_text(json.dumps(res))
    return res


def lesson_actions(lesson_dir: Path) -> list:
    """A lesson's actions in order (one per recorded picture; consecutive pictures of one key hold collapse to one)."""
    out, prev_t = [], None
    for ln in open(lesson_dir / "truth.jsonl"):
        r = json.loads(ln)
        if (
            r["scene"].startswith("click_")
            or prev_t is None
            or r["t"] - prev_t > 0.3
            or (out and out[-1] != r["scene"])
        ):
            out.append(r["scene"])
        prev_t = r["t"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", choices=["student", "replay", "random"], required=True)
    ap.add_argument("--bundle")
    ap.add_argument("--lesson", help="lesson folder for --policy replay")
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--first-seed", type=int, default=1000)
    ap.add_argument("--limit", type=float, default=300)
    ap.add_argument("--display", default=":96")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    act = load_model(Path(a.bundle)) if a.policy == "student" else None
    lesson = lesson_actions(Path(a.lesson)) if a.policy == "replay" else None
    rows = []
    for i in range(a.runs):
        r = run(
            a.policy,
            a.display,
            Path(a.out) / f"{a.policy}-{i:02d}",
            a.limit,
            act,
            lesson,
            a.first_seed + i,
        )
        rows.append(r)
        print(
            json.dumps(
                {
                    k: r.get(k)
                    for k in ("policy", "seed", "accepted", "maps", "seconds", "error")
                }
            ),
            flush=True,
        )
    print(
        json.dumps(
            {
                "policy": a.policy,
                "accepted": f"{sum(r['accepted'] for r in rows)}/{len(rows)}",
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
