"""Is there an edge ahead? One call for the walking explorer; it presses nothing and decides nothing.

    eyes = judge.load("edge_eyes.pt", "passed.json")
    eyes(picture)  # the whole game picture, BGR -> {-45: "free", 0: "edge", 45: "don't know"}, degrees from the camera, right is +

Exactly these weights must have passed the test on this game (sha256 in passed.json), else the answer is always "don't know".
"free" is said only when the net is clearly below its limit: between the two it says "don't know".
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import cv2
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edge_net as en  # noqa: E402

WAYS = (-45, 0, 45)
UNKNOWN = "don't know"
FREE = 0.5  # of the limit


class Eyes:
    def __init__(self, net, limit: float, checked: bool):
        self.net, self.limit, self.checked = net, float(limit), checked

    def __call__(self, picture) -> dict:
        if not self.checked or picture is None or picture.std() < 8:  # black or plain: loading  # fmt: skip
            return dict.fromkeys(WAYS, UNKNOWN)
        small = cv2.resize(picture, (en.WIDE, en.WIDE * 9 // 16), interpolation=cv2.INTER_AREA)  # fmt: skip
        x = torch.from_numpy(small[..., ::-1].transpose(2, 0, 1).copy())[None]
        p = en.judge(self.net, x)[
            0
        ]  # with its mirror image, as in the test: the limit belongs to that
        return {w: "edge" if v >= self.limit else "free" if v < FREE * self.limit else UNKNOWN for w, v in zip(WAYS, p)}  # fmt: skip


def load(weights, passed) -> Eyes:
    net, d = en.load(weights)
    try:
        ok = json.loads(Path(passed).read_text())
        checked = ok["pass"] is True and ok["sha256"] == hashlib.sha256(Path(weights).read_bytes()).hexdigest()  # fmt: skip
    except (OSError, ValueError, KeyError, TypeError):
        checked = False
    return Eyes(net, d["limit"], checked)
