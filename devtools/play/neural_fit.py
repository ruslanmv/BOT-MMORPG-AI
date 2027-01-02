"""Fit an action-scoring neural network by behavioral cloning, on CPU."""

from __future__ import annotations

import numpy as np

from bot_mmorpg.plugins.gameplay.neural_ranker import SCHEMA, WIDTH


def gradients(x, labels, parameters):
    """Mean softmax cross-entropy, differentiated through the hidden layer."""
    hidden, bias, output = parameters
    h = np.tanh(x @ hidden + bias)
    logits = h @ output
    logits -= logits.max(axis=1, keepdims=True)
    p = np.exp(logits)
    p /= p.sum(axis=1, keepdims=True)
    p[np.arange(len(labels)), labels] -= 1
    p /= len(labels)
    dh = p[..., None] * output * (1 - h * h)
    return [
        x.reshape(-1, x.shape[-1]).T @ dh.reshape(-1, hidden.shape[1]),
        dh.sum(axis=(0, 1)),
        (h * p[..., None]).sum(axis=(0, 1)),
    ]


def fit(rows, labels, actions, features):
    """Deterministic full batch Adam. No teacher calls or test worlds."""
    x = np.asarray(rows, dtype=np.float64)
    y = np.asarray(labels)
    if (
        x.ndim != 3
        or x.shape != (len(x), len(actions), len(features))
        or not x.size
        or not np.isfinite(x).all()
        or len(actions) < 2
        or len(set(actions)) != len(actions)
        or len(set(features)) != len(features)
        or y.shape != (len(x),)
        or y.dtype.kind not in "iu"
        or set(y) != set(range(len(actions)))
    ):
        raise ValueError("need finite examples for every distinct action")
    rng = np.random.default_rng(73)
    params = [
        rng.normal(0, np.sqrt(2 / (len(features) + WIDTH)), (len(features), WIDTH)),
        np.zeros(WIDTH),
        rng.normal(0, 1 / np.sqrt(WIDTH), WIDTH),
    ]
    first = [np.zeros_like(w) for w in params]
    second = [np.zeros_like(w) for w in params]
    for step in range(1, 401):
        for w, g, m, v in zip(params, gradients(x, y, params), first, second):
            m *= 0.9
            m += 0.1 * g
            v *= 0.999
            v += 0.001 * g * g
            w -= 0.02 * (m / (1 - 0.9**step)) / (np.sqrt(v / (1 - 0.999**step)) + 1e-8)
    hidden, bias, output = params
    return dict(
        schema=SCHEMA,
        actions=list(actions),
        features=list(features),
        hidden=hidden.tolist(),
        bias=bias.tolist(),
        output=output.tolist(),
    )
