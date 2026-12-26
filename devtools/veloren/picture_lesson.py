"""Learn to walk one route from the picture alone, then prove it (docs/veloren-picture-walk-task.md; development only).

  python devtools/veloren/picture_lesson.py learn --route route.json --work <folder> --rounds 5
  python devtools/veloren/picture_lesson.py freeze --work <folder> --model round3.pt
  python devtools/veloren/picture_lesson.py final --route route.json --work <folder>        once, 20 starts, 3 players

learn: the teacher walks the route, with pushes to the side. Then, every round, the network trains, walks practice
starts (that score chooses the network), and walks again while the teacher only says what it would have done: so it also
learns to come back when it is wrong. World and training never run together, and finished steps are kept: the same
command goes on after a stop.
The network sees two pictures (now and half a second ago) and answers: hold W, jump, turn the mouse by how much.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import random
import re
import shutil
import statistics
import sys
import time
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import gentle  # noqa: E402
import picture_env as pe  # noqa: E402
import quest_env as q  # noqa: E402

BACK = 5  # pictures between the two that the network sees: half a second
NEAR = 6.0
FASTEST = 14.0  # m/s, clearly more than the character can walk
FINAL_SEED, PRACTICE_SEED = 9001, 500
# the written rules: seed, starts, arrivals needed, lead over the better simple player
RULES = {"short": (FINAL_SEED, 20, 12, 6), "long": (9002, 12, 8, 4)}


def starts(seed: int, n: int) -> list:
    """Start places up to 4 m aside and up to 40 degrees off, the same for every player."""
    r = random.Random(seed)
    out = []
    for _ in range(n):
        d, a = 4 * math.sqrt(r.random()), r.uniform(-math.pi, math.pi)
        out.append((d * math.sin(a), d * math.cos(a), math.radians(r.uniform(-40, 40))))
    return out


def off_line(pos, line) -> float:
    return min(math.dist(pos[:2], p[:2]) for p in line)


def comes_back(line: list, near: float = 8.0, after: float = 25.0) -> bool:
    """The way returns to a place where it already was. A player that sees only the last half second cannot know which
    of the two times it is, so such a way cannot be learned from pictures (found the hard way: lessons 2 to 4)."""
    d = [0.0]
    for a, b in zip(line, line[1:]):
        d.append(d[-1] + math.dist(a[:2], b[:2]))
    return any(d[j] - d[i] > after and math.dist(line[i][:2], line[j][:2]) < near
               for i in range(len(line)) for j in range(i + 1, len(line)))  # fmt: skip


def hopeless(pos, goal, left_s: float) -> bool:
    """The goal cannot be reached any more in the time left, so the run may end early as not arrived."""
    return math.dist(pos[:2], goal[:2]) - NEAR > FASTEST * left_s


def check_pc() -> None:
    why = gentle.unsafe(*gentle.power())
    if why:
        raise SystemExit(f"stopped: {why}")
    gentle.rest()


# ---- players: picture history in, (hold W, jump, turn) out ----


def fixed(turn: float):
    return lambda frames: (True, False, turn)


def make_net():
    from torch import nn

    def c(i, o, s=2):
        return [nn.Conv2d(i, o, 3, s, 1), nn.GroupNorm(8, o), nn.SiLU()]

    return nn.Sequential(*c(6, 32), *c(32, 64), *c(64, 96), *c(96, 128), *c(128, 128), nn.Flatten(),
                         nn.Dropout(0.3), nn.Linear(128 * 3 * 5, 128), nn.SiLU(), nn.Linear(128, 3))  # fmt: skip


class NetPlayer:
    def __init__(self, path: Path):
        import torch

        self.torch = torch
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        self.net = make_net().to(self.dev).eval()
        self.net.load_state_dict(torch.load(path, map_location=self.dev, weights_only=True))  # fmt: skip

    def __call__(self, frames):
        t = self.torch
        with t.no_grad():
            x = t.stack([t.from_numpy(p.copy()) for p in (frames[0], frames[-1])])
            x = x.to(self.dev).permute(0, 3, 1, 2).reshape(1, 6, 90, 160).float() / 127.5 - 1  # fmt: skip
            w, j, y = self.net(x)[0].tolist()
        return w > 0, j > 0, max(-1.0, min(1.0, y)) * pe.TURN_MAX


class LineTeacher:
    """Follows the line of one good walk: turn towards the point about 6 m further along it, hold W when roughly facing
    it, jump at a step up or when blocked. The game's own path finder only finds that first walk: it sometimes stands
    still for minutes on a route it walked before, and a network would learn that too."""

    AHEAD = 6.0

    def __init__(self, line: list):
        self.line, self.at, self.slow = line, 0, 0
        self.last, self.free, self.side = deque(maxlen=30), 0, 1

    def act(self, f) -> pe.Act:
        a = self.follow(f)
        self.last.append(f.pos[:2])
        stuck = len(self.last) == 30 and math.dist(self.last[0], self.last[-1]) < 1.5
        if (
            self.free == 0 and stuck
        ):  # three seconds on one spot: go around, once left, once right
            self.free, self.side = 15, -self.side
            self.last.clear()
        if self.free:
            self.free -= 1
            return pe.Act(True, True, self.side * pe.TURN_MAX if self.free > 9 else 0.0)
        return a

    def follow(self, f) -> pe.Act:
        near = range(max(0, self.at - 4), min(len(self.line), self.at + 12))
        k = min(near, key=lambda i: math.dist(self.line[i][:2], f.pos[:2]))
        if math.dist(self.line[k][:2], f.pos[:2]) > 20:
            k = min(range(len(self.line)), key=lambda i: math.dist(self.line[i][:2], f.pos[:2]))  # fmt: skip
        self.at = k
        j = k
        while j < len(self.line) - 1 and math.dist(self.line[j][:2], self.line[k][:2]) < self.AHEAD:  # fmt: skip
            j += 1
        to = self.line[j]
        off = pe.wrap(pe.heading(to[0] - f.pos[0], to[1] - f.pos[1]) - f.heading)
        w = abs(off) < 1.0
        self.slow = self.slow + 1 if w and f.speed < 1.5 else 0
        step = self.line[min(k + 1, len(self.line) - 1)][2] - f.pos[2] > 0.8
        return pe.Act(w, (step and w) or self.slow > 4, max(-pe.TURN_MAX, min(pe.TURN_MAX, 0.5 * off)))  # fmt: skip


# ---- the world ----


class Walker:
    def __init__(self, window, route: dict):
        self.w, self.start, self.goal = window, route["start"], route["goal"]
        self.safe = bool(
            route.get("safe")
        )  # nothing can hurt the walker, whoever steers
        self.line = route.get("line") or [self.start[:2], self.goal[:2]]

    def place(self, aside) -> None:
        dx, dy, off = aside
        spot = [self.start[0] + dx, self.start[1] + dy, self.start[2] + 2.0]
        for _ in range(4):
            f = self.w.next(5)
            if f is None:
                raise SystemExit("the game window is gone")
            if f.dead:
                self.w.send(respawn=True)
                time.sleep(4)
            self.w.send(w=False, jump=False, go=spot, safe=self.safe)
            time.sleep(4)  # the land around the start loads again
            f = self.w.next(5)
            if f is not None and not f.dead and math.dist(f.pos[:2], spot[:2]) < 3:
                break
        else:
            raise SystemExit("could not get back to the start")
        first = self.line[min(8, len(self.line) - 1)]
        ang = pe.heading(first[0] - self.start[0], first[1] - self.start[1]) + off
        self.w.send(sub=[float(v) for v in self.goal], look=[math.sin(ang), math.cos(ang)])  # fmt: skip
        time.sleep(1.0)

    def run(self, player, seconds: float, drive=None, keep: list | None = None, teacher=None, goal=None,
            lost_m: float | None = None) -> dict:  # fmt: skip
        """One walk. `drive(t, frame, own, teacher)` may choose who steers (training only)."""
        teacher, goal = teacher or LineTeacher(self.line), goal or self.goal
        past, t0, f = deque(maxlen=BACK + 1), time.time(), None
        track, res = [], "time"
        while (t := time.time() - t0) < seconds:
            f = self.w.next(5)
            if f is None:
                res = "window gone"
                break
            if f.dead:
                res = "dead"
                break
            track.append([round(v, 1) for v in f.pos])
            if math.dist(f.pos[:2], goal[:2]) < NEAR:
                res = "arrived"
                break
            if hopeless(f.pos, goal, seconds - t):
                res = "too far"
                break
            if lost_m is not None and off_line(f.pos, self.line) > lost_m:
                res = "lost"  # practice only: saves the time until the limit
                break
            if lost_m is not None and len(track) > 250 and math.dist(track[-1][:2], track[-250][:2]) < 5:  # fmt: skip
                res = "stuck"  # practice only: 25 seconds on one spot
                break
            past.append(f.picture)
            act = player(past) if player else None
            if drive is not None:
                want = teacher.act(f)
                if keep is not None and want is not None:
                    keep.append((f.picture, len(track) - 1, want.w, want.jump, want.yaw / pe.TURN_MAX))  # fmt: skip
                act = drive(t, f, act, want)
            self.w.send(w=bool(act[0]), jump=bool(act[1]), yaw=float(act[2]))
        self.w.send(w=False, jump=False)
        left = round(math.dist(track[-1][:2], goal[:2])) if track else None
        return {"arrived": res == "arrived", "end": res, "s": round(time.time() - t0, 1), "left_m": left,
                "track": track[::5]}  # fmt: skip


def film_home(seed: int) -> Path:
    """The same game settings in a normal 16:9 window, without the first-start button, hints and chat box."""
    old, new = Path(f"H:/botmmo/pilot-user-{seed}"), Path(f"H:/botmmo/pilot-user-{seed}-film")  # fmt: skip
    shutil.copytree(old / "voxygen", new / "voxygen", dirs_exist_ok=True)
    cfg = new / "voxygen" / "settings.ron"
    s = cfg.read_text(encoding="utf-8")
    for a, b in ((r"(fullscreen: \(\s*enabled: )true", r"\1false"), (r"intro_show: \w+", "intro_show: Never"),
                 (r"chat_opacity: [\d.]+", "chat_opacity: 0.0"), (r"toggle_hotkey_hints: true", "toggle_hotkey_hints: false")):  # fmt: skip
        s = re.sub(a, b, s)
    cfg.write_text(s, encoding="utf-8")
    prof = new / "voxygen" / "profile.ron"
    if prof.exists():
        prof.write_text(re.sub(r"disabled: false", "disabled: true", prof.read_text(encoding="utf-8")), encoding="utf-8")  # fmt: skip
    return new


@contextlib.contextmanager
def world(route: dict, work: Path, port: int = 14240, show: bool = False):
    gentle.check_size(worlds=1, players=1)
    seed = route["seed"]
    server = q.Server(
        seed, port, Path("H:/botmmo/vel-worlds") / f"w{seed}", helper="looker"
    )
    try:
        with pe.Window(port, "looker", film_home(seed) if show else Path(f"H:/botmmo/pilot-user-{seed}"), work / "client.log", show) as w:  # fmt: skip
            if pe.wait_until_in_game(w, 90) is None:
                raise SystemExit("the window did not get into the game")
            time.sleep(6)
            yield Walker(w, route)
    finally:
        server.close()


def pushed(rng: random.Random, every: tuple = (3, 7)):
    """The teacher drives, but now and then the mouse is pushed aside for up to a second: the way back is learned."""
    state = {"until": 0.0, "next": rng.uniform(2, 5), "turn": 0.0}

    def drive(t, f, own, want):
        if t > state["next"]:
            state.update(until=t + rng.uniform(0.3, 1.0), next=t + rng.uniform(*every),
                         turn=rng.choice((-1, 1)) * rng.uniform(0.05, 0.2))  # fmt: skip
        if want is None:
            return (False, False, 0.0)
        return (want.w, want.jump, state["turn"] if t < state["until"] else want.yaw)

    return drive


def mostly_own(rng: random.Random, line):
    """The network drives; the teacher takes over for a moment now and then, and when it is far from the route."""
    state = {"teacher": False, "until": rng.uniform(4, 8)}

    def drive(t, f, own, want):
        d = off_line(f.pos, line)
        if t > state["until"]:
            state["teacher"] = not state["teacher"]
            state["until"] = t + (rng.uniform(1, 2.5) if state["teacher"] else rng.uniform(4, 9))  # fmt: skip
        if d > 15:
            state.update(teacher=True, until=t + 3)
        if state["teacher"] and want is not None:
            return (want.w, want.jump, want.yaw)
        return own

    return drive


def save_run(path: Path, keep: list) -> None:
    import numpy as np

    pics, at, w, j, y = zip(*keep)
    part = path.with_suffix(".part.npz")
    np.savez_compressed(part, pictures=np.stack(pics), at=np.array(at, np.int32), w=np.array(w, np.uint8),
                        jump=np.array(j, np.uint8), yaw=np.array(y, np.float32))  # fmt: skip
    part.replace(path)


def train(files: list, out: Path, epochs: int = 12, watch: bool = True) -> dict:
    """`watch=False`: learn from every run.

    The last run of every fifth is kept aside only to watch the learning; the walks choose the network."""
    import numpy as np
    import torch
    from torch.nn import functional as F

    torch.manual_seed(0)
    torch.set_num_threads(gentle.threads())
    pics, a, b, lab, val = [], [], [], [], []
    n = 0
    for k, f in enumerate(files):
        with np.load(f, allow_pickle=False) as z:
            p, at = z["pictures"], z["at"]
            y = np.stack([z["w"], z["jump"], z["yaw"]], 1).astype(np.float32)
        i = np.arange(len(p))
        # half a second back in the same walk; moments without a teacher step are missing, so look the number up
        prev = np.clip(np.searchsorted(at, at - BACK), 0, i)
        pics.append(p)
        a.append(prev + n)
        b.append(i + n)
        lab.append(y)
        val.append(np.full(len(p), watch and k % 5 == 4))
        n += len(p)
    pics, a, b = np.concatenate(pics), np.concatenate(a), np.concatenate(b)
    lab, val = torch.from_numpy(np.concatenate(lab)), np.concatenate(val)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    net = make_net().to(dev)
    opt = torch.optim.AdamW(net.parameters(), 6e-4, weight_decay=1e-3)
    tr, va = np.flatnonzero(~val), np.flatnonzero(val)
    if not len(va):
        va = tr[-200:]
    steps = epochs * max(1, len(tr) // 64)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)
    jumps = float(lab[tr, 1].mean())
    weight = torch.tensor(min(10.0, (1 - jumps) / max(jumps, 0.01)), device=dev)
    breathe = gentle.Breather()

    def batch(idx, noise):
        x = np.concatenate([pics[a[idx]], pics[b[idx]]], 3)
        x = torch.from_numpy(x).to(dev).permute(0, 3, 1, 2).float() / 127.5 - 1
        if noise:  # day light changes
            x = x * (0.7 + 0.6 * torch.rand(len(x), 1, 1, 1, device=dev)) + 0.2 * torch.randn(len(x), 1, 1, 1, device=dev)  # fmt: skip
        return x, lab[idx].to(dev)

    def loss(p, y):
        return (F.binary_cross_entropy_with_logits(p[:, 0], y[:, 0])
                + 0.3 * F.binary_cross_entropy_with_logits(p[:, 1], y[:, 1], pos_weight=weight)
                + 4 * F.smooth_l1_loss(p[:, 2], y[:, 2], beta=0.1))  # fmt: skip

    rng, hist = np.random.default_rng(0), []
    for _ in range(epochs):
        net.train()
        order = rng.permutation(tr)
        for i in range(0, max(1, len(order) - 63), 64):
            x, y = batch(order[i : i + 64], True)
            v = loss(net(x), y)
            opt.zero_grad()
            v.backward()
            opt.step()
            sched.step()
            breathe()
        net.eval()
        err, side, big = 0.0, 0, 0
        with torch.no_grad():
            for i in range(0, len(va), 128):
                x, y = batch(va[i : i + 128], False)
                p = net(x)[:, 2].clamp(-1, 1)
                err += float((p - y[:, 2]).abs().sum())
                m = y[:, 2].abs() > 0.2
                side += int(((p > 0) == (y[:, 2] > 0))[m].sum())
                big += int(m.sum())
        hist.append({"turn_error": round(err / len(va), 3), "right_side": round(side / max(1, big), 3)})  # fmt: skip
    torch.save(net.state_dict(), out)
    return {"pictures": n, "last": hist[-1], "first": hist[0]}


class Lesson:
    def __init__(self, work: Path, route: dict | None = None):
        self.work = Path(work)
        (self.work / "runs").mkdir(parents=True, exist_ok=True)
        self.file = self.work / "state.json"
        self.state = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}  # fmt: skip
        self.route = route

    def save(self) -> None:
        part = self.file.with_suffix(".part")
        part.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        part.replace(self.file)

    def say(self, **k) -> None:
        line = json.dumps({"t": time.strftime("%H:%M:%S"), **k})
        print(line, flush=True)
        with open(self.work / "log.jsonl", "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def measure(
        self, walks: int = 3, timed: tuple | None = (30, 120), tries: int = 10
    ) -> None:
        """One good walk by the game's path finder gives the line; then the teacher must walk it every time."""
        if "teacher_s" in self.state:
            return

        def follow(t, f, own, a):
            return (a.w, a.jump, a.yaw) if a else (False, False, 0.0)

        with world(self.route, self.work) as w:
            for _ in range(tries):
                w.place((0, 0, 0))
                walked = []
                for spot in [*self.route.get("via", []), self.route["goal"]]:
                    w.w.send(sub=[float(v) for v in spot])
                    r = w.run(None, 75, follow, teacher=pe.Teacher(), goal=spot)
                    self.say(path_finder=r["end"], s=r["s"], left_m=r["left_m"])
                    walked += r["track"]
                    if not r["arrived"]:
                        break
                if r["arrived"]:
                    break
            else:
                raise SystemExit("no way found on this route: choose another")
            line = w.line = [*walked, list(self.route["goal"])]
            line[-1][2] = line[-2][2]
            if comes_back(line):
                raise SystemExit("the way comes back to a place where it already was: choose another")  # fmt: skip
            took = []
            for _ in range(walks):
                w.place((0, 0, 0))
                t = w.run(None, 300, follow)
                self.say(teacher=t["end"], s=t["s"], left_m=t["left_m"])
                took.append(t["s"] if t["arrived"] else None)
        if timed is None:
            took = [s for s in took if s] or [None]  # only a time limit is needed
        if None in took:
            raise SystemExit(
                "the teacher cannot walk this route every time: choose another"
            )
        if timed and not timed[0] <= statistics.median(took) <= timed[1]:
            raise SystemExit(f"{took} s: the rule asks for {timed} s, choose another")
        self.state.update(teacher_s=statistics.median(took), line=line)
        self.save()

    def record(self, name: str, model: Path | None, walks: int, seed: int, every: tuple = (3, 7)) -> None:  # fmt: skip
        todo = [k for k in range(walks) if not (self.work / "runs" / f"{name}-{k:02}.npz").exists()]  # fmt: skip
        if not todo:
            return
        self.route["line"] = self.state["line"]
        places = starts(seed, walks)
        player = NetPlayer(model) if model else None
        with world(self.route, self.work) as w:
            for k in todo:
                check_pc()
                rng, keep = random.Random(seed * 1000 + k), []
                w.place(places[k])
                drive = (
                    mostly_own(rng, self.state["line"]) if model else pushed(rng, every)
                )
                r = w.run(player, 3 * self.state["teacher_s"], drive, keep)
                self.say(recorded=f"{name}-{k:02}", end=r["end"], s=r["s"], pictures=len(keep))  # fmt: skip
                if len(keep) > 50:
                    save_run(self.work / "runs" / f"{name}-{k:02}.npz", keep)

    def test(self, players: dict, seed: int, n: int, note, lost_m: float | None = None, played: dict | None = None) -> dict:  # fmt: skip
        """Every player on every start; nobody helps. Runs that end in a fault stay "not arrived". `played`: results
        (player, start) from before an interruption; they are kept and not played again."""
        self.route["line"] = self.state["line"]
        places, won = starts(seed, n), {k: 0 for k in players}
        todo = []
        for i, place in enumerate(places):
            for name in players:
                if (name, i) in (played or {}):
                    won[name] += played[name, i]
                else:
                    todo.append((i, place, name))
        while todo:
            with world(self.route, self.work) as w:
                while todo:
                    i, place, name = todo[0]
                    check_pc()
                    w.place(place)
                    r = w.run(players[name], 2 * self.state["teacher_s"], lost_m=lost_m)
                    todo.pop(0)
                    won[name] += r["arrived"]
                    note({"player": name, "start": i, **r})
                    if r["end"] == "window gone":
                        break  # a new window for the next walk
        return won

    def find_fixed_turn(self, lost_m: float | None = None) -> None:
        """The best single turn, on practice starts only."""
        if "fixed" in self.state:
            return
        turns = {f"{t:+.3f}": fixed(t) for t in (-0.02, -0.01, -0.004, 0.004, 0.01, 0.02)}  # fmt: skip
        far = {k: [] for k in turns}
        won = self.test(turns, PRACTICE_SEED, 3, lambda r: far[r["player"]].append(r["left_m"] or 999), lost_m)  # fmt: skip
        best = max(turns, key=lambda k: (won[k], -statistics.mean(far[k])))
        self.state["fixed"] = float(best)
        self.save()
        self.say(best_fixed_turn=best, arrived=won[best])


def learn(a) -> int:
    route = json.loads(Path(a.route).read_text(encoding="utf-8"))
    le = Lesson(a.work, route)
    gentle.begin("the picture-walk lesson")
    le.measure()
    le.record("r0", None, a.walks, 1)
    scores = le.state.setdefault("practice", {})
    for n in range(1, a.rounds + 1):
        model = le.work / f"round{n}.pt"
        if not model.exists():
            check_pc()
            files = sorted((le.work / "runs").glob("r*-??.npz"))
            files = [f for f in files if int(f.name[1 : f.name.index("-")]) < n]
            tmp = model.with_suffix(".tmp")
            le.say(round=n, runs=len(files), **train(files, tmp))
            tmp.replace(model)
        if str(n) not in scores:
            won = le.test({"net": NetPlayer(model)}, PRACTICE_SEED, a.tests,
                          lambda r: le.say(practice=n, **{k: r[k] for k in ("start", "end", "s", "left_m")}))  # fmt: skip
            scores[str(n)] = won["net"]
            le.save()
            le.say(round=n, practice=f"{won['net']} of {a.tests}")
        if scores[str(n)] >= 0.9 * a.tests:
            break
        if n < a.rounds:
            le.record(f"r{n}", model, a.walks, 1 + n)
    le.find_fixed_turn()
    le.say(done=scores)
    return 0


def dose(a) -> int:
    """How many walks are needed? The network learns from the first few walks only, more each time, and is tried."""
    le = Lesson(a.work, json.loads(Path(a.route).read_text(encoding="utf-8")))
    gentle.begin("how many walks are needed")
    le.measure(timed=(120, 300))
    amounts = [int(n) for n in a.amounts.split(",")]
    le.record(
        "r0", None, max(amounts), 1, every=tuple(float(x) for x in a.every.split("-"))
    )
    done = le.state.setdefault("dose", {})
    for n in amounts:
        model = le.work / f"walks{n}.pt"
        if not model.exists():
            check_pc()
            tmp = model.with_suffix(".tmp")
            files = [le.work / "runs" / f"r0-{k:02}.npz" for k in range(n)]
            le.say(walks=n, **train(files, tmp, watch=False))
            tmp.replace(model)
        if str(n) not in done:
            won = le.test({"net": NetPlayer(model)}, PRACTICE_SEED, a.tests,
                          lambda r, n=n: le.say(walks=n, **{k: r[k] for k in ("start", "end", "s", "left_m")}), 60)  # fmt: skip
            done[str(n)] = won["net"]
            le.save()
            le.say(walks=n, arrived=f"{won['net']} of {a.tests}")
    le.say(done=done)
    return 0


def along(line: list, k: int, metres: float) -> int:
    """The point of the line this far before (minus) or after point k."""
    step, left = (1 if metres > 0 else -1), abs(metres)
    while left > 0 and 0 <= k + step < len(line):
        left -= math.dist(line[k][:2], line[k + step][:2])
        k += step
    return k


def trouble(tracks: list, line: list, most: int = 3) -> list:
    """Where failed walks ended or left the way: points of the line, at most `most`, 25 m apart, most failures first."""
    spots = []
    for track in tracks:
        on = [p for p in track if off_line(p, line) < 6] or track[:1]
        k = min(range(len(line)), key=lambda i: math.dist(line[i][:2], on[-1][:2]))
        near = next((s for s in spots if math.dist(line[s[1]][:2], line[k][:2]) < 25), None)  # fmt: skip
        if near:
            near[0] += 1
        else:
            spots.append([1, k])
    return [k for _, k in sorted(spots, key=lambda s: -s[0])[:most]]


def survey(a) -> int:
    """The first of eight directions with a way of six pieces of 140 m that only goes forward (lesson 5)."""
    base = json.loads(Path(a.route).read_text(encoding="utf-8"))
    gentle.begin("looking for a longer way")
    for ang in (135, 180, 0, 90, 225, 45, 270, 315):  # degrees from north, clockwise
        x, y, z = base["start"]
        dx, dy = math.sin(math.radians(ang)), math.cos(math.radians(ang))
        spots = [[x + 140 * k * dx, y + 140 * k * dy, z] for k in range(1, 7)]
        route = {"seed": base["seed"], "start": base["start"], "via": spots[:-1], "goal": spots[-1], "safe": True}  # fmt: skip
        le = Lesson(Path(a.work) / f"way{ang}", route)
        check_pc()
        try:
            le.measure(timed=(60, 150), tries=2)
        except SystemExit as why:
            print(json.dumps({"direction": ang, "no": str(why)}), flush=True)
            if "stopped" in str(why):
                raise
            continue
        (Path(a.work) / "route.json").write_text(json.dumps(route), encoding="utf-8")
        (Path(a.work) / "state.json").write_text(json.dumps(le.state), encoding="utf-8")
        print(json.dumps({"direction": ang, "teacher_s": le.state["teacher_s"]}), flush=True)  # fmt: skip
        return 0
    raise SystemExit("no way found in eight directions")


def patch(a) -> int:
    """Learn, try, and record short extra walks only where it failed; then again (lesson 4)."""
    le = Lesson(a.work, json.loads(Path(a.route).read_text(encoding="utf-8")))
    gentle.begin("extra walks where it fails")
    if comes_back(le.state["line"]):
        raise SystemExit(
            "this way comes back to itself: it cannot be learned from pictures"
        )
    done, line = le.state.setdefault("patch", {}), le.state["line"]
    le.record("r0", None, 8, 1, (3, 7))
    le.route["line"] = line
    for n in range(a.rounds + 1):
        model = le.work / f"patch{n}.pt"
        if not model.exists():
            check_pc()
            files = sorted((le.work / "runs").glob("r0-??.npz"))
            files += sorted(f for f in (le.work / "runs").glob("x*.npz") if int(f.name[1 : f.name.index("-")]) <= n)  # fmt: skip
            tmp = model.with_suffix(".tmp")
            le.say(patch=n, files=len(files), **train(files, tmp, watch=False))
            tmp.replace(model)
        if str(n) not in done:
            bad = []

            def note(r, n=n, bad=bad):
                le.say(patch=n, **{k: r[k] for k in ("start", "end", "s", "left_m")})
                if not r["arrived"]:
                    bad.append(r["track"])

            won = le.test({"net": NetPlayer(model)}, PRACTICE_SEED, a.tests, note, 60)
            done[str(n)] = {"won": won["net"], "spots": trouble(bad, line)}
            le.save()
            le.say(patch=n, arrived=f"{won['net']} of {a.tests}", spots=done[str(n)]["spots"])  # fmt: skip
        if done[str(n)]["won"] >= 5 or n == a.rounds:
            break
        todo = [(i, k, j) for i, k in enumerate(done[str(n)]["spots"]) for j in range(4)
                if not (le.work / "runs" / f"x{n + 1}-{i}{j}.npz").exists()]  # fmt: skip
        if todo:
            with world(le.route, le.work) as w:
                for i, k, j in todo:
                    check_pc()
                    first, last = along(line, k, -20), along(line, k, 40)
                    w.start, w.line = line[first], line[first:]
                    rng, keep = random.Random(100 * n + 10 * i + j), []
                    w.place(starts(300 + 10 * n + i, 4)[j])
                    r = w.run(None, 45, pushed(rng), keep, goal=line[last])
                    le.say(extra=f"x{n + 1}-{i}{j}", end=r["end"], s=r["s"], pictures=len(keep))  # fmt: skip
                    if (
                        r["arrived"] and len(keep) > 20
                    ):  # only walks that show the way through
                        save_run(le.work / "runs" / f"x{n + 1}-{i}{j}.npz", keep)
    le.say(done={k: v["won"] for k, v in done.items()})
    return 0


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def freeze(a) -> int:
    le = Lesson(a.work)
    if "final" in le.state:
        raise SystemExit("the final was played already: nothing to freeze")
    le.state["frozen"] = {"model": a.model, "sha256": sha(le.work / a.model)}
    le.save()
    print(json.dumps(le.state["frozen"]))
    return 0


def verdict(won: dict, rule: str = "short") -> dict:
    _, n, need, lead = RULES[rule]
    simple = max(won["hold W"], won["fixed turn"])
    return {
        "of": n,
        **won,
        "passed": won["net"] >= need and won["net"] - simple >= lead,
    }


def kept(rows: list) -> dict:
    """The walks of an interrupted final that count. A walk of ours that a fault ended stays "not arrived"; one of a
    simple player is played again, so that a fault never helps us."""
    return {(r["player"], r["start"]): r["arrived"] for r in rows
            if r["player"] == "net" or r["end"] != "window gone"}  # fmt: skip


def final(a) -> int:
    le = Lesson(a.work, json.loads(Path(a.route).read_text(encoding="utf-8")))
    if "passed" in le.state.get("final", {}):
        raise SystemExit("the final was played already; it is played once")
    fr = le.state.get("frozen")
    if not fr or sha(le.work / fr["model"]) != fr["sha256"]:
        raise SystemExit("freeze the network first; it must not change afterwards")
    tried = [*le.state.get("dose", {}).values(), *(v["won"] for v in le.state.get("patch", {}).values())]  # fmt: skip
    if a.rule == "long" and max(tried, default=0) < 5:
        raise SystemExit("the rule asks for 5 of 6 in practice first")
    gentle.begin("the picture-walk final test")
    le.find_fixed_turn(60)
    out, played = le.work / "final.jsonl", {}
    if (
        "final" in le.state
    ):  # interrupted: the finished walks count, the same frozen network plays the rest
        if le.state["final"]["sha256"] != fr["sha256"]:
            raise SystemExit("the network is not the one the final began with")
        played = kept([json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()])  # fmt: skip
        le.state["final"].setdefault("continued", []).append(time.strftime("%Y-%m-%d %H:%M"))  # fmt: skip
    else:
        le.state["final"] = {"started": time.strftime("%Y-%m-%d %H:%M"), **fr}
    le.save()

    def note(r):
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(r) + "\n")
        le.say(final=r["player"], start=r["start"], end=r["end"], s=r["s"])

    players = {"net": NetPlayer(le.work / fr["model"]), "hold W": fixed(0.0), "fixed turn": fixed(le.state["fixed"])}  # fmt: skip
    won = le.test(players, *RULES[a.rule][:2], note, played=played)
    le.state["final"].update(verdict(won, a.rule))
    le.save()
    le.say(**le.state["final"])
    return 0


def covered(player, box=None):
    """The same player with the whole picture black, or only a part (top, bottom, left, right) of it."""
    import numpy as np

    def play(frames):
        seen = []
        for p in (frames[0], frames[-1]):
            p = np.array(p)
            t, b, le, r = box or (0, 90, 0, 160)
            p[t:b, le:r] = 0
            seen.append(p)
        return player(seen)

    return play


def probe(a) -> int:
    """After the final, not part of the pass: what does the network really use, and does it work on another route?"""
    route = json.loads(Path(a.route).read_text(encoding="utf-8"))
    le = Lesson(a.work, route)
    if "passed" not in le.state.get("final", {}):
        raise SystemExit("first the final")
    gentle.begin("what the picture walker uses")
    net = NetPlayer(le.work / le.state["frozen"]["model"])
    out = le.state.setdefault("probe", {})
    if "covered" not in out:
        players = {"black picture": covered(net), "minimap covered": covered(net, (0, 26, 134, 160))}  # fmt: skip
        out["covered"] = {"of": 5, **le.test(players, PRACTICE_SEED, 5, lambda r: le.say(probe=r["player"], end=r["end"], s=r["s"], left_m=r["left_m"]))}  # fmt: skip
        le.save()
    if a.other and "unseen route" not in out:
        ot = Lesson(le.work / "other", json.loads(Path(a.other).read_text(encoding="utf-8")))  # fmt: skip
        ot.measure(timed=None)  # the time rule is for the route of the final
        won = ot.test({"net": net}, PRACTICE_SEED, 5, lambda r: le.say(probe="unseen route", end=r["end"], s=r["s"], left_m=r["left_m"]))  # fmt: skip
        out["unseen route"] = {"of": 5, "arrived": won["net"]}
        le.save()
    le.say(probe_done=out)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "what", choices=["learn", "dose", "patch", "survey", "freeze", "final", "probe"]
    )
    ap.add_argument("--route")
    ap.add_argument("--work", required=True)
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--walks", type=int, default=10)
    ap.add_argument("--tests", type=int, default=10)
    ap.add_argument("--model")
    ap.add_argument("--every", default="8-15", help="seconds between two pushes (dose)")
    ap.add_argument("--rule", choices=sorted(RULES), default="short")
    ap.add_argument(
        "--amounts", default="2,4,8", help="numbers of teacher walks (dose)"
    )
    ap.add_argument("--other", help="a route the network never saw (probe)")
    a = ap.parse_args(argv)
    return {
        "learn": learn,
        "freeze": freeze,
        "final": final,
        "probe": probe,
        "dose": dose,
        "patch": patch,
        "survey": survey,
    }[a.what](a)


if __name__ == "__main__":
    raise SystemExit(main())
