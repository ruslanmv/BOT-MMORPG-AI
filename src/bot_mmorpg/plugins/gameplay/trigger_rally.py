"""Portable inference for the offline Trigger Rally development driver.

The simulator supplies the local heading error, yaw rate and normalized speed
error. The learned model chooses steering, throttle and braking at 10 Hz.
This module neither reads a game window nor sends keyboard input.
"""

import json
import math
from pathlib import Path

FORMAT = "trigger-rally-mlp-v1"
WIDTH = 24


def _check_vector(values, length):
    if not isinstance(values, list) or len(values) != length:
        raise ValueError("Invalid Trigger Rally layer width")
    for number in values:
        if type(number) not in (int, float) or not -1e6 <= number <= 1e6:
            raise ValueError("Invalid Trigger Rally weight")


def validate_model(model):
    """Check all four learned tensors before accepting weights from disk."""
    if not isinstance(model, dict) or model.get("format") != FORMAT:
        raise ValueError("Invalid Trigger Rally model format")
    for key, rows, columns in (("w1", 3, WIDTH), ("w2", WIDTH, 3)):
        matrix = model.get(key)
        if not isinstance(matrix, list) or len(matrix) != rows:
            raise ValueError("Invalid Trigger Rally matrix")
        for row in matrix:
            _check_vector(row, columns)
    _check_vector(model.get("b1"), WIDTH)
    _check_vector(model.get("b2"), 3)
    return model


def load_model(path):
    """Read a small JSON network without loading executable objects."""
    with Path(path).open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Oversized Trigger Rally model")
    return validate_model(json.loads(raw))


def predict(model, features):
    """Apply a validated 3 → 24 → 3 ReLU network and clamp physical controls."""
    if len(features) != 3 or not all(
        math.isfinite(x) and abs(x) <= 1e6 for x in features
    ):
        raise ValueError("Expected three finite driving observations")
    angle, yaw, speed = map(float, features)
    w_angle, w_yaw, w_speed = model["w1"]
    turn, gas, brake = model["b2"]
    for i, bias in enumerate(model["b1"]):
        hidden = angle * w_angle[i] + yaw * w_yaw[i] + speed * w_speed[i] + bias
        if hidden > 0:
            s, g, b = model["w2"][i]
            turn += hidden * s
            gas += hidden * g
            brake += hidden * b
    return (
        max(-1.0, min(turn, 1.0)),
        max(0.0, min(gas, 1.0)),
        max(0.0, min(brake, 1.0)),
    )
