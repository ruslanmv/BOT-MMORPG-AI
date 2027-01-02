"""Why does the player lose? Swap one part of it with the scripted fighter's choice and count the wins again.

    python -m devtools.teeworlds.why NET

Only for measuring on practice, unseen made-up and check maps: a real player never gets help from the script.
"""

import json
import multiprocessing as mp
import sys

import numpy as np
import torch

from devtools.teeworlds.duel import CHECK, POINTS, PRACTICE, SECONDS, Arena
from devtools.teeworlds.learn import Net, choose

#        who moves, who aims and fires, ticks for one decision
WAYS = {
    "script, every tick": ("script", "script", 1),
    "script, every 2 ticks": ("script", "script", 2),
    "script, every 4 ticks": ("script", "script", 4),
    "network": ("net", "net", 4),
    "network, every 2 ticks": ("net", "net", 2),
    "network moves, script shoots": ("net", "script", 4),
    "script moves, network shoots": ("script", "net", 4),
}


def one(job):
    way, path, name, seed, side = job
    torch.set_num_threads(1)
    moves, shoots, hold = WAYS[way]
    g, net = Arena(name, seed), None
    if "net" in (moves, shoots):
        net = Net(g.obs.shape[1])
        net.load_state_dict(torch.load(path, weights_only=True), strict=False)
    g.mode[:] = [s != side for s in range(2)]
    g.step(1)
    for _ in range(SECONDS * 50 // hold):
        mine = theirs = None
        if net is not None:
            with torch.no_grad():
                mine = choose(net, torch.from_numpy(g.obs[side][None]), best=True)[0][0].numpy()
        if "script" in (moves, shoots):
            theirs = g.ask(side)
        a = np.array(theirs if moves == "script" else mine)
        b = theirs if shoots == "script" else mine
        if not (a[2] and moves == "script"):  # the hook of the script needs its own aim
            a[3:] = b[3:]
        g.act[side] = a
        g.step(hold)
        if g.told[:, 0].max() >= POINTS:
            break
    p = g.told[:, 0].astype(int).tolist()
    g.close()
    return way, name, p[side], p[1 - side]


if __name__ == "__main__":
    groups = {"practice": PRACTICE, "check": CHECK, "made": [f"../made/{k}" for k in range(560, 584)]}
    jobs = [(w, sys.argv[1], m[i % len(m)], 5000 + i, i // len(m) % 2) for w in WAYS for m in groups.values() for i in range(16)]  # fmt: skip
    with mp.get_context("spawn").Pool(4, maxtasksperchild=8) as pool:
        rows = pool.map(one, jobs, chunksize=1)
    where = {n: k for k, m in groups.items() for n in m}
    for w in WAYS:
        mine = [r for r in rows if r[0] == w]
        won = {k: sum(r[2] > r[3] for r in mine if where[r[1]] == k) for k in groups}
        print(json.dumps({"who": w, "won of 16": won, "points": [round(float(np.mean([r[q] for r in mine])), 1) for q in (2, 3)]}))  # fmt: skip
