"""A pretend minimap world for the live explorer (development only, no game): land, roads, a lake, rocks nobody can see on the
minimap, a view cone and an arrow in the colours measured on the real one. It runs the real ``explore_live.explore`` with a fake
helper and a fake clock, so a change can be tested and measured in seconds.

    python devtools/outdoor_map/pretend.py [--worlds 1-8] [--steps 40]     # new squares per pretend minute, for each world

Not a Genshin result: it can show mistakes in the logic, never how well the explorer does in the game.
"""

from __future__ import annotations

import argparse
import inspect
import json
import math
import sys
import types
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "pc_control")]

SIZE, SPEED = (
    1400,
    2.0,
)  # map pixels; walking speed in minimap pixels a second (measured live 2026-12-27)
LONGEST_DRIVE = 1.5  # as in pc_control/host.py
ANSWER = 0.05  # the helper looks for a new step about this often
NAMES = {
    "w": 0,
    "w+d": 45,
    "d": 90,
    "s+d": 135,
    "s": 180,
    "s+a": 225,
    "a": 270,
    "w+a": 315,
}


class World:
    """One made-up area. ``pos`` is in map pixels; the explorer only ever sees minimap crops around it."""

    def __init__(self, seed: int, rocks: int = 60, start=None, lakes: int = 9):
        r = np.random.default_rng(seed)
        self.r, self.t = r, 0.0
        im = np.full((SIZE, SIZE, 3), (30, 112, 100), np.uint8)
        for _ in range(5000):  # ground marks: something to match
            x, y, k = *r.integers(0, SIZE, 2), int(r.integers(-22, 22))
            c = tuple(int(np.clip(v + k, 0, 255)) for v in (30, 112, 100))
            cv2.circle(im, (int(x), int(y)), int(r.integers(1, 5)), c, -1)
        self.water = np.zeros((SIZE, SIZE), np.uint8)
        for _ in range(lakes):
            c = r.integers(100, SIZE - 100, 2)
            if np.hypot(*(c - SIZE / 2)) > 190:
                cv2.ellipse(self.water, (int(c[0]), int(c[1])), (int(r.integers(40, 130)), int(r.integers(30, 90))), int(r.integers(0, 180)), 0, 360, 1, -1)  # fmt: skip
        im[self.water > 0] = (170, 120, 40)
        for _ in range(9):
            a, b = r.integers(0, SIZE, 2), r.integers(0, SIZE, 2)
            line = np.zeros((SIZE, SIZE), np.uint8)
            cv2.line(line, tuple(map(int, a)), tuple(map(int, b)), 1, 5)
            im[(line > 0) & (self.water == 0)] = (110, 160, 160)
        self.im = im
        self.pos = np.array(start if start is not None else (SIZE / 2, SIZE / 2), float)
        self.start, self.track = (
            self.pos.copy(),
            [],
        )  # the true place after every step (never shown to the explorer)
        self.rocks = [(p, float(s)) for p, s in zip(r.uniform(150, SIZE - 150, (rocks, 2)), r.uniform(4, 11, rocks)) if np.hypot(*(p - self.pos)) > s + 4]  # fmt: skip
        self.cam, self.swim, self.sent = 0.0, False, []
        self.swam, self.let_go = (
            0,
            [],
        )  # tenths of a second in water; (why the keys were let go, pixels to the water that way)
        self.guard = True
        self.seen = []  # (time, true place, true camera) of every picture

    # seconds walked by the angle between the way she walks and the way the camera looks; degrees turned by the mouse
    ahead_s, side_s, turned = 0.0, 0.0, 0.0

    # driven keys: what is down, when it runs out, whether another window came; seconds walked; how often nobody renewed
    _t, held, until, lost, driven, ran_out = 0.0, "", 0.0, False, 0.0, 0

    @property
    def t(self) -> float:
        return self._t

    @t.setter
    def t(self, now: float) -> None:
        """Time goes on: with driven keys down the character walks during every look, sleep and thought."""
        t, self._t = self._t, now
        while self.held and t < now - 1e-9:
            dt = min(0.1, now - t, max(self.until - t, 0.0))
            if dt <= 1e-9:  # the helper lets go by itself
                self.held, self.ran_out = "", self.ran_out + 1
                break
            self.walk(math.radians(NAMES[self.held] + self.cam), dt)
            # the camera turns by itself about as much as during a hold
            self.cam = (self.cam + self.r.normal(0, 4.0 * math.sqrt(dt))) % 360
            self.driven += dt
            t += dt

    def other_window(self) -> None:
        """Another window comes to the front: driven keys are let go, and the next ``drive`` is refused once."""
        self.lost, self.held = bool(self.held), ""

    def turn(self, dx: float) -> None:
        """The mouse turns the camera: about 13 counts a degree (measured in the game 2026-12-27), a tenth more or less."""
        d = float(np.clip(dx, -3000, 3000)) / 13 * (1 + self.r.normal(0, 0.05))
        self.cam, self.turned = (self.cam + d) % 360, self.turned + abs(d)

    def facing(self):
        """Share of the walking time in which the camera looked where she went (within 30 degrees)."""
        both = self.ahead_s + self.side_s
        return round(self.ahead_s / both, 3) if both else None

    def walk(self, way: float, dt: float) -> None:
        if abs((math.degrees(way) - self.cam + 180) % 360 - 180) <= 30:
            self.ahead_s += dt
        else:
            self.side_s += dt
        p = self.pos + np.array([math.sin(way), -math.cos(way)]) * SPEED * dt
        if self.free(p) and p.min() > 120 and p.max() < SIZE - 120:
            self.pos = p
        self.swim = self.wet(self.pos)
        self.swam += self.swim * dt * 10

    def drive(self, keys, seconds: float = 1.0) -> dict:
        """As host.py's: the keys stay down until renewed, changed or the time is up (1.5 s at most); no keys lets go."""
        keys = keys.split("+") if isinstance(keys, str) else list(keys or [])
        keys = [k.lower() for k in keys if k]
        if keys and self.lost:
            self.lost = False
            return {"ok": False, "error": "ControlError: another window came to the front; the keys were let go"}  # fmt: skip
        name = next((n for n in NAMES if set(n.split("+")) == set(keys)), "")
        if keys and not name:
            return {"ok": False, "error": f"not a way to walk: {keys}"}
        self.held = name
        self.until = self.t + max(0.0, min(LONGEST_DRIVE, float(seconds)))
        return {"ok": True, "held": keys}

    def crop(self, _full=None):
        x, y = np.round(self.pos).astype(int)
        c = self.im[y - 96 : y + 96, x - 96 : x + 96].copy()
        yy, xx = np.mgrid[-96:96, -96:96] + 0.5
        ang = (np.degrees(np.arctan2(xx, -yy)) - self.cam + 180) % 360 - 180
        cone = (np.abs(ang) < 45) & (np.hypot(xx, yy) < 80)
        c[cone] = np.clip(c[cone] * 1.25, 0, 255).astype(np.uint8)
        a = math.radians(self.cam)
        tip = [
            (96 + 10 * math.sin(a + d), 96 - 10 * math.cos(a + d))
            for d in (0, 2.4, -2.4)
        ]
        cv2.fillPoly(c, [np.array(tip, np.int32)], (230, 200, 40))
        return c

    def free(self, p) -> bool:
        return all(np.hypot(*(p - c)) > s for c, s in self.rocks)

    def send(self, what, watch=None, **k):
        """The helper: walks while the keys are held. ``watch`` is asked every 0.1 s; a reason lets go, and the answer says how long it really walked."""
        self.sent.append((what, k))
        if what == "drive":
            out = self.drive(k.get("keys"), k.get("seconds", 1.0))
            if out["ok"] and k.get(
                "turn"
            ):  # proposed 2026-12-27: turn while the keys stay down
                self.turn(k["turn"])
            self.t += ANSWER
            return out
        self.held = ""  # any other step first lets go of driven keys
        let_go, walked = "", 0.0
        if what == "mouse":
            self.turn(k.get("dx", 0))
            self.t += k.get("seconds", 0.3)
        if what == "hold":
            way = math.radians(NAMES[k["keys"]] + self.cam)
            for _ in range(int(k["seconds"] / 0.1)):
                self.walk(way, 0.1)
                walked += 0.1
                if watch is not None and self.guard:
                    t = self.t
                    let_go = watch() or ""
                    self.t = t  # it looks while walking: no extra time
                    if let_go:
                        self.let_go.append((let_go, self.water_ahead(way)))
                        break
            if "walk " in k.get("why", ""):
                self.track.append(self.pos.copy())
            self.t += walked
            self.cam = (
                self.cam + self.r.uniform(-12, 12)
            ) % 360  # the camera turns a little by itself
        return {"ok": True, "let_go": let_go, "seconds": round(walked, 1)}

    def water_ahead(self, way: float, far: int = 80):
        """Map pixels to the first water that way (radians), or None."""
        d = np.array([math.sin(way), -math.cos(way)])
        return next((k for k in range(far) if self.wet(self.pos + d * k)), None)

    def wet(self, p) -> bool:
        return bool(self.water[tuple(np.round(p).astype(int)[::-1])])


SKILL = np.random.default_rng(5).integers(0, 255, (140, 240, 3), np.uint8)


class Stream:
    """The game's pictures: ``look_s`` is what one costs. Every picture notes the true place it was taken at."""

    def __init__(self, world: World, look_s: float):
        self.world, self.look_s = world, look_s

    def latest(self, fresh=True, timeout=3.0):
        world = self.world
        world.t += self.look_s
        world.seen.append((world.t, world.pos.copy(), world.cam))
        full = np.zeros((1080, 1920, 3), np.uint8)
        full[930:1070, 1660:1900] = 0 if world.swim else SKILL
        x, y = np.round(world.pos).astype(int)
        v = cv2.resize(world.im[y - 20 : y + 20, x - 35 : x + 35], (1200, 600), interpolation=cv2.INTER_NEAREST)  # fmt: skip
        full[200:800, 300:1500] = v
        return full

    def close(self, *_a, **_k):
        pass


def _clock(world: World):
    return types.SimpleNamespace(perf_counter=lambda: world.t, sleep=lambda s: setattr(world, "t", world.t + s))  # fmt: skip


def _heading(real, wrong: float, offset: float):
    dice = np.random.default_rng(77)

    def heading(crop):
        off = offset
        if dice.random() < wrong:
            off += float(dice.uniform(20, 60)) * (1 if dice.random() < 0.5 else -1)
        return int(real(crop) + off) % 360

    return heading


def _cal(world: World):
    bar = np.full(
        (10, 200, 3), (60, 230, 150), np.uint8
    )  # full health, always: nothing hurts in this world
    return types.SimpleNamespace(crop=world.crop, boxes=lambda _f: {"health": bar}, layout=None)  # fmt: skip


def run(world: World, out: Path, steps: int = 40, memory=None, wrong: float = 0.0, offset: float = 0.0):  # fmt: skip
    """The real explorer in this world. Returns its summary; steps.jsonl and the memory files land where they always do.
    ``wrong``: this share of the camera readings is 20 to 60 degrees off, to either side. ``offset``: every reading is off by this."""
    import explore_live as e

    said: list = []
    host, rec = types.ModuleType("host"), types.ModuleType("live_record")
    host.send, rec.Stream = world.send, lambda *_: Stream(world, 0.4)
    out.mkdir(parents=True, exist_ok=True)
    args = types.SimpleNamespace(exe="pretend", memory=str(memory) if memory else None, steps=steps, hold=1.5, out=out)  # fmt: skip
    with mock.patch.dict(sys.modules, {"host": host, "live_record": rec}), mock.patch.object(e, "time", _clock(world)), mock.patch.object(e, "heading", _heading(e.heading, wrong, offset)), mock.patch("builtins.print", lambda *a, **_: said.append(a[0])):  # fmt: skip
        e.explore(args, _cal(world))
    s = json.loads(said[-1]) | {"seconds_in_water": round(world.swam / 10, 1), "let_go": len(world.let_go), "why": world.let_go}  # fmt: skip
    rows = [json.loads(x) for x in (out / "steps.jsonl").read_text().splitlines()]
    known = [r for r in rows if r["moved_px"] is not None]
    if memory is None and known:  # where it believed to be at its last sure step, against the true place  # fmt: skip
        s["place_error_px"] = round(float(np.hypot(*(np.array(known[-1]["at"]) - (world.track[rows.index(known[-1])] - world.start)))), 1)  # fmt: skip
    return s


def run_walking(world: World, out: Path, seconds: float = 180, memory=None, wrong: float = 0.0, offset: float = 0.0, look_s: float = 0.1, tries=None):  # fmt: skip
    """The same for drive_explore.py, which looks while it walks. Its own thinking costs no pretend time."""
    import drive_explore as d
    import explore_live as e

    out.mkdir(parents=True, exist_ok=True)
    args = types.SimpleNamespace(exe="pretend", memory=str(memory) if memory else None, seconds=seconds, out=out, tries=tries)  # fmt: skip
    clock, t0 = _clock(world), world.t
    own = {"clock": clock.perf_counter, "sleep": clock.sleep}
    own = {k: v for k, v in own.items() if k in inspect.signature(d.run).parameters}
    with mock.patch.object(d, "time", clock), mock.patch.object(e, "time", clock), mock.patch.object(e, "heading", _heading(e.heading, wrong, offset)):  # fmt: skip
        s = d.run(args, _cal(world), world.send, Stream(world, look_s), **own)
    s |= {"seconds_in_water": round(world.swam / 10, 1), "let_go": len(world.let_go), "why": world.let_go, "ran_out": world.ran_out, "seconds_driven": round(world.driven, 1), "facing": world.facing(), "turned": round(world.turned)}  # fmt: skip
    f = out / "steps.jsonl"
    rows = [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
    if memory is None and rows:  # against the true place on the picture of that row
        t = rows[-1]["t"] + t0
        true = min(world.seen, key=lambda v: abs(v[0] - t))[1]
        s["place_error_px"] = round(float(np.hypot(*(np.array(rows[-1]["at"]) - (true - world.start)))), 1)  # fmt: skip
    return s


def main() -> None:
    import tempfile

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--worlds", default="1-8")
    ap.add_argument("--steps", type=int, default=40)
    ap.add_argument(
        "--wrong",
        type=float,
        default=0.0,
        help="share of camera readings 20-60 degrees off",
    )
    ap.add_argument(
        "--offset", type=float, default=0.0, help="every camera reading is off by this"
    )
    ap.add_argument("--lakes", type=int, default=9)
    ap.add_argument(
        "--no-guard", action="store_true", help="never let go early, to compare"
    )
    ap.add_argument("--walking", type=float, metavar="SECONDS", help="drive_explore.py for so long, not steps with stops")  # fmt: skip
    a = ap.parse_args()
    lo, hi = (int(v) for v in a.worlds.split("-"))
    rows = []
    for w in range(lo, hi + 1):
        with tempfile.TemporaryDirectory() as d:
            world = World(w, lakes=a.lakes)
            world.guard = not a.no_guard
            if a.walking:
                s = run_walking(world, Path(d), a.walking, wrong=a.wrong, offset=a.offset)  # fmt: skip
            else:
                s = run(world, Path(d), a.steps, wrong=a.wrong, offset=a.offset)
        rows.append(s)
        print(json.dumps({"world": w, **{k: s[k] for k in ("stopped", "steps", "minutes", "walked_px", "farthest_px", "new_squares", "squares_per_minute", "repeat_share", "place_error_px", "seconds_in_water", "let_go", "why", "ran_out", "seconds_driven") if k in s}}), flush=True)  # fmt: skip
    lost = sum("lost" in r["stopped"] for r in rows)
    print(json.dumps({"worlds": len(rows), "ended_lost": lost, "largest_place_error_px": max(r.get("place_error_px", 0) for r in rows), **{k: round(float(np.mean([r[k] for r in rows if k in r] or [0])), 2) for k in ("farthest_px", "new_squares", "squares_per_minute", "repeat_share", "place_error_px", "seconds_in_water", "let_go")}}))  # fmt: skip


if __name__ == "__main__":
    main()
