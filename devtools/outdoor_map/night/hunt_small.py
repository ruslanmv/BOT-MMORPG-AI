"""Hunt small, low-level enemies on the owner's word (2026-12-28: "continue fighting with all mobs, small ones, start with low
level"). Not the explorer's automatic fighting, which stays behind its checks; this loop is watched from the PC session.

    python devtools/outdoor_map/night/hunt_small.py --minutes 10 --max-level 20 --out .dev-data/hunt

Each round: look around in 8 camera steps for red enemy bars; read the level over each bar (RapidOCR in .dev-data/venv-ocr,
absolute path); attack only a bar whose level was READ and is <= --max-level, and only when at most two bars are in sight.
Turn towards it, step closer, attack (clicks, skill E). Leave when health < 50 %, more than two bars, or 25 s without the bar
shrinking; then heal with the healer (slot 4) if her bar is there. Every fight is a line in fights.jsonl (level, health
before/after, seconds, won/left). Single player only; nothing is picked up (the owner counts monster drops as "never press").
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [
    str(ROOT / "devtools" / d)
    for d in ("outdoor_map", "enemy_eyes", "pc_control", "survival")
]
import calibrate  # noqa: E402
import explore_live as e  # noqa: E402
import healthbar  # noqa: E402
import host  # noqa: E402
import levels as lv  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import combos  # noqa: E402

OCR = ROOT / ".dev-data" / "venv-ocr" / "Scripts" / "python.exe"
READ = "import sys,cv2,numpy as np;from rapidocr_onnxruntime import RapidOCR;im=cv2.imdecode(np.frombuffer(sys.stdin.buffer.read(),np.uint8),1);r,_=RapidOCR(intra_op_num_threads=1)(cv2.resize(im,None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC));print(' '.join(t for _,t,s in (r or []) if float(s)>0.5))"  # fmt: skip


def shot(tmp: Path):
    host.send("screenshot", out=str(tmp), width=1920)
    return cv2.imread(str(tmp))


def level(full, bar):
    c = lv.crop(full, bar)
    if c is None or c.size == 0 or not OCR.exists():
        return None
    ok, png = cv2.imencode(".png", c)
    try:
        r = subprocess.run(
            [str(OCR.resolve()), "-c", READ],
            input=png.tobytes(),
            capture_output=True,
            timeout=30,
        )
        return lv.parse(r.stdout.decode().strip())
    except Exception:
        return None


def heal(slot: int, back: int) -> None:
    for k, w in ((str(slot), 1.3), ("e", 1.3), ("q", 1.3), (str(back), 14)):
        host.send("key", name=k, why="hunt: heal with the healer")
        time.sleep(w)


def fight(tmp, cal, bar, lvl, back, log, combo=None) -> dict:
    t0, full = time.time(), shot(tmp)
    hp0 = e.health(full, cal)
    best, last_drop, why = bar[2] - bar[0], time.time(), "won"
    if combo is None:
        host.send("key", name="e", why=f"hunt: skill on a level {lvl} enemy")
    while True:
        bx = (bar[0] + bar[2]) / 2 * 1280
        host.send(
            "mouse", dx=int((bx - 640) * 0.9), dy=0, why="hunt: turn to the enemy"
        )
        host.send("hold", keys=["w"], seconds=0.35, why="hunt: step closer")
        for k in combo.next_keys(time.time()) if combo else ["click"] * 4:
            if k == "click":
                host.send("click", x=640, y=400, image_width=1280, why="hunt: attack")
            else:
                host.send(
                    "key", name=k, why=f"hunt: combo key {k} on a level {lvl} enemy"
                )
            time.sleep(0.35)
        full = shot(tmp)
        hp = e.health(full, cal)
        bars = healthbar.find(cv2.resize(full, (1280, 720)))
        if hp is not None and hp < 0.5:
            why = "left: health below half"
        elif len(bars) > 2:
            why = "left: more than two enemies"
        elif not bars:
            why = "won"
        elif time.time() - last_drop > 25:
            why = "left: 25 s without progress"
        else:
            near = min(
                bars, key=lambda b: abs((b[0] + b[2]) / 2 - (bar[0] + bar[2]) / 2)
            )
            if near[2] - near[0] < best - 0.002:
                best, last_drop = near[2] - near[0], time.time()
            bar = near
            continue
        break
    if why.startswith("left"):
        host.send("hold", keys=["s", "shift"], seconds=3, why="hunt: get away")
    row = {"level": lvl, "health_before": hp0, "health_after": e.health(shot(tmp), cal), "seconds": round(time.time() - t0, 1), "end": why}  # fmt: skip
    with log.open("a") as f:
        f.write(json.dumps(row) + "\n")
    print(json.dumps(row), flush=True)
    return row


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--max-level", type=int, default=20)
    ap.add_argument("--healer", type=int, default=4)
    ap.add_argument("--fighter", type=int, default=1)
    ap.add_argument("--out", type=Path, default=ROOT / ".dev-data" / "hunt")
    ap.add_argument(
        "--character",
        default="Keqing",
        help="the fighter's name, for her combo (combos.json)",
    )
    ap.add_argument("--combos", type=Path, default=ROOT / ".dev-data" / "combos.json")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    cal = calibrate.Calibration.load(
        ROOT / ".dev-data" / "game_sessions" / "calibration.json"
    )
    tmp, log, end = (
        a.out / "now.png",
        a.out / "fights.jsonl",
        time.time() + 60 * a.minutes,
    )
    rows = (
        json.loads(a.combos.read_text(encoding="utf-8"))["characters"]
        if a.combos.exists()
        else {}
    )
    combo = combos.Combo(rows[a.character]) if a.character in rows else None
    seen = {"looks": 0, "bars": 0, "too_high": 0, "unread": 0, "fights": 0}
    host.send("key", name=str(a.fighter), why="hunt: the fighter in front")
    while time.time() < end:
        hp = e.health(shot(tmp), cal)
        if hp is None or hp < 0.6:
            heal(a.healer, a.fighter)
            if (e.health(shot(tmp), cal) or 0) < 0.5:
                print("health stays low: stop", flush=True)
                break
        target = None
        for step in range(8):
            full = shot(tmp)
            seen["looks"] += 1
            bars = healthbar.find(cv2.resize(full, (1280, 720)))
            seen["bars"] += len(bars)
            if 0 < len(bars) <= 2:
                for b in bars:
                    lvl = level(full, b)
                    if lvl is None:
                        seen["unread"] += 1
                    elif lvl > a.max_level:
                        seen["too_high"] += 1
                    else:
                        target = (b, lvl)
                        break
            if target:
                break
            host.send("mouse", dx=500, dy=0, why="hunt: look around")
            time.sleep(0.4)
        if target:
            seen["fights"] += 1
            fight(tmp, cal, target[0], target[1], a.fighter, log, combo)
        else:
            host.send(
                "hold", keys=["w"], seconds=3, why="hunt: walk on to find enemies"
            )
    print(json.dumps(seen), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
