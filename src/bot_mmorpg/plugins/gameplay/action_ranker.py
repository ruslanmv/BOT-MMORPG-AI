"""Small conditional logit model. Each row describes one candidate control.

The same weights apply to every candidate. A local encoder defines the
features and action order. Downloaded data cannot specify executable code.
"""

from __future__ import annotations

import numpy as np


class ActionRanker:
    def __init__(self, checkpoint, *, actions, features):
        if not isinstance(checkpoint, dict) or set(checkpoint) != {
            "schema",
            "actions",
            "features",
            "weights",
        }:
            raise ValueError("invalid action model")
        values = checkpoint["weights"]
        if (
            checkpoint["schema"] != "action-ranker.v1"
            or checkpoint["actions"] != list(actions)
            or checkpoint["features"] != list(features)
            or not isinstance(values, list)
            or len(values) != len(features)
            or not all(type(v) in (float, int) and -1e5 < v < 1e5 for v in values)
        ):
            raise ValueError("unexpected action order, feature schema or coefficients")
        self.weights = np.asarray(values, dtype=np.float64)
        self.shape = (len(actions), len(features))

    def predict(self, candidates):
        x = np.asarray(candidates, dtype=np.float64)
        if x.shape != self.shape or not np.isfinite(x).all():
            raise ValueError("invalid candidate features")
        return int(np.argmax(x @ self.weights))
