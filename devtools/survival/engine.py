"""Eyes and hands of supervisor.py in the live game: one look, one decision, one short action.

    e = Engine(Eyes(...), Hands(send, sleep), clock)
    act = e.tick()          # act.do == "explore": the explorer may play until the next look; anything else is already done
    e.finish(180)           # before a run ends for any reason: goes on until she is safe, somebody takes over, or the time is up

Every action holds its keys for at most a second and is renewed by the next look, so a new decision interrupts it within one look.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), *(str(HERE.parent / d) for d in ("enemy_eyes", "outdoor_map"))]  # fmt: skip
import healthbar  # noqa: E402
import red_arrows  # noqa: E402
import team as tm  # noqa: E402
from camera import counts, signed  # noqa: E402
from supervisor import EXPLORE, FLEE_BELOW, TAKEOVER, Act, Obs, Supervisor  # noqa: E402

__all__ = ["FLEE_BELOW", "Engine", "Eyes", "Hands"]
KEYS = {0: "w", 45: "w+d", 90: "d", 135: "s+d", 180: "s", 225: "s+a", 270: "a", 315: "w+a"}  # fmt: skip
SPRINT_S, REST_S = 3.0, 3.5  # as in leave.py: sprint in bursts, so that the strength comes back
FROZEN_S = 1.0  # the game always moves a little; the same picture for longer is a hanging capture

# the team list and the quest text, not the whole right fifth of the picture (an enemy stood there on 2026-12-29 and was not seen)
AREAS = ((0.0, 0.0, 1.0, 0.12), (0.0, 0.85, 1.0, 1.0), (0.87, 0.12, 1.0, 0.56), (0.0, 0.0, 0.18, 0.32))  # fmt: skip
BAR = healthbar.Bar(ignore=AREAS)
DIM = healthbar.Bar(ignore=AREAS, least_light=110)  # evening: believed only while something else says that somebody is there
SHORT = healthbar.Bar(ignore=AREAS, short=0.008, wide=1.2)  # believed only next to an enemy already known


class Hands:
    def __init__(self, send, sleep, turned=None, teleport=None):
        self.send, self.sleep, self.turned, self.teleport = send, sleep, turned, teleport  # fmt: skip
        self.refused, self.run_since, self.last = "", None, ""
        self.left = 0.0  # degrees of the last turn that the helper really made

    def _send(self, what, **k):
        r = self.send(what, **k)
        self.refused = "" if r.get("ok") else str(r.get("error", "no answer"))
        return r

    def _turn(self, degrees, why):
        r = self._send("mouse", dx=counts(degrees, self.per_degree), dy=0, why=why)
        if r.get("ok") and self.turned:
            self.turned(degrees)

    def do(self, act: Act, now: float, per_degree: float) -> None:
        self.per_degree = per_degree
        why = f"survival: {act.why}"[:180]
        d, self.last = act.do, act.do
        if d in ("explore",):
            return
        if d in ("wait", "takeover"):
            self._send("drive", keys=[], seconds=0.1)
            self.sleep(0.1)
        elif d == "turn":
            self._turn(act.value, why)
            self.sleep(0.12)
        elif d in ("go", "dash", "sprint"):
            keys = KEYS[round((act.value % 360) / 45) * 45 % 360]
            if d == "sprint":
                self.run_since = now if self.run_since is None else self.run_since
                keys += "+shift" if (now - self.run_since) % (SPRINT_S + REST_S) < SPRINT_S else ""  # fmt: skip
            keys += "+shift" if d == "dash" else ""
            more = {"turn": counts(act.turn, per_degree)} if act.turn else {}
            r = self._send("drive", keys=keys, seconds=0.5 if d == "dash" else 1.0, why=why, **more)  # fmt: skip
            if act.turn and r.get("ok"):
                if r.get("turned"):
                    if self.turned:
                        self.turned(r["turned"] / per_degree)
                else:  # an older helper: the turn separately
                    self._turn(act.turn, why)
            self.sleep(0.1)
        elif d == "hit":
            self._send("click", x=640, y=400, image_width=1280, why=why)
            self.sleep(0.12)
        elif d in ("skill", "burst"):
            self._send("key", name="e" if d == "skill" else "q", why=why)
            self.sleep(0.15)
        elif d == "switch":
            self._send("key", name=str(act.value), why=why)
            self.sleep(0.1)
        elif d == "climb_down":
            self._send("drive", keys="s", seconds=0.5, why=why)
            self.sleep(0.2)
        elif d == "teleport":
            self._send("drive", keys=[], seconds=0.1)
            if self.teleport:
                self.jumped = self.teleport(act.why)
        else:
            raise ValueError(d)


class Eyes:
    """Everything one look needs, from one picture."""

    def __init__(self, latest, health, on_foot, heading=None, where=None, free=None, can_teleport=lambda: False, team=None, seen=None):  # fmt: skip
        """``latest()`` a picture; ``health(full)``; ``on_foot(full)`` 0..1; ``heading(full)`` of the camera; ``where(full)`` place on the small
        map or None; ``free(full)`` compass ways that are free."""
        self.latest, self.health, self.on_foot = latest, health, on_foot
        self.heading, self.where, self.free = heading or (lambda f: None), where or (lambda f: None), free or (lambda f: [])  # fmt: skip
        self.seen = seen or (lambda f: None)  # the heading of this picture alone
        self.can_teleport, self.reader = can_teleport, tm.Reader(team)
        self.before, self.changed, self.last_hp, self.lost_at = None, None, None, -math.inf  # fmt: skip

    def __call__(self, now, refused="", full=None, busy=False) -> Obs:
        full = self.latest() if full is None else full
        small = full[::16, ::16].copy()
        if self.before is None or not (small == self.before).all():
            self.before, self.changed = small, now
        if now - self.changed > FROZEN_S:
            return Obs(now, fresh=False, refused=refused)
        hp, screen = self.health(full), self.reader.read(full)
        if screen.climbing and self.changed != now:
            # A duplicate frame cannot confirm a second look at the prompts.
            screen.climbing = False
        if hp is not None:
            if self.last_hp is not None and hp < self.last_hp - 0.02:
                self.lost_at = now
            self.last_hp = hp
        boxes = healthbar.find(full, BAR)
        arrows = red_arrows.arrows(full) if not boxes or busy else []
        if boxes:  # the red of a bar in the ring around her looks like an arrow too
            h, w = full.shape[:2]
            at = [math.degrees(math.atan2(((b[0] + b[2]) / 2 - 0.5) * w, (0.5 - b[1]) * h)) for b in boxes]  # fmt: skip
            arrows = [a for a in arrows if all(abs(signed(a - b)) > 20 for b in at)]
        if not boxes and (arrows or now - self.lost_at < 4.0):
            boxes = healthbar.find(full, DIM)
        # A first turn can be requested on the very frame that starts combat.
        # Measure its starting angle too, even though the tick began on foot.
        tracking = busy or bool(boxes or arrows)
        cam = self.heading(full) if tracking else None
        ways = [] if cam is None else [round(signed(w - cam)) for w in self.free(full)]
        # A second enemy's long bar must not hide a shrinking target.
        short = [b for b in healthbar.find(full, SHORT) if b not in boxes] if busy else []
        return Obs(now, True, self.on_foot(full) >= 0.55 or screen.can_switch, hp, screen, boxes,
                   short, arrows, cam, self.seen(full) if tracking else None,
                   self.where(full) if busy else None, ways, self.can_teleport(), refused)  # fmt: skip


class Engine:
    def __init__(self, eyes, hands, clock, mind=None, wait=0.0):
        self.eyes, self.hands, self.clock = eyes, hands, clock
        self.mind, self.wait = mind or Supervisor(), wait
        self.observer = None
        self.lowest_health = 1.0

    def tick(self, full=None) -> Act:
        now = self.clock()
        if self.observer is not None and full is None:
            full = self.eyes.latest()
        o = self.eyes(now, self.hands.refused, full, self.mind.state != EXPLORE)
        self.last_obs = o
        act = self.mind.step(o)
        if (
            self.observer is not None
            and o.fresh
            and not o.refused
            and full is not None
            and getattr(self.eyes, "changed", now) == now
        ):
            self.observer(now, full, self.mind, o)
        turn = act.value if act.do == "turn" else act.turn
        if turn:
            self.mind.turner.ask(turn, o.heading if o.seen_heading is None else o.seen_heading)
        self.hands.do(act, now, self.mind.turner.per_degree)
        return act

    @property
    def busy(self) -> bool:
        return self.mind.active

    def finish(self, longest: float = 180.0) -> str:
        """The mission's time is up or something ended it: never while she is attacked. Says how it ended."""
        m, deadline = self.mind, self.clock() + longest
        unclear_since = None
        last_climb, attempts, next_try = None, 0, -math.inf
        while True:
            act = self.tick()
            now = self.clock()
            o = self.last_obs
            if m.state == TAKEOVER:
                return f"please take over: {m.why}"
            # A pending low-HP or grey-portrait check can still be in EXPLORE.
            # Only a fresh, resolved observation authorizes a safe exit.
            if act.do == "explore" and not self.busy and not m.threatened(now):
                possible_threat = any(q and q[-1] for q in m.looks.values())
                if (
                    o.on_foot
                    and all(m.team_up.values())
                    and not m.team.count["fell"]
                    and not possible_threat
                ):
                    return "safe"
                if unclear_since is None:
                    unclear_since = now
                if now - unclear_since >= 6.0:
                    break
                # The explorer is no longer running to handle a last-second
                # climb. Ease down only on two fresh, agreeing HUD readings.
                confirmed = (
                    o.fresh
                    and not o.on_foot
                    and o.screen.climbing
                    and o.screen.active
                    and not o.screen.can_switch
                    and o.health is not None
                    and o.health >= 0.70
                    and not (
                        m.team.count["fell"] or possible_threat or o.arrows or o.boxes
                    )
                )
                if (
                    confirmed
                    and last_climb
                    and last_climb[0] == o.screen.active
                    and 0 < o.t - last_climb[1] <= 1.0
                    and o.health >= last_climb[2] - 0.02
                    and attempts < 3
                    and next_try <= now < deadline - 0.5
                ):
                    attempts += 1
                    m.log.append({"t": round(now, 1), "finish_descent": attempts})
                    self.hands.do(
                        Act("climb_down", None, "climbing at end"),
                        now,
                        m.turner.per_degree,
                    )
                    last_climb, next_try = None, now + 0.7
                    continue
                last_climb = (o.screen.active, o.t, o.health) if confirmed else None
            else:
                unclear_since = None
                last_climb = None
            if now >= deadline:
                break
            if act.do == "explore":
                # During finish no explorer is driving the clock or releasing keys.
                self.hands.do(Act("wait"), now, m.turner.per_degree)
        action = m._takeover(Obs(now), "could not verify safety at the end of the mission")
        self.hands.do(action, now, m.turner.per_degree)
        return f"please take over: {m.why}"

    def says(self) -> dict:
        m = self.mind
        return {"state": m.state, "why": m.why, "lowest_health": m.lowest, **m.count, "team": m.team.count, "tracking": dict(m.tracking),
                "health_samples": m.health_samples, "team_up": dict(m.team_up),
                "counts_per_degree": round(m.turner.per_degree, 2), "log": sorted(m.log + m.team.log, key=lambda x: x["t"])[-200:]}  # fmt: skip
