"""Fight small, low-level enemies close by, on the owner's word (2026-12-28: "continue fighting with all mobs, small ones, start
with low level"). A watched loop: the owner is at the PC. The explorer's own fighting stays behind its checks.

    python devtools/outdoor_map/night/hunt_small.py --max-level 20 --out .dev-data/hunt

It looks around once or twice from where she stands and never walks on by itself (a blind step can end at a cliff or in water):
``game_explore`` brings her to the next place. It attacks only when one or two bars are in sight and the level over EACH was read
twice, equal and not above --max-level. Every click needs a readable health bar in the same picture: menus, dialogs and shops hide
it, so nothing is pressed there. It leaves below half health, with more than two enemies, when health is unreadable three times,
after 25 s without progress or 60 s in all. "won" means: nobody in sight on three looks while her health is readable.
Every fight is a line in fights.jsonl. Nothing is picked up. Single player only.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [
    str(ROOT / "devtools" / d)
    for d in ("outdoor_map", "enemy_eyes", "pc_control", "survival")
]
from camera import bearing, counts  # noqa: E402

MOST, FLOOR, START, WORST = 2, 0.5, 0.6, 0.25
NO_PROGRESS_S, LONGEST_S, STEPS = 25.0, 60.0, 12


class Hunt:
    """``look() -> (picture, health or None, bars)``; ``read(picture, bar) -> level or None``; ``send`` as in pc_control/host.py."""

    def __init__(self, look, read, send, max_level, clock=time.time, sleep=time.sleep, fighter=1, healer=4):  # fmt: skip
        self.look, self.read, self.send_raw = look, read, send
        self.max_level, self.clock, self.sleep = max_level, clock, sleep
        self.fighter, self.healer = fighter, healer
        self.seen = {"looks": 0, "too_high": 0, "unread": 0, "too_many": 0, "fights": 0}

    def send(self, action, **args) -> None:
        r = self.send_raw(action, **args)
        if isinstance(r, dict) and r.get("ok") is False:
            raise RuntimeError(f"the helper refused: {r.get('error')}")

    def health(self, looks=3):
        """None: not readable three times in a row, so this is not the walking screen."""
        for _ in range(looks):
            hp = self.look()[1]
            if hp is not None:
                return hp
            self.sleep(0.5)
        return None

    def heal(self) -> bool:
        for k, wait in ((str(self.healer), 1.3), ("e", 1.3), ("q", 1.3), (str(self.fighter), 14)):  # fmt: skip
            if self.health() is None:
                return False
            self.send("key", name=k, why="hunt: heal with the healer")
            self.sleep(wait)
        return (self.health() or 0) >= START

    def target(self):
        """(bar, level) of one or two weak enemies: every bar in sight read twice with the same answer, else None."""
        self.seen["looks"] += 1
        _, hp, bars = self.look()
        if hp is None or not bars:
            return None
        if len(bars) > MOST:
            self.seen["too_many"] += 1
            return None
        rounds = []
        for _ in range(2):
            full, hp, bars = self.look()
            if hp is None or not 0 < len(bars) <= MOST:
                return None
            rounds.append([self.read(full, b) for b in sorted(bars)])
        if None in rounds[0] + rounds[1] or rounds[0] != rounds[1]:
            self.seen["unread"] += 1
            return None
        if max(rounds[0]) > self.max_level:
            self.seen["too_high"] += 1
            return None
        near = min(range(len(bars)), key=lambda i: abs(sum(sorted(bars)[i][::2]) / 2 - 0.5))  # fmt: skip
        return sorted(bars)[near], rounds[0][near]

    def fight(self, bar, level) -> dict:
        t0 = last = self.clock()
        hp = lowest = before = self.health()
        size, away, blind, steps, clicks = bar[2] - bar[0], 0, 0, 0, 0
        if hp is None:
            return self._end(level, before, None, None, t0, 0, "left: health unreadable")  # fmt: skip
        self.send("key", name="e", why=f"hunt: skill on a level {level} enemy")
        while True:
            _, hp, bars = self.look()
            now = self.clock()
            blind = blind + 1 if hp is None else 0
            lowest = lowest if hp is None else min(lowest, hp)
            if blind >= 3:
                why = "left: health unreadable"
            elif hp is not None and hp < FLOOR:
                why = "left: health below half"
            elif len(bars) > MOST:
                why = "left: more than two enemies"
            elif now - last > NO_PROGRESS_S:
                why = "left: 25 s without progress"
            elif now - t0 > LONGEST_S:
                why = "left: 60 s are over"
            elif hp is None:
                self.sleep(0.4)  # nothing is pressed on a screen without her health bar
                continue
            elif not bars:
                away += 1
                if away < 3:
                    self.sleep(0.6)
                    continue
                why = "won"
            else:
                away, x = 0, sum(bar[::2]) / 2
                bar = min(bars, key=lambda b: abs(sum(b[::2]) / 2 - x))
                if bar[2] - bar[0] < size - 0.002:
                    size, last = bar[2] - bar[0], now
                x = sum(bar[::2]) / 2 * 1280
                self.send("mouse", dx=counts(bearing(x / 1280)), dy=0, why="hunt: turn to the enemy")  # fmt: skip
                if steps < STEPS:
                    steps += 1
                    self.send("hold", keys=["w"], seconds=0.35, why="hunt: step closer")
                for _ in range(2):
                    if self.look()[1] is None:
                        break
                    self.send("click", x=640, y=400, image_width=1280, why="hunt: attack")  # fmt: skip
                    clicks += 1
                    self.sleep(0.35)
                continue
            break
        if why.startswith("left") and blind == 0:
            self.send("hold", keys=["s", "shift"], seconds=3, why="hunt: get away")
        return self._end(level, before, self.health(), lowest, t0, clicks, why)

    def _end(self, level, before, after, lowest, t0, clicks, why) -> dict:
        return {"level": level, "health_before": before, "health_after": after, "lowest": lowest,
                "seconds": round(self.clock() - t0, 1), "clicks": clicks, "end": why}  # fmt: skip

    def run(self, minutes: float, log=lambda row: None) -> dict:
        end, empty, lost, why = self.clock() + 60 * minutes, 0, 0, "time is up"
        while self.clock() < end:
            hp = self.health()
            if hp is None:
                why = "health unreadable: not the walking screen"
                break
            if hp < START and not self.heal():
                why = "health stays low"
                break
            found = None
            for _ in range(8):
                found = self.target()
                if found:
                    break
                if self.look()[1] is not None:
                    self.send("mouse", dx=500, dy=0, why="hunt: look around")
                self.sleep(0.4)
            if not found:
                empty += 1
                if empty == 2:
                    why = "nobody weak enough in sight: game_explore brings her on"
                    break
                continue
            empty = 0
            self.seen["fights"] += 1
            row = self.fight(*found)
            log(row)
            lost = 0 if row["end"] == "won" else lost + 1
            if lost == 2:
                why = "two fights in a row not won"
                break
            if row["health_after"] is None or (row["lowest"] or 0) < WORST:
                why = "stopped after this fight: " + row["end"]
                break
        return self.seen | {"stopped": why}


READ = "import sys,cv2,numpy as np;from rapidocr_onnxruntime import RapidOCR;im=cv2.imdecode(np.frombuffer(sys.stdin.buffer.read(),np.uint8),1);r,_=RapidOCR(intra_op_num_threads=1)(cv2.resize(im,None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC));print(' '.join(t for _,t,s in (r or []) if float(s)>=0.8))"  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--max-level", type=int, default=20)
    ap.add_argument("--healer", type=int, default=4)
    ap.add_argument("--fighter", type=int, default=1)
    ap.add_argument("--out", type=Path, default=ROOT / ".dev-data" / "hunt")
    a = ap.parse_args(argv)
    import cv2

    import calibrate
    import explore_live as e
    import healthbar
    import host
    import levels as lv

    a.out.mkdir(parents=True, exist_ok=True)
    cal = calibrate.Calibration.load(
        ROOT / ".dev-data" / "game_sessions" / "calibration.json"
    )
    tmp, log, ocr = a.out / "now.png", a.out / "fights.jsonl", lv.python()
    if ocr is None:
        ap.error("no level reader (.dev-data/venv-ocr): no fights")

    def look():
        tmp.unlink(missing_ok=True)  # a failed picture must not show the last one
        host.send("screenshot", out=str(tmp), width=1920)
        full = cv2.imread(str(tmp))
        if full is None:
            return None, None, []
        return full, e.health(full, cal), healthbar.find(cv2.resize(full, (1280, 720)))

    def read(full, bar):
        c = lv.crop(full, bar)
        if c is None or c.size == 0:
            return None
        png = cv2.imencode(".png", c)[1].tobytes()
        try:
            r = subprocess.run([str(ocr.resolve()), "-c", READ], input=png, capture_output=True, timeout=30)  # fmt: skip
        except (OSError, subprocess.TimeoutExpired):
            return None
        return lv.parse(r.stdout.decode(errors="replace").strip())

    def keep(row):
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)

    h = Hunt(look, read, host.send, a.max_level, fighter=a.fighter, healer=a.healer)
    if h.health() is None:
        print(json.dumps({"stopped": "health unreadable: not the walking screen"}))
        return 1
    h.send("key", name=str(a.fighter), why="hunt: the fighter in front")
    time.sleep(1.3)
    print(json.dumps(h.run(a.minutes, keep)), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
