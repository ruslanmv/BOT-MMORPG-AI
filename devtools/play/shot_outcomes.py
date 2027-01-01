"""Fit the shared CPU action ranker to every attempted choice, including misses."""

from __future__ import annotations

import numpy as np

from bot_mmorpg.plugins.gameplay.neural_ranker import SCHEMA, WIDTH


def fit(rows, labels, actions, features):
    """Class-balanced logistic loss over all teacher trials, with full-batch Adam."""
    x = np.asarray(rows, dtype=np.float64)
    y = np.asarray(labels)
    if (
        x.ndim != 3
        or x.shape != (len(x), len(actions), len(features))
        or y.shape != x.shape[:2]
        or y.dtype.kind not in "biu"
        or set(np.unique(y)) != {0, 1}
        or not np.isfinite(x).all()
        or len(actions) < 2
        or len(set(actions)) != len(actions)
        or not features
        or len(set(features)) != len(features)
    ):
        raise ValueError(
            "Need a binary outcome for each distinct option and finite input"
        )
    x = x.reshape(-1, len(features))
    y = y.reshape(-1).astype(np.float64)
    center = x.mean(axis=0)
    scale = np.maximum(0.05, x.std(axis=0))
    x = (x - center) / scale
    weights = np.where(y > 0, 0.5 / y.sum(), 0.5 / (len(y) - y.sum()))
    rng = np.random.default_rng(73)
    hidden = rng.normal(0, np.sqrt(2 / (len(features) + WIDTH)), (len(features), WIDTH))
    bias = np.zeros(WIDTH)
    output = rng.normal(0, 1 / np.sqrt(WIDTH), WIDTH)
    params = [hidden, bias, output]
    first = [np.zeros_like(w) for w in params]
    second = [np.zeros_like(w) for w in params]
    for step in range(1, 401):
        h = np.tanh(x @ hidden + bias)
        p = 1 / (1 + np.exp(-np.clip(h @ output, -60, 60)))
        residual = (p - y) * weights
        dh = residual[:, None] * output * (1 - h * h)
        derivatives = (x.T @ dh, dh.sum(axis=0), h.T @ residual)
        for w, g, m, v in zip(params, derivatives, first, second):
            m *= 0.9
            m += 0.1 * g
            v *= 0.999
            v += 0.001 * g * g
            w -= 0.02 * (m / (1 - 0.9**step)) / (np.sqrt(v / (1 - 0.999**step)) + 1e-8)
    # Fold centring and scaling into the first affine layer. Ranking logits
    # requires neither a sigmoid nor a separate preprocessing file in Play.
    hidden /= scale[:, None]
    bias -= center @ hidden
    return dict(
        schema=SCHEMA,
        actions=list(actions),
        features=list(features),
        hidden=hidden.tolist(),
        bias=bias.tolist(),
        output=output.tolist(),
    )
