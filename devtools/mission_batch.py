"""Batch only neural inference. The existing referee still owns each mission.

One lane runs one job at a time. Every lane either requests its next action
or retires, including on an exception. Only the serving thread uses the model.
"""

from __future__ import annotations

from collections import OrderedDict, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Condition

import numpy as np
import torch

from bot_mmorpg.plugins.mission import policies, spec
from bot_mmorpg.plugins.mission.skills import SkillManager
from bot_mmorpg.plugins.mission.world import ACTIONS
from devtools import mission_compare


class _Player(policies.ModelPlayer):
    """Keep normal ModelPlayer.commit and act, with per-attempt memory."""

    def __init__(self, server, name):
        self.server = server
        self.name = name
        self.action = None

    def reset(self, kind):
        self.kind = kind
        self.skills = SkillManager()
        self.history = deque(maxlen=15)

    def propose(self, frame):
        server = self.server
        with server.ready:
            if server.stopped:
                raise RuntimeError("mission batch stopped")
            self.action = None
            server.requests.append((self, frame))
            if len(server.requests) == server.live:
                server.ready.notify_all()
            server.ready.wait_for(lambda: self.action is not None or server.stopped)
            if server.stopped:
                raise RuntimeError("mission batch stopped")
            return self.skills.check(self.action)


class _Server:
    def __init__(self, net, count):
        self.net = net.eval()
        self.ready = Condition()
        self.requests = []
        self.cache = OrderedDict()
        self.live = count
        self.stopped = False
        self.failure = None

    def lane(self, jobs, results, indices, name):
        try:
            for i in indices:
                results[i] = jobs[i](_Player(self, name))
        except BaseException as exc:
            with self.ready:
                if self.failure is None:
                    self.failure = exc
        finally:
            with self.ready:
                self.live -= 1
                self.ready.notify_all()

    def infer(self):
        # Pixel equality only. The bounded cache belongs to one fixed encoder.
        keys = [frame.tobytes() for _, frame in self.requests]
        missing = {
            key: frame
            for key, (_, frame) in zip(keys, self.requests)
            if key not in self.cache
        }
        if missing:
            features = self.net.features(np.stack(list(missing.values())))
            if features.ndim != 2 or len(features) != len(missing):
                raise ValueError("one feature row required per picture")
            for key, row in zip(missing, features):
                self.cache[key] = row.clone()  # Avoid retaining entire batches.

        groups = defaultdict(list)
        for key, (player, _) in zip(keys, self.requests):
            player.history.append(self.cache[key])
            self.cache.move_to_end(key)
            groups[len(player.history)].append(player)
        while len(self.cache) > 512:
            self.cache.popitem(last=False)

        # The TCN pads each layer itself. Left-padding a short history with
        # features would add bias and mission embeddings to nonexistent frames.
        for length, players in groups.items():
            x = torch.stack([f for p in players for f in p.history])
            kinds = torch.tensor(
                [spec.KINDS.index(p.kind) for p in players], dtype=torch.long
            )
            scores = self.net.logits(x.view(len(players), length, -1), kinds)
            if (
                scores.shape != (len(players), length, len(ACTIONS))
                or not torch.isfinite(scores[:, -1]).all()
            ):
                raise ValueError("invalid action scores")
            for p, action in zip(players, scores[:, -1].argmax(dim=-1).tolist()):
                p.action = action

    @torch.inference_mode()
    def serve(self):
        with self.ready:
            while self.live:
                self.ready.wait_for(
                    lambda: self.failure is not None or len(self.requests) == self.live
                )
                if self.failure is not None:
                    raise self.failure
                if self.requests:
                    self.infer()
                    self.requests.clear()
                    self.ready.notify_all()
            if self.failure is not None:
                raise self.failure


def run_jobs(net, jobs, batch_size=24, *, name=None):
    """Run independent callables in parallel with a fresh ModelPlayer per job."""
    jobs = list(jobs)
    if type(batch_size) is not int or batch_size < 1:
        raise ValueError("batch_size must be a positive integer")
    if not jobs:
        return []
    count = min(batch_size, len(jobs))
    server = _Server(net, count)
    results = [None] * len(jobs)
    with ThreadPoolExecutor(max_workers=count) as pool:
        try:
            for i in range(count):
                pool.submit(
                    server.lane,
                    jobs,
                    results,
                    range(i, len(jobs), count),
                    name or "student",
                )
            server.serve()
        finally:
            # Release every blocked producer before executor shutdown, including
            # on failed inference, interrupted submission or a failed referee.
            with server.ready:
                server.stopped = True
                server.ready.notify_all()
    return results


def run_batch(net, name, kind, seeds, batch_size=24):
    """Return normal mission_compare reports in requested seed order."""
    jobs = [partial(mission_compare.run, kind=kind, seed=seed) for seed in seeds]
    return run_jobs(net, jobs, batch_size, name=name)
