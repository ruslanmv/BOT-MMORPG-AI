"""Neural court player. The network chooses movement and jump every native tick."""

import math
import numpy as np
from . import volley_driver as court

SCHEMA = "blobby-volley.return.v3"
FIELDS = (
    "serve",
    "ball live",
    "first touch available",
    "setting",
    "later touch",
    "on ground",
    "player height",
    "player vy",
    "court x",
    "grid phase",
    "opponent x",
    "opponent height",
    "opponent velocity",
    "receiver depth",
    "ball x",
    "ball y",
    "ball vx",
    "ball vy",
    "relative x",
    "time to ground",
    "landing on our side",
    "landing x",
    "behind landing",
    "low contact x",
    "low contact dx",
    "approach angle",
    "high contact time",
    "high x",
    "high contact dx",
    "high approach possible",
    "toss origin error",
    "toss speed",
    "toss height",
    "descending fast",
    "net distance",
    "net clearance",
    "service depth",
    "home depth",
    "front depth",
    "net depth",
    "mid contact x",
    "mid contact dx",
    "mid contact time",
    "mid jump phase",
    "high jump phase",
    "reach above net",
    "behind ball",
    "mid approach possible",
)
SHAPES = ((len(FIELDS), 64), (64,), (64, 64), (64,), (64, 5), (5,))


def mid_contact(bx, by, vx, vy):
    # Horizontal position on the descent at the bottom of a jumping player.
    delta = vy * vy + 0.574 * (219 - by)
    if delta < 0:
        return bx, 0
    ticks = math.ceil((math.sqrt(delta) - vy) / 0.287)
    return bx + vx * ticks, ticks


def _scale(value):
    return min(1.0, max(-1.0, value))


def features(state):
    x, y, bx, by, vx, vy, t, land, serve, live = court.situation(state)
    r = state["raw"]
    right = state["side"] == "right"
    rival, ry, rv = r[1:4] if right else r[5:8]
    if right:
        rival, rv = 800 - rival, -rv
    n = r[16 + right]
    low, high, when = court.approaches(bx, by, vx, vy)
    mid, at = mid_contact(bx, by, vx, vy)
    # Centre of a cushion pass directed at the top of the net. Feeding
    # distances at several heights lets the net learn which to pursue.
    cushion = low - (381 - low) / 23
    return (
        serve,
        live,
        n == 0,
        n == 1,
        n >= 2,
        y >= 455,
        (455.5 - y) / 250,
        r[4 + 4 * right] / 15,
        (x - 200) / 180,
        x % 4.5 / 2,
        (rival - 600) / 180,
        (455.5 - ry) / 250,
        rv / 4.5,
        _scale((rival - 630) / 12),
        (bx - 400) / 370,
        (by - 230) / 315,
        vx / 13,
        vy / 13,
        (bx - x) / 400,
        t / 90,
        land < 400,
        (land - 400) / 370,
        _scale((land - 18 - x) / 4),
        (low - 200) / 300,
        _scale((low - x) / 18),
        _scale((cushion - x) / 3),
        when / 90,
        _scale((high - 200) / 200),
        _scale((high - x - 51) / 3),
        135 < high < 390,
        _scale(abs(bx - 200 - (1 + (vy + 12.9) / 0.287) * vx) / 4),
        _scale((vx - 2.35) * 5),
        _scale((vy - 2.5) / 2),
        _scale(vy - 10.5),
        _scale((bx - 400) / 20),
        _scale((by - 246) / 14),
        _scale((x - 168) / 4),
        _scale((x - 191) / 4),
        _scale((x - 308) / 4),
        _scale((x - 360) / 5),
        _scale((mid - 320) / 80),
        _scale((mid - x - 69) / 3),
        at / 90,
        _scale(at - 32),
        _scale(when - 32),
        _scale((y - 220) / 15),
        _scale((x - bx) / 30),
        0 < at <= 98 and 255 < mid <= 401,
    )


def load_model(student):
    if student.get("schema") != SCHEMA or student.get("features") != list(FIELDS):
        raise ValueError("Invalid return policy")
    layers = tuple(np.array(a, dtype=np.float32) for a in student["layers"])
    if tuple(a.shape for a in layers) != SHAPES or any(
        not np.isfinite(a).all() or np.max(np.abs(a)) > 100 for a in layers
    ):
        raise ValueError("Invalid return parameters")
    return layers


def predict(model, state):
    a, b, c, d, e, f = model
    z = np.asarray(features(state), dtype=np.float32)
    logits = np.maximum(np.maximum(z @ a + b, 0) @ c + d, 0) @ e + f
    direction = int(logits[:3].argmax()) - 1
    return (-direction if state["side"] == "right" else direction), int(
        logits[4] > logits[3]
    )
