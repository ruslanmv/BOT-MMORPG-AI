"""Find out WHY the dream player loses, before training it any longer.

    export PYTHONPATH=. OMP_NUM_THREADS=1 BOTMMO_DEV=1
    python -m devtools.supertux_player.checks missed DATA.npz DREAM.pt     # which deaths did it not see coming?
    python -m devtools.supertux_player.checks foes DATA.npz DREAM.pt       # which enemies does it predict badly?
    python -m devtools.supertux_player.checks deaths DREAM.pt              # play 21 levels: how sure was it before it lost?
    python -m devtools.supertux_player.checks real DREAM.pt [EVERY_NTH] [SECONDS]  # same planner, but it looks into the real game
    python -m devtools.supertux_player.checks compare NEW.txt OLD.txt      # two `dream test` outputs, level by level

Save the WHOLE output of `dream test` in a file (never through `| head`: that cut one result off).
"""

import json
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch

from . import dream as D
from .learn import Try
from .levels import levels
from .world import MOVES


def _load(data, model):
    both = D.Both().eval()
    both.load_state_dict(torch.load(model, weights_only=True))
    return np.load(data), both


def missed(data, model):
    d, both = _load(data, model)
    cells, nums, lost = d["cells"], d["nums"], d["step"][:, 5] > 0
    with torch.inference_mode():
        risk = torch.sigmoid(both.tux(torch.from_numpy(cells), torch.from_numpy(nums))[:, 5]).numpy()
    at = 9 + 2 * len(D.MOVES)
    foe, spikes = nums[:, at] < 4, ((cells & D.HURT) > 0).any(1)
    for name, m in (("enemy near", foe & ~spikes), ("enemy and danger block", foe & spikes), ("danger block only", ~foe & spikes), ("nothing near", ~foe & ~spikes)):
        k = m & lost
        seen = f"seen {(risk[k] > 0.5).mean():.3f}, thought safe {(risk[k] < 0.1).mean():.3f}" if k.any() else ""
        print(f"{name}: {m.sum()} moments, {k.sum()} lost, {seen}, false alarms {((risk > 0.5) & m & ~lost).sum()}")
    for j in np.flatnonzero(foe & lost & (risk < 0.1))[:: max(1, int((foe & lost & (risk < 0.1)).sum()) // 15)]:
        print("  enemy at %.2f %.2f, speed %.2f %.2f, spiky %d" % tuple(nums[j, at : at + 5]), "| Tux speed %.2f %.2f, ground %d" % tuple(nums[j, :3]))


def foes(data, model):
    d, both = _load(data, model)
    see, kind, go = d["see"], d["kind"], d["go"]
    with torch.inference_mode():
        say = both.foes(torch.from_numpy(d["area"]), torch.from_numpy(see), torch.from_numpy(kind)).numpy()
    off, moved = np.abs(say[:, :2] - go[:, :2]).max(1) * 32, np.abs(go[:, :2]).max(1) * 32
    print("kind: how many, wrong by (pixels), worst 1 in 100, starts from standing still, of these not foreseen")
    for q in np.unique(kind):
        m = kind == q
        start = m & (np.abs(see[:, :2]).max(1) < 0.02) & (moved > 4)
        print(f"{q}: {m.sum()}, {off[m].mean():.2f}, {np.quantile(off[m], 0.99):.1f}, {start.sum()}, {(off[start] > 4).sum()}")


def _play(job):
    model, name, seed = job
    torch.set_num_threads(1)
    state = torch.load(model, weights_only=True)
    t = Try([name], np.random.default_rng(seed))
    t.restart(name, seed)
    head, over, sure, begin = D.Thinker(state, seed), False, [], time.time()
    while not over and t.steps < 900 and time.time() - begin < 16:
        f, seen = t.f, t.map.copy()
        move = head.move(f, seen, t.last)
        sure.append(round(float(head.sure), 2))
        _, over = t.act(move)
    t.world.close()
    if t.end != "lost":
        return f"{name}: {t.end or 'still playing'} after {t.steps}"
    foe = f["foes"][0]
    near = np.hypot(foe[0], foe[1]) < 1.9
    why = f"enemy of kind {foe[7]:.0f}" if near else "danger block" if (seen[0][7:12, 6:9] & D.HURT).any() else "other"
    return f"{name}: lost after {t.steps} by {why}; sure before (1, 2, 3, 4, 6, 9, 13, 18, 24 choices): {[sure[-k] for k in (1, 2, 3, 4, 6, 9, 13, 18, 24) if k <= len(sure)]}"


def deaths(model):
    with ProcessPoolExecutor(4) as pool:
        for text in pool.map(_play, [(model, n, 5) for n in levels("practice")[2::4]]):
            print(text)


class RealThinker(D.Thinker):
    """The same ideas and the same points, but each future is played in a copy of the game.

    Only a check (the player may not do this): if it plays much better, the imagination is the weak part;
    if not, the planning is.
    """

    world = None

    def imagine(self, f, foes, last, plans):
        n, steps = plans.shape
        start = self.togo(np.array([f["x"]], np.float32), np.array([f["y"]], np.float32))[0]
        hold, nearest = np.full(n, start, np.float32), np.full(n, 1e9, np.float32)
        when, safe, air = np.zeros(n), np.ones(n, np.float32), np.zeros(n)
        for i, plan in enumerate(plans):
            self.world.save()
            for k, move in enumerate(plan):
                g, _ = self.world.act(MOVES[move])
                if g["state"]:
                    safe[i] = g["state"] > 0
                    if g["state"] > 0:
                        hold[i] = nearest[i] = -50
                    break
                x, y = np.array([g["x"]], np.float32), np.array([g["y"]], np.float32)
                hole = self.falls(x, y)[0]
                hold[i] = hold[i] if hole else min(self.togo(x, y)[0], start + 40)
                if hold[i] < nearest[i] - 0.05:
                    nearest[i], when[i] = hold[i], k
                air[i] = 0 if g["ground"] else 1.5 * (g["vy"] > 250) + 12 * hole
            self.world.back()
        self.safe = safe
        return safe * (start - 0.7 * hold - 0.3 * np.minimum(nearest, start) + 20) - 0.02 * when - air - 25 * (1 - safe)


def _real(job):
    model, name, seconds = job
    torch.set_num_threads(1)
    t, over, begin = Try([name], np.random.default_rng(11)), False, time.time()
    t.restart(name, 11)
    head = RealThinker(torch.load(model, weights_only=True), 11)
    while not over and t.steps < 16 * 240 and time.time() - begin < seconds:
        head.world = t.world
        head.move(t.f, t.map, t.last)
        for move in head.plan[:4]:  # the real game is slow to look into: think again after four choices
            _, over = t.act(int(move))
            head.memory.add(t.map, t.f["x"], t.f["y"])
            if over:
                break
    t.world.close()
    way = 1.0 if t.end == "finish" else round(min(1 - t.best / max(1.0, t.start), 1), 3)
    return dict(level=name, end=t.end or "time", way=way, seconds=round(t.steps / 16, 1), ms=round((time.time() - begin) / max(1, t.steps) * 1000))


def real(model, every=4, seconds=600):
    with ProcessPoolExecutor(4) as pool:
        for g in pool.map(_real, [(model, n, float(seconds)) for n in levels("practice")[:: int(every)]]):
            print(json.dumps(g), flush=True)


def _read(file):
    return {(g := json.loads(text))["level"]: g for text in open(file) if text.startswith('{"level"')}


def compare(new, old):
    new, old = _read(new), _read(old)
    names, rng = sorted(set(new) & set(old)), random.Random(1)
    for what, value in (("way", lambda g: g["way"]), ("finished", lambda g: float(g["end"] == "finish"))):
        d = [value(new[n]) - value(old[n]) for n in names]
        luck = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(4000))
        a, b = (sum(value(g[n]) for n in names) / len(names) for g in (new, old))
        says = "better" if luck[100] > 0 else "worse" if luck[3899] < 0 else "cannot be said"
        print(f"{what}: new {a:.3f}, old {b:.3f}, difference {a - b:+.3f} (95%: {luck[100]:+.3f} to {luck[3899]:+.3f}) -> {says}")
    print(len(names), "levels; finished by new:", [n for n in names if new[n]["end"] == "finish"], "by old:", [n for n in names if old[n]["end"] == "finish"])


if __name__ == "__main__":
    {"missed": missed, "foes": foes, "deaths": deaths, "real": real, "compare": compare}[sys.argv[1]](*sys.argv[2:])
