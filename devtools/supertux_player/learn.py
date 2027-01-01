"""SuperTux: a neural network learns to play by playing (reinforcement learning, PPO).

It earns points for getting closer to the finish and for the finish, and loses points for being lost.
Practice often starts at a place reached before, so late parts of a level get practised too.

    python -m devtools.supertux_player.learn train OUT.pt MINUTES [FROM.pt [LESSONS_FOLDER]]
    python -m devtools.supertux_player.learn copy LESSONS_FOLDER OUT.pt MINUTES [FROM.pt]
    python -m devtools.supertux_player.learn test MODEL.pt check
"""

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch
from torch import nn

from .build import ROOT
from .levels import levels
from .world import COLS, MOVES, ROWS, World

PATIENCE = 16 * 10  # choices without new ground before a try ends
BITS = (1, 2, 4, 8, 16, 32, 64, 128)
FOES = 4
PLAIN = 9 + 5 * FOES
NUMBERS = PLAIN + len(MOVES)


class Player(nn.Module):
    def __init__(self):
        super().__init__()
        self.eyes = nn.Sequential(
            nn.Conv2d(10, 32, 3, padding=1), nn.ReLU(), nn.Conv2d(32, 32, 3, stride=2, padding=1),
            nn.ReLU(), nn.Conv2d(32, 32, 3, stride=2, padding=1), nn.ReLU(), nn.Flatten(),
        )  # fmt: skip
        self.mind = nn.Sequential(nn.Linear(32 * 5 * 6 + NUMBERS, 256), nn.ReLU())
        self.move, self.worth = nn.Linear(256, len(MOVES)), nn.Linear(256, 1)
        nn.init.orthogonal_(self.move.weight, 0.01)
        nn.init.zeros_(self.move.bias)
        with torch.no_grad():
            self.move.bias[2] = self.move.bias[4] = 1.0  # first idea: run right, jump sometimes

    def hidden(self, seen, numbers):
        bits = torch.tensor(BITS, dtype=torch.uint8)[None, :, None, None]
        speed = seen[:, 1:].to(torch.int8).float() / 32
        planes = torch.cat([((seen[:, :1] & bits) > 0).float(), speed], 1)
        return self.mind(torch.cat([self.eyes(planes), numbers], 1))

    def forward(self, seen, numbers):
        x = self.hidden(seen, numbers)
        return self.move(x), self.worth(x)[:, 0]


def numbers(f, last):
    row = np.zeros(NUMBERS, np.float32)
    row[:9] = (
        f["vx"] / 320, f["vy"] / 600, f["ground"], f["big"], f["swim"], f["fx"], f["fy"],
        float(f["x"] > f["goal"]), 1.0,
    )  # fmt: skip
    row[9:PLAIN] = f["foes"][:FOES, :5].ravel() * np.tile([0.1, 0.1, 0.3, 0.3, 1.0], FOES)
    np.clip(row, -4, 4, out=row)
    row[PLAIN + last] = 1
    return row


class Try:
    """One player in one level."""

    def __init__(self, names, rng, places=None):
        self.world, self.names, self.rng, self.places = World(), names, rng, places
        self.end, self.left = None, 0  # tries left in this level before the next one is loaded
        self.restart()

    def restart(self, name=None, seed=None):
        fixed = name is not None
        if fixed or self.left <= 0 or self.end == "broken":
            self.name, self.left = name or self.names[self.rng.integers(len(self.names))], 0
        spots = (self.places or {}).get(self.name)
        at = spots[self.rng.integers(len(spots))] if spots and self.rng.random() < 0.5 else (0, 0)
        seed = int(self.rng.integers(1 << 30)) if seed is None else seed
        for _ in range(3):
            try:
                if fixed:
                    self.f, self.map = self.world.load(self.name, seed, at)
                    break
                if self.left > 0:
                    self.world.back()
                else:  # load once, then go back to this moment for the next tries
                    self.world.load(self.name, seed)
                    self.left = 8
                self.left -= 1
                self.world.save()
                self.f, self.map = self.world.again(seed, at)
                break
            except (RuntimeError, BrokenPipeError):  # the game itself stopped: open it again
                self.world.close()
                self.world, at, self.left = World(), (0, 0), 0
        self.last = 0
        self.start = self.best = self.f["to_go"]
        self.idle = self.steps = 0
        self.spots, self.end = [], None

    def see(self):
        return self.map, numbers(self.f, self.last)

    def act(self, move):
        """Returns points and whether the try is over."""
        self.last = move
        self.steps += 1
        try:
            f, self.map = self.world.act(MOVES[move])
        except (RuntimeError, BrokenPipeError):
            self.world.close()
            self.world, self.left = World(), 0
            self.end = "broken"
            return 0.0, True
        gain = self.best - f["to_go"]
        self.f = f
        pay = -0.01
        if gain > 0:
            self.best, self.idle = f["to_go"], 0
            pay += min(gain, 3) * 0.2
        else:
            self.idle += 1
        if f["ground"] and self.steps % 24 == 0:
            self.spots.append((round(f["x"] - 16), round(f["y"] - 34)))
        if f["state"] > 0:
            self.end = "finish"
            return pay + 10, True
        if f["state"] < 0:
            self.end = "lost"
            return pay - 3, True
        if self.idle > PATIENCE:
            self.end = "stuck"
            return pay - 1, True
        return pay, False


_tries = None


def play(job):
    """Several tries at once in this process, for a fixed number of choices each."""
    global _tries
    state, names, places, seed, count, steps = job
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    net = Player()
    net.load_state_dict(state)
    if _tries is None or len(_tries) != count:
        rng = np.random.default_rng(seed)
        _tries = [Try(names, rng, places) for _ in range(count)]
    for t in _tries:
        t.places = places
    shape = (steps, count)
    maps = np.zeros((*shape, 3, ROWS, COLS), np.uint8)
    nums = np.zeros((*shape, NUMBERS), np.float32)
    acts, pays = np.zeros(shape, np.int64), np.zeros(shape, np.float32)
    ends, logs = np.zeros(shape, bool), np.zeros(shape, np.float32)
    worth = np.zeros((steps + 1, count), np.float32)
    told = []
    with torch.no_grad():
        for k in range(steps + 1):
            seen = [t.see() for t in _tries]
            m, n = np.stack([s[0] for s in seen]), np.stack([s[1] for s in seen])
            logits, value = net(torch.from_numpy(m), torch.from_numpy(n))
            worth[k] = value.numpy()
            if k == steps:
                break
            pick = torch.distributions.Categorical(logits=logits)
            a = pick.sample()
            maps[k], nums[k], acts[k], logs[k] = m, n, a.numpy(), pick.log_prob(a).numpy()
            for j, t in enumerate(_tries):
                pays[k, j], ends[k, j] = t.act(int(a[j]))
                if ends[k, j]:
                    # a place counts only if Tux lived on for a while after it
                    good = t.spots[:-2] if t.end == "lost" else t.spots
                    told.append((t.name, t.end, t.start - t.best, good))
                    t.restart()
    gain, run = np.zeros(shape, np.float32), np.zeros(count, np.float32)
    for k in range(steps - 1, -1, -1):
        on = 1.0 - ends[k]
        run = pays[k] + 0.99 * worth[k + 1] * on - worth[k] + 0.99 * 0.95 * on * run
        gain[k] = run
    flat = [v.reshape(steps * count, *v.shape[2:]) for v in (maps, nums, acts, logs, gain)]
    return (*flat, (gain + worth[:-1]).reshape(-1), told)


def one_game(job):
    """One honest game from the start: how far, and did it finish?"""
    state, name, seed = job
    torch.set_num_threads(1)
    net = Player()
    net.load_state_dict(state)
    t = Try([name], np.random.default_rng(seed))
    t.restart(name, seed)
    over = False
    with torch.no_grad():
        while not over and t.steps < 16 * 240:
            m, n = t.see()
            logits, _ = net(torch.from_numpy(m)[None], torch.from_numpy(n)[None])
            _, over = t.act(int(logits[0].argmax()))
    t.world.close()
    way = 1 - t.best / max(1.0, t.start)
    end = t.end or "time"
    return dict(level=name, end=end, way=1.0 if end == "finish" else round(min(way, 1), 3), seconds=round(t.steps / 16, 1))


def test(pool, state, part, seed=11):
    return list(pool.map(one_game, [(state, n, seed) for n in levels(part)]))


def line(games):
    done = sum(g["end"] == "finish" for g in games)
    return f"finished {done}/{len(games)}, mean way {np.mean([g['way'] for g in games]):.3f}"


def lesson(file):
    """Play one of the teacher's games again and write down what Tux saw and what it did."""
    game = json.loads(open(file).read())
    moves = game["moves"]
    if game["end"] != "finish":
        moves = moves[: max(0, len(moves) - 32)]  # the end of an unfinished game may be a trap
    if len(moves) < 40:
        return None
    t = Try([game["level"]], np.random.default_rng(0))
    t.restart(game["level"], game["seed"])
    maps, nums = [], []
    for move in moves:
        m, n = t.see()
        maps.append(m)
        nums.append(n)
        t.last = move
        t.f, t.map = t.world.act(MOVES[move])
    t.world.close()
    return np.stack(maps), np.stack(nums), np.array(moves)


def copy(pool, folder, out, minutes, start=None):
    """The network learns to do what the teacher did, from what it sees itself."""
    from pathlib import Path

    got = [g for g in pool.map(lesson, sorted(map(str, Path(folder).glob("*.json")))) if g]
    m, n, a = (torch.from_numpy(np.concatenate([g[i] for g in got])) for i in range(3))
    print(len(got), "games,", len(m), "moments", flush=True)
    torch.manual_seed(1)
    torch.set_num_threads(4)
    net = Player()
    if start:
        net.load_state_dict(torch.load(start, weights_only=True))
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=0.01)
    begin, best, passed = time.time(), -1.0, 0
    while time.time() - begin < 60 * minutes:
        right = 0
        for p in torch.randperm(len(m)).split(512):
            keep = torch.ones(len(p), NUMBERS)
            keep[torch.rand(len(p)) < 0.5, PLAIN:] = 0  # not just "the same as before"
            logits, _ = net(m[p], n[p] * keep)
            loss = nn.functional.cross_entropy(logits, a[p], label_smoothing=0.05)
            opt.zero_grad()
            loss.backward()
            opt.step()
            right += (logits.argmax(1) == a[p]).sum().item()
        passed += 1
        if passed % 5 == 0:
            games = test(pool, net.state_dict(), "check")
            print(passed, f"{(time.time() - begin) / 60:.1f} min, same move {right / len(m):.2f}, check:", line(games), flush=True)
            score = float(np.mean([g["way"] + (g["end"] == "finish") for g in games]))
            if score > best:
                best = score
                torch.save(net.state_dict(), out)


def stops(file):
    """Places on the ground along one of the teacher's games: good spots to start practice."""
    game = json.loads(open(file).read())
    world, found = World(), []
    world.load(game["level"], game["seed"])
    for k, move in enumerate(game["moves"][: None if game["end"] == "finish" else -32]):
        f, _ = world.act(MOVES[move])
        if k % 16 == 15 and f["ground"] and not f["state"]:
            found.append((round(f["x"] - 16), round(f["y"] - 34)))
    world.close()
    return game["level"], found


def train(pool, out, minutes, start=None, folder=None, workers=4, count=16, steps=128):
    torch.manual_seed(5)
    net = Player()
    if start:
        net.load_state_dict(torch.load(start, weights_only=True))
    opt = torch.optim.Adam(net.parameters(), 2e-4 if start else 3e-4, eps=1e-5)
    first = torch.optim.Adam(net.worth.parameters(), 1e-3)
    begin, checked, r, total, best = time.time(), time.time(), 0, 0, -1.0
    # 84 levels are far too few to learn from (arXiv 2611.16175): thousands of made ones help
    made = tuple(f"made/{f.stem}" for f in sorted((ROOT / "made/made").glob("*.stl")))
    names, places, known, ends = made + levels("practice") * max(1, len(made) // 1500), {}, {}, []
    print(len(made), "made levels and", len(levels("practice")), "original ones", flush=True)
    if folder:
        from pathlib import Path

        for name, found in pool.map(stops, sorted(map(str, Path(folder).glob("*.json")))):
            known[name] = known.get(name, []) + found
        places = {k: list(v) for k, v in known.items()}
    while time.time() - begin < 60 * minutes:
        torch.set_num_threads(1)
        state = {k: v.detach().clone() for k, v in net.state_dict().items()}
        jobs = [(state, names, places, 31 * r + w, count, steps) for w in range(workers)]
        got = list(pool.map(play, jobs))
        m, n, a, old, adv, goal = (
            torch.from_numpy(np.concatenate([g[i] for g in got])) for i in range(6)
        )
        for g in got:
            for name, end, way, spots in g[6]:
                ends.append((end, way))
                k = len(known.get(name, []))
                mine = places.get(name, [])
                places[name] = mine[:k] + (mine[k:] + spots)[-4 if name.startswith("made/") else -40 :]
        total += len(m)
        torch.set_num_threads(4)
        adv = (adv - adv.mean()) / (adv.std() + 1e-6)
        if start and r < 12:
            # a copied player has no feeling yet for what a place is worth: learn that first
            for _ in range(6):
                for p in torch.randperm(len(m)).split(1024):
                    with torch.no_grad():
                        hidden = net.hidden(m[p], n[p])
                    loss = nn.functional.smooth_l1_loss(net.worth(hidden)[:, 0], goal[p])
                    first.zero_grad()
                    loss.backward()
                    first.step()
        for _ in range(0 if start and r < 12 else 2):
            for p in torch.randperm(len(m)).split(1024):
                logits, value = net(m[p], n[p])
                pick = torch.distributions.Categorical(logits=logits)
                ratio = (pick.log_prob(a[p]) - old[p]).exp()
                loss = -torch.min(ratio * adv[p], ratio.clamp(0.8, 1.2) * adv[p]).mean()
                loss = loss + 0.5 * nn.functional.smooth_l1_loss(value, goal[p])
                loss = loss - 0.01 * pick.entropy().mean()
                opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), 0.5)
                opt.step()
        r += 1
        if time.time() - checked > 300 or r == 2:
            checked = time.time()
            games = test(pool, net.state_dict(), "check")
            last = ends[-600:]
            share = {e: round(sum(x[0] == e for x in last) / len(last), 2) for e in ("finish", "lost", "stuck", "broken")} if last else {}
            print(r, f"{total / 1e6:.2f}M choices, {(time.time() - begin) / 60:.0f} min, practice {share},",
                  f"places {sum(map(len, places.values()))}, check:", line(games), flush=True)  # fmt: skip
            torch.save(net.state_dict(), str(out).replace(".pt", "-last.pt"))
            score = np.mean([g["way"] for g in games]) + np.mean([g["end"] == "finish" for g in games])
            if score > best:
                best = score
                torch.save(net.state_dict(), out)


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        if sys.argv[1] == "train":
            train(pool, sys.argv[2], float(sys.argv[3]), *sys.argv[4:6])
        elif sys.argv[1] == "copy":
            copy(pool, sys.argv[2], sys.argv[3], float(sys.argv[4]), (sys.argv + [None])[5])
        elif sys.argv[1] == "test" and sys.argv[3] in ("practice", "check"):
            games = test(pool, torch.load(sys.argv[2], weights_only=True), sys.argv[3])
            print(line(games))
            for g in games:
                print(json.dumps(g))
