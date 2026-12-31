"""Private, offline MissionWorld training. Protocol in docs/mission-active-task.md."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

from bot_mmorpg.plugins.mission import policies
from bot_mmorpg.plugins.mission.temporal import PlayNet, to_input
from devtools.mission_bench import CLIP, KINDS, play_episode
from devtools.mission_compare import run, summarize

INITIAL = "4e17fb510141bd654d68cd91737caf17f8ed5ebf136c190248e3e8fc88775608"
ARCHIVED = "99c43f7f21fa2a733b41a26e07e4448b9765e380852fc7e3ee29172736d7ff57"
SEEDS = (17, 29, 43)
LESSONS = (range(100, 280), range(300, 390), range(390, 480))
DEV, CHECK = range(3600, 3620), range(4600, 4660)
SHARED = ("experts", "unmasked")
ARMS = ("single", *SHARED, *KINDS)
IGNORE = -100


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2, allow_nan=False)


def check_splits():
    ids = [
        *LESSONS,
        DEV,
        CHECK,
        range(900, 960),
        range(1900, 1960),
        range(2900, 2960),
        range(3900, 3960),
    ]
    seen = set()
    for seeds in ids:
        # Never instantiate a world here. Manager retries resolve to distinct seeds.
        values = set(seeds) | {s * 1000 + a for s in seeds for a in range(2)}
        if seen & values:
            raise ValueError("Mission split collision")
        seen.update(values)


class MissionHeads(PlayNet):
    """The existing v2 encoder and memory, optionally with one action head per mission."""

    def __init__(self, experts=False):
        super().__init__("mnv3_tcn", size=(144, 160), grid=3)
        self.experts = experts
        if experts:
            self.head = nn.ModuleList(copy.deepcopy(self.head) for _ in KINDS)
        self.backbone.requires_grad_(False)
        self.eval()

    def features(self, frames):
        x = to_input(frames, self.size).contiguous(memory_format=torch.channels_last)
        return self.backbone(x)

    def logits(self, features, kinds):
        x = self.time(self.proj(features) + self.kind_vec(kinds)[:, None, :])
        if not self.experts:
            return self.head(x)
        # Each clip has a single label source. Unselected heads get no loss.
        all_scores = torch.stack([head(x) for head in self.head], dim=1)
        return all_scores[torch.arange(len(kinds), device=kinds.device), kinds]

    def forward(self, clips, kinds):
        b, t = clips.shape[:2]
        return self.logits(self.backbone(clips.flatten(0, 1)).reshape(b, t, -1), kinds)

    def stream(self, frame, kind="farm"):
        self._cache.append(self.features(frame[None])[0])
        x = torch.stack(list(self._cache))[None]
        return self.logits(x, torch.tensor([KINDS.index(kind)]))[0, -1]


def load_model(path, experts=False, expected=None, fork=False):
    """Initialize both arms from the same verified checkpoint before corrections."""
    if expected and digest(path) != expected:
        raise ValueError("Checkpoint digest mismatch")
    state = torch.load(path, weights_only=True, map_location="cpu")
    if fork:
        for param in ("weight", "bias"):
            value = state.pop(f"head.{param}")
            for i in range(len(KINDS)):
                state[f"head.{i}.{param}"] = value
    net = MissionHeads(experts)
    net.load_state_dict(state, strict=True)
    net.backbone.to(memory_format=torch.channels_last)
    return net.eval()


def start_model(root, arm):
    return load_model(
        root / (INITIAL[:16] + ".pt"), arm in SHARED, INITIAL, arm in SHARED
    )


def teacher_check():
    results = {}
    for kind in KINDS:
        rows = [run(policies.Teacher(), kind, seed) for seed in DEV]
        stats = summarize(rows)
        if stats["completed"] < 19 or stats["action_attempt_step_violations"]:
            raise ValueError(f"Teacher failed on {kind}: {stats}")
        results[kind] = stats
    return results


def lesson(seed, kind, student=None, *, with_cut=False):
    trace = {}
    frames, labels, _ = play_episode(
        seed,
        kind,
        policies.Teacher(),
        student,
        beta=0.5,
        rnd=random.Random(seed),
        trace=trace,
    )
    keep = trace["active_steps"]
    if with_cut:
        return frames, labels, keep
    return frames[:keep], labels[:keep]


@torch.no_grad()
def encode(net, episodes):
    # Detach the fixed CNN from the trainable projection. Keep full float32.
    pool = []
    for frames, labels, kind in episodes:
        x = torch.cat(
            [net.features(frames[i : i + 64]) for i in range(0, len(frames), 64)]
        )
        pool.append((x, torch.from_numpy(labels), kind))
    return pool


def corrections(models, seeds):
    from devtools.mission_batch import run_jobs

    pool = {}
    for j, model in enumerate(models):
        # Alternate groups of three so each driver contributes equally per kind.
        indices = [i for i in range(len(seeds)) if (i // 3) % len(models) == j]
        jobs = [
            lambda player, i=i: lesson(seeds[i], KINDS[i % 3], player, with_cut=True)
            for i in indices
        ]
        for i, episode in zip(indices, run_jobs(model, jobs, 24)):
            pool[i] = (*episode, i % 3)
    return [pool[i] for i in range(len(seeds))]


def batches(episodes, seed):
    """Schedule every clip once, ensuring active supervision per mission and update."""
    rng = random.Random(seed)
    active, tail = ([[] for _ in KINDS] for _ in range(2))
    for i, (x, y, k, keep) in enumerate(episodes):
        if not 0 < keep <= len(x) == len(y):
            raise ValueError("Invalid active prefix")
        for start in range(0, len(x), CLIP):
            (active if start < keep else tail)[k].append((i, start))

    if not all(active):
        raise ValueError("Need labeled clips for every mission")
    longest = max(len(a) + len(t) for a, t in zip(active, tail))
    updates = min(min(map(len, active)), (longest + 2) // 3)
    groups = []
    for a, t in zip(active, tail):
        rng.shuffle(a)
        rng.shuffle(t)
        groups.append(a + t)
    for i in range(updates):
        yield [group[i::updates] for group in groups]


def training_batch(data, groups, arm):
    """Drop unscored pixels as well as labels. Only the control uses full recordings."""
    xs, ys, kinds = [], [], []
    for k, clips in enumerate(groups):
        if arm in KINDS and KINDS[k] != arm:
            continue
        for i, start in clips:
            x, y, _, keep = data[i]
            stop = min(start + CLIP, len(y) if arm == "unmasked" else keep)
            if start >= stop:
                continue
            pad = CLIP - (stop - start)
            xs.append(F.pad(x[start:stop], (0, 0, 0, pad)))
            ys.append(F.pad(y[start:stop], (0, pad), value=IGNORE))
            kinds.append(k)
    return torch.stack(xs), torch.stack(ys), torch.tensor(kinds)


def balanced_loss(pred, y, kinds):
    """Each mission has equal weight regardless of the number of short clips."""
    terms = F.cross_entropy(
        pred.transpose(1, 2), y, ignore_index=IGNORE, reduction="none"
    )
    valid = y != IGNORE
    return torch.stack(
        [terms[valid & (kinds == k)[:, None]].mean() for k in kinds.unique()]
    ).mean()


def fit(model, data, arm, seed):
    opt = torch.optim.AdamW(
        (p for p in model.parameters() if p.requires_grad), lr=0.001, weight_decay=1e-4
    )
    losses = []
    # The TCN, projection and readouts have no dropout or batch normalization.
    # Backbone normalization must always remain in eval mode.
    for epoch in range(6):
        total = count = 0
        for groups in batches(data, 100 * seed + epoch):
            x, y, kinds = training_batch(data, groups, arm)
            loss = balanced_loss(model.logits(x, kinds), y, kinds)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += loss.item()
            count += 1
        losses.append(total / count)
    return losses


def lesson_stats(raw):
    """Fingerprint both the paired data and the exact supervised prefixes."""
    full, active = hashlib.sha256(), hashlib.sha256()
    by_kind = {k: {"total": 0, "kept": 0} for k in KINDS}
    for frames, labels, keep, k in raw:
        for h, n in ((full, len(labels)), (active, keep)):
            part = hashlib.sha256(frames[:n].tobytes() + labels[:n].tobytes())
            h.update(part.hexdigest().encode())
        by_kind[KINDS[k]]["total"] += len(labels)
        by_kind[KINDS[k]]["kept"] += keep
    return {
        "count": len(raw),
        "by_kind": by_kind,
        "sha256": full.hexdigest(),
        "active_sha256": active.hexdigest(),
    }


def train(root):
    check_splits()
    torch.set_num_threads(1)
    out = root / "trained"
    out.mkdir()
    stats = {"teacher": teacher_check(), "episodes": [], "losses": {}, "hashes": {}}
    print(stats["teacher"], flush=True)
    models = {(arm, seed): start_model(root, arm) for arm in ARMS for seed in SEEDS}
    cnn = models["single", SEEDS[0]]
    episodes = []
    for index, seeds in enumerate(LESSONS):
        if index == 0:
            raw = [
                (*lesson(s, KINDS[i % 3], with_cut=True), i % 3)
                for i, s in enumerate(seeds)
            ]
        else:
            drivers = [cnn] if index == 1 else [cnn, models["experts", SEEDS[0]]]
            raw = corrections(drivers, seeds)
        info = lesson_stats(raw)
        stats["episodes"].append(info)
        print("lessons", index, info, flush=True)
        encoded = encode(cnn, [(fr, ac, k) for fr, ac, _, k in raw])
        episodes.extend((*row, source[2]) for row, source in zip(encoded, raw))
        del raw, encoded
        if index:
            info["updates_per_epoch"] = sum(1 for _ in batches(episodes, 0))
            # Independent optimizers read the same immutable features. Wait for
            # the entire round before collecting any new student trajectories.
            with ThreadPoolExecutor(max_workers=2) as pool:
                tasks = {
                    key: pool.submit(fit, net, episodes, *key)
                    for key, net in models.items()
                }
                for (arm, seed), task in tasks.items():
                    key = f"{arm}-{seed}"
                    losses = task.result()
                    stats["losses"].setdefault(key, []).append(losses)
                    print("round", index, key, losses[-1], flush=True)
                    if index == 2:
                        path = out / (key + ".pt")
                        torch.save(models[arm, seed].state_dict(), path)
                        stats["hashes"][key] = digest(path)
    write(out / "training.json", stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    train(parser.parse_args().root)
