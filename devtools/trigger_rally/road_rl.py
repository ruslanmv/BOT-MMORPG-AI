"""The neural driver learns from its own experience (reinforcement learning, PPO).

It starts anywhere on a practice road, earns points for getting ahead, and loses points for
leaving the road, missing a checkpoint or crashing. No teacher is needed after the first minute.

    python -m devtools.trigger_rally.road_rl train TEACHER.json OUT.npz MINUTES [FROM.npz]
    python -m devtools.trigger_rally.road_rl test MODEL.npz check
"""

import json
import math
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .fetch import ROOT
from .road_drive import HZ, PAST, drive, gates_of, line
from .road_practice import keys, road
from .road_student import AHEAD, K, notes
from .road_teacher import teacher
from .roads import RADIUS, ROADS, edge_metres

HIDDEN = 128
OLD = 3 + 5 + 2 + K + 6 * K
INPUTS = OLD + K + 3  # plus how much road is left beside the line, and where the next checkpoint is
FLIP = np.ones(INPUTS, np.float32)  # the same road in a mirror
FLIP[[1, 2, 6, 8]] = -1
FLIP[10 : 10 + 2 * K] = -1
FLIP[OLD + K] = -1
SHARE = 2.5  # the game adds 2.5 s for each second off the road
SLOW = 4.0  # m/s
CRASH = 20.0  # as bad as losing 100 m: one crash on a whole road means it is not passed


MISS = 8.0  # a missed checkpoint costs more than driving past it can bring
_room = {}


def room(rd):
    """Metres from the line to the edge of the road, at the same places ahead."""
    if rd.key not in _room:
        n, hz = rd.info["pixels"], rd.info["hz"]
        wide = edge_metres(np.fromfile(ROADS / rd.key / "r.raw", np.uint8).reshape(n, n) == 255, hz)
        cell = np.floor(rd.route / hz + 0.5).astype(int) % n
        free = np.minimum(wide[cell[:, 1], cell[:, 0]], 12.0) / 6 - 1
        at = np.minimum(np.arange(len(free))[:, None] + AHEAD, len(free) - 1)
        _room[rd.key] = free[at]
    return _room[rd.key]


def grown(flat):
    """An older network gets the inputs it does not know yet, with weight zero."""
    rest = (1 + HIDDEN + 1) * HIDDEN + (HIDDEN + 1) * 2
    had = len(flat) - rest
    return np.r_[flat[:had], np.zeros(INPUTS * HIDDEN - had), flat[had:]]


def sense(rd, i, s, last, gate):
    """Speed, turning, sliding; the feeling of the body; its last move; the road ahead."""
    v = math.hypot(s[5], s[6])
    dx, dy = s[3:5]
    slip = math.atan2(dx * s[6] - dy * s[5], dx * s[5] + dy * s[6]) if v > 3 else 0.0
    at = np.minimum(i + AHEAD, len(rd.route) - 1)
    off = rd.route[at] - s[:2]
    side = np.arctan2(dx * off[:, 1] - dy * off[:, 0], off @ np.array([dx, dy]) + 1e-6)
    body = (s[10] / 5, 3 * s[11], s[12], s[13], s[14] - 1)
    x = np.r_[v / 25.0, s[7], 2.0 * slip, body, last, side, notes(rd)[i], room(rd)[i], to_gate(rd, gate, s)]
    return np.clip(x, -5, 5).astype(np.float32)


def to_gate(rd, gate, s):
    """Direction and distance of the next checkpoint. After a miss this shows the way back."""
    goals = rd.info["goals"]
    if gate >= len(goals):
        return 0.0, 1.0, 0.0
    x, y = goals[gate][0] - s[0], goals[gate][1] - s[1]
    far = math.hypot(x, y)
    return math.atan2(s[3] * y - s[4] * x, s[3] * x + s[4] * y), min(far, 120.0) / 60 - 1, float(far < RADIUS + 15)


def layers_of(flat, out):
    sizes, made, k = (INPUTS, HIDDEN, HIDDEN, out), [], 0
    for a, b in zip(sizes, sizes[1:]):
        made.append((flat[k : k + a * b].reshape(a, b), flat[k + a * b : k + a * b + b]))
        k += a * b + b
    return made


def think(layers, x):
    for w, b in layers[:-1]:
        x = np.tanh(x @ w + b)
    return np.clip(x @ layers[-1][0] + layers[-1][1], -1, 1)


def pedals(a, s):
    """Two outputs: steering, and one pedal axis (forward = gas, back = brake).

    Almost standing still, the car always gets gas. Before this limit the network sometimes
    braked to a stop in front of a hard place and then never left.
    """
    if math.hypot(s[5], s[6]) < SLOW:
        a = (a[0], max(a[1], 0.6))
    return float(a[0]), float(max(0.0, a[1])), float(max(0.0, -a[1]))


def player(flat):
    layers, last, gate = layers_of(grown(flat), 2), [np.zeros(2)], [0]

    def policy(rd, i, s):
        goals = rd.info["goals"]
        if gate[0] < len(goals) and math.dist(s[:2], goals[gate[0]]) < RADIUS:
            gate[0] += 1
        last[0] = think(layers, sense(rd, i, s, last[0], gate[0]))
        return pedals(last[0], s)

    return policy


def net_file(rd, flat, name, seconds=6):
    """Everything the physics program needs to let this network look ahead by itself."""
    gates = gates_of(rd)
    table = np.c_[notes(rd), room(rd)]
    parts = [[1, seconds, len(rd.route), table.shape[1], K, *AHEAD], rd.route.ravel(), table.ravel()]
    parts += [[len(gates)], np.ravel(gates), [3]]
    for w, b in layers_of(grown(flat), 2):
        parts += [w.shape, w.ravel(), b]
    folder = ROOT / "ahead"
    folder.mkdir(exist_ok=True)
    path = (folder / f"{name}-{rd.key}.net").resolve()
    np.concatenate([np.ravel(p).astype(np.float32) for p in parts]).tofile(path)
    return path


def own_lap(job):
    """`shake`: a different, invisibly small trembling. Whether a hard road is passed can hang on
    the last digit of one move, so one lap per road is a poor measure."""
    flat, car, key, *shake = job
    policy = player(flat)
    if not shake or not shake[0]:
        return drive(road(key), policy, car=car)
    rng = np.random.default_rng(shake[0])

    def trembling(rd, i, s):
        turn, gas, brake = policy(rd, i, s)
        return min(1.0, max(-1.0, turn + 1e-3 * rng.normal())), gas, brake

    return drive(road(key), trembling, car=car)


def measure(pool, flat, car, which, times=4):
    """Passed roads on average over several laps, and every lap."""
    names = keys(which)
    laps = list(pool.map(own_lap, [(flat, car, k, n) for n in range(times) for k in names], chunksize=2))
    return sum(v["passed"] for v in laps) / times, laps


_gates = {}


def session(job):
    """Several short drives with a bit of random trying out. Returns what happened."""
    flat, spread, car, names, seed, steps, hard = job
    rng = np.random.default_rng(seed)
    layers = layers_of(flat, 2)
    xs, acts, pays, ends, tails, falls = [], [], [], [], [], []
    while len(xs) < steps:
        rd = road(names[rng.integers(len(names))])
        if rd.key not in _gates:
            _gates[rd.key] = gates_of(rd)
        route, info, gates = rd.route, rd.info, _gates[rd.key]
        n = len(route)
        flip = FLIP if rng.random() < 0.5 else None
        begin = 0 if rng.random() < 0.25 else int(rng.integers(0, max(1, n - 60)))
        if hard and rng.random() < 0.5:  # again where it crashed lately, with room to get fast
            key, place, _ = hard[rng.integers(len(hard))]
            rd = road(key)
            if key not in _gates:
                _gates[key] = gates_of(rd)
            route, info, gates, n = rd.route, rd.info, _gates[key], len(rd.route)
            begin = max(0, place - int(rng.integers(60, 200)))
        if begin:
            way = route[begin + 3] - route[begin]
            # the car looks along +y at 0 degrees and turns to the left
            pose = [*route[begin], math.degrees(math.atan2(-way[0], way[1]))]
        else:
            pose = [*info["start"], info["degrees"]]
        gate = next((g for g, (at, _, _) in enumerate(gates) if at > begin + 4), len(gates))
        args = [info["pixels"], info["tile"], info["hz"], info["vt"], *pose]
        args += [f"../../cars/{car}.vehicle", 250 // HZ]
        index, last, slow, back, late = begin, np.zeros(2), 0, None, 0
        act = before = last
        length = int(rng.integers(20 * HZ, 70 * HZ))
        with subprocess.Popen(
            [str(ROOT / "drive-road"), *map(str, args)], cwd=ROADS / rd.key,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        ) as proc:  # fmt: skip
            for t in range(length + 1):
                row = proc.stdout.readline().split()
                lost = len(row) != 15
                if not lost:
                    s = tuple(map(float, row))
                    lost = not all(map(math.isfinite, s))
                if t:
                    if lost:
                        pay, over = -CRASH, True
                    else:
                        near = route[index : index + 25] - s[:2]
                        step = int((near**2).sum(1).argmin())
                        index += step
                        v = math.hypot(s[5], s[6])
                        if gate < len(gates) and math.dist(s[:2], gates[gate][1:]) < RADIUS - 1:
                            gate += 1
                            back = None
                        missed = back is None and gate < len(gates) and index > gates[gate][0] + PAST
                        if missed:
                            back, late = math.dist(s[:2], gates[gate][1:]), 0
                            falls.append((rd.key, gates[gate][0], 1))
                        if back is not None:  # now every metre towards the checkpoint counts
                            index, late = min(index, gates[gate][0]), late + 1
                            far = math.dist(s[:2], gates[gate][1:])
                            gain, back = back - far, far
                        slow = slow + 1 if v < 1.5 else 0
                        away = math.dist(s[:2], route[index])
                        crash = s[14] < 0.2 or s[9] != 0 or slow > 2.5 * HZ or away > (40 if back is None else 120)
                        crash = crash or late > 20 * HZ
                        pay = (step * 0.2 if back is None else 0.1 * gain) - MISS * missed - (0 if s[8] else SHARE * 2.5 / HZ)
                        pay -= 0.02 * abs(float(act[0] - before[0]))
                        pay -= CRASH if crash else 0.0
                        over = crash or index >= n - 2
                    if over and pay < -CRASH / 2:
                        falls.append((rd.key, index, 0))
                    pays.append(pay)
                    ends.append(over)
                    if over or t == length:
                        tails.append((len(xs), None if over else sense(rd, index, s, last, gate) * (1 if flip is None else flip)))
                        break
                elif lost:
                    raise RuntimeError("the physics program did not start")
                x = sense(rd, index, s, last, gate)
                seen = x if flip is None else x * flip
                wish = seen
                for w, b in layers[:-1]:
                    wish = np.tanh(wish @ w + b)
                wish = wish @ layers[-1][0] + layers[-1][1]
                wish = wish + spread * rng.normal(size=2)
                xs.append(seen)
                acts.append(wish.astype(np.float32))
                before = last
                act = np.clip(wish, -1, 1)
                if flip is not None:
                    act = act * np.array([-1.0, 1.0])
                last = act
                proc.stdin.write("%.7g %.7g %.7g\n" % pedals(act, s))
                proc.stdin.flush()
            proc.kill()
    return np.array(xs), np.array(acts), np.array(pays, np.float32), np.array(ends), tails, falls


def first_lesson(job):
    """The simple rule-based teacher shows one lap, so the start is not pure chance."""
    params, car, key, seed = job
    rule, last, rows, gate = teacher(tuple(params)), [np.zeros(2)], [], [0]
    push = np.random.default_rng(seed).uniform(-0.3, 0.3, 2000)

    def policy(rd, i, s):
        goals = rd.info["goals"]
        gate[0] += gate[0] < len(goals) and math.dist(s[:2], goals[gate[0]]) < RADIUS
        turn, gas, brake = rule(rd, i, s)
        good = np.array([turn, gas - brake])
        rows.append(np.r_[sense(rd, i, s, last[0], gate[0]), good])
        t = len(rows)
        if (t // 8) % 9 == 5:
            good = np.clip(good + [push[t // 72], 0], -1, 1)
        last[0] = good
        return pedals(good, s)

    drive(road(key), policy, car=car)
    return np.array(rows, np.float32)


def train(pool, given, out, minutes, start=None, steps=64000):
    import torch

    torch.set_num_threads(4)
    torch.manual_seed(3)
    nn, car, names = torch.nn, given["car"], keys("practice")

    def net(outputs):
        return nn.Sequential(
            nn.Linear(INPUTS, HIDDEN), nn.Tanh(), nn.Linear(HIDDEN, HIDDEN), nn.Tanh(),
            nn.Linear(HIDDEN, outputs),
        )  # fmt: skip

    def flat():
        return np.concatenate(
            [v.detach().numpy().ravel() for m in actor[::2] for v in (m.weight.T, m.bias)]
        )

    actor, critic = net(2), net(1)
    begin = time.time()
    if start is None:
        rows = pool.map(first_lesson, [(given["params"], car, k, n) for n, k in enumerate(names)])
        data = torch.from_numpy(np.concatenate(list(rows)))
        opt = torch.optim.Adam(actor.parameters(), 1e-3)
        for _ in range(4000):
            d = data[torch.randint(len(data), (1024,))]
            loss = ((actor(d[:, :-2]) - d[:, -2:]) ** 2 * torch.tensor([3.0, 1.0])).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        print("first lesson", len(data), round(loss.item(), 4), f"{time.time() - begin:.0f} s", flush=True)
    else:
        for m, (w, b) in zip(actor[::2], layers_of(grown(start), 2)):
            m.weight.data = torch.tensor(w.T, dtype=torch.float32).contiguous()
            m.bias.data = torch.tensor(b, dtype=torch.float32)
    spread = nn.Parameter(torch.tensor([-2.1, -1.4] if start is None else [-2.5, -1.7]))
    opt = torch.optim.Adam(
        [dict(params=[*actor.parameters(), spread], lr=2e-4), dict(params=critic.parameters(), lr=6e-4)]
    )
    gamma, lam, best, r, total = 0.998, 0.97, -9.0, 0, 0
    checked, hard, most = 0.0, [], -1
    while time.time() - begin < 60 * minutes:
        left = max(0.1, 1 - (time.time() - begin) / (60 * minutes))  # smaller steps towards the end
        opt.param_groups[0]["lr"], opt.param_groups[1]["lr"] = 2e-4 * left, 6e-4 * left
        now = flat().astype(np.float64)
        jobs = [(now, spread.exp().detach().numpy(), car, names, 7919 * r + w, steps // 2, hard) for w in range(8)]
        got = list(pool.map(session, jobs))
        hard = ([f for g in got for f in g[5]] + hard)[:1500]
        x = torch.from_numpy(np.concatenate([g[0] for g in got]))
        a = torch.from_numpy(np.concatenate([g[1] for g in got]))
        with torch.no_grad():
            value = critic(x)[:, 0].numpy()
        gain = np.zeros(len(x), np.float32)
        k, lengths, crashes = 0, [], 0
        for g in got:
            first = 0
            for stop, tail in g[4]:
                if tail is None:
                    after = 0.0
                    crashes += g[2][stop - 1] < -CRASH / 2
                else:
                    with torch.no_grad():
                        after = critic(torch.from_numpy(tail.astype(np.float32))[None]).item()
                run = 0.0
                for t in range(stop - 1, first - 1, -1):
                    run = g[2][t] + gamma * after - value[k + t] + gamma * lam * run
                    gain[k + t] = run
                    after = value[k + t]
                lengths.append(stop - first)
                first = stop
            k += len(g[0])
        total += len(x)
        adv = torch.from_numpy((gain - gain.mean()) / (gain.std() + 1e-6))
        goal = torch.from_numpy(gain + value)
        with torch.no_grad():
            old = torch.distributions.Normal(actor(x), spread.exp()).log_prob(a).sum(1)
        for _ in range(5):
            for p in torch.randperm(len(x)).split(8192):
                dist = torch.distributions.Normal(actor(x[p]), spread.exp())
                new = dist.log_prob(a[p]).sum(1)
                ratio = (new - old[p]).exp()
                # the judge first learns how good the given driver is, before anything is changed
                loss = -(start is None or r > 2) * torch.min(ratio * adv[p], ratio.clamp(0.8, 1.2) * adv[p]).mean()
                loss = loss + 0.5 * nn.functional.smooth_l1_loss(critic(x[p])[:, 0], goal[p]) / 5
                loss = loss - 0.001 * dist.entropy().sum(1).mean()
                opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_([*actor.parameters(), *critic.parameters()], 0.5)
                opt.step()
            with torch.no_grad():
                moved = (old - torch.distributions.Normal(actor(x), spread.exp()).log_prob(a).sum(1)).mean()
            if moved > 0.03:
                break
        r += 1
        if time.time() - checked > 720 or r == 1:
            checked = time.time()
            now = flat()
            passed, laps = measure(pool, now, car, "check")
            score = float(np.mean([v["score"] for v in laps]))
            pace = np.concatenate([g[2] for g in got]).clip(0).mean()
            print(
                r, f"{total / 1e6:.1f}M steps, {(time.time() - begin) / 60:.0f} min, crashes {crashes}/{len(lengths)},",
                f"pace {pace * 10 * HZ:.1f} m/s, spread {spread.exp().detach().numpy().round(2)},",
                f"misses {sum(f[2] for g in got for f in g[5])}, check {passed:.1f}/30 {score:.3f}:", line(laps), flush=True,
            )  # fmt: skip
            np.savez(str(out).replace(".npz", "-last.npz"), flat=now, car=car)
            if (passed, score) > (most, best):  # the rule counts passed roads
                most, best = passed, score
                np.savez(out, flat=now, car=car)


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        if sys.argv[1] == "train":
            start = None
            if len(sys.argv) > 5:
                with np.load(sys.argv[5], allow_pickle=False) as model:
                    start = model["flat"]
            given = json.loads(open(sys.argv[2]).read())
            train(pool, given, sys.argv[3], float(sys.argv[4]), start)
        elif sys.argv[1] == "test" and sys.argv[3] in ("check", "practice"):
            with np.load(sys.argv[2], allow_pickle=False) as model:
                jobs = [(grown(model["flat"]), str(model["car"]), k) for k in keys(sys.argv[3])]
            laps = list(pool.map(own_lap, jobs))
            print(line(laps))
            for v in laps:
                print(v["road"], v["passed"], v["reset"], v["done"], v["adjusted_s"], v["limit_s"])
