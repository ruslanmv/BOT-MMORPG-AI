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


def make_net():
    import torch
    from torch import nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv2d(6, 32, 3, padding=1), nn.ReLU(), nn.Conv2d(32, 48, 3, stride=2, padding=1), nn.ReLU(),
                nn.Conv2d(48, 64, 3, stride=2, padding=1), nn.ReLU(), nn.Conv2d(64, 64, 3, padding=1), nn.ReLU(),
                nn.Flatten())  # fmt: skip
            self.head = nn.Sequential(nn.Linear(64 * 7 * 7 + N_SCALAR, 384), nn.ReLU(), nn.Dropout(0.1),
                                      nn.Linear(384, 192), nn.ReLU(), nn.Linear(192, N_DIR + 1 + 2))  # fmt: skip
            g = torch.arange(SIDE).float() - SIDE // 2
            self.register_buffer("gx", g[None, None, None, :] / 12.0, persistent=False)
            self.register_buffer("gy", g[None, None, :, None] / 12.0, persistent=False)

        def forward(self, h, w, s):
            """h, w: (N, 25, 25), row = y, column = x: heights in m; bit 0 water, bit 1 "walked here lately"."""
            h, w = h[:, None].float(), w[:, None].long()
            along = (
                self.gx * s[:, 0, None, None, None]
                + self.gy * s[:, 1, None, None, None]
            )  # towards the goal
            x = torch.cat([h.clamp(-6, 6) / 3.0, (h > 6).float(), (h < -12).float(), (w & 1).float(),
                           ((w >> 1) & 1).float(), along.expand_as(h)], 1)  # fmt: skip
            return self.head(torch.cat([self.conv(x), s], 1))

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
