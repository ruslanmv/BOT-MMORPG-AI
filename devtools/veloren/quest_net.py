"""The learned walker of the Veloren quest player: a small network that picks the next step (development only).

In:  the ground around the character (25 x 25 columns, 1 m apart: height relative to the feet, and water), its speed,
     whether it stands, swims or touches a wall, how far it moved in the last 2 s, its last step, and the direction,
     distance and height difference to the next route point.
Out: one of 16 walking directions or "stand still", whether to jump, whether to go slowly. 5 decisions per second.
It also sees where on its block it stands and where it walked in the last 20 s (round 0 had neither and got stuck).
"""

from __future__ import annotations

import collections
import math

import numpy as np

SIDE = 25
N_DIR = 16  # plus one class for standing still
N_SCALAR = 20


def scalars(
    o: dict, goal: tuple, last: tuple, moved: float, moved_long: float = 20.0
) -> np.ndarray:
    """What the character feels. Indices 0-1, 4-5, 11-12 and 16-17 are (x, y) pairs (quest_train.turn relies on it)."""
    x, y, z = o["pos"]
    dx, dy, dz = goal[0] - x, goal[1] - y, goal[2] - z
    d = math.hypot(dx, dy) or 1.0
    v = o["vel"]
    # 16-17: where on its block it stands (-0.5 .. 0.5): decides whether it fits through a door or past an edge
    return np.array([dx / d, dy / d, min(d, 60.0) / 60.0, max(-3.0, min(3.0, dz / 10.0)), v[0] / 10, v[1] / 10, v[2] / 10,
                     o["ground"], o["water"], o["wall"], min(moved, 20.0) / 10.0, last[0], last[1], last[2],
                     o["energy"], min(d, 6.0) / 6.0, x - math.floor(x) - 0.5, y - math.floor(y) - 0.5,
                     min(moved_long, 40.0) / 20.0, str(o["state"]).startswith(("Climb", "Wallrun"))], np.float32)  # fmt: skip


def direction_class(x: float, y: float) -> int:
    if math.hypot(x, y) < 0.1:
        return N_DIR
    return int(round(math.atan2(y, x) / (2 * math.pi) * N_DIR)) % N_DIR


def plan(h, w, s, rounds: int = 40):
    """Thinking ahead: how far is every cell of the ground patch from the goal, on foot? (torch, whole batches)

    Repeated 8-neighbour relaxation over the patch. Walls cannot be crossed, a rise of 1 is a step, 2-5 is a slow climb,
    drops are fine up to about 8. The goal is its own cell when it lies inside the patch; cells on the rim start with
    the straight distance that would remain from there. Returns (N, 25, 25) metres and the cost of every single step."""
    import torch

    n, half = len(h), SIDE // 2
    h = h.float()
    g = torch.arange(SIDE, device=h.device).float() - half
    d = s[:, 2] * 60.0
    gx, gy = s[:, 0] * d, s[:, 1] * d
    rest = torch.hypot(
        g[None, None, :] - gx[:, None, None], g[None, :, None] - gy[:, None, None]
    )
    inside = (gx.abs() < half) & (gy.abs() < half)
    rim = torch.zeros(SIDE, SIDE, dtype=torch.bool, device=h.device)
    rim[[0, -1], :] = True
    rim[:, [0, -1]] = True
    big = torch.full((), 200.0, device=h.device)
    # a goal inside the patch may be behind something: leaving over the rim stays possible, at a price
    cost = torch.where(rim[None], rest + 30.0 * inside[:, None, None], big)
    cost = torch.where((rest < 1.0) & inside[:, None, None], rest, cost)
    wall = h > 6
    cost = torch.where(wall, big, cost)
    wet = (w.long() & 1).float()
    pad_h = torch.nn.functional.pad(h, (1, 1, 1, 1), value=99.0)
    moves = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx or dy:
                to = pad_h[:, 1 + dy : 1 + dy + SIDE, 1 + dx : 1 + dx + SIDE]
                rise = to - h
                c = (
                    math.hypot(dx, dy) * (1.0 + wet)
                    + 3.0 * (rise - 1).clamp(min=0)
                    + 1.5 * (-rise - 5).clamp(min=0)
                )
                moves.append(
                    (dy, dx, torch.where((to > 6) | wall | (rise > 5), big, c))
                )
    step = torch.stack([c for _, _, c in moves], 1)
    for k in range(rounds):
        p = torch.nn.functional.pad(cost, (1, 1, 1, 1), value=200.0)
        near = torch.stack(
            [
                p[:, 1 + dy : 1 + dy + SIDE, 1 + dx : 1 + dx + SIDE]
                for dy, dx, _ in moves
            ],
            1,
        )
        new = torch.minimum(cost, (near + step).amin(1))
        if k % 4 == 3 and torch.equal(new, cost):
            break
        cost = new
    return cost.clamp(max=200.0).reshape(n, SIDE, SIDE), moves


def hint(cost, moves, steps: int = 3):
    """Follow the plan from the character's own block for a few steps, one possible step at a time (never through a wall).
    Returns the unit direction to where that leads and the gain in metres."""
    import torch

    n, half = len(cost), SIDE // 2
    i = torch.arange(n, device=cost.device)
    x = torch.full((n,), half, device=cost.device)
    y = x.clone()
    for _ in range(steps):
        go = []
        for dy, dx, c in moves:
            nx, ny = (x + dx).clamp(0, SIDE - 1), (y + dy).clamp(0, SIDE - 1)
            go.append(c[i, y, x] + cost[i, ny, nx])
        v, k = torch.stack(go, 1).min(1)
        ok = v < cost[i, y, x] + 1.0
        d = torch.tensor([(dx, dy) for dy, dx, _ in moves], device=cost.device)[k]
        x = torch.where(ok, x + d[:, 0], x).clamp(0, SIDE - 1)
        y = torch.where(ok, y + d[:, 1], y).clamp(0, SIDE - 1)
    u = torch.stack([(x - half).float(), (y - half).float()], 1)
    gain = cost[:, half, half] - cost[i, y, x]
    return u / u.norm(dim=1, keepdim=True).clamp(min=1.0), gain.clamp(-5, 5) / 3.0


def make_net():
    import torch
    from torch import nn

    class Net(nn.Module):
        """Two steps: draw the way on the ground patch (where would the route go?), then choose the next step from it."""

        def __init__(self):
            super().__init__()

            def wide(a, b, d):
                return nn.Sequential(
                    nn.Conv2d(a, b, 3, padding=d, dilation=d), nn.ReLU()
                )

            self.look = nn.Sequential(wide(8, 48, 1), wide(48, 48, 1), wide(48, 48, 2), wide(48, 48, 4), wide(48, 48, 6),
                                      wide(48, 48, 2), wide(48, 48, 1))  # fmt: skip
            self.route = nn.Conv2d(48, 1, 1)
            self.conv = nn.Sequential(
                nn.Conv2d(48 + 8 + 1, 64, 3, stride=2, padding=1), nn.ReLU(), nn.Conv2d(64, 96, 3, stride=2, padding=1),
                nn.ReLU(), nn.Conv2d(96, 48, 3, padding=1), nn.ReLU(), nn.Flatten())  # fmt: skip
            r = (
                SIDE // 2 - 3
            )  # and the middle of the patch at full detail: the next 3 m decide the step
            self.near = slice(r, r + 7)
            self.head = nn.Sequential(nn.Linear(48 * 7 * 7 + 7 * 7 * 2 + N_SCALAR + 3, 384), nn.ReLU(), nn.Dropout(0.1),
                                      nn.Linear(384, 192), nn.ReLU(), nn.Linear(192, N_DIR + 1 + 2))  # fmt: skip
            g = torch.arange(SIDE).float() - SIDE // 2
            self.register_buffer("gx", g[None, None, None, :] / 12.0, persistent=False)
            self.register_buffer("gy", g[None, None, :, None] / 12.0, persistent=False)

        def forward(self, h, w, s, with_route: bool = False):
            """h, w: (N, 25, 25), row = y, column = x: heights in m; bit 0 water, bit 1 "walked here lately"."""
            with torch.no_grad():
                cost, moves = plan(h, w, s)
                way, gain = hint(cost, moves)
                here = cost[:, SIDE // 2, SIDE // 2, None, None]
                better = ((here - cost) / 8.0).clamp(-2, 2)[:, None]
            h, w = h[:, None].float(), w[:, None].long()
            along = (
                self.gx * s[:, 0, None, None, None]
                + self.gy * s[:, 1, None, None, None]
            )  # towards the goal
            x = torch.cat([h.clamp(-6, 6) / 3.0, (h > 6).float(), (h < -12).float(), (w & 1).float(),
                           ((w >> 1) & 1).float(), along.expand_as(h), better, (cost[:, None] >= 199).float()], 1)  # fmt: skip
            f = self.look(x)
            drawn = self.route(f)
            seen = torch.sigmoid(drawn)
            y = self.conv(torch.cat([f, x, seen], 1))
            mid = torch.cat([seen, x[:, :1]], 1)[:, :, self.near, self.near].flatten(1)
            out = self.head(torch.cat([y, mid, s, way, gain[:, None]], 1))
            return (out, drawn[:, 0]) if with_route else out

    return Net()


class Learned:
    """The trained network as a walker. It remembers its last 20 s: where it walked and whether it got anywhere."""

    kind = "learned"

    def __init__(self, net, device: str = "cpu", seed: int = 0):
        self.net, self.device, self.rng = (
            net.to(device).eval(),
            device,
            np.random.default_rng(seed),
        )
        self.reset()

    def reset(self):
        self.last, self.track, self.stuck = (
            (0.0, 0.0, 0.0),
            collections.deque(maxlen=101),
            0,
        )

    def features(self, o: dict, goal: tuple) -> tuple:
        """Call once per observation: it also updates the memory."""
        x, y = o["pos"][:2]
        self.track.append((x, y))
        t = self.track
        moved = math.dist(t[max(0, len(t) - 11)], t[-1])
        moved_long = math.dist(t[0], t[-1]) if len(t) > 50 else 40.0
        self.stuck = self.stuck + 1 if len(t) > 10 and moved < 1.5 else 0
        w = np.array(o["w"], np.uint8).reshape(SIDE, SIDE)
        cx, cy = math.floor(x), math.floor(y)
        for px, py in list(t)[:-5]:
            c, r = math.floor(px) - cx + SIDE // 2, math.floor(py) - cy + SIDE // 2
            if 0 <= c < SIDE and 0 <= r < SIDE:
                w[r, c] |= 2
        return (
            np.asarray(o["h"], np.int8).reshape(SIDE, SIDE),
            w,
            scalars(o, goal, self.last, moved, moved_long),
        )

    def decide(self, f: tuple) -> tuple:
        import torch

        with torch.no_grad():
            z = (
                self.net(
                    *(torch.from_numpy(a[None].copy()).to(self.device) for a in f)
                )[0]
                .cpu()
                .numpy()
            )
        logits = z[: N_DIR + 1]
        if (
            self.stuck > 10
        ):  # not getting anywhere: try its other ideas too, not only its favourite
            p = np.exp((logits - logits.max()) / 1.5)
            c = int(self.rng.choice(N_DIR + 1, p=p / p.sum()))
        else:
            c = int(logits.argmax())
        jump, speed = bool(z[-2] > 0.0), 0.5 if z[-1] > 0.0 else 1.0
        if c == N_DIR:
            return 0.0, 0.0, jump
        return (
            speed * math.cos(c / N_DIR * 2 * math.pi),
            speed * math.sin(c / N_DIR * 2 * math.pi),
            jump,
        )

    def act(self, o: dict, goal: tuple) -> tuple:
        a = self.decide(self.features(o, goal))
        self.last = (a[0], a[1], float(a[2]))
        return a


def load(path, device: str = "cpu") -> Learned:
    import torch

    net = make_net()
    net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return Learned(net, device)


class Planner(Learned):
    """No learning at all: follow the plan layer's hint and jump at steps. The bar a learned walker has to clear."""

    kind = "planner"

    def __init__(self, seed: int = 0):
        super().__init__(make_net(), seed=seed)

    def decide(self, f: tuple) -> tuple:
        import torch

        h, w, s = (torch.from_numpy(a[None].copy()) for a in f)
        with torch.no_grad():
            u, _ = hint(*plan(h, w, s))
        x, y = float(u[0, 0]), float(u[0, 1])
        if self.stuck > 15 and self.rng.random() < 0.5:
            a = self.rng.uniform(0, 2 * math.pi)
            return math.cos(a), math.sin(a), True
        half = SIDE // 2
        rise = max(int(f[0][half + round(k * y), half + round(k * x)]) for k in (1, 2))
        return x, y, bool(2 <= rise <= 5 and f[2][7])
