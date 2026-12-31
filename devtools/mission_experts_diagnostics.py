"""Offline teacher-action and CPU diagnostics for frozen MissionWorld players."""

from fractions import Fraction
from statistics import median
from time import perf_counter_ns

import numpy as np
import torch

from bot_mmorpg.plugins.mission.world import ACTIONS
from devtools.mission_experts import ARMS, KINDS, SEEDS, encode, lesson

WARMUP = 8
PAIRS = 60
READS = ("shared_all", "separate_all", "routed", "archived")


def _auc(positive, scores):
    """Probability that a positive outranks a negative, with half credit for ties."""
    negatives = np.sort(scores[~positive])
    positives = scores[positive]
    low = negatives.searchsorted(positives, side="left")
    high = negatives.searchsorted(positives, side="right")
    return Fraction(int((low + high).sum()), 2 * len(negatives) * len(positives))


def _mission_auc(labels, scores):
    if labels.ndim != 1 or not np.isin(labels, range(len(ACTIONS))).all():
        raise ValueError("Invalid teacher actions")
    support = {name: int((labels == i).sum()) for i, name in enumerate(ACTIONS)}
    include = [i for i, n in enumerate(support.values()) if 0 < n < len(labels)]
    result = {
        "support": support,
        "excluded": [name for i, name in enumerate(ACTIONS) if i not in include],
        "by_seed": {},
        "mean_shared": None,
        "mean_separate": None,
        "mean_delta": None,
        "passed": False,
    }
    if not include:
        return result

    means = {}
    for arm in ("shared", "separate"):
        total = Fraction()
        for seed in SEEDS:
            p = scores[arm, seed]
            if p.shape != (len(labels), len(ACTIONS)) or not np.isfinite(p).all():
                raise ValueError("Invalid action probabilities")
            macro = sum(_auc(labels == i, p[:, i]) for i in include) / len(include)
            result["by_seed"].setdefault(str(seed), {})[arm] = float(macro)
            total += macro
        means[arm] = total / len(SEEDS)
        result["mean_" + arm] = float(means[arm])
    delta = means["shared"] - means["separate"]
    result.update(mean_delta=float(delta), passed=delta >= -Fraction(1, 50))
    return result


def _active_metrics(labels, scores):
    result = _mission_auc(labels, scores)
    del result["passed"]
    for arm in ("shared", "separate"):
        total = 0
        for seed in SEEDS:
            if not len(labels):
                continue
            correct = int((scores[arm, seed].argmax(axis=1) == labels).sum())
            total += correct
            result["by_seed"].setdefault(str(seed), {})[arm + "_top1"] = correct / len(
                labels
            )
        result[f"mean_{arm}_top1"] = (
            total / (len(labels) * len(SEEDS)) if len(labels) else None
        )
    return result


def _encoder(models, archived):
    reference = models["single", SEEDS[0]]
    frozen = reference.backbone.state_dict()
    for arm in ARMS:
        for seed in SEEDS:
            net = models[arm, seed]
            net.eval()
            state = net.backbone.state_dict()
            if (
                any(p.requires_grad for p in net.backbone.parameters())
                or state.keys() != frozen.keys()
                or any(not torch.equal(v, frozen[k]) for k, v in state.items())
            ):
                raise ValueError("Expected identical frozen encoders")
    archived.eval()
    if any(
        p.device.type != "cpu"
        for net in (*models.values(), archived)
        for p in net.parameters()
    ):
        raise ValueError("CPU diagnostics require CPU models")
    return reference


def _traces(models, archived, ids):
    cnn = _encoder(models, archived)
    auc = {}
    active_auc = {}
    samples = {}
    for index, kind in enumerate(KINDS):
        nets = {
            (label, seed): models[arm, seed]
            for label, arm in (("shared", "experts"), ("separate", kind))
            for seed in SEEDS
        }
        predictions = {key: [] for key in nets}
        targets = []
        active = []
        for world in ids:
            frames, labels, keep = lesson(world, kind, with_cut=True)
            if not len(labels) or len(frames) != len(labels):
                raise ValueError("Incomplete teacher trace")
            if not 1 <= keep <= len(labels):
                raise ValueError("Invalid active teacher length")
            # A causal forward pass per episode resets history at every boundary.
            [(x, _, _)] = encode(cnn, [(frames, labels, index)])
            targets.append(labels)
            active.append(np.arange(len(labels)) < keep)
            for key, net in nets.items():
                logits = net.logits(x[None], torch.tensor([index]))[0]
                predictions[key].append(logits.double().softmax(-1).numpy())
            # The archived v2 CNN differs. Cache its own preceding frames.
            if index not in samples and len(labels) >= 15:
                samples[index] = (
                    frames[14:15].copy(),
                    x[:14].clone(),
                    archived.features(frames[:14]),
                )
        labels = np.concatenate(targets) if targets else np.array([], dtype=int)
        scores = {
            key: np.concatenate(parts) for key, parts in predictions.items() if parts
        }
        auc[kind] = _mission_auc(labels, scores)
        # Descriptive only. Retain the winning action in each episode and
        # reuse the exact same predictions as the full-trace gate.
        mask = np.concatenate(active) if active else np.array([], dtype=bool)
        active_auc[kind] = _active_metrics(
            labels[mask], {key: p[mask] for key, p in scores.items()}
        )
    return auc, active_auc, samples


def _read(net, frame, history, kinds):
    # Recompute the current frame on every call, even on repeated inputs.
    seq = torch.cat((history, net.features(frame)))[None]
    return net.logits(seq.expand(len(kinds), -1, -1), kinds)[:, -1]


def _timings(models, archived, samples, seed):
    shared = models["experts", seed]
    separate = [models[k, seed] for k in KINDS]
    all_kinds = torch.arange(len(KINDS))
    routes = all_kinds.split(1)
    times = {key: [] for key in READS}
    for i in range(-WARMUP, PAIRS):
        route = i % len(KINDS)
        frame, history, v2_history = samples[route]
        calls = {
            "shared_all": lambda: _read(shared, frame, history, all_kinds),
            "separate_all": lambda: [
                _read(net, frame, history, k) for net, k in zip(separate, routes)
            ],
            "routed": lambda: _read(shared, frame, history, routes[route]),
            "archived": lambda: _read(archived, frame, v2_history, routes[route]),
        }
        # Rotate position in each pair to distribute warm-cache effects.
        offset = i % len(READS)
        for key in READS[offset:] + READS[:offset]:
            start = perf_counter_ns()
            calls[key]()
            elapsed = perf_counter_ns() - start
            if i >= 0:
                times[key].append(elapsed)
    return times


def _summary(times):
    ns = {key: median(times[key]) for key in READS}
    return {
        "median_ms": {key: value / 1e6 for key, value in ns.items()},
        "shared_ratio": ns["shared_all"] / ns["separate_all"],
        "routed_ratio": ns["routed"] / ns["archived"],
        "passed": 10 * ns["shared_all"] <= 7 * ns["separate_all"],
    }


@torch.inference_mode()
def diagnostics(models, archived, ids):
    """Consume only caller-provided raw teacher IDs. Run after freezing all models."""
    ids = tuple(ids)
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate teacher ID")
    threads = torch.get_num_threads()
    try:
        torch.set_num_threads(1)
        auc, active_auc, samples = _traces(models, archived, ids)
        timing = {"passed": False, "pairs_per_seed": 0}
        if len(samples) == len(KINDS):
            runs = {
                str(seed): _timings(models, archived, samples, seed) for seed in SEEDS
            }
            pooled = {k: [t for run in runs.values() for t in run[k]] for k in READS}
            timing = {
                **_summary(pooled),
                "pairs_per_seed": PAIRS,
                "warmup_per_seed": WARMUP,
                "by_seed": {s: _summary(run) for s, run in runs.items()},
            }
        return {
            "auc": auc,
            "auc_pass": all(row["passed"] for row in auc.values()),
            "active_auc": active_auc,
            "timing": timing,
            "timing_pass": timing["passed"],
        }
    finally:
        torch.set_num_threads(threads)
