"""Test sidecar for the label panel: real /premium routes, fake game capture, fast clock."""

import sys, time
import numpy as np, uvicorn
from fastapi import FastAPI
from bot_mmorpg.plugins.ai_training import labeling as lab
from bot_mmorpg.plugins.ai_training.api import make_router
from bot_mmorpg.plugins.platform_bridge.frame_source import Frame

root, token, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
H, W = 360, 640
yy, xx = np.mgrid[0:H, 0:W]


def scene(kind, t):
    img = np.zeros((H, W, 3), np.uint8)
    if kind in ("driving", "on_foot", "cutscene"):
        sky = (np.array([90, 150, 220]) * (1 - yy[..., None] / H * 0.5)).astype(
            np.uint8
        )
        img[:] = sky
        g = yy > H * 0.55
        img[g] = (60, 140, 70) if kind != "driving" else (70, 70, 75)
        if kind == "driving":
            lane = (
                g
                & (abs(xx - W / 2 - (yy - H) * 0.15) < 4)
                & (((yy + t * 9) // 18) % 2 == 0)
            )
            img[lane] = (240, 220, 80)
            car = (abs(xx - W / 2) < 60) & (yy > H - 90) & (yy < H - 30)
            img[car] = (190, 30, 40)
        else:
            body = (abs(xx - W / 2) < 10) & (yy > H * 0.55 - 40) & (yy < H * 0.55 + 30)
            img[body] = (240, 200, 160)
            for k in range(5):
                tree = ((xx - (60 + k * 130)) ** 2 + (yy - H * 0.5) ** 2) < 30**2
                img[tree] = (30, 100 + k * 10, 40)
        if kind == "cutscene":
            img[: H // 8] = 0
            img[-H // 8 :] = 0
    elif kind == "map_open":
        img[:] = (20, 40, 70)
        img[(xx % 40 < 2) | (yy % 40 < 2)] = (60, 90, 130)
        coast = ((xx - 400) ** 2 / 3 + (yy - 180) ** 2) < 120**2
        img[coast] = (200, 190, 140)
        img[((xx - 380) ** 2 + (yy - 170) ** 2) < 36] = (230, 60, 200)
    else:  # menu_or_phone
        img[:] = (25, 25, 30)
        ph = (abs(xx - W * 0.75) < 60) & (abs(yy - H / 2) < 120)
        img[ph] = (40, 40, 50)
        for r in range(4):
            for c in range(3):
                ic = (abs(xx - (W * 0.75 - 36 + c * 36)) < 12) & (
                    abs(yy - (H / 2 - 70 + r * 40)) < 12
                )
                img[ic] = (60 + 40 * c, 120, 200 - 30 * r)
    img[8:20, 8:80] = (255, 255, 255)  # hud
    return img


KINDS = [
    "driving",
    "driving",
    "on_foot",
    "map_open",
    "driving",
    "on_foot",
    "menu_or_phone",
    "cutscene",
]


class FakeElgato:
    def __init__(self):
        self.i = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def read(self):
        self.i += 1
        return Frame(
            scene(KINDS[(self.i // 4) % len(KINDS)], self.i), time.time(), self.i
        )


_start = lab.Collector.start


def fast_start(self, *a, **kw):
    kw["sleep"] = lambda s: time.sleep(0.01)
    return _start(self, *a, **kw)


lab.Collector.start = fast_start

app = FastAPI()
app.include_router(
    make_router(
        expected_token=token,
        data_root=root,
        label_source_factory=lambda: (FakeElgato(), "Game Capture HD60 X"),
    )
)
uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
