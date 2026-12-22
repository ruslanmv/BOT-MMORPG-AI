"""Independent evaluation: offline classification metrics and simulator rollouts.

Seeds for simulator evaluation come from ranges that never overlap the
teacher/training ranges, so the held-out test is independent by construction.
Validation seeds are used for selection; test seeds are evaluated once.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable, Sequence

import numpy as np

# Disjoint seed ranges (documented so a reviewer can check independence).
SEED_RANGES = {
    "teacher": (0, 99_999),
    "improve": (100_000, 199_999),
    "val": (500_000, 599_999),
    "test": (900_000, 999_999),
}


def seeds(kind: str, n: int, offset: int = 0) -> list[int]:
    lo, hi = SEED_RANGES[kind]
    out = list(range(lo + offset, lo + offset + n))
    if out and out[-1] > hi:
        raise ValueError(f"seed range {kind} exhausted")
    return out


def macro_f1(
    y_true: np.ndarray, y_pred: np.ndarray, num_classes: int
) -> dict[str, Any]:
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    per: dict[int, float] = {}
    present = sorted(set(y_true.tolist()))
    for c in present:
        tp = int(np.sum((y_pred == c) & (y_true == c)))
        fp = int(np.sum((y_pred == c) & (y_true != c)))
        fn = int(np.sum((y_pred != c) & (y_true == c)))
        denom = 2 * tp + fp + fn
        per[c] = (2 * tp / denom) if denom else 0.0
    return {
        "samples": len(y_true),
        "accuracy": float(np.mean(y_true == y_pred)) if len(y_true) else 0.0,
        "macro_f1": float(np.mean(list(per.values()))) if per else 0.0,
        "per_class_f1": {str(k): round(v, 4) for k, v in per.items()},
        "classes_present": len(present),
        "num_classes": int(num_classes),
    }


PREDICT_BATCH_SIZE = 64


def predict_classes(
    model, frames: np.ndarray, batch: int = PREDICT_BATCH_SIZE
) -> np.ndarray:
    import torch

    model.eval()
    out: list[np.ndarray] = []
    with torch.no_grad():
        for i in range(0, len(frames), batch):
            x = (
                torch.from_numpy(frames[i : i + batch])
                .permute(0, 3, 1, 2)
                .float()
                .div_(255.0)
            )
            out.append(model(x).argmax(1).cpu().numpy())
    return np.concatenate(out) if out else np.zeros(0, dtype=np.int64)


def model_policy(model) -> Callable[[np.ndarray], int]:
    import torch

    model.eval()

    def act(obs: np.ndarray) -> int:
        with torch.no_grad():
            x = torch.from_numpy(obs[None]).permute(0, 3, 1, 2).float().div_(255.0)
            return int(model(x).argmax(1).item())

    return act


def random_policy(n_actions: int, seed: int) -> Callable[[np.ndarray], int]:
    rng = np.random.default_rng(seed)
    return lambda _obs: int(rng.integers(0, n_actions))


def rollout_eval(
    policy: Callable[[np.ndarray], int],
    seed_list: Sequence[int],
    sim_factory: Callable[[], Any],
    should_stop: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Run the policy alone (teacher disconnected) on the given seeds."""
    sim = sim_factory()
    success = 0
    steps: list[int] = []
    for s in seed_list:
        if should_stop:
            should_stop()
        obs = sim.reset(s)
        info: dict[str, Any] = {"reached_goal": False}
        while not sim.done:
            obs, _r, _d, info = sim.step(policy(obs))
        success += int(info["reached_goal"])
        steps.append(sim.steps)
    n = len(seed_list)
    return {
        "episodes": n,
        "successes": success,
        "success_rate": success / n if n else 0.0,
        "mean_steps": float(np.mean(steps)) if steps else 0.0,
        "seed_first": int(seed_list[0]) if n else None,
        "seed_last": int(seed_list[-1]) if n else None,
    }


def gate(
    candidate: float,
    baseline: float,
    min_improvement: float,
    previous: float | None = None,
) -> dict[str, Any]:
    """Accept only if the candidate beats the baseline by the margin and,
    when a previously accepted model exists, strictly improves on it (an
    equal score is "no evidence of improvement": keep the existing version).
    """
    reasons: list[str] = []
    if candidate < baseline + min_improvement:
        reasons.append(
            f"candidate {candidate:.3f} does not beat baseline {baseline:.3f} by {min_improvement:.2f}"
        )
    if previous is not None and not candidate > previous:
        reasons.append(
            f"candidate {candidate:.3f} does not improve on previous accepted {previous:.3f}"
        )
    return {"accepted": not reasons, "reasons": reasons}


def summarize(values: Iterable[float]) -> dict[str, float]:
    v = np.asarray(list(values), dtype=float)
    return {"mean": float(v.mean()) if v.size else 0.0, "n": int(v.size)}
