"""Made-up fights for the whole engine: real supervisor, real hands, a mock helper that takes the keys. No game, no pictures.

    python devtools/survival/practice.py scenes [PART OF]       # every situation of the owner's list, one line each
    python devtools/survival/practice.py groups 1 31            # won and fallen for five groups, today's hard world

The enemies are those of combat/ring.py. The numbers of the world (damage, healing) are made up: they compare rules, they do not say how often
somebody really falls."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "combat")]
import engine as en  # noqa: E402
import team as tm  # noqa: E402
from ring import GROUPS, Ring, turn  # noqa: E402
from supervisor import EXPLORE, Obs, Supervisor  # noqa: E402

HEALS = {(4, "e"): 0.25, (4, "q"): 0.4, (2, "q"): 0.4, (3, "q"): 0.0}
COOL = {(1, "e"): 7.5, (1, "q"): 12, (2, "e"): 6, (2, "q"): 20, (3, "e"): 24, (3, "q"): 15, (4, "e"): 32, (4, "q"): 20}  # fmt: skip


class World(Ring):
    def __init__(self, seed=1, group="1 small", harsh=True, health=1.0, gain=11.2, **flaw):
        """``flaw``: what goes wrong. deaf={slot}: a switch key does nothing; down={slot}: fallen; cool={(slot, key): seconds};
        freeze=(from, to), blind=(from, to), dark=(from, to): no bars; shut=[compass ways] within ``shut_near`` metres of the start; tough: hits
        from the front take nothing; vanish: the enemies are gone after so many seconds; no_escape: a run does not get away;
        stuck_camera=n: the first n turns do nothing; menu=(from, to); front=seconds: another window comes to the front."""
        super().__init__(seed, group, harsh)
        self.everyone = {1: health, 2: 1.0, 3: 1.0, 4: 1.0}
        for s in flaw.get("down", ()):
            self.everyone[s] = 0.0
        self.out, self.health, self.gain, self.flaw = 1, health, gain, flaw
        self.cool = {k: 0.0 for k in COOL} | dict(flaw.get("cool", {}))
        self.charge = {s: 0.4 for s in self.everyone} | flaw.get("charge", {})
        self.fell, self.keys, self.log, self.shield = [], [], [], 0.0
        self.held, self.held_until, self.changed = None, 0.0, -9.0
        self.moves = 0.0  # when she last did something
        self.idle = self.turns = self.hidden = 0
        self.dead_foes = 0

    # --- the world goes on ---
    def pass_time(self, seconds):
        n = max(1, round(seconds / 0.05))
        for _ in range(n):
            before = self.health
            way, speed = None, 5.0
            if self.held is not None and self.t < self.held_until:
                way, speed = self.held
                a = (self.face + way) % 360
                near = math.hypot(*self.pos) < self.flaw.get("shut_near", 8)
                if near and any(abs(turn(a - s)) < 30 for s in self.flaw.get("shut", ())):  # fmt: skip
                    way = None
            super().run(0.05, way, speed)
            if self.health < before and self.t < self.shield:
                self.health = before
            if self.flaw.get("no_escape"):
                for f in self.foes:  # as fast as she is
                    d = self.pos - f["pos"]
                    far = float(np.hypot(*d))
                    if far > 1.6:
                        f["pos"] = f["pos"] + d / far * 4.0 * 0.05
            if self.flaw.get("vanish") and self.t > self.flaw["vanish"]:
                self.foes = []
            if self.health <= 0:
                self.fell.append((round(self.t, 1), self.out))
                self.everyone[self.out] = 0.0
                up = [s for s, h in self.everyone.items() if h > 0]
                self.health = self.everyone[up[0]] if up else 0.0
                self.out = up[0] if up else self.out

    def on(self, what):
        a = self.flaw.get(what)
        return bool(a) and a[0] <= self.t < a[1]

    # --- the helper ---
    def send(self, what, **k):
        if self.flaw.get("front") and self.t > self.flaw["front"]:
            return {"ok": False, "error": "another window came to the front; the keys were let go"}  # fmt: skip
        self.keys.append((round(self.t, 2), what, k.get("keys", k.get("name", k.get("dx")))))  # fmt: skip
        self.moves = self.t if what != "drive" or k.get("keys") else self.moves
        if what == "drive":
            names = k["keys"].split("+") if isinstance(k["keys"], str) else k["keys"]
            if not names:
                self.held = None
                return {"ok": True}
            x = ("d" in names) - ("a" in names)
            y = ("w" in names) - ("s" in names)
            fast = "shift" in names
            if fast and k["seconds"] < 0.8 and self.t > self.safe:
                self.safe = self.t + self.dash
            self.held = (math.degrees(math.atan2(x, y)), 8.0 if fast else 5.0)
            self.held_until = self.t + k["seconds"]
            out = {"ok": True}
            if k.get("turn"):
                self._turn(k["turn"])
                out["turned"] = k["turn"]
            return out
        self.held = None
        if what == "mouse":
            self._turn(k["dx"])
        elif what == "click":
            self._hit(0.45 * (1.4 if self.out == 3 else 1.0))
        elif what == "key":
            self._key(k["name"])
        return {"ok": True}

    def _turn(self, dx):
        self.turns += 1
        if self.turns > self.flaw.get("stuck_camera", 0):
            self.face = turn(self.face + dx / self.gain)

    def hit(self, *a, **k):
        n = len(self.foes)
        super().hit(*a, **k)
        self.dead_foes += n - len(self.foes)

    def _hit(self, power, wide=60, reach=2.6, everyone=False):
        if self.flaw.get("tough") and self.out != 3 and power < 1:
            for f in self.foes:  # open only from behind: more than 60 degrees round from where she first stood
                f.setdefault("shield", math.degrees(math.atan2(*(self.pos - f["pos"])[::-1])))  # fmt: skip
                a = math.degrees(math.atan2(*(self.pos - f["pos"])[::-1]))
                if abs(turn(a - f["shield"])) < 60:
                    return
        self.hit(power, wide, reach, everyone)

    def _key(self, name):
        if name in "1234":
            s = int(name)
            if s != self.out and self.everyone[s] > 0 and s not in self.flaw.get("deaf", ()) and self.t - self.changed > 1.0:  # fmt: skip
                self.everyone[self.out] = self.health
                self.out, self.changed, self.health = s, self.t, self.everyone[s]
            return
        if name not in "eq" or self.t < self.cool[self.out, name] or (name == "q" and self.charge[self.out] < 1):  # fmt: skip
            return
        self.cool[self.out, name] = self.t + COOL[self.out, name]
        if name == "q":
            self.charge[self.out] = 0.0
        else:
            self.charge = {s: min(1.0, c + 0.25) for s, c in self.charge.items()}
        heal = HEALS.get((self.out, name), 0.0)
        if heal:
            self.everyone = {s: min(1.0, h + heal) if h > 0 else 0.0 for s, h in self.everyone.items()}  # fmt: skip
            self.health = min(1.0, self.health + heal)
        elif self.out == 3:
            self.shield = self.t + 8.0
            self.hit(1.0, 180, 3.0, True)
        else:
            self._hit(1.8 if name == "e" else 3.0, 180, 4.0, True)

    # --- what is seen ---
    def look(self, now, refused="", full=None, busy=False):
        near = any(np.hypot(*(f["pos"] - self.pos)) < 6 for f in self.foes)  # standing still far from everybody is resting
        self.idle = max(self.idle, self.t - self.moves if near and not self.on("freeze") else 0)  # fmt: skip
        if self.on("freeze") and self.t > self.flaw["freeze"][0] + en.FROZEN_S:
            return Obs(now, fresh=False, refused=refused)
        if self.on("menu") or not any(self.everyone.values()):
            return Obs(now, on_foot=False, refused=refused)
        s = tm.Screen(self.out, can_switch=True)
        for k, h in self.everyone.items():
            s.members[k] = tm.Member() if k == self.out else tm.Member(round(h, 2) if h > 0 else None, h > 0, self.charge[k] >= 1 and self.t >= self.cool[k, "q"])  # fmt: skip
        s.skill = self.t >= self.cool[self.out, "e"]
        s.burst = self.t >= self.cool[self.out, "q"] and self.charge[self.out] >= 1
        dark = self.on("dark")
        boxes = [] if dark else self.boxes()
        out = [f for f in self.foes if abs(self.bearing(f["pos"])) > 38 or dark]
        arrows = [self.bearing(f["pos"]) + self.r.normal(0, 4) for f in out if self.r.random() < 0.85]  # fmt: skip
        shut = self.flaw.get("shut", ())
        ways = [w for w in range(-135, 181, 45)]
        if self.flaw.get("seen_shut", True) and math.hypot(*self.pos) < self.flaw.get("shut_near", 8):  # fmt: skip
            ways = [w for w in ways if all(abs(turn(self.face + w - s)) >= 30 for s in shut)]  # fmt: skip
        hp = None if self.on("blind") else round(min(1.0, self.health + self.r.normal(0, 0.004)), 2)  # fmt: skip
        return Obs(now, True, True, hp, s, boxes, self.boxes(0.006) if not boxes and not dark else [], arrows,
                   (self.face + self.r.normal(0, 4)) % 360, None, tuple(self.pos), ways, self.flaw.get("map", False), refused)  # fmt: skip


def draw(w: World):
    """The game's screen as the readers know it, drawn: team list, skills, enemy bars, red arrows. To test eyes and mind together."""
    import cv2

    r = w.r
    im = np.full((1080, 1920, 3), (70, 110, 80), np.uint8)
    im[::7, ::5] = r.integers(40, 120, 3)  # a game picture is never quite the same twice
    o = w.look(w.t, busy=True)
    if not o.fresh or not o.on_foot:
        return None if not o.fresh else np.full((1080, 1920, 3), int(r.integers(5, 30)), np.uint8)
    for s, y in enumerate(tm.ROWS, 1):
        m, front, el = o.screen.members[s], s == o.screen.active, tm.TEAM[s].element
        col = tuple(int(v) for v in cv2.cvtColor(np.uint8([[[sum(tm.HUES[el]) // 2, 190, 230]]]), cv2.COLOR_HSV2BGR)[0, 0])  # fmt: skip
        cv2.rectangle(im, (1857, y - 27), (1887, y - 2), (170,) * 3 if front else (255,) * 3, -1)  # fmt: skip
        cv2.putText(im, str(s), (1864, y - 7), 0, 0.7, (60, 60, 60), 2)
        cv2.rectangle(im, (1775, y - 45), (1835, y - 3), (120, 120, 120) if m.up is False else (90, 90, 200), -1)  # fmt: skip
        cv2.putText(im, tm.TEAM[s].name, (1690, y - 12), 0, 0.6, (255, 255, 255), 2)
        if not front and m.health:
            cv2.rectangle(im, (1691, y - 2), (1691 + round(66 * m.health), y + 2), (30, 215, 150) if m.health > 0.3 else (70, 70, 255), -1)  # fmt: skip
        if m.burst:
            cv2.circle(im, (1615, y - 15), 26, col, -1)
            cv2.circle(im, (1615, y - 15), 9, (255, 255, 255), -1)
        if front:
            if o.screen.skill:
                cv2.circle(im, (1699, 992), 14, (255, 255, 255), -1)
            if o.screen.burst:
                cv2.circle(im, (1820, 970), 50, col, -1)
                cv2.circle(im, (1820, 970), 14, (255, 255, 255), -1)
    for x0, y0, x1, _ in o.boxes or o.short:
        cv2.rectangle(im, (round(x0 * 1920), round(y0 * 1080)), (round(x1 * 1920), round(y0 * 1080) + 6), (60, 60, 230), -1)  # fmt: skip
    for a in o.arrows:
        x, y = 960 + 450 * math.sin(math.radians(a)), 540 - 450 * math.cos(math.radians(a))
        if y > 250:
            cv2.circle(im, (round(x), round(y)), 12, (99, 87, 255), -1)
    return im


def play(w: World, mission_s=20.0, longest=240.0, mind=None) -> dict:
    """The mission: walk ahead. It would end after ``mission_s``; then finish() must bring her to safety."""
    seen = []

    def jump(_):
        if w.flaw.get("map") == "works":
            w.foes, w.pos = [], w.pos + 500
        w.pass_time(4.0)
        return {"ok": w.flaw.get("map") == "works"}

    e = en.Engine(w.look, en.Hands(w.send, w.pass_time, teleport=jump), lambda: w.t, mind or Supervisor())  # fmt: skip
    explored = 0
    while w.t < mission_s and e.mind.state != "HUMAN_TAKEOVER":
        act = e.tick()
        seen.append((round(w.t, 2), e.mind.state, act.do, e.mind.hp))
        if act.do == "explore":
            explored += 1
            w.send("drive", keys="w", seconds=0.5)
            w.pass_time(0.2)
    end = e.finish(longest) if e.mind.state != "HUMAN_TAKEOVER" else f"please take over: {e.mind.why}"  # fmt: skip
    m = e.mind
    return {"end": end, "fell": len(w.fell), "left": len(w.foes), "won": m.count["won"], "gone": m.count["gone_unconfirmed"], "health": round(w.health, 2),
            "lowest": round(m.lowest, 2), "seconds": round(w.t), "idle": round(w.idle, 1), "heals": m.team.count["healed"], "retreats": m.count["retreats"],
            "false_win": m.count["won"] > 0 and w.dead_foes == 0, "quiet_end": end == "safe" and bool(w.foes) and m.threatened(w.t),
            "states": [x["to"] for x in m.log if "to" in x], "engine": e, "seen": seen, "explored": explored}  # fmt: skip


SCENES = {
    "nobody there": dict(group="1 small", vanish=0.01),
    "1 small enemy": dict(group="1 small"),
    "attacked from behind": dict(group="2 small", face=180),
    "two enemies at sunset (no bars for 12 s)": dict(group="2 small", dark=(0, 12)),
    "enemy behind a wooden shield": dict(group="1 small", tough=True),
    "health 41 %": dict(health=0.41),
    "health 40 %": dict(health=0.40),
    "health 11 %": dict(health=0.11),
    "health 9 %": dict(health=0.09),
    "Barbara has fallen": dict(group="2 small", health=0.4, down={4}, charge={2: 1.0}),
    "Barbara's skill is not ready": dict(group="2 small", health=0.4, cool={(4, "e"): 25.0}),
    "the key for Barbara does nothing": dict(group="2 small", health=0.4, deaf={4}, charge={2: 1.0}),
    "running does not get away, no map": dict(group="2 small", health=0.09, no_escape=True),
    "running does not get away, the map does": dict(group="2 small", health=0.09, no_escape=True, map="works", down={2, 3, 4}),
    "between rocks": dict(group="2 small", health=0.09, shut=[0, 45, 90, 135, 225, 270, 315]),
    "between rocks nobody sees": dict(group="2 small", health=0.09, shut=[0, 45, 90, 135, 225, 270, 315], seen_shut=False),
    "health not readable for 3 s": dict(group="2 small", blind=(3, 6)),
    "health not readable any more": dict(group="1 small", blind=(3, 999)),
    "the picture hangs for 3 s": dict(group="1 small", freeze=(3, 6)),
    "the picture hangs for good": dict(group="1 small", freeze=(3, 999)),
    "the mission's time ends in the fight": dict(group="2 small", mission_s=4.0),
    "the enemy goes without falling": dict(group="1 small", vanish=6.0),
    "the first two turns do nothing": dict(group="1 small", stuck_camera=2, face=100),
    "a menu opens and stays": dict(group="1 small", menu=(4, 999)),
    "another window comes to the front": dict(group="1 small", front=4.0),
    "one strong enemy": dict(group="1 strong"),
}  # fmt: skip


def scene(name, seed=1) -> dict:
    k = dict(SCENES[name])
    mission, face = k.pop("mission_s", 20.0), k.pop("face", 0)
    w = World(seed, **k)
    w.face = face
    return play(w, mission)


def rough(seed) -> World:
    """One to three things go wrong at the same time, drawn from the seed."""
    r = np.random.default_rng(seed + 10_000)
    group = str(r.choice(["1 small", "2 small", "3 small", "4 small", "1 strong", "1 strong, 2 small"]))  # fmt: skip
    t = float(r.uniform(2, 8))
    ways = [int(w) for w in r.permutation(range(0, 360, 45))]
    all_ = {
        "deaf": {int(r.choice([1, 3, 4]))}, "down": {int(r.choice([2, 3, 4]))}, "cool": {(4, "e"): 25.0, (1, "e"): 5.0}, "freeze": (t, t + 2.5), "blind": (t, t + 3),
        "dark": (t, t + 15), "shut": ways[: int(r.integers(3, 8))], "tough": True, "no_escape": True, "stuck_camera": 3, "seen_shut": False,
    }  # fmt: skip
    pick = r.choice(sorted(all_), size=int(r.integers(1, 4)), replace=False)
    flaw = {str(k): all_[str(k)] for k in pick}
    w = World(seed, group, bool(r.random() < 0.7), float(r.uniform(0.3, 1.0)), float(r.uniform(9.5, 13.5)), **flaw)  # fmt: skip
    w.face, w.story = float(r.uniform(0, 360)), f"{group} {sorted(flaw)}"
    return w


def play_old(w: World, rule, healer, longest=240.0) -> dict:
    """The same world with leave.fight_back, as the explorer used it until now; then she runs, and the run is over."""
    sys.path.insert(0, str(HERE))
    import leave
    from focus import Focus

    def look():
        o = w.look(w.t)
        bars = [(o.heading or 0) + ((b[0] + b[2]) / 2 - 0.5) * 80 for b in o.boxes]
        return {"health": o.health, "walking": o.on_foot, "bars": bars, "boxes": o.boxes, "pos": None, "arrows": o.arrows if rule.always and not o.boxes else [], "short": o.short}  # fmt: skip

    def go(way, dash):
        return w.send("drive", keys=en.KEYS[round((way % 360) / 45) * 45 % 360] + ("+shift" if dash else ""), seconds=0.4)  # fmt: skip

    def keep(bars, degrees=0):
        if degrees:
            w.send("mouse", dx=degrees * 11.5)
        o = w.look(w.t)
        if o.ways:
            go(max(o.ways, key=lambda x: min([abs(turn(x - (b - (o.heading or 0)))) for b in bars] or [90])), False)  # fmt: skip

    f = leave.fight_back(look, w.send, lambda: w.t, w.pass_time, 1, lambda: w.look(w.t).heading or 0.0, keep=keep, focus=Focus(50 / 1280),
                         ways=lambda: w.look(w.t).ways, go=go, rule=rule, healer=healer)  # fmt: skip
    t0 = w.t
    while w.foes and any(h > 0 for h in w.everyone.values()) and w.t - t0 < 40:
        o = w.look(w.t)
        away = [turn(w.bearing(x["pos"])) for x in w.foes]
        if o.ways:
            go(max(o.ways, key=lambda x: min(abs(turn(x - a)) for a in away)), False)
        w.pass_time(0.2)
        if min(np.hypot(*(x["pos"] - w.pos)) for x in w.foes) > 25:
            break
    return {"end": f["end"], "fell": len(w.fell), "left": len(w.foes), "seconds": round(w.t), "quiet_end": bool(w.foes) and min(np.hypot(*(x["pos"] - w.pos)) for x in w.foes) < 6}  # fmt: skip


def compare(a, b, make=rough) -> None:
    import leave

    for name, f in (("careful rule (until 2026-12-28)", lambda w: play_old(w, leave.CAREFUL, 0)), ("stand rule (#512)", lambda w: play_old(w, leave.STAND, 4)), ("this engine", play)):  # fmt: skip
        r = [f(make(s)) for s in range(a, b)]
        print(json.dumps({"rule": name, "worlds": len(r), "nobody_fell": sum(x["fell"] == 0 for x in r), "all_beaten": sum(x["left"] == 0 and x["fell"] == 0 for x in r),
                          "ended_next_to_an_enemy": int(sum(x["quiet_end"] for x in r)), "seconds": round(np.mean([x["seconds"] for x in r]))}), flush=True)  # fmt: skip


def main(argv) -> None:
    if argv[:1] == ["compare"]:
        return compare(int(argv[1]), int(argv[2]))
    if argv[:1] == ["rough"]:
        for s in range(int(argv[1]), int(argv[2])):
            w = rough(s)
            x = play(w)
            if x["fell"] or x["false_win"] or x["quiet_end"] or x["idle"] > 1 or "take over" in x["end"]:  # fmt: skip
                print(s, w.story, {k: x[k] for k in ("end", "fell", "left", "lowest", "idle", "seconds", "false_win", "quiet_end")}, flush=True)  # fmt: skip
        return
    if argv[:1] == ["groups"]:
        a, b = int(argv[1]), int(argv[2])
        for harsh in (False, True):
            for g in GROUPS:
                r = [play(World(s, g, harsh)) for s in range(a, b)]
                print(json.dumps({"harsh": harsh, "group": g, "all_beaten": round(np.mean([x["left"] == 0 for x in r]), 2), "somebody_fell": round(np.mean([x["fell"] > 0 for x in r]), 2),
                                  "seconds": round(np.mean([x["seconds"] for x in r])), "heals": round(np.mean([x["heals"] for x in r]), 1), "longest_idle": max(x["idle"] for x in r),
                                  "false_wins": sum(x["false_win"] for x in r), "quiet_ends": sum(x["quiet_end"] for x in r), "takeovers": sum("take over" in x["end"] for x in r)}), flush=True)  # fmt: skip
        return
    part, of = (int(v) for v in (argv[1:3] or (0, 1)))  # to run several parts at the same time
    for n in list(SCENES)[part::of]:
        r = [scene(n, s) for s in range(1, 11)]
        ends = {}
        for x in r:
            ends[x["end"]] = ends.get(x["end"], 0) + 1
        print(f"{n:42} fell {sum(x['fell'] > 0 for x in r):2}/10  beaten {sum(x['left'] == 0 for x in r):2}  won {sum(x['won'] > 0 for x in r):2}  false {sum(x['false_win'] for x in r)}  quiet {sum(x['quiet_end'] for x in r)}  idle {max(x['idle'] for x in r):4}  {np.mean([x['seconds'] for x in r]):4.0f} s  low {min(x['lowest'] for x in r)}  {ends}", flush=True)  # fmt: skip


if __name__ == "__main__":
    assert EXPLORE == "EXPLORE"
    main(sys.argv[1:] or ["scenes"])
