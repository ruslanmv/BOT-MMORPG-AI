"""Sidecar for labelling-screen screenshots with REAL gameplay: frames come from a gameplay video (e.g. our Xonotic
HD capture of a bot match) instead of a capture card. Same /premium routes as the app.

    PYTHONPATH=src .venv/bin/python devtools/ui_checks/label_sidecar_real.py ROOT TOKEN PORT VIDEO.mp4
"""

import subprocess
import sys
import time

import numpy as np
import uvicorn
from fastapi import FastAPI

from bot_mmorpg.plugins.ai_training import labeling as lab
from bot_mmorpg.plugins.ai_training.api import make_router
from bot_mmorpg.plugins.platform_bridge.frame_source import Frame

root, token, port, video = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
W, H = 1280, 720
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vf", f"fps=1,scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                     capture_output=True, check=True).stdout  # fmt: skip
FRAMES = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)


class VideoSource:
    def __init__(self):
        self.i = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def read(self):
        f = FRAMES[self.i % len(FRAMES)]
        self.i += 1
        return Frame(np.array(f), time.time(), self.i)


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
        label_source_factory=lambda: (VideoSource(), "Game Capture HD60 X"),
    )
)
uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
