"""One neural network learns to duel: first it copies the scripted fighter, then it practises and keeps what works.

    python -m devtools.teeworlds.learn copy  OUT.pt [minutes] [wide]     lessons on made-up arenas; wide = numbers in each layer
    python -m devtools.teeworlds.learn play  IN.pt OUT.pt [minutes] [mirror] [made]     practice matches against the scripted fighter and older selves
    python -m devtools.teeworlds.learn test  NET.pt practice|check|made [vary]     vary: play as in practice, not always the favourite
"""

import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from devtools.teeworlds.duel import CHECK, HOLD, PRACTICE, SCRIPT, Arena, match

KINDS = [3, 2, 2, 2, 6]  # direction, jump, hook, fire, weapon (0 = keep)
CUTS = np.cumsum(KINDS).tolist()
WORKERS, PER, STEPS = 4, 32, 256
GAMMA, LAM = 0.9975, 0.97
SHAKE = -2.5  # the aim never shakes by more than 0.08 (about 5 degrees) while it practises
LONG = 12000 // HOLD  # decisions until an arena starts again (4 minutes)


# the same place seen in a mirror (left and right swapped): which numbers swap places, which change their sign
RAYS = 24
WIDE, HIGH = 31, 19  # the map around the player, in tiles: 0 air, 1 wall, 2 spikes, 3 wall without hook
SEEN = 146 + 2 + WIDE * HIGH
PLACE = np.arange(SEEN)
PLACE[148:] = 148 + np.arange(WIDE * HIGH).reshape(HIGH, WIDE)[:, ::-1].ravel()
PLACE[28:100] = [28 + 3 * ((RAYS // 2 - j) % RAYS) + c for j in range(RAYS) for c in range(3)]
SIGN = np.ones(SEEN, "f4")
SIGN[[1, 22, 25, 101, 103, 106, 116, *range(119, 136, 3), 137, 139, 142, 144, 146]] = -1


def mirror_view(x):
    return x[..., PLACE] * SIGN


def mirror_act(a):
    b = np.array(a, "f4")
    b[..., 0], b[..., 5] = -b[..., 0], np.arctan2(np.sin(b[..., 5]), -np.cos(b[..., 5]))
    return b


class Net(nn.Module):
    maps = True  # False: leave the small map out (its weights stay zero)

    wide = 256

    def __init__(self, size: int):
        super().__init__()
        size, wide = 146, Net.wide
        self.a, self.b = nn.Linear(size, wide), nn.Linear(wide, wide)
        self.map1, self.map2 = nn.Conv2d(3, 8, 5, 2), nn.Conv2d(8, 16, 3, 2)
        self.mapa, self.mapv = nn.Linear(16 * 3 * 6 + 2, wide), nn.Linear(16 * 3 * 6 + 2, wide)
        for m in (self.mapa, self.mapv):  # starts without any effect, so an older network plays on unchanged
            nn.init.zeros_(m.weight), nn.init.zeros_(m.bias)
        self.do = nn.Linear(wide, CUTS[-1])
        self.aim, self.aim0 = nn.Linear(wide, 3), nn.Linear(size, 2)  # a direct line from what it sees to where it aims
        self.va, self.vb, self.v = nn.Linear(size, wide), nn.Linear(wide, wide), nn.Linear(wide, 1)
        nn.init.orthogonal_(self.do.weight, 0.01), nn.init.orthogonal_(self.aim.weight, 0.01)

    def forward(self, x):
        g, x = x[:, 146:], x[:, :146]
        t = g[:, 2:].view(-1, HIGH, WIDE)
        ma = mv = 0
        if Net.maps:
            t = torch.stack([(t == 1) | (t == 3), t == 2, t == 3], 1).float()
            t = torch.relu(self.map2(torch.relu(self.map1(t)))).flatten(1)
            t = torch.cat([t, g[:, :2]], 1)
            ma, mv = self.mapa(t), self.mapv(t)
        h = torch.tanh(self.b(torch.tanh(self.a(x) + ma)))
        m = self.aim(h)
        v = torch.tanh(self.vb(torch.tanh(self.va(x) + mv)))
        return self.do(h), m[:, :2] + self.aim0(x), (m[:, 2] - 1.5).clamp(-4, SHAKE), self.v(v)[:, 0]


def parts(z):
    return [z[:, a:b] for a, b in zip([0] + CUTS[:-1], CUTS)]


def choose(net, x, best=False):
    """-> what to press, its index form, its log-probability, the value"""
    z, m, s, v = net(x)
    idx, lp = [], 0
    for p in parts(z):
        p = F.log_softmax(p, 1)
        k = p.argmax(1) if best else torch.multinomial(p.exp(), 1)[:, 0]
        idx.append(k)
        lp = lp + p.gather(1, k[:, None])[:, 0]
    e = torch.zeros_like(s) if best else torch.randn_like(s)
    angle = torch.atan2(m[:, 1], m[:, 0]) + e * s.exp()
    lp = lp - 0.5 * e**2 - s
    i = torch.stack(idx, 1)
    act = torch.cat([(i[:, :1] - 1).float(), i[:, 1:4].float(), (i[:, 4:] - 1).float(), angle[:, None]], 1)
    return act, i, lp, v


def judge(net, x, i, angle):
    z, m, s, v = net(x)
    lp, ent = 0, 0
    for k, p in enumerate(parts(z)):
        p = F.log_softmax(p, 1)
        lp = lp + p.gather(1, i[:, k : k + 1])[:, 0]
        ent = ent - (p.exp() * p).sum(1)
    d = angle - torch.atan2(m[:, 1], m[:, 0])
    d = torch.atan2(torch.sin(d), torch.cos(d))
    return lp - 0.5 * (d / s.exp()) ** 2 - s, ent, v


class Crowd:
    """Many arenas at once. Side `me` learns; the other is the scripted fighter or an older self."""

    def __init__(self, k: int, old_share: float, flips: bool = False, made: int = 0):
        self.made = made  # how many made-up arenas to draw from (0 = only the eight practice maps)
        self.rng = np.random.default_rng(1000 + k + int(time.time()) % 100000)
        self.g = [self.arena(j) for j in range(PER)]
        self.me = np.array([(j // 8 + k) % 2 for j in range(PER)])
        self.old = np.array([j < old_share * PER for j in self.rng.permutation(PER)])
        for g, me, old in zip(self.g, self.me, self.old):
            g.mode[1 - me] = not old
            g.step(1)
        self.age = self.rng.integers(0, LONG, PER)
        self.flips = flips
        self.flip = self.rng.random(PER) < (0.5 if flips else 0)
        self.tally = np.zeros(4)  # points for and against the script, seconds, falls

    def arena(self, j):
        name = f"../made/{self.rng.integers(self.made)}" if self.made and j % 4 else PRACTICE[(j // (4 if self.made else 1)) % 8]
        return Arena(name, int(self.rng.integers(1, 1 << 30)))

    def see(self, mine=True):
        x = np.stack([g.obs[m if mine else 1 - m] for g, m in zip(self.g, self.me)])
        x[self.flip] = mirror_view(x[self.flip])
        return torch.from_numpy(x)

    def step(self, act, other=None):
        gain, over = np.zeros(PER, "f4"), np.zeros(PER, "f4")
        if self.flip.any():
            act = np.where(self.flip[:, None], mirror_act(act), act)
            other = None if other is None else np.where(self.flip[:, None], mirror_act(other), other)
        for j, g in enumerate(self.g):
            m, was = self.me[j], g.told.copy()
            g.act[m] = act[j]
            if self.old[j]:
                g.act[1 - m] = other[j]
            g.step()
            d = g.told - was
            mine, his = d[m, 0], d[1 - m, 0]
            r = mine - his
            if was[m, 4] and g.told[m, 4]:
                r += 0.04 * d[m, 1]
            if was[1 - m, 4] and g.told[1 - m, 4]:
                r -= 0.05 * min(0, d[1 - m, 1])
            gain[j] = r
            if not self.old[j]:
                self.tally += max(0, mine), max(0, his), HOLD / 50, mine < 0
            self.age[j] += 1
            if self.age[j] >= LONG:
                self.age[j], over[j] = 0, 1
                self.flip[j] = self.flips and self.rng.random() < 0.5
                if self.made and j % 4 and self.rng.random() < 0.4:  # the game keeps 0.5 MB of every map it closes
                    mode = g.mode.copy()
                    g.close()
                    self.g[j] = Arena(f"../made/{self.rng.integers(self.made)}", int(self.rng.integers(1, 1 << 30)))
                    self.g[j].mode[:] = mode
                    self.g[j].step(1)
                else:
                    g.reset()
        return gain, over


def worker(k, pipe, size, old_share, flips, made, maps, wide):
    Net.maps, Net.wide = maps, wide
    torch.set_num_threads(1)
    torch.manual_seed(k + int(time.time()))
    net, old = Net(size), Net(size)
    c = Crowd(k, old_share, flips, made)
    while True:
        try:
            msg = pipe.recv()
        except EOFError:  # the main program is done
            return
        net.load_state_dict(msg[0])
        old.load_state_dict(msg[1])
        X, I, A, P, V, R, D = [], [], [], [], [], [], []
        with torch.no_grad():
            for _ in range(STEPS):
                x = c.see()
                act, i, lp, v = choose(net, x)
                other = choose(old, c.see(False))[0].numpy() if c.old.any() else None
                r, over = c.step(act.numpy(), other)
                for a, b in zip((X, I, A, P, V, R, D), (x, i, act[:, 5], lp, v, torch.from_numpy(r), torch.from_numpy(over))):
                    a.append(b)
            last = net(c.see())[3]
            adv, run = [], 0
            for t in reversed(range(STEPS)):
                nxt = last if t == STEPS - 1 else V[t + 1]
                keep = 1 - D[t]
                run = R[t] + GAMMA * nxt * keep - V[t] + GAMMA * LAM * keep * run
                adv.append(run)
            adv = torch.stack(adv[::-1])
        out = [torch.cat(list(z)).numpy() for z in (X, I, A, P)] + [adv.flatten().numpy(), (adv + torch.stack(V)).flatten().numpy()]
        pipe.send((out, c.tally.copy()))
        c.tally[:] = 0


def save(net, path):
    torch.save(net.state_dict(), str(path) + ".new")
    Path(str(path) + ".new").replace(path)


def play(src, dst, minutes, flips=False, made=0, maps=True, old_share=0.3, lr=1e-4, first=12):
    # first: so many rounds only the judge of the situation learns, then the player too
    Net.maps = maps
    size = Arena(PRACTICE[0], 1).obs.shape[1]
    net = load(src)
    opt = torch.optim.Adam(net.parameters(), lr=lr, eps=1e-5)
    ctx, pipes = mp.get_context("spawn"), []
    for k in range(WORKERS):
        a, b = ctx.Pipe()
        ctx.Process(target=worker, args=(k, b, size, old_share, flips, made, maps, Net.wide), daemon=True).start()
        pipes.append(a)
    past = [{k: v.clone() for k, v in net.state_dict().items()}]
    t0, n, tally, learn = time.time(), 0, np.zeros(4), 0.0
    while time.time() - t0 < minutes * 60:
        for p in pipes:
            p.send((net.state_dict(), past[np.random.randint(len(past))]))
        got = [p.recv() for p in pipes]
        t1 = time.time()
        tally = tally + sum(g[1] for g in got)
        X, I, A, P, G, T = (torch.from_numpy(np.concatenate([g[0][q] for g in got])) for q in range(6))
        G = (G - G.mean()) / (G.std() + 1e-6)
        torch.set_num_threads(4)
        now = 1 - (time.time() - t0) / (minutes * 60)
        for q in opt.param_groups:
            q["lr"] = lr * max(0.1, now)
        kl = 0.0
        for _ in range(2):
            for j in torch.randperm(len(X)).split(1024):
                lp, ent, v = judge(net, X[j], I[j], A[j])
                up = (lp - P[j]).exp()
                loss = 0.5 * F.mse_loss(v, T[j])
                if n >= first:
                    loss = loss - torch.min(up * G[j], up.clamp(0.8, 1.2) * G[j]).mean() - 0.001 * ent.mean()
                opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), 0.5)
                opt.step()
            kl = float((P[j] - lp).mean())
            if kl > 0.03:
                break
        n, learn = n + 1, learn + time.time() - t1
        if n % 10 == 0:
            f, a, s, falls = tally
            print(json.dumps({"min": round((time.time() - t0) / 60, 1), "moments": n * len(X), "for": round(f / s * 60, 2), "against": round(a / s * 60, 2),
                              "falls": round(falls / s * 60, 2), "kl": round(kl, 4), "learn_share": round(learn / (time.time() - t0), 2), "noise": round(float(net(X[:2000])[2].exp().mean()), 3)}), flush=True)  # fmt: skip
            tally = np.zeros(4)
            save(net, dst)
        if n % 75 == 0:
            past = (past + [{k: v.clone() for k, v in net.state_dict().items()}])[-12:]
    save(net, dst)


def load(path):
    state = torch.load(path, weights_only=True)
    Net.wide = state["a.weight"].shape[0]
    net = Net(SEEN)
    net.load_state_dict(state, strict=False)
    return net


def _lesson(job):
    k, state, steps, Net.wide = job
    torch.set_num_threads(1)
    c = Crowd(k, 0, made=560)
    net = Net(c.g[0].obs.shape[1])
    if state:
        net.load_state_dict(state)
    X, Y = [], []
    drive = c.rng.random(PER) < (0.6 if state else 0)  # who plays: the pupil or the teacher; the teacher always answers
    for _ in range(steps):
        x, y = c.see(), np.stack([g.ask(m) for g, m in zip(c.g, c.me)])
        X.append(x.numpy()), Y.append(y)
        act = y.copy()
        if state:
            with torch.no_grad():
                act[drive] = choose(net, x)[0].numpy()[drive]
        c.step(act)
    X, Y = np.concatenate(X), np.concatenate(Y)
    keep = X[:, 0] > 0
    X, Y = X[keep], Y[keep]
    turn = c.rng.random(len(X)) < 0.5  # half of the lessons are seen in a mirror
    X[turn], Y[turn] = mirror_view(X[turn]), mirror_act(Y[turn])
    return X[:, :148], X[:, 148:].astype("i1"), Y


def copy(dst, minutes, wide=512):
    Net.wide = wide
    t0, state, data = time.time(), None, []
    size = Arena(PRACTICE[0], 1).obs.shape[1]
    net = Net(size)
    opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    with mp.get_context("spawn").Pool(4, maxtasksperchild=1) as pool:
        for turn in range(99):
            if time.time() - t0 > minutes * 60:
                break
            data = (data + pool.map(_lesson, [(100 * turn + k, state, 1500, wide) for k in range(4)], chunksize=1))[-24:]
            X = torch.from_numpy(np.concatenate([d[0] for d in data]))
            M = torch.from_numpy(np.concatenate([d[1] for d in data]))
            Y = torch.from_numpy(np.concatenate([d[2] for d in data]))
            for q in opt.param_groups:
                q["lr"] = 1e-3 * max(0.05, 1 - (time.time() - t0) / (minutes * 60))
            I = torch.stack([Y[:, 0] + 1, Y[:, 1], Y[:, 2], Y[:, 3], Y[:, 4] + 1], 1).long()
            torch.set_num_threads(4)
            hit = np.zeros(6)
            for ep in range(3):
                for j in torch.randperm(len(X)).split(2048):
                    z, m, s, _ = net(torch.cat([X[j], M[j].float()], 1))
                    a = Y[j, 5]
                    off = 1 - (F.normalize(m, dim=1) * torch.stack([a.cos(), a.sin()], 1)).sum(1)
                    loss = sum(F.cross_entropy(p, I[j, k]) for k, p in enumerate(parts(z))) + 3 * off.mean() + 0.1 * (s + 2).pow(2).mean()
                    opt.zero_grad()
                    loss.backward()
                    opt.step()
                    if ep == 2:
                        see = X[j, 100] > 0  # how far the aim is off while it sees the opponent, in degrees (the middle one)
                        hit += [*[float((p.argmax(1) == I[j, k]).float().mean()) for k, p in enumerate(parts(z))], float(torch.rad2deg(torch.acos((1 - off[see]).clamp(-1, 1))).median())]
            state = {k: v.clone() for k, v in net.state_dict().items()}
            save(net, dst)
            print(turn, len(X), (hit / (len(X) // 2048 + 1)).round(3).tolist(), round((time.time() - t0) / 60, 1), "min", flush=True)


def _test(job):
    path, name, seed, side, vary = job
    torch.set_num_threads(1)
    torch.manual_seed(5)
    net = Net(SEEN) if path == "random" else load(path)

    def me(obs):
        with torch.no_grad():
            return choose(net, torch.from_numpy(obs[None]), best=not vary)[0][0].numpy()

    p = [me, SCRIPT]
    r = match(name, seed, p if side == 0 else p[::-1])
    return {**r, "side": side, "won": r["points"][side] > r["points"][1 - side]}


def test(path, maps, first, vary=False):
    jobs = [(path, maps[i % len(maps)], first + i, (i // len(maps)) % 2, vary) for i in range(48)]
    with mp.get_context("spawn").Pool(4, maxtasksperchild=6) as pool:
        rows = pool.map(_test, jobs, chunksize=1)
    by = {m: [(r["points"][r["side"]], r["points"][1 - r["side"]]) for r in rows if r["map"] == m] for m in maps}
    for m, v in by.items():
        print(m, v)
    mine, his = (round(float(np.mean([v[q] for m in by.values() for v in m])), 1) for q in (0, 1))
    print("won", sum(r["won"] for r in rows), "of", len(rows), "points", mine, "to", his)


if __name__ == "__main__":
    what, *a = sys.argv[1:]
    if what == "copy":
        copy(a[0], float(a[1]) if len(a) > 1 else 10, int(a[2]) if len(a) > 2 else 512)
    elif what == "play":
        play(a[0], a[1], float(a[2]) if len(a) > 2 else 60, "mirror" in a, 560 if "made" in a else 0, "nomap" not in a)
    else:
        test(a[0], {"practice": PRACTICE, "check": CHECK, "made": [f"../made/{k}" for k in range(560, 584)]}[a[1]], 3000, "vary" in a)
