"""Paired, offline practice runs with the real explorer. See ROAD_TRIAL.md."""

import argparse
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drive_explore as driver  # noqa: E402
import host  # noqa: E402
import memory  # noqa: E402
import pretend  # noqa: E402

SECONDS = 30


class Trial(pretend.World):
    """Only the scorer sees true displacement and collisions."""

    def __init__(self, seed):
        super().__init__(seed)
        if seed % 2 == 0:
            bend = np.zeros_like(self.water)
            route = np.array([(18, 70), (18, 0), (65, -47), (120, -47)], np.int32)
            cv2.polylines(bend, [route + self.start.astype(np.int32)], False, 1, 5)
            self.im[(bend > 0) & (self.water == 0)] = (110, 160, 160)
        self.coverage = memory.Coverage()
        self.coverage.walk((0, 0), (0, 0))
        self.stalls = 0

    def walk(self, way, dt):
        before = self.pos.copy()
        super().walk(way, dt)
        self.stalls += int(np.array_equal(before, self.pos))
        self.coverage.walk(before - self.start, self.pos - self.start)

    def send(self, what, watch=None, **kw):
        answer = super().send(what, watch, **kw)
        if answer.get("turned"):
            self.t += host.turn_seconds(answer["turned"])
        return answer


def run(seed, roads):
    w = Trial(seed)
    with tempfile.TemporaryDirectory() as folder:
        args = SimpleNamespace(
            memory=None, out=Path(folder), seconds=SECONDS, early_roads=roads
        )
        result = driver.run(
            args,
            pretend._cal(w),
            w.send,
            pretend.Stream(w, 0.3),
            clock=lambda: w.t,
            sleep=lambda s: setattr(w, "t", w.t + s),
        )
    keys = [k["keys"] for act, k in w.sent if act == "drive" and k.get("keys")]
    return {
        "seed": seed,
        "bend": seed % 2 == 0,
        "cells": len(w.coverage.cells) - 1,
        "drives": len(keys),
        "non_w": sum(k != "w" for k in keys),
        "stalls": w.stalls,
        "wet_s": round(w.swam / 10, 3),
        "expired": w.ran_out,
        "held": bool(w.held),
        "stop": result["stopped"],
        "hints": result.get("roads", {}).get("hints", 0),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roads", action="store_true")
    parser.add_argument("--seeds", type=int, nargs="+", default=range(1461, 1469))
    args = parser.parse_args()
    for seed in args.seeds:
        print(json.dumps(run(seed, args.roads)), flush=True)
