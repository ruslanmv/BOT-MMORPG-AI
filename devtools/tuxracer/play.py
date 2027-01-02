"""Players and the runner (docs/tux-racer-task.md).

python devtools/tuxracer/play.py --course bunny_hill --player hand --out runs.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eyes  # noqa: E402
import game  # noqa: E402
import hud  # noqa: E402

# The numbers of the hand-written player. Practice may change them; the rule itself stays the same.
HAND = {
    "gain": 1.0,  # how much of the sideways distance to a fish is steered away
    "lead": 0.35,  # counts the change of that distance, so it does not swing
    "dead": 0.07,  # small errors are left alone
    "near": 0.5,  # prefer fish that lie ahead over fish that are close
    "tree": 1.2,  # how strongly trees push away
    "careful": 0.35,  # let go of forward when this much of the way ahead is tree
    "home": 0.0,  # pull towards the open side when no fish is seen
}
FINAL = {"frozen_river", "path_of_daggers", "milos_castle", "challenge_one", "quiet_river", "in_search_of_vodka"}  # fmt: skip


class Straight:
    def act(self, img, t):
        return ("forward",)


class Hand:
    def __init__(self, p=None):
        self.p, self.e, self.t = {**HAND, **(p or {})}, 0.0, None
        self.motion, self.free_until = eyes.Motion(), 0.0
        self.side, self.backs, self.back_at = "left", 0, -99.0

    def put_back(self, t):
        """Put back on the track, maybe facing the same corner: leave to the other side, further on every repeat."""
        self.backs = self.backs + 1 if t - self.back_at < 25 else 1
        self.back_at = t
        self.side = "right" if self.side == "left" else "left"
        self.free_until = t + min(4.0, 0.6 + 0.8 * self.backs)

    def act(self, img, t):
        p = self.p
        moving = self.motion.step(img, t)
        tree = eyes.trees(img)
        n = len(tree)
        left, mid, right = tree[: n // 2].mean(), tree[n // 2 - 1 : n // 2 + 2].mean(), tree[n // 2 + 1 :].mean()  # fmt: skip
        if (
            t > 3 and t > self.free_until and moving < eyes.Lost.STILL
        ):  # stuck: turn to the open side for a while
            self.side, self.free_until = ("left" if left < right else "right"), t + 1.6
        if t < self.free_until:
            return (self.side, "forward")
        seen = eyes.fish(img)
        target = p["home"] * (left - right)
        if seen:
            best = min(seen, key=lambda f: p["near"] * abs(f[0]) + (335 - f[1]) / 185)
            target = best[0] / max(0.25, (best[1] - 175) / 100)  # far fish: turn more for the same distance  # fmt: skip
            target = max(-1.5, min(1.5, target))
        error = p["gain"] * target + p["tree"] * (left - right) * (1 + 2 * mid)
        dt = 0.05 if self.t is None else max(0.02, t - self.t)
        rate = max(-3.0, min(3.0, (error - self.e) / dt))
        self.e, self.t = error, t
        u = error + p["lead"] * 0.1 * rate
        keys = [] if mid > p["careful"] else ["forward"]
        if u > p["dead"]:
            keys.append("right")
        elif u < -p["dead"]:
            keys.append("left")
        return tuple(keys)


class Net:
    """The learned player: two small pictures in, keys out (look.py)."""

    def __init__(self, file):
        import look

        self.look, self.eye, self.pulse, self.next, self.keys = look, look.Eye(file), look.Pulse(), 0.0, ()

    def put_back(self, t):
        self.eye.put_back()
        self.next, self.keys = t + 1.1, ()  # the game needs a second for it; keys pressed in that time are lost

    def act(self, img, t):
        if t < self.next:  # twenty looks a second, as in its lessons
            return self.keys
        self.next = max(self.next + 0.05, t)
        turn, paddle, brake = self.eye(self.look.small(img))
        key = self.pulse(turn)
        self.keys = (("left",) if key < 0 else ("right",) if key > 0 else ()) + (("forward",) if paddle else ()) + (("brake",) if brake else ())  # fmt: skip
        return self.keys


def learned(file):
    """A version: a .json with the numbers of the adjusted rule, or a .pt with the small neural network."""
    return Net(file) if str(file).endswith(".pt") else Hand(json.loads(Path(file).read_text()))


PLAYERS = {"straight": Straight, "hand": Hand}


def run(course: str, player, display=":81", limit=300.0, watch=None) -> dict:
    """One race from the start. Time and fish are the game's own numbers; the player never gets them."""
    read = hud.Hud()
    with game.Tux(display) as g:
        g.tap("Return", 1.0)
        g.tap("Down", 0.3)
        g.tap("Return", 1.2)
        for _ in range(game.order().index(course)):
            g.tap("Down", 0.2)
        g.tap("Return", 2.5)
        g.tap("Return", 0.05)
        t0 = time.time()
        fish, clock, moved, n, look = 0, 0, t0, 0, 0.0
        lost, back = eyes.Lost(), 0  # the same help for every player
        while True:
            t = time.time() - t0
            img = g.shot()
            g.hold(*player.act(img, t))
            n += 1
            if lost.step(img, t):
                g.tap("r", 0.05)
                back += 1
                if hasattr(player, "put_back"):
                    player.put_back(t)
            if watch:
                watch(img, t)
            if t - look > 0.25:
                look = t
                now, f = read.time(img), read.fish(img)
                if f is not None and fish <= f <= fish + 12:
                    fish = f
                if now is not None and now != clock:
                    clock, moved = now, time.time()
                if time.time() - moved > 2.5:  # the clock stands still: over the line
                    done = True
                    break
            if t > limit:
                done = False
                break
            time.sleep(0.012)
        g.hold()
    return {"course": course, "fish": fish, "seconds": clock, "finished": done, "put_back": back, "looks_a_second": round(n / t, 1)}  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--course", required=True)
    ap.add_argument("--player", choices=sorted(PLAYERS), default="hand")
    ap.add_argument("--net", default="", help="a version file (.pt or .json)")
    ap.add_argument("--display", default=":81")
    ap.add_argument("--limit", type=float, default=300)
    ap.add_argument("--params", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if a.course in FINAL:
        raise SystemExit("this course is kept for the final test")
    player = learned(a.net) if a.net else Hand(json.loads(a.params)) if a.params else PLAYERS[a.player]()
    r = {"player": a.net or a.player, **run(a.course, player, a.display, a.limit)}
    print(json.dumps(r))
    if a.out:
        with open(a.out, "a") as f:
            f.write(json.dumps(r) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
