"""Play SuperTux levels with a player and write one JSON line per level (practice or the one final).

    python3 devtools/supertux/play.py --player planner --split practice --levels 4 --out .dev-data/stx/p1.jsonl
Players: ``planner`` (ours: reads the level map, hand-written), ``hold-right`` (baseline), ``idle`` (presses nothing).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402
import levelmap  # noqa: E402

LEVELS = Path("/usr/share/games/supertux2/levels")
SKIP = ("cutscene", "credits", "intro", "worldmap", "bonus", "secret")
LIMIT_S = 180.0


def split_levels() -> dict[str, list[str]]:
    out = {"practice": [], "final": []}
    for w in ("world1", "world2"):
        for f in sorted((LEVELS / w).glob("*.stl")):
            if any(s in f.stem for s in SKIP) or not harness.goal(
                f.read_text(encoding="utf-8")
            ):
                continue
            final = (
                int(
                    hashlib.sha256(("stx-play-final:" + f.stem).encode()).hexdigest(),
                    16,
                )
                % 4
                == 0
            )
            out["final" if final else "practice"].append(f"{w}/{f.stem}")
    return out


class Idle:
    def start(self, g, maps):
        pass

    def step(self, g):
        time.sleep(0.1)


class HoldRight:
    """Baseline written in the rule: hold Right, press Space every 0.75 s."""

    def start(self, g, maps):
        g.key("keydown", "Right")

    def step(self, g):
        g.key("key", "--delay", "250", "space")
        time.sleep(0.5)


class Planner:
    """Hand-written: looks at the next cells of the level map and jumps over walls, gaps, spikes and enemies."""

    P = {"jump_s": 0.45, "look": 2, "enemy_cols": 4, "stuck_s": 1.5, "back_s": 4.5}

    def start(self, g, maps):
        self.maps, self.best, self.best_t, self.jump_until, self.passed = (
            maps,
            -1.0,
            time.time(),
            0.0,
            set(),
        )
        g.key("keydown", "Right")
        g.key("keydown", "Control_L")  # run

    def feet_row(self, m, c, y):
        r0 = int(y // 32)
        for r in range(r0, r0 + 4):
            if m.stand(c, r) and not m.solid(c, r - 1):
                return r
        return r0 + 1

    def jump(self, g, secs):
        now = time.time()
        if now < self.jump_until + 0.15:
            return
        g.key("keydown", "space")
        time.sleep(secs)
        g.key("keyup", "space")
        self.jump_until = time.time()

    def step(self, g):
        _t, x, y, sec = g.pos
        m = self.maps.get(sec)
        now = time.time()
        if x > self.best + 8:
            self.best, self.best_t = x, now
        if m is None:
            time.sleep(0.05)
            return
        c = int((x + 16) // 32)
        fr = self.feet_row(m, c, y)
        P = self.P
        reason = None
        for cc in range(c + 1, c + 1 + P["look"]):
            if m.solid(cc, fr - 1) or m.solid(cc, fr - 2):
                reason = "wall"
                break
            if m.bad(cc, fr) or not any(m.stand(cc, r) for r in range(fr, fr + 4)):
                reason = "gap"
                break
        if reason is None:
            for kind, ex, ey in m.enemies:
                key = (sec, kind, ex, ey)
                if key in self.passed:
                    continue
                if ex < x - 32:
                    self.passed.add(key)
                    continue
                if (ex - x) < 32 * P["enemy_cols"] and abs(ey - y) < 32 * 3:
                    reason = "enemy"
                    break
        if reason is None and now - self.best_t > P["stuck_s"]:
            reason = "stuck"
        if reason == "stuck" and now - self.best_t > P["back_s"]:
            g.key("keyup", "Right")
            g.key("keydown", "Left")
            time.sleep(0.5)
            g.key("keyup", "Left")
            g.key("keydown", "Right")
            self.best_t = now
        if reason:
            self.jump(g, P["jump_s"])
        else:
            time.sleep(0.03)


class Planner2(Planner):
    """v2: also predicts moving platforms from their paths and the game clock, and waits at an edge until a place to
    land is in reach (instead of jumping into the gap)."""

    P = {**Planner.P, "reach_cols": 5, "wait_max_s": 6.0, "lead_s": 0.5}

    def start(self, g, maps):
        super().start(g, maps)
        self.waiting_since, self.holding = None, True

    def landable(self, m, c, r, t):
        plats = m.platform_cells(t)
        return (m.stand(c, r) and not m.solid(c, r - 1)) or (c, r) in plats

    def step(self, g):
        tick, x, y, sec = g.pos
        m = self.maps.get(sec)
        now = time.time()
        if x > self.best + 8:
            self.best, self.best_t = x, now
        if m is None:
            time.sleep(0.05)
            return
        P, t = self.P, tick * 0.05
        c = int((x + 16) // 32)
        plats_now = m.platform_cells(t)
        fr = self.feet_row(m, c, y)
        for r in range(int(y // 32), int(y // 32) + 3):  # standing on a platform?
            if (c, r) in plats_now or (int(x // 32), r) in plats_now:
                fr = r
                break
        wall = any(
            m.solid(cc, fr - 1) or m.solid(cc, fr - 2)
            for cc in range(c + 1, c + 1 + P["look"])
        )
        ahead = c + 1
        gap = m.bad(ahead, fr) or not any(
            self.landable(m, ahead, r, t) for r in range(fr, fr + 4)
        )
        enemy = False
        for kind, ex, ey in m.enemies:
            key = (sec, kind, ex, ey)
            if key in self.passed:
                continue
            if ex < x - 32:
                self.passed.add(key)
            elif (ex - x) < 32 * P["enemy_cols"] and abs(ey - y) < 32 * 3:
                enemy = True
                break
        if gap:
            # land somewhere within reach a moment from now: still tiles or a predicted platform
            target = any(self.landable(m, cc, r, t + P["lead_s"])
                         for cc in range(c + 2, c + 1 + P["reach_cols"]) for r in range(fr - 3, fr + 3))  # fmt: skip
            if target or (
                self.waiting_since and now - self.waiting_since > P["wait_max_s"]
            ):
                self.go(g)
                self.waiting_since = None
                self.jump(g, P["jump_s"])
            else:
                self.wait(g, now)
            return
        self.waiting_since = None
        self.go(g)
        if wall or enemy or now - self.best_t > P["stuck_s"]:
            if now - self.best_t > P["back_s"]:
                g.key("keyup", "Right")
                g.key("keydown", "Left")
                time.sleep(0.5)
                g.key("keyup", "Left")
                g.key("keydown", "Right")
                self.best_t = now
            self.jump(g, P["jump_s"])
        else:
            time.sleep(0.03)

    def go(self, g):
        if not self.holding:
            g.key("keydown", "Right")
            self.holding = True

    def wait(self, g, now):
        if self.holding:
            g.key("keyup", "Right")
            g.key("key", "--delay", "60", "Left")  # brake (ice)
            self.holding = False
        if self.waiting_since is None:
            self.waiting_since = now
        self.best_t = now  # waiting is not being stuck
        time.sleep(0.05)


PLAYERS = {
    "planner2": Planner2,
    "planner": Planner,
    "hold-right": HoldRight,
    "idle": Idle,
}


def play(player: str, name: str, display: str) -> dict:
    level = LEVELS / f"{name}.stl"
    row = {"player": player, "level": name, "finished": False, "error": None}
    g = harness.Game(display)
    try:
        g.open(level)
        maps = levelmap.load(level)
        p = PLAYERS[player]()
        p.start(g, maps)
        t0, best = time.time(), 0.0
        while time.time() - t0 < LIMIT_S and not g.finished():
            p.step(g)
            if g.pos[3] == g.goal[0]:
                best = max(best, g.pos[1])
        row.update(finished=g.finished(), seconds=round(time.time() - t0, 1), deaths=g.deaths, death_at=g.death_at,
                   progress=round(min(1.0, best / g.goal[1]), 3), goal=list(g.goal))  # fmt: skip
    except Exception as e:  # a harness error: the run does not count (rule: no verdict)
        row["error"] = f"{type(e).__name__}: {e}"
        traceback.print_exc()
    finally:
        g.close()
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--player", choices=list(PLAYERS), required=True)
    ap.add_argument("--split", choices=["practice", "final"], default="practice")
    ap.add_argument(
        "--levels", default="", help="comma list, or a number = first N of the split"
    )
    ap.add_argument("--display", default=":91")
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--i-am-the-final", action="store_true", help="needed for --split final"
    )
    a = ap.parse_args()
    names = split_levels()[a.split]
    if a.split == "final" and not a.i_am_the_final:
        raise SystemExit(
            "the final levels are played once, by the frozen player: pass --i-am-the-final"
        )
    if a.levels.isdigit():
        names = names[: int(a.levels)]
    elif a.levels:
        names = [n for n in a.levels.split(",") if n in names] or sys.exit(
            "those levels are not in this split"
        )
    for n in names:
        r = play(a.player, n, a.display)
        print(json.dumps(r), flush=True)
        with open(a.out, "a") as f:
            f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
