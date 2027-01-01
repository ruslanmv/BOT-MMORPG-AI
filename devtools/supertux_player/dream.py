"""SuperTux: a network learns how the game moves, and the AI thinks ahead in its own head.

1. watch: players of all kinds run around in practice levels; each moment and the next one are kept.
2. learn: a small network (the "dream") learns from them what happens next: where Tux lands, how fast he is,
   whether he is lost.
3. play: before each move the AI imagines about a hundred short futures in its dream and takes the best. It uses only
   what Tux has seen so far (its own map of the level), never the real game's future and never where the finish is.

    python -m devtools.supertux_player.dream watch OUT.npz MINUTES PLAYER.pt [DREAM.pt]
    python -m devtools.supertux_player.dream learn DATA.npz[,MORE.npz] OUT.pt MINUTES
    python -m devtools.supertux_player.dream test DREAM.pt check
"""

import heapq
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch
from torch import nn

from .build import ROOT
from .learn import Player, Try, line
from .levels import levels
from .search import idea
from .world import COLS, JUMP, MOVES, ROWS

# for the comparison in docs/supertux-paper-plan.md: switch off one built-in law at a time (touch, walls, holes)
OFF = frozenset(os.environ.get("TUX_WITHOUT", "").split(","))
SEED = int(os.environ.get("TUX_SEED", "3"))
THREADS = int(os.environ.get("TUX_THREADS", 4))  # for learning; more threads than free cores makes it many times slower
os.environ["TUX_PIT"] = "1"  # the bottom of the level is shown as danger

LEFT, ABOVE = 7, 9  # where Tux is in the picture (agent.cpp)
SOLID, PLATFORM, HURT, WATER, ENEMY, GOOD, BOX, GOAL = 1, 2, 4, 8, 16, 32, 64, 128
STILL = SOLID | PLATFORM | HURT | WATER | BOX
PH, PW = np.mgrid[-4:4, -3:4].reshape(2, -1)  # the blocks around Tux that decide what happens next
EACH, AREA = 7, np.mgrid[-3:4, -3:4].reshape(2, -1)  # what decides where an enemy goes next
NEAR, AHEAD, HIGH, WIDE = 3, 26, 400, 3000
BITS = np.array([SOLID, PLATFORM, HURT, WATER, BOX], np.uint8)
NUMS = 9 + 2 * len(MOVES) + EACH * NEAR
CARE = 3  # being lost is rare, so it counts this much more while learning
SPEED = np.array([320.0, 600.0], np.float32)


TOUCH = 6  # numbers about the touch with each near enemy
JUMPS, SPAN = torch.tensor([float(m & JUMP > 0) for m in MOVES]), torch.linspace(0, 1, 9)


def contact(nums):
    """Physics given to the network: will Tux and a near enemy touch during this choice, when, and from which side?

    Both fly on as they move now (Tux with gravity, or with the speed of a new jump); each is a box.
    """
    at = 9 + 2 * len(MOVES)
    f = nums[:, at:].view(len(nums), NEAR, EACH)
    jump = (nums[:, 9 + len(MOVES) : at] @ JUMPS) * (1 - nums[:, 9 : 9 + len(MOVES)] @ JUMPS) * nums[:, 2] > 0
    vy, air = torch.where(jump, -0.9, nums[:, 1]), ((nums[:, 2] == 0) & (nums[:, 4] == 0)) | jump
    dx = f[:, :, 0, None] + (f[:, :, 2, None] / 4 - nums[:, None, None, 0] * 0.625) * SPAN  # in blocks
    dy = f[:, :, 1, None] + (f[:, :, 3, None] / 4 - vy[:, None, None] * 1.172) * SPAN - 0.06 * air[:, None, None] * SPAN**2
    high = (f[:, :, 6] + 0.97) / 2
    gap = torch.maximum(dx.abs() - (f[:, :, 5, None] + 0.99) / 2, dy.abs() - high[:, :, None]).clamp(-1, 1.5)
    low, closest = gap.min(2)
    hit = gap < 0.03
    first = torch.where(hit.any(2), hit.float().argmax(2), closest)[:, :, None]
    dx, dy = dx.gather(2, first)[:, :, 0].clamp(-3, 3), dy.gather(2, first)[:, :, 0].clamp(-3, 3)
    above = ((dy - high) * 4).clamp(-4, 4)
    return torch.stack([low * 4, hit.any(2).float(), SPAN[first[:, :, 0]], dx, dy, above], 2).flatten(1)


class Dream(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(len(BITS) * len(PH) + NUMS + TOUCH * NEAR, 384), nn.ReLU(), nn.Linear(384, 256), nn.ReLU(),
            nn.Linear(256, 256), nn.ReLU(), nn.Linear(256, 7),
        )  # fmt: skip

    def forward(self, cells, nums):
        """Step sideways and down (blocks), new speed; then on the ground? lost? big?"""
        touch = contact(nums)
        if "touch" in OFF:
            touch = torch.zeros_like(touch)  # the network keeps its size, so the comparison is fair
        out = self.net(torch.cat([bits_of(cells), nums, touch], 1))
        if "inertia" in OFF:
            return out
        go = nums[:, :2] * torch.tensor([0.625, 1.172]), nums[:, :2], torch.zeros(len(nums), 3)
        return out + torch.cat(go, 1)


class Foes(nn.Module):
    """Where an enemy is after the next choice: step in blocks, new speed."""

    def __init__(self):
        super().__init__()
        self.kind = nn.Embedding(256, 8)
        self.net = nn.Sequential(
            nn.Linear(len(BITS) * AREA.shape[1] + 8 + 11, 128), nn.ReLU(), nn.Linear(128, 128), nn.ReLU(), nn.Linear(128, 4)
        )

    def forward(self, cells, nums, kind):
        out = self.net(torch.cat([bits_of(cells), nums, self.kind(kind)], 1))
        if "inertia" in OFF:
            return out
        return out + torch.cat([nums[:, :2] / 4, nums[:, :2]], 1)  # it goes on as it moves; only changes are learned


class Both(nn.Module):
    def __init__(self):
        super().__init__()
        self.tux, self.foes = Dream(), Foes()


def bits_of(cells):
    return ((cells[:, :, None] & torch.from_numpy(BITS)) > 0).flatten(1).float()


def foes_of(f):
    """Enemies: middle x and y (pixels), speed (pixels each choice), spiky, size (blocks), kind, number."""
    foes = f["foes"][np.abs(f["foes"][:, 0]) < 19].copy()
    foes[:, 0], foes[:, 1] = foes[:, 0] * 32 + f["x"], foes[:, 1] * 32 + f["y"] - 16
    foes[:, 2:4] *= 4
    return foes


def foe_nums(foes, x, y):
    """What the enemy network sees as numbers; x and y: where Tux is."""
    dx, dy = (x - foes[:, 0]) / 32, (y - 16 - foes[:, 1]) / 32
    return np.stack([foes[:, 2] / 8, foes[:, 3] / 8, foes[:, 4], foes[:, 5], foes[:, 6], foes[:, 0] / 32 % 1, foes[:, 1] / 32 % 1,
                     np.clip(dx / 8, -2, 2), np.clip(dy / 8, -2, 2), np.sign(dx), np.abs(dx) < 1.5], 1).astype(np.float32)  # fmt: skip


class Memory:
    """The level as the AI has seen it so far."""

    def __init__(self):
        self.map, self.seen = np.zeros((HIGH, WIDE), np.uint8), np.zeros((HIGH, WIDE), bool)
        self.right = 0

    def add(self, seen, x, y):
        c, r = int(np.floor(x / 32)) - LEFT, int(np.floor((y - 16) / 32)) - ABOVE
        cells = np.where(seen[0] & ENEMY, 0, seen[0] & (STILL | GOAL | GOOD))
        a, b = max(0, -r), max(0, -c)
        e, g = min(ROWS, HIGH - r), min(COLS, WIDE - c)
        if a < e and b < g:
            self.map[r + a : r + e, c + b : c + g] = cells[a:e, b:g]
            self.seen[r + a : r + e, c + b : c + g] = True
            self.right = max(self.right, c + g - 1)

    def around(self, x, y, what=(PH, PW)):
        r = np.clip(np.floor((y - 16) / 32).astype(np.int64)[:, None] + what[0], 0, HIGH - 1)
        c = np.clip(np.floor(x / 32).astype(np.int64)[:, None] + what[1], 0, WIDE - 1)
        return self.map[r, c]


def nums_of(x, y, vx, vy, ground, big, swim, last, move, foes, alive=None):
    """Numbers for many futures at once. foes: see foes_of."""
    n = len(x)
    out = np.zeros((n, NUMS), np.float32)
    out[:, 0], out[:, 1] = vx / SPEED[0], vy / SPEED[1]
    out[:, 2], out[:, 3], out[:, 4] = ground, big, swim
    out[:, 5], out[:, 6] = x / 32 % 1, y / 32 % 1
    out[:, 7], out[:, 8] = np.abs(vx) > 225, 1
    k = np.arange(n)
    out[k, 9 + last] = 1
    out[k, 9 + len(MOVES) + move] = 1
    part = out[:, 9 + 2 * len(MOVES) :]
    part[:, 0::EACH] = 4  # nobody near
    if len(foes):
        dx, dy = (foes[:, 0] - x[:, None]) / 32, (foes[:, 1] - (y[:, None] - 16)) / 32
        far = dx * dx + dy * dy
        if alive is not None:
            far = np.where(alive, far, 1e9)
        for i, f in enumerate(np.argsort(far, 1)[:, :NEAR].T):
            ok = far[k, f] < 16
            row = np.stack([dx[k, f], dy[k, f], foes[f, 2] / 8, foes[f, 3] / 8, foes[f, 4], foes[f, 5], foes[f, 6]], 1)
            part[ok, EACH * i : EACH * i + EACH] = row[ok]
    return out


def moment(f, seen, foes, last, move, g):
    """What the dream has to learn: this moment and this move, and what came of it."""
    x, y, vx, vy = (np.array([f[k]], np.float32) for k in ("x", "y", "vx", "vy"))
    nums = nums_of(x, y, vx, vy, f["ground"], f["big"], f["swim"], np.array([last]), np.array([move]), foes)[0]
    near = seen[0][ABOVE + PH, LEFT + PW]
    cells = np.where(near & ENEMY, 0, near & STILL).astype(np.uint8)
    step = np.array([(g["x"] - f["x"]) / 32, (g["y"] - f["y"]) / 32, g["vx"] / SPEED[0], g["vy"] / SPEED[1],
                     g["ground"], g["state"] < 0, g["big"]], np.float32)  # fmt: skip
    return [(cells, nums, step)] if abs(step[0]) < 2 and abs(step[1]) < 2 else []


def all_moves(t, rows):
    """Close to danger: try every move in a copy of the game and go back each time."""
    f, seen, foes = t.f, t.map.copy(), foes_of(t.f)
    for move in range(len(MOVES)):
        t.world.save()
        g, _ = t.world.act(MOVES[move])
        rows += moment(f, seen, foes, t.last, move, g)
        t.world.back()


def note(f, seen, foes, last, move, g, memory, rows, walks):
    """One moment for Tux, and every second time one for each enemy that is still there."""
    rows += moment(f, seen, foes, last, move, g)
    if len(foes) and g["state"] >= 0 and len(rows) % 2:
        new, area, see = foes_of(g), memory.around(foes[:, 0], foes[:, 1] + 16, AREA), foe_nums(foes, f["x"], f["y"])
        there = {int(n): k for k, n in enumerate(new[:, 8])}
        for k, foe in enumerate(foes):
            if (j := there.get(int(foe[8]))) is not None and np.abs(new[j, :2] - foe[:2]).max() < 64:
                go = np.r_[(new[j, :2] - foe[:2]) / 32, new[j, 2:4] / 8].astype(np.float32)
                walks.append((area[k] & STILL, see[k], np.int64(foe[7]), go))


def come_true(t, head, rows, walks):
    """Play what the thinker imagined in a copy of the game: its best plan and the best one that begins differently.

    The thinker picks the plans its dream is most wrong about in a good way (it sees no danger there), so these moments teach
    the dream more than moments from other players do."""
    first = head.plan[0]
    other = np.where(head.plans[:, 0] != first, head.points, -1e9).argmax()
    for plan in (head.plan, head.plans[other]):
        t.world.save()
        f, seen, last = t.f, t.map.copy(), t.last
        for move in plan:
            g, new = t.world.act(MOVES[int(move)])
            if f["state"] == 0:
                note(f, seen, foes_of(f), last, int(move), g, head.memory, rows, walks)
            if g["state"] != 0:
                break
            f, seen, last = g, new.copy(), int(move)
        t.world.back()


def watch(job):
    """Mixed players collect moments: the trained one, and random ideas that make many mistakes."""
    state, dream, names, seed, seconds = job
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    rng, net, until = np.random.default_rng(seed), Player().eval(), time.time() + seconds
    net.load_state_dict(state)
    places, rows, walks = {}, [], []
    head = Thinker(dream, seed) if dream else None
    memory = head.memory if head else Memory()
    t = Try(names, rng, places)
    plan, style = [], 0
    while time.time() < until:
        f, seen = t.f, t.map
        if not plan:
            style = rng.random()
            plan = idea(rng, t.last)[: int(rng.integers(8, 40))]
        if head and style < 0.85:  # the thinker itself: it learns from its own mistakes
            move = head.move(f, seen, t.last)
            plan.pop(0)
            if head.turn % 2:
                try:
                    come_true(t, head, rows, walks)
                except (RuntimeError, BrokenPipeError):
                    pass
        elif style < 0.4:
            with torch.inference_mode():
                m, n = t.see()
                logits, _ = net(torch.tensor(m)[None], torch.from_numpy(n)[None])
            move = int(torch.distributions.Categorical(logits=logits[0]).sample())
            plan.pop(0)
        else:
            move = plan.pop(0)
        last, close = t.last, f["foes"][0, :2]
        if np.abs(close).max() < 2.3 or (rng.random() < 0.3 and (seen[0][ABOVE - 1 : ABOVE + 3, LEFT - 1 : LEFT + 2] & HURT).any()):
            try:
                all_moves(t, rows)
            except (RuntimeError, BrokenPipeError):
                pass  # the game stopped; the next move starts a new one
        memory.add(seen, f["x"], f["y"])
        seen = seen.copy()
        _, over = t.act(move)
        g = t.f
        if t.end != "broken" and f["state"] == 0:
            note(f, seen, foes_of(f), last, move, g, memory, rows, walks)
        if over:
            places.setdefault(t.name, []).extend(t.spots[:-2])
            places[t.name] = places[t.name][-12:]
            plan = []
            t.restart()
            head = Thinker(dream, int(rng.integers(1 << 30))) if dream else None
            memory = head.memory if head else Memory()
    t.world.close()
    return [np.stack([r[k] for r in rows]) for k in range(3)] + [np.stack([r[k] for r in walks]) for k in range(4)]


def learn(file, out, total):
    """total: how many steps. Steps, not minutes, so that two versions learn equally much on a busy computer."""
    # "-FILE": an older recording, used for Tux only (its enemies were numbered differently)
    files = [(f[0] == "-", np.load(f.lstrip("-"))) for f in file.split(",")]
    d = {k: np.concatenate([f[k] for old, f in files if not (old and k in ("area", "see", "kind", "go"))]) for k in files[0][1].files}
    both = Both()
    follow(both.foes, *(torch.from_numpy(d[k]) for k in ("area", "see", "kind", "go")), total)
    cells, nums, step = (torch.from_numpy(d[k]) for k in ("cells", "nums", "step"))
    torch.manual_seed(SEED)
    torch.set_num_threads(THREADS)
    n = len(cells)
    held = n // 20  # the newest moments are never learned from
    net = both.tux
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-4)
    begin = time.time()
    lost, care = step[:, 5], torch.tensor([1.0, CARE, 1.0])
    print(n, "moments, lost in", f"{lost.mean():.4f}", flush=True)
    for k in range(1, total + 1):
        opt.param_groups[0]["lr"] = 2e-3 * (1 - k / total) + 2e-5
        p = torch.randint(n - held, (2048,))
        y = net(cells[p], nums[p])
        t = step[p]
        loss = nn.functional.smooth_l1_loss(y[:, :4], t[:, :4], beta=0.02) * 10
        loss = loss + nn.functional.binary_cross_entropy_with_logits(y[:, 4:], t[:, 4:], pos_weight=care)
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        if k % 2000 == 0:
            report(net, cells[-held:], nums[-held:], step[-held:], f"{(time.time() - begin) / 60:.1f} min, {k} steps:")
        if k % (total // 4) == 0 and k < total:  # for a curve: how good after how much learning
            torch.save(both.state_dict(), f"{out}.{k}")
    torch.save(both.state_dict(), out)
    report(net, cells[-held:], nums[-held:], step[-held:], "end:")


def follow(net, area, see, kind, go, total):
    """The enemies' half: where they walk, fly and jump."""
    torch.manual_seed(SEED + 1)
    torch.set_num_threads(THREADS)
    n = len(see)
    held, opt = n // 20, torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-4)
    for k in range(total):
        opt.param_groups[0]["lr"] = 2e-3 * (1 - k / total) + 2e-5
        p = torch.randint(n - held, (2048,))
        loss = nn.functional.smooth_l1_loss(net(area[p], see[p], kind[p]), go[p], beta=0.02)
        opt.zero_grad()
        loss.backward()
        opt.step()
    with torch.inference_mode():
        off = (net(area[-held:], see[-held:], kind[-held:]) - go[-held:])[:, :2].abs() * 32
        straight = (see[-held:, :2] / 4 - go[-held:, :2]).abs() * 32
    print(n, f"enemy steps: wrong by {off.mean():.2f} pixels (just going straight on: {straight.mean():.2f})", flush=True)


def report(net, cells, nums, step, text):
    with torch.inference_mode():
        y = torch.cat([net(c, n) for c, n in zip(cells.split(8192), nums.split(8192))])
    off = (y[:, :2] - step[:, :2]).abs() * 32
    lost, say = step[:, 5] > 0, y[:, 5] > 0
    early = say & lost
    print(text, f"wrong by {off[:, 0].mean():.2f} and {off[:, 1].mean():.2f} pixels (worst 1 in 100: {off.max(1)[0].quantile(0.99):.1f}),",
          f"ground right {((y[:, 4] > 0) == (step[:, 4] > 0)).float().mean():.3f},",
          f"lost: {early.sum() / max(1, lost.sum()):.2f} seen before, {(say & ~lost).sum() / max(1, say.sum()):.2f} false alarms", flush=True)  # fmt: skip


class Thinker:
    def __init__(self, state, seed=0, futures=96):
        both = Both().eval()
        self.net, self.foes, self.rng, self.many = both.tux, both.foes, np.random.default_rng(seed), futures
        both.load_state_dict(state)
        self.memory, self.plan, self.way, self.turn = Memory(), None, None, 0

    def route(self, x, y):
        """How far each block is from the end of what we know, on the AI's own map (Dijkstra)."""
        m = self.memory
        r, c = int((y - 16) // 32), int(x // 32)
        top, left = max(0, r - 24), max(0, c - 40)
        box = m.map[top : r + 25, left : m.right + 1]
        seen = m.seen[top : r + 25, left : m.right + 1]
        high, wide = box.shape
        cost = np.ones((high, wide), np.float32)
        floor = np.full(wide, 99)
        for k in range(high - 1, -1, -1):  # the air high above any floor is hard to reach
            floor = np.where(box[k] & (SOLID | PLATFORM | BOX), 0, floor + 1)
            cost[k] += np.where(floor > 5, 3, 0)
        cost[(box & HURT) > 0] = 15
        cost[((box & (SOLID | BOX)) > 0) & ((box & PLATFORM) == 0)] = 1e9  # a slope is both: Tux walks through its square
        cost[~seen] = 6
        far = np.full((high, wide), 1e6, np.float32)
        goal = np.argwhere(box & GOAL)
        self.goal = len(goal) > 0
        # a finish or a door in sight is best, but it may be out of reach: the edge of the known map counts too
        heap = [(0.0, int(a), int(b)) for a, b in goal]
        heap += [(30.0 if len(goal) else 0.0, k, wide - 1) for k in range(high) if cost[k, -1] < 1e8]
        for d, a, b in heap:
            far[a, b] = min(far[a, b], d)
        heapq.heapify(heap)
        while heap:
            d, a, b = heapq.heappop(heap)
            if d > far[a, b]:
                continue
            for p, q, w in ((a, b + 1, 1), (a, b - 1, 1), (a + 1, b, 1.3), (a - 1, b, 1)):
                if 0 <= p < high and 0 <= q < wide and cost[p, q] < 1e8 and d + cost[p, q] * w < far[p, q]:
                    far[p, q] = d + cost[p, q] * w
                    heapq.heappush(heap, (float(far[p, q]), p, q))
        self.way = far, top, left
        # is there something to stand on below? (danger or nothing known: no)
        land, now = np.zeros((high, wide), bool), np.zeros(wide, bool)
        for k in range(high - 1, -1, -1):
            now = np.where(box[k] & (SOLID | PLATFORM | BOX), True, np.where(box[k] & HURT, False, now))
            land[k] = now
        self.land = np.lib.stride_tricks.sliding_window_view(np.pad(land, ((0, 0), (2, 2))), 5, 1).any(2)

    def wall(self, x, y):
        if "walls" in OFF:
            return np.zeros(len(x), bool)
        m = self.memory.map[np.clip(y // 32, 0, HIGH - 1).astype(int), np.clip(x // 32, 0, WIDE - 1).astype(int)]
        return ((m & (SOLID | BOX)) > 0) & ((m & PLATFORM) == 0)

    def falls(self, x, y):
        if "holes" in OFF:
            return np.zeros(len(x), bool)
        _, top, left = self.way
        r, c = ((y - 16) // 32 - top).astype(int), (x // 32 - left).astype(int)
        # past the known edge it is thought to go on as it ends
        return (r >= self.land.shape[0]) | ~self.land[np.clip(r, 0, self.land.shape[0] - 1), np.clip(c, 0, self.land.shape[1] - 1)]

    def crowd(self, foes, f, steps):
        """Where the enemies will be after each choice. Tux is thought to run on as he does now."""
        out, x, y = [foes], f["x"], f["y"]
        for _ in range(steps):
            foes = foes.copy()
            if len(foes):
                cells = self.memory.around(foes[:, 0], foes[:, 1] + 16, AREA) & STILL
                go = self.foes(torch.from_numpy(cells), torch.from_numpy(foe_nums(foes, x, y)), torch.from_numpy(foes[:, 7]).long()).numpy()
                foes[:, :2] += go[:, :2] * 32
                foes[:, 2:4] = go[:, 2:] * 8
            x += f["vx"] / 16
            out.append(foes)
        return out

    def togo(self, x, y):
        far, top, left = self.way
        r, c = (y - 16) / 32 - top - 0.5, x / 32 - left - 0.5
        best = np.full(len(x), 1e6, np.float32)
        a, b = np.floor(r).astype(int), np.floor(c).astype(int)
        for p in (a, a + 1):
            for q in (b, b + 1):
                ok = (p >= 0) & (q >= 0) & (p < far.shape[0]) & (q < far.shape[1])
                v = np.where(ok, far[np.clip(p, 0, far.shape[0] - 1), np.clip(q, 0, far.shape[1] - 1)], 1e6)
                best = np.minimum(best, v + np.abs(p - r) + np.abs(q - c))
        past = c - (far.shape[1] - 1)  # beyond what we have seen
        return np.where(past > 0, (30 if self.goal else 0) - past, np.minimum(best, 2000))

    def ideas(self):
        plans = [[2] * AHEAD, [1] * AHEAD, [0] * AHEAD, [6] * AHEAD]
        for wait in (0, 2, 4, 7):
            for hold in (3, 6, 10):
                plans.append(([2] * wait + [4] * hold + [2] * AHEAD)[:AHEAD])
        if self.plan is not None:
            keep = list(self.plan[1:]) + [int(self.plan[-1])]
            plans.append(keep)
            for _ in range(24):  # small changes of the last good plan
                new, a = list(keep), int(self.rng.integers(AHEAD))
                new[a : a + int(self.rng.integers(1, 10))] = [int(self.rng.integers(len(MOVES)))] * 10
                plans.append(new[:AHEAD])
        while len(plans) < self.many:
            plans.append(idea(self.rng, 2)[:AHEAD])
        return np.array([p[:AHEAD] for p in plans])

    def imagine(self, f, foes, last, plans):
        n = len(plans)
        x, y, vx, vy = (np.full(n, f[k], np.float32) for k in ("x", "y", "vx", "vy"))
        ground, big, swim = (np.full(n, f[k], np.float32) for k in ("ground", "big", "swim"))
        last, safe = np.full(n, last), np.ones(n, np.float32)
        alive, crowd = np.ones((n, len(foes)), bool), self.crowd(foes, f, plans.shape[1])
        nearest, when = np.full(n, 1e9, np.float32), np.zeros(n)
        start = self.togo(x[:1], y[:1])[0]
        hold = np.full(n, start, np.float32)
        for k in range(plans.shape[1]):
            move, foes = plans[:, k], crowd[k]
            nums = nums_of(x, y, vx, vy, ground, big, swim, last, move, foes, alive)
            cells = self.memory.around(x, y) & STILL
            s = self.net(torch.from_numpy(cells), torch.from_numpy(nums)).numpy()
            risk = 1 / (1 + np.exp(np.minimum(50, -s[:, 5])))
            at = 9 + 2 * len(MOVES)
            near = np.flatnonzero(np.abs(nums[:, at]) + np.abs(nums[:, at + 1]) < 3)
            if len(near):  # a jump on an enemy has to work with a little bad luck too
                worse = nums[near]
                worse[:, at] -= 0.2 * np.sign(worse[:, at])
                worse[:, at + 1] -= 0.15
                more = self.net(torch.from_numpy(cells[near]), torch.from_numpy(worse)).numpy()[:, 5]
                risk[near] = np.maximum(risk[near], 1 / (1 + np.exp(np.minimum(50, -more))))
            down = vy > 0
            # one law is built in: nobody goes through a wall (small mistakes would add up to that)
            side = x + s[:, 0] * 32
            edge = side + np.where(s[:, 0] > 0, 15, -15)
            stop = self.wall(edge, y - 6) | self.wall(edge, y - 26)
            x, vx = np.where(stop, x, side), np.where(stop, 0, s[:, 2] * SPEED[0])
            fall = y + s[:, 1] * 32
            floor = (s[:, 1] > 0) & (self.wall(x - 12, fall - 2) | self.wall(x + 12, fall - 2))
            roof = (s[:, 1] < 0) & (self.wall(x - 10, fall - 28) | self.wall(x + 10, fall - 28))
            y = np.where(floor, np.floor((fall - 2) / 32) * 32, np.where(roof, y, fall)).astype(np.float32)
            vy = np.where(floor | roof, 0, s[:, 3] * SPEED[1]).astype(np.float32)
            x, vx = x.astype(np.float32), vx.astype(np.float32)
            if len(foes):  # jumped on: that enemy is gone in this future
                under = (np.abs(foes[:, 0] - x[:, None]) < 16 * foes[:, 5] + 24) & (np.abs(foes[:, 1] - 16 * foes[:, 6] - y[:, None]) < 28)
                alive &= ~(under & (down & (vy < -100))[:, None])
            ground, last = ((s[:, 4] > 0) | floor).astype(np.float32), move
            big = np.where(s[:, 6] > 0, big, 0)
            safe *= 1 - np.where(risk > 0.01, risk, 0)
            far, lost = self.togo(x, y), self.falls(x, y)
            far = np.where(lost, hold, np.minimum(far, start + 40))  # over a hole nothing counts until the other side
            hold = far
            better = (far < nearest - 0.05) & (safe > 0.6)
            nearest, when = np.where(better, far, nearest), np.where(better, k, when)
        end, nearest = hold, np.minimum(nearest, start)
        # where it ends counts, and a little how near it came; being lost is far worse than being slow
        air = np.where((ground == 0) & (vy > 250), 1.5, 0) + np.where((ground == 0) & self.falls(x, y), 12, 0)
        self.safe = safe
        return safe * (start - 0.7 * end - 0.3 * nearest + 20) - 0.02 * when - air - 25 * (1 - safe)

    def move(self, f, seen, last):
        self.memory.add(seen, f["x"], f["y"])
        if self.turn % 4 == 0 or self.way is None:
            self.route(f["x"], f["y"])
        self.turn += 1
        plans = self.ideas()
        with torch.inference_mode():
            points = self.imagine(f, foes_of(f), last, plans)
        self.plans, self.points = plans, points
        self.plan = plans[int(points.argmax())]
        self.sure = self.safe[int(points.argmax())]  # how sure it is to live through this plan
        return int(self.plan[0])


def one_game(job):
    state, name, seed, most = job
    torch.set_num_threads(1)
    begin, t, over = time.time(), Try([name], np.random.default_rng(seed)), False
    t.restart(name, seed)
    head = Thinker(state, seed)
    while not over and t.steps < 16 * 240 and time.time() - begin < most:
        _, over = t.act(head.move(t.f, t.map, t.last))
    t.world.close()
    way = 1 - t.best / max(1.0, t.start)
    end = t.end or "time"
    return dict(level=name, end=end, way=1.0 if end == "finish" else round(min(way, 1), 3), seconds=round(t.steps / 16, 1),
                ms=round((time.time() - begin) / max(1, t.steps) * 1000))  # fmt: skip


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "learn":
        learn(sys.argv[2], sys.argv[3], int(sys.argv[4]))
        raise SystemExit
    with ProcessPoolExecutor(4) as pool:
        if what == "watch":
            made = tuple(f"made/{f.stem}" for f in sorted((ROOT / "made/made").glob("*.stl")))
            names = made + levels("practice") * max(1, len(made) // 300)
            state = torch.load(sys.argv[4], weights_only=True)
            dream = torch.load(sys.argv[5], weights_only=True) if len(sys.argv) > 5 else None
            got = list(pool.map(watch, [(state, dream, names, 70 + w, 60 * float(sys.argv[3])) for w in range(4)]))
            parts = {k: np.concatenate([g[i] for g in got]) for i, k in enumerate(("cells", "nums", "step", "area", "see", "kind", "go"))}
            np.savez(sys.argv[2], **parts)
            print({k: v.shape for k, v in parts.items()})
        elif what == "test" and sys.argv[3] in ("practice", "check"):
            state = torch.load(sys.argv[2], weights_only=True)
            names = levels(sys.argv[3])[:: int((sys.argv + ["1"])[4])]
            games = list(pool.map(one_game, [(state, n, 11, float((sys.argv + ["600"])[5] if len(sys.argv) > 5 else 600)) for n in names]))
            print(line(games))
            for g in games:
                print(json.dumps(g))
