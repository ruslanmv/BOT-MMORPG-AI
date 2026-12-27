"""Is there a chest in the picture, and in which direction? A hint for the walking explorer, nothing more. CPU only.

    eyes = ChestAdvice("chest_net.pt", fov=81)      # fov: width of the game's view in degrees, measured once on the PC
    eyes.advice(full_bgr)                           # {"chest": 0..1, "says_chest": bool, "way": degrees from straight ahead, right is positive}
                                                    # or None when the picture is not usable

Off in Genshin until a test with the PC's own pictures has passed: ``allowed()`` reads .dev-data/chest_eyes/passed.json, which only that test may write.
Use it to go a little out of the way. Never towards water, a cliff or an enemy, never in a fight, and look for the game's own prompt when close:
only the prompt says that it is a chest. Ask it every one or two seconds: a picture takes a good part of a second on one core.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chest_net as cn  # noqa: E402

FLAT = 4.0  # a loading screen, a black or a one-coloured picture says nothing
PASSED = HERE.parents[1] / ".dev-data" / "chest_eyes" / "passed.json"


def allowed(weights, path=PASSED) -> bool:
    """A test on real pictures of this game passed, with exactly these weights."""
    import hashlib

    try:
        r = json.loads(Path(path).read_text())
        return r["pass"] is True and r["weights_sha256"] == hashlib.sha256(Path(weights).read_bytes()).hexdigest()  # fmt: skip
    except (OSError, ValueError, KeyError, TypeError):
        return False


class ChestAdvice:
    def __init__(self, weights, fov: float):
        self.models, self.limit = cn.load(weights)
        self.top = torch.load(weights, map_location="cpu", weights_only=True).get("top", cn.TOP)  # fmt: skip
        self.fov = fov

    def advice(self, full):
        ok = isinstance(full, np.ndarray) and full.dtype == np.uint8 and full.ndim == 3 and full.shape[2] == 3  # fmt: skip
        if not ok or full.shape[1] < cn.W or abs(full.shape[1] / full.shape[0] - 16 / 9) > 0.06:  # fmt: skip
            return None
        im = cv2.resize(full, (cn.W, cn.H), interpolation=cv2.INTER_AREA)
        if im.std() < FLAT:
            return None
        x = im[self.top : cn.LOW, :, ::-1].transpose(2, 0, 1).copy()
        p = cn.together(self.models, torch.from_numpy(x)[None])[0]
        best = int(p.argmax())
        a, b = max(0, best - 1), min(cn.COLS, best + 2)  # between columns
        x = float((p[a:b] * (np.arange(a, b) + 0.5)).sum() / p[a:b].sum()) / cn.COLS
        way = math.degrees(math.atan((x - 0.5) * 2 * math.tan(math.radians(self.fov / 2))))  # fmt: skip
        return {"chest": round(float(p[best]), 3), "says_chest": bool(p[best] > self.limit), "way": round(way, 1)}  # fmt: skip
