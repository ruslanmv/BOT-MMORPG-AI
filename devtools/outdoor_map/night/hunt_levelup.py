"""Hunt small, low-level enemies on the owner's word (2026-12-28: "continue fighting with all mobs, small ones, start with low
level"). Not the explorer's automatic fighting, which stays behind its checks; this loop is watched from the PC session.

    python devtools/outdoor_map/night/hunt_levelup.py --minutes 10 --max-level 20 --out .dev-data/hunt

Each round: look around in 8 camera steps for red enemy bars; read the level over each bar (RapidOCR in .dev-data/venv-ocr,
absolute path); attack only a bar whose level was READ and is <= --max-level, and only when at most two bars are in sight.
Turn towards it, step closer, attack (clicks, skill E). Leave when health < 50 %, more than two bars, or 25 s without the bar
shrinking; then heal with the healer (slot 4) if her bar is there. Every fight is a line in fights.jsonl (level, health
before/after, seconds, won/left). Single player only.

Level-up additions (the owner, 2026-12-28): "when there is the red triangle follow the mobs", "don't forget the drop", "the chest is
always an important priority". So each look also checks, in this order: the chest marker (walk to it, open the chest with F), the red
mark of an enemy that noticed her but is out of sight (attack_warning/mobs.py: turn that way and walk), then bars as before. After a
won fight she walks to where the enemy was and presses F on the panels that may be pressed: only kinds whose check has passed
(prompts.py checked.json: items, chests); talking, cooking, statues and everything else are never pressed.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [
    str(ROOT / "devtools" / d)
    for d in ("outdoor_map", "enemy_eyes", "pc_control", "survival", "attack_warning")
]
import calibrate  # noqa: E402
import chest_marker as cm  # noqa: E402
import detect  # noqa: E402
from camera import COUNTS_PER_DEGREE, bearing, counts  # noqa: E402
import mobs  # noqa: E402
import prompts as pr  # noqa: E402
import explore_live as e  # noqa: E402
import healthbar  # noqa: E402
import host  # noqa: E402
import levels as lv  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import combos  # noqa: E402

OCR = ROOT / ".dev-data" / "venv-ocr" / "Scripts" / "python.exe"
READ = "import sys,cv2,numpy as np;from rapidocr_onnxruntime import RapidOCR;im=cv2.imdecode(np.frombuffer(sys.stdin.buffer.read(),np.uint8),1);r,_=RapidOCR(intra_op_num_threads=1)(cv2.resize(im,None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC));print(' '.join(t for _,t,s in (r or []) if float(s)>0.5))"  # fmt: skip


CAL = None  # set by main(): then nothing is pressed without a readable health bar
TMP, MOST_OLD_S = None, 1.0
_bar = {"at": -1e9, "health": None}


def shot(tmp: Path):
    Path(tmp).unlink(missing_ok=True)  # a failed picture must not show the last one
    host.send("screenshot", out=str(tmp), width=1920)
    full = cv2.imread(str(tmp))
    _bar.update(at=time.time(), health=None if full is None or CAL is None else e.health(full, CAL))  # fmt: skip
    return np.zeros((720, 1280, 3), np.uint8) if full is None else full


def act(action: str, **args) -> dict | None:
    """The only way to the keyboard and the mouse here. A click or a key needs her health bar in a picture at most a second old:
    menus, shops, dialogs and the revival window hide it, so nothing is pressed there. Letting go of a wall (X) and jumping
    (Space) are always allowed. A refusal of the helper ends the hunt."""
    if CAL is not None and (
        action == "click" or action == "key" and args.get("name") not in ("x", "space")
    ):
        if time.time() - _bar["at"] > MOST_OLD_S:
            shot(TMP)
        if _bar["health"] is None:
            return None
    r = host.send(action, **args)
    if isinstance(r, dict) and r.get("ok") is False:
        raise RuntimeError(f"the helper refused: {r.get('error')}")
    return r


# One reader that stays running: starting RapidOCR anew for each bar took seconds and she stood still meanwhile (the owner saw it).
SERVE = "import sys,struct,cv2,numpy as np;from rapidocr_onnxruntime import RapidOCR;o=RapidOCR(intra_op_num_threads=1);i,w=sys.stdin.buffer,sys.stdout\nwhile True:\n h=i.read(4)\n if len(h)<4: break\n im=cv2.imdecode(np.frombuffer(i.read(struct.unpack('<I',h)[0]),np.uint8),1);r,_=o(cv2.resize(im,None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC));w.write(' '.join(t for _,t,s in (r or []) if float(s)>0.5).replace(chr(10),' ')+chr(10));w.flush()"  # fmt: skip
_reader = None


def _read_text(png: bytes) -> str:
    global _reader
    if _reader is None or _reader.poll() is not None:
        _reader = subprocess.Popen([str(OCR.resolve()), "-c", SERVE], stdin=subprocess.PIPE, stdout=subprocess.PIPE)  # fmt: skip
    _reader.stdin.write(len(png).to_bytes(4, "little") + png)
    _reader.stdin.flush()
    return _reader.stdout.readline().decode(errors="replace").strip()


def level(full, bar):
    c = lv.crop(full, bar)
    if c is None or c.size == 0 or not OCR.exists():
        return None
    ok, png = cv2.imencode(".png", c)
    try:
        return lv.parse(_read_text(png.tobytes()))
    except Exception:
        return None


KINDS_DIR = ROOT / ".dev-data" / "game_sessions" / "prompt_kinds"
CHEST_SURE = 0.8  # live it scores 0.81-0.94 (the explorer asks 0.9 and loses it every other look); the party list is masked


def turn(degrees: float, why: str) -> None:
    act(
        "mouse",
        dx=int(max(-1800, min(1800, degrees * COUNTS_PER_DEGREE))),
        dy=0,
        why=why,
    )


def first_mark(marks):
    """Of several red marks the one closest to straight ahead: that enemy first, the next one after it (the owner: one by one)."""
    return min(marks, key=lambda m: abs(m[0])) if marks else None


class Walls:
    """Three times off a wall within a minute: this is no place to hunt. 2026-12-28, 17:14: 21 times in one hunt of 4 minutes, two
    looks for enemies. The scores say whether it was a wall at all (climbing 0.48; something else would read differently)."""

    MOST, WITHIN_S = 3, 60.0

    def __init__(self):
        self.times, self.scores = [], []

    def off(self, now: float, score: float) -> bool:
        self.times = [t for t in self.times if now - t <= self.WITHIN_S] + [now]
        self.scores.append(round(float(score), 2))
        return len(self.times) >= self.MOST


def choose(read, max_level):
    """(target, go nearer to this one) for the bars and their levels in sight. One enemy that is too strong forbids the fight with
    its weak friend, because both would join in. The nearest one (widest bar) counts: unread, she goes nearer to read it first."""
    if any(v is not None and v > max_level for _, v in read):
        return None, None
    wide = sorted(read, key=lambda r: r[0][0] - r[0][2])
    if not wide:
        return None, None
    bar, lvl = wide[0]
    return ((bar, lvl), None) if lvl is not None else (None, bar)


def same_again(first, second) -> bool:
    """A level counts only when two pictures say the same (a lost digit makes 82 an 8)."""
    known = [[v for _, v in sorted(r)] for r in (first, second)]
    return len(known[0]) == len(known[1]) and known[0] == known[1]


def press_panels(tmp, kinds, press, seen, tries: int = 6) -> int:
    """F on each panel in front whose kind may be pressed (its check passed); stops at the first other panel."""
    n = 0
    for _ in range(tries):
        full = shot(tmp)
        prompt = detect.f_prompt(full)
        if prompt is None:
            break
        kind = pr.take(detect.prompt_kind(detect.prompt_crop(full, prompt), kinds))
        if kind not in press:
            seen["not_pressed"] += 1
            break
        act("key", name="f", why=f"levelup: pick up ({kind})")
        seen["picked_" + kind] = seen.get("picked_" + kind, 0) + 1
        n += 1
        time.sleep(0.7)
    return n


def loot(tmp, kinds, press, seen) -> None:
    """After a won fight: to where the enemy was, then the drops (two short looks around)."""
    act("hold", keys=["w"], seconds=1.0, why="levelup: to the drops")
    for _ in range(3):
        if not press_panels(tmp, kinds, press, seen):
            act("hold", keys=["w"], seconds=0.5, why="levelup: look for more drops")
            turn(45, "levelup: look for drops")


def chest_arrow(full, at):
    """Degrees of the small white arrow beside the chest marker (0 = up/ahead, 90 = right, 180 = behind), or None when there is
    none. The game shows that arrow when the chest is out of sight; the marker's own place then says little."""
    g = cv2.cvtColor(cv2.resize(full, (1280, 720)), cv2.COLOR_BGR2HSV)
    x, y = int(at[0]), int(at[1])
    box = g[max(0, y - 40) : y + 40, max(0, x - 40) : x + 40]
    white = (box[..., 2] > 200) & (box[..., 1] < 60)
    yy, xx = np.nonzero(white)
    cx, cy = x - max(0, x - 40), y - max(0, y - 40)
    keep = (np.abs(xx - cx) > 17) | (
        np.abs(yy - cy) > 17
    )  # the marker itself is about 28 x 26
    if keep.sum() < 8:
        return None
    dx, dy = xx[keep].mean() - cx, yy[keep].mean() - cy
    return float(math.degrees(math.atan2(dx, -dy)))


def chest_metres(full, at):
    """The distance the game writes under the chest marker ("52m"), read with the running reader; None when unreadable."""
    k = full.shape[1] / 1280
    x, y = at[0], at[1]
    crop = full[
        int((y + 10) * k) : int((y + 34) * k), int((x - 40) * k) : int((x + 40) * k)
    ]
    if crop.size == 0 or not OCR.exists():
        return None
    ok, png = cv2.imencode(".png", crop)
    try:
        m = re.search(r"(\d+)\s*m", _read_text(png.tobytes()))
        return int(m.group(1)) if m else None
    except Exception:
        return None


CHEST_WALLS = 2  # 2026-12-28, 20:05: 21 times off the same wall in one hunt, because the marker was still there after each
# one. After the second wall the chest rests until the next hunt, which begins where the explorer has taken her


def to_chest(tmp, cal, icon, kinds, press, seen, seconds: float = 90, hud=None) -> bool:
    """Run to the chest marker (it may be missed for up to 3 looks), then open the chest. The distance under the marker tells
    whether she gets nearer; if not, she is stuck: a jump, then a step round to the side. True when something was pressed."""
    end, missed, best, still, side = time.time() + seconds, 0, None, 0, 1
    while time.time() < end:
        full = shot(tmp)
        if (e.health(full, cal) or 0) < 0.6:
            return False  # low health first
        if (
            hud is not None and hud.score(full) < 0.55
        ):  # climbing on the way: let go
            act("drive", keys=[], seconds=0.1)
            act(
                "key",
                name="x",
                why="levelup: let go of the wall (on the way to a chest)",
            )
            seen["climbs_left"] = seen.get("climbs_left", 0) + 1
            n = seen["chest_walls"] = seen.get("chest_walls", 0) + 1
            if n < CHEST_WALLS:  # once round the wall; the second time the chest is left (main)
                time.sleep(0.8)
                turn(120, "levelup: away from the wall in front of the chest")
                act("hold", keys=["w", "shift"], seconds=2.0, why="levelup: round the wall to the chest")  # fmt: skip
            return False
        had = seen.get("picked_chest", 0)
        if press_panels(tmp, kinds, press, seen) and seen.get("picked_chest", 0) > had:
            seen["chests"] += (
                1  # a flower picked up on the way is no chest: she goes on (2026-12-28: it was counted as one)
            )
            return True
        m = cm.find(full, icon, sure=CHEST_SURE)
        if m is None:
            missed += 1
            if missed > 3:
                return False
            act("hold", keys=["w"], seconds=0.6, why="levelup: on towards the chest")
            continue
        missed = 0
        d = chest_metres(full, m)
        if d is not None and (best is None or d < best - 1):
            best, still = d, 0
        elif (
            d is not None
        ):  # only a distance that did not shrink says stuck; the game often shows none (marker with an arrow)
            still += 1
        arrow = chest_arrow(full, m)
        turn(
            arrow if arrow is not None else cm.bearing(m[0], m[1]),
            "levelup: turn to the chest marker",
        )
        if still >= 2:  # not nearer: stuck on a rock or a bush
            act(
                "hold",
                keys=["w", "space"],
                seconds=0.8,
                why="levelup: jump towards the chest (stuck)",
            )
            if still >= 3:
                act(
                    "hold",
                    keys=["a" if side > 0 else "d", "w"],
                    seconds=1.2,
                    why="levelup: round the obstacle to the chest",
                )
                side, still = -side, 1
            continue
        near = d is not None and d <= 6
        act(
            "hold",
            keys=["w"] if near else ["w", "shift"],
            seconds=0.6 if near else 1.6,
            why=f"levelup: run to the chest ({d} m)",
        )
    return False


def heal(slot: int, back: int) -> None:
    for k, w in ((str(slot), 1.3), ("e", 1.3), ("q", 1.3), (str(back), 14)):
        act("key", name=k, why="hunt: heal with the healer")
        time.sleep(w)


HIGH = 0.33  # an enemy whose bar is this high on the screen stands above her (a watchtower, a rock): out of a sword's reach


GROUP_BELOW = 15  # a group of up to GROUP_MAX enemies is fought when every read level is at least this far below the fighter
GROUP_MAX = 4
SHIELD = 3  # Noelle's skill (a shield that stays with the team) before a group


def frozen(full) -> bool:
    """The game's own "Space" button with a red broken chain, right of her, while she is frozen (the owner's photo,
    2026-12-28: about 0.70-0.88 across, 0.35-0.60 down). Bright red next to white in that box."""
    g = cv2.cvtColor(cv2.resize(full, (1280, 720)), cv2.COLOR_BGR2HSV)[
        250:430, 890:1130
    ]
    h, s, v = (g[..., i].astype(int) for i in range(3))
    red = ((h <= 8) | (h >= 176)) & (s >= 170) & (v >= 190)
    white = (s <= 40) & (v >= 235)
    return int(red.sum()) > 250 and int(white.sum()) > 400


def unfreeze(tmp, seen) -> bool:
    """Space quickly while the chain button is there (at most about 4 s). True when she was frozen."""
    if not frozen(shot(tmp)):
        return False
    seen["frozen"] = seen.get("frozen", 0) + 1
    for _ in range(4):
        for _ in range(8):
            act(
                "key",
                name="space",
                why="hunt: frozen, Space to break the ice (the game's own button)",
            )
            time.sleep(0.08)
        if not frozen(shot(tmp)):
            break
    return True


def break_free(why: str) -> None:
    """Frozen, knocked down or hit hard: press jump quickly (breaks ice faster, harmless otherwise), then dash aside
    (the owner: don't stay frozen doing nothing)."""
    for _ in range(6):
        act("key", name="space", why=f"hunt: break free ({why})")
        time.sleep(0.12)
    act("hold", keys=["a", "shift"], seconds=0.35, why="hunt: dodge aside")


def fight(tmp, cal, bar, lvl, back, log, combo=None, ranged=0, many=1, limit=2) -> dict:
    t0, full = time.time(), shot(tmp)
    hp0 = e.health(full, cal)
    best, last_drop, why = bar[2] - bar[0], time.time(), "won"
    high = bool(ranged) and (bar[1] + bar[3]) / 2 < HIGH
    if high:  # the owner: up there, the character with the long-range attack (Barbara's water bullets aim by themselves)
        act(
            "key",
            name=str(ranged),
            why=f"hunt: a level {lvl} enemy up high: the ranged character",
        )
        time.sleep(1.0)
    if (
        many >= 3 and not high and SHIELD
    ):  # a group: Noelle's shield first, then the fighter again
        for k, w in ((str(SHIELD), 1.0), ("e", 0.8), (str(back), 0.8)):
            act("key", name=k, why="hunt: Noelle's shield before a group")
            time.sleep(w)
    if combo is None:
        act("key", name="e", why=f"hunt: skill on a level {lvl} enemy")
    hp_last, blind, away, widest, hit = hp0, 0, 0, bar[2] - bar[0], False
    while True:
        bx = (bar[0] + bar[2]) / 2 * 1280
        act("mouse", dx=counts(bearing(bx / 1280)), dy=0, why="hunt: turn to the enemy")
        # go to the enemy, don't wait for it (the owner): long steps while no hit lands, short ones once it does
        far = (
            time.time() - last_drop > 2.5 and not high
        )  # up high: stay and shoot, climbing a tower helps nothing
        if not high:  # up high: no steps, shoot from here
            act(
                "hold",
                keys=["w", "shift"] if far else ["w"],
                seconds=1.0 if far else 0.35,
                why="hunt: run to the enemy" if far else "hunt: step closer",
            )
        for k in (
            ["click"] * 5
            if high
            else combo.next_keys(time.time())
            if combo
            else ["click"] * 4
        ):
            if k == "click":
                act(
                    "click",
                    x=640,
                    y=400,
                    image_width=1280,
                    why="hunt: ranged attack up high" if high else "hunt: attack",
                )
            else:
                act("key", name=k, why=f"hunt: combo key {k} on a level {lvl} enemy")
            time.sleep(0.35)
        full = shot(tmp)
        if frozen(full):
            unfreeze(tmp, {})
            full = shot(tmp)
        hp = e.health(full, cal)
        bars = healthbar.find(cv2.resize(full, (1280, 720)))
        if hp is not None and hp_last is not None and hp < hp_last - 0.04:
            # keep the picture (private, on the PC): the first real frozen moments tune frozen() on game pixels
            keep = ROOT / ".dev-data" / "hunt" / "hit"
            keep.mkdir(parents=True, exist_ok=True)
            if len(list(keep.glob("*.png"))) < 40:
                cv2.imwrite(str(keep / f"{int(time.time() * 10)}.png"), full)
            break_free("health went down")  # frozen or hit: never stand still
        hp_last = hp if hp is not None else hp_last
        blind = blind + 1 if hp is None else 0
        widest = max([widest] + [b[2] - b[0] for b in bars])
        hit = hit or (len(bars) == 1 and bars[0][2] - bars[0][0] < 0.8 * widest)
        if hp is not None and hp < 0.5:
            why = "left: health below half"
        elif blind >= 2:
            why = "left: health cannot be read"
        elif time.time() - t0 > 60:
            why = "left: 60 s are over"
        elif hp is None:
            time.sleep(0.4)
            continue
        elif len(bars) > limit:
            why = f"left: more than {limit} enemies"
        elif not bars:
            away += 1
            if (
                away < 3
            ):  # hidden for a moment (its bar flickers, she turned): look again before it is called won
                time.sleep(0.2)
                continue
            why = "won"
        elif time.time() - last_drop > 25:
            why = "left: 25 s without progress"
        else:
            near = min(
                bars, key=lambda b: abs((b[0] + b[2]) / 2 - (bar[0] + bar[2]) / 2)
            )
            if near[2] - near[0] < best - 0.002:
                best, last_drop = near[2] - near[0], time.time()
            bar, away = near, 0
            continue
        break
    if why.startswith("left") and not high:
        act("hold", keys=["s", "shift"], seconds=3, why="hunt: get away")
    if high:
        why += " (ranged, up high)"
        act("key", name=str(back), why="hunt: the fighter in front again")
    row = {"at": time.time(), "level": lvl, "health_before": hp0, "health_after": e.health(shot(tmp), cal), "seconds": round(time.time() - t0, 1), "end": why, "hit_seen": hit}  # fmt: skip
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
    ap.add_argument(
        "--ranged",
        type=int,
        default=4,
        help="slot of a ranged character for enemies up high (Barbara); 0 = skip them",
    )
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
    global CAL, TMP
    CAL, TMP = cal, a.out / "now.png"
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
    seen = {"looks": 0, "bars": 0, "too_high": 0, "unread": 0, "fights": 0, "marks_followed": 0, "chest_markers": 0, "chests": 0, "not_pressed": 0}  # fmt: skip
    kinds = detect.load_kinds(KINDS_DIR)
    press = pr.checked(
        KINDS_DIR, kinds
    )  # what may be pressed: kinds whose check has passed
    icon = cm.load(ROOT / ".dev-data" / "game_sessions" / "map_icons")
    act("key", name=str(a.fighter), why="hunt: the fighter in front")
    empty = 0
    marks_rest, mark_row = 0.0, 0
    # the walking screen's skill corner (explore_live.Hud): not like it twice in a row = climbing or swimming (the owner:
    # "avoid climbing walls without sense, you will kill the character"); measured live: walking 1.0, climbing 0.48
    first = shot(tmp)
    hud = e.Hud(e.Hud.corner(first)) if e.Hud.corner(first).std() >= 5 else None
    not_walking = 0
    walls = Walls()
    while time.time() < end:
        hp = e.health(shot(tmp), cal)
        if hp is None or hp < 0.6:
            heal(a.healer, a.fighter)
            if (e.health(shot(tmp), cal) or 0) < 0.5:
                print("health stays low: stop", flush=True)
                break
        if unfreeze(tmp, seen):
            continue
        if hud is not None:
            look_now = shot(tmp)
            score = hud.score(look_now)
            if score < 0.55:
                not_walking += 1
                if (
                    not_walking >= 2
                ):  # climbing (or swimming): let go at once, turn round and go elsewhere
                    act("drive", keys=[], seconds=0.1)
                    for _ in range(3):
                        act(
                            "key",
                            name="x",
                            why="levelup: let go of the wall (climbing)",
                        )
                        time.sleep(0.8)
                    time.sleep(1.5)
                    turn(160, "levelup: away from the wall")
                    act(
                        "hold",
                        keys=["w", "shift"],
                        seconds=2.0,
                        why="levelup: run away from the wall",
                    )
                    seen["climbs_left"] = seen.get("climbs_left", 0) + 1
                    not_walking = 0
                    leave_it = walls.off(time.time(), score)
                    seen["wall_scores"] = walls.scores
                    if leave_it:
                        seen["ended"] = "three times off a wall: the explorer walks by the map"  # fmt: skip
                        break
                    if mark_row:  # a red mark led into a wall: the enemy is behind or above it (the owner); leave the marks
                        marks_rest, mark_row = (
                            time.time() + 20,
                            0,
                        )  # for 20 s, the explorer finds the way round by the map
                        empty = 3  # one more empty look ends the hunt and hands over to the explorer
                    continue
                act("drive", keys=[], seconds=0.1)  # stand still for one more look
                time.sleep(0.4)
                continue
            not_walking = 0
            hud.learn(look_now)
        if press and press_panels(
            tmp, kinds, press, seen
        ):  # auto-loot on every look (the owner: always, in every mode)
            continue
        target, closer = None, None
        full = shot(tmp)
        seen["looks"] += 1
        bars = healthbar.find(cv2.resize(full, (1280, 720)))
        seen["bars"] += len(bars)
        many, limit = len(bars), 2
        if 0 < len(bars) <= GROUP_MAX:
            read = [(b, level(full, b)) for b in bars]
            lvls = [x for _, x in read if x is not None]
            # a group of weak enemies is fought too (the owner: improve fighting); every level must be read and low
            if len(bars) > 2 and not (
                len(lvls) == len(bars) and max(lvls) <= a.max_level + 5 - GROUP_BELOW
            ):
                read = []
            else:
                limit = GROUP_MAX if len(bars) > 2 else 2
            seen["unread"] += sum(v is None for _, v in read)
            seen["too_high"] += sum(v is not None and v > a.max_level for _, v in read)
            target, closer = choose(read, a.max_level)
            if target:
                full = shot(tmp)
                again = [(b, level(full, b)) for b in healthbar.find(cv2.resize(full, (1280, 720)))]  # fmt: skip
                if not same_again(read, again):
                    seen["read_differently"] = seen.get("read_differently", 0) + 1
                    target = None
                    continue
        if (
            not target
            and icon is not None
            and "chest" in press
            and seen.get("chest_walls", 0) < CHEST_WALLS
            and cm.find(full, icon, sure=CHEST_SURE)
        ):
            seen["chest_markers"] += 1  # the chest first (the owner)
            to_chest(tmp, cal, icon, kinds, press, seen, hud=hud)
            continue
        if not target and not bars and time.time() >= marks_rest:
            marks = mobs.find(full)
            if marks:
                # an enemy noticed her and is close. Its bar may be below half, which the bar finder does not see, so attack
                # first: normal attacks aim at the nearest enemy by themselves. Then turn half way to the mark and run a little.
                seen["marks_followed"] += 1
                mark_row += 1
                for k in combo.next_keys(time.time()) if combo else ["click"] * 4:
                    if k == "click":
                        act(
                            "click",
                            x=640,
                            y=400,
                            image_width=1280,
                            why="levelup: attack the enemy near (auto-aim)",
                        )
                    else:
                        act(
                            "key",
                            name=k,
                            why=f"levelup: combo key {k} on the enemy near",
                        )
                    time.sleep(0.3)
                if (
                    mark_row >= 4
                ):  # four marks without a fight: they lead nowhere now; 15 s of running on instead
                    marks_rest, mark_row = time.time() + 15, 0
                    seen["marks_rested"] = seen.get("marks_rested", 0) + 1
                    continue
                # 2026-12-28 trace: 12 mark episodes, half turns and 0.6 s runs, at most 1.8 s in all, 3 fights: she lost them.
                # Now the whole turn (half only for a mark behind her, so the picture is not lost) and a real run.
                ang = first_mark(marks)[0]
                turn(
                    ang if abs(ang) <= 120 else ang / 2, "levelup: turn to the red mark"
                )
                act(
                    "hold",
                    keys=["w", "shift"],
                    seconds=1.5,
                    why="levelup: run to the enemy",
                )
                continue
        if not target and closer is not None:
            turn(
                bearing((closer[0] + closer[2]) / 2),
                "levelup: turn to an enemy too far to read",
            )
            act(
                "hold",
                keys=["w", "shift"],
                seconds=1.0,
                why="levelup: run nearer to read its level",
            )
            continue
        if not target and bars:  # too strong or too many: the other way
            turn(150, "levelup: away from enemies too strong or too many")
            act(
                "hold",
                keys=["w", "shift"],
                seconds=2.0,
                why="levelup: run away from them",
            )
            continue
        if not target:
            # nothing here: no blind running into walls (the owner). After a few empty looks the hunt ends and the explorer,
            # which walks by the map (roads, water, remembered walls), takes her somewhere new.
            empty += 1
            if empty >= 4:
                seen["ended"] = "nothing near: back to the explorer"
                break
            act(
                "hold",
                keys=["w"],
                seconds=0.6,
                why="levelup: a short step, looking for enemies",
            )
            continue
        empty = 0
        if target:
            seen["fights"] += 1
            mark_row = 0
            row = fight(
                tmp,
                cal,
                target[0],
                target[1],
                a.fighter,
                log,
                combo,
                a.ranged,
                many,
                limit,
            )
            if row["end"] == "won" and press:
                loot(tmp, kinds, press, seen)
    print(json.dumps(seen), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
