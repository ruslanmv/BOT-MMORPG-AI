"""Test sidecar for the Premium setup panel: real /premium routes plus real labeling
datasets made with the app's own collector (fake capture), so the recording list
shows true values. ROOT TOKEN PORT [--empty]

- forest-run  (game "custom"): 150 frames, 30 test frames labeled -> ready
- river-path  (game "custom"): 150 frames, 8 test frames labeled -> needs labels
- gta-drive   (game "gta_v"): ready, but for another game (must not be listed for "custom")
"""

import sys
import time
from pathlib import Path

import numpy as np
import uvicorn
from fastapi import FastAPI

from bot_mmorpg.plugins.ai_training import labeling as lab
from bot_mmorpg.plugins.ai_training.api import make_router
from bot_mmorpg.plugins.platform_bridge.frame_source import Frame

root, token, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
empty = "--empty" in sys.argv[4:]
datasets = Path(root) / "premium" / "datasets"


class Fake:
    def __init__(self):
        self.i = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def read(self):
        self.i += 1
        img = np.full((180, 320, 3), (self.i * 7) % 255, np.uint8)
        return Frame(img, time.time(), self.i)


def make(dataset_id, game_id, platform_id, labeled):
    c = lab.Collector()
    c.start(
        datasets,
        dataset_id,
        ["forest", "river"],
        game_id,
        platform_id,
        Fake,
        "fake",
        every_s=0.5,
        duration_s=75,
        sleep=lambda s: None,
    )
    c._thread.join(30)
    for n, (ep, i) in enumerate(lab.queue(datasets, dataset_id)[:labeled]):
        lab.set_label(datasets, dataset_id, ep, i, "forest" if n % 2 else "river")


if not empty and not (datasets / "forest-run").exists():
    make("forest-run", "custom", "steam_pc", 30)
    make("river-path", "custom", "steam_pc", 8)
    make("gta-drive", "gta_v", "steam_pc", 30)

app = FastAPI()
app.include_router(make_router(expected_token=token, data_root=root))
uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
