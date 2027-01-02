"""Attack student. Both heads see only the current physical observation."""

import numpy as np
from . import volley_driver as court

FIELDS = court.FIELDS + (
    "receiver x",
    "receiver vertical position",
    "receiver velocity",
    "ground grid offset",
    "distance to service line",
    "ball vx near toss",
    "ball dy near apex",
    "ball dy near spike",
    "toss origin error",
    "net clearance",
    "near player height",
    "receiver depth",
    "service zone",
    "upper ball distance",
    "ball peak speed",
)
SCHEMA = "blobby-volley.attack.v2"
SHAPES = ((len(FIELDS), 64), (64,), (64, 64), (64,), (64, 5), (5,))


def clip(x):
    return min(2.0, max(-2.0, x))


def features(state):
    raw = state["raw"]
    right = state["side"] == "right"
    ox, oy, ov = raw[1:4] if right else raw[5:8]
    if right:
        ox, ov = 800 - ox, -ov
    x, y, bx, by, vx, vy, *_ = court.situation(state)
    return court.features(state) + (
        (ox - 600) / 150,
        (455.5 - oy) / 250,
        ov / 4.5,
        x % 4.5 / 2,
        clip((x - 170) / 8),
        clip((vx - 2.33) * 8),
        clip(vy - 2),
        clip(vy - 10),
        clip(abs(bx - 200 - (1 + (vy + 12.9) / 0.287) * vx) / 4),
        clip((284 - by) / 40),
        clip((455.5 - y) / 8),
        clip((ox - 630) / 16),
        clip((x - 190) / 6),
        clip((x - 320) / 12),
        clip((vy - 4) * 2),
    )


def load_model(student):
    if student.get("schema") != SCHEMA or student.get("features") != list(FIELDS):
        raise ValueError("Invalid attack schema")
    layers = tuple(np.array(a, dtype=np.float32) for a in student["layers"])
    if tuple(a.shape for a in layers) != SHAPES or any(
        not np.isfinite(a).all() or np.max(np.abs(a)) > 100 for a in layers
    ):
        raise ValueError("Invalid attack parameters")
    return layers


def predict(model, state):
    a, b, c, d, e, f = model
    z = np.asarray(features(state), dtype=np.float32)
    logits = np.maximum(np.maximum(z @ a + b, 0) @ c + d, 0) @ e + f
    direction = int(logits[:3].argmax()) - 1
    return (-direction if state["side"] == "right" else direction), int(
        logits[4] > logits[3]
    )
