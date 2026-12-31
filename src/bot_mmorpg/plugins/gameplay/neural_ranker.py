"""CPU inference from numerical weights. No checkpoint-specified code or layers."""

from __future__ import annotations

import numpy as np

WIDTH = 32
SCHEMA = "action-mlp-tanh32.v1"


def _vector(data, width):
    if (
        not isinstance(data, list)
        or len(data) != width
        or any(type(n) not in (int, float) or not -1000 < n < 1000 for n in data)
    ):
        raise ValueError("invalid neural parameters")
    return data


class NeuralRanker:
    """One shared MLP scores the feature row of every legal control."""

    def __init__(self, checkpoint, *, actions, features):
        if (
            not isinstance(checkpoint, dict)
            or set(checkpoint)
            != {"schema", "actions", "features", "hidden", "bias", "output"}
            or checkpoint["schema"] != SCHEMA
            or checkpoint["actions"] != list(actions)
            or checkpoint["features"] != list(features)
        ):
            raise ValueError("unexpected network, action order or feature schema")
        self.shape = (len(actions), len(features))
        rows = checkpoint["hidden"]
        if not isinstance(rows, list) or len(rows) != len(features):
            raise ValueError("invalid neural input width")
        self.hidden = np.array([_vector(r, WIDTH) for r in rows], dtype=np.float64)
        self.bias = np.array(_vector(checkpoint["bias"], WIDTH), dtype=np.float64)
        self.output = np.array(_vector(checkpoint["output"], WIDTH), dtype=np.float64)

    def predict(self, candidates):
        x = np.asarray(candidates, dtype=np.float64)
        if x.shape != self.shape or not np.isfinite(x).all():
            raise ValueError("invalid candidate features")
        with np.errstate(over="raise", invalid="raise"):
            scores = np.tanh(x @ self.hidden + self.bias) @ self.output
        return int(scores.argmax())
