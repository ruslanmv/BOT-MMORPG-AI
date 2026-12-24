"""The learned walker of the Veloren quest player: a small network that picks the next step (development only).

In:  the ground around the character (25 x 25 columns, 1 m apart: height relative to the feet, and water), its speed,
     whether it stands, swims or touches a wall, how far it moved in the last 2 s, its last step, and the direction,
     distance and height difference to the next route point.
Out: one of 16 walking directions or "stand still", and whether to jump. 5 decisions per second.
"""

from __future__ import annotations

import collections
import math

import numpy as np

SIDE = 25
N_DIR = 16  # plus one class for standing still
N_SCALAR = 17


def scalars(o: dict, goal: tuple, last: tuple, moved: float) -> np.ndarray:
    dx, dy, dz = goal[0] - o["pos"][0], goal[1] - o["pos"][1], goal[2] - o["pos"][2]
    d = math.hypot(dx, dy) or 1.0
    v = o["vel"]
    return np.array([dx / d, dy / d, min(d, 60.0) / 60.0, max(-3.0, min(3.0, dz / 10.0)), v[0] / 10, v[1] / 10, v[2] / 10,
                     o["ground"], o["water"], o["wall"], min(moved, 20.0) / 10.0, last[0], last[1], last[2],
                     o["energy"], min(d, 6.0) / 6.0, 1.0], np.float32)  # fmt: skip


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
                nn.Conv2d(5, 32, 3, padding=1), nn.ReLU(), nn.Conv2d(32, 48, 3, stride=2, padding=1), nn.ReLU(),
                nn.Conv2d(48, 64, 3, stride=2, padding=1), nn.ReLU(), nn.Conv2d(64, 64, 3, padding=1), nn.ReLU(),
                nn.Flatten())  # fmt: skip
            self.head = nn.Sequential(nn.Linear(64 * 7 * 7 + N_SCALAR, 384), nn.ReLU(), nn.Dropout(0.1),
                                      nn.Linear(384, 192), nn.ReLU(), nn.Linear(192, N_DIR + 1 + 1))  # fmt: skip
            g = torch.arange(SIDE).float() - SIDE // 2
            self.register_buffer("gx", g[None, None, None, :] / 12.0, persistent=False)
            self.register_buffer("gy", g[None, None, :, None] / 12.0, persistent=False)

        def forward(self, h, w, s):
            """h, w: (N, 25, 25) heights in m and water flags (row = y, column = x); s: (N, N_SCALAR)."""
            h = h[:, None].float()
            along = (
                self.gx * s[:, 0, None, None, None]
                + self.gy * s[:, 1, None, None, None]
            )  # towards the goal
            x = torch.cat([h.clamp(-6, 6) / 3.0, (h > 6).float(), (h < -12).float(), w[:, None].float(),
                           along.expand_as(h)], 1)  # fmt: skip
            return self.head(torch.cat([self.conv(x), s], 1))

    return Net()


class Learned:
    """The trained network as a walker."""

    kind = "learned"

    def __init__(self, net, device: str = "cpu"):
        self.net, self.device = net.to(device).eval(), device
        self.reset()

    def reset(self):
        self.last, self.track = (0.0, 0.0, 0.0), collections.deque(maxlen=11)

    def features(self, o: dict, goal: tuple):
        self.track.append(o["pos"][:2])
        moved = math.dist(self.track[0], self.track[-1])
        return (np.asarray(o["h"], np.int8).reshape(SIDE, SIDE), np.asarray(o["w"], np.uint8).reshape(SIDE, SIDE),
                scalars(o, goal, self.last, moved))  # fmt: skip

    def act(self, o: dict, goal: tuple) -> tuple:
        import torch

        h, w, s = self.features(o, goal)
        with torch.no_grad():
            z = (
                self.net(
                    *(
                        torch.from_numpy(a[None].copy()).to(self.device)
                        for a in (h, w, s)
                    )
                )[0]
                .cpu()
                .numpy()
            )
        c = int(z[: N_DIR + 1].argmax())
        jump = float(z[-1]) > 0.0
        a = (
            (0.0, 0.0)
            if c == N_DIR
            else (math.cos(c / N_DIR * 2 * math.pi), math.sin(c / N_DIR * 2 * math.pi))
        )
        self.last = (a[0], a[1], float(jump))
        return a[0], a[1], jump


def load(path, device: str = "cpu") -> Learned:
    import torch

    net = make_net()
    net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return Learned(net, device)
