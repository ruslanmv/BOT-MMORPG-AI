"""Fit a shared action scorer from whole, verified AutoTeach episodes."""

from __future__ import annotations

import numpy as np

from bot_mmorpg.plugins.ai_training import dataset as ds
from bot_mmorpg.plugins.gameplay.action_ranker import ActionRanker
from devtools.play.lessons import checked_episodes


def fit(x, labels, actions, features):
    """Minimize softmax cross-entropy + L2 by damped Newton steps on CPU."""
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(labels)
    n, k, d = len(x), len(actions), len(features)
    if (
        x.shape != (n, k, d)
        or not np.isfinite(x).all()
        or not n
        or not d
        or k < 2
        or len(set(features)) != d
        or len(set(actions)) != k
        or y.shape != (n,)
        or y.dtype.kind not in "iu"
        or set(y) != set(range(k))
    ):
        raise ValueError("need finite examples for every distinct action")
    # Use differences to each chosen row. The target logit is now always 0.
    z = x - x[np.arange(n), y, None, :]
    w = np.zeros(d)
    penalty = 0.05

    def loss(v):
        return np.logaddexp.reduce(z @ v, axis=1).sum() + penalty * (v @ v) / 2

    for _ in range(40):
        logits = z @ w
        p = np.exp(logits - logits.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        mean = (p[:, :, None] * z).sum(axis=1)
        gradient = mean.sum(axis=0) + penalty * w
        if np.max(np.abs(gradient)) < 1e-7:
            break
        centered = (z - mean[:, None, :]) * np.sqrt(p[:, :, None])
        matrix = centered.reshape(-1, d)
        delta = np.linalg.solve(matrix.T @ matrix + penalty * np.eye(d), gradient)
        before = loss(w)
        for _ in range(20):
            if loss(w - delta) <= before:
                w -= delta
                break
            delta *= 0.5
        else:
            raise ValueError("action optimizer failed to descend")
    return dict(
        schema="action-ranker.v1",
        actions=list(actions),
        features=list(features),
        weights=w.tolist(),
    )


def train(plan, root, dataset, fit_worlds, features, make_encoder):
    """Encode before revealing each label. Reset memory on world boundaries."""
    episodes = checked_episodes(plan, root, dataset)
    if not 0 < fit_worlds < len(episodes):
        raise ValueError("keep whole diagnostic worlds outside training")
    data = []
    for entry in episodes:
        frames, y, mask = ds.load_episode(root / "premium/datasets", dataset, entry)
        contexts = entry["meta"].get("context", [{}] * len(y))
        if (
            not 0 < len(y) <= plan.max_steps
            or len(y) != entry["frames"]
            or y.dtype.kind not in "iu"
            or np.any(y < 0)
            or np.any(y >= len(plan.actions))
            or mask.dtype.kind != "b"
            or not mask.all()
            or not isinstance(contexts, list)
            or len(contexts) != len(y)
        ):
            raise ValueError("missing or invalid action or context")
        encoder = make_encoder()
        rows = []
        for image, ctx, label in zip(frames, contexts, y):
            rows.append(encoder.encode(image, ctx).copy())
            encoder.advance(int(label))
        data.append((np.stack(rows), y))
    train_x, train_y = zip(*data[:fit_worlds])
    model = fit(
        np.concatenate(train_x), np.concatenate(train_y), plan.actions, features
    )
    ranker = ActionRanker(model, actions=plan.actions, features=features)
    correct = [np.array([ranker.predict(row) for row in x]) == y for x, y in data]
    report = {}
    for split, samples in (
        ("train", correct[:fit_worlds]),
        ("diagnostic", correct[fit_worlds:]),
    ):
        report[split] = {
            "worlds": len(samples),
            "decisions": sum(map(len, samples)),
            "correct": int(np.concatenate(samples).sum()),
            "mean_world_agreement": float(np.mean([s.mean() for s in samples])),
        }
    return model, report
