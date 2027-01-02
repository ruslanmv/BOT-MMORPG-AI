"""First lesson: the brain copies the hand-written rule on practice mountains, so that practice does not start from nothing.

    python copy_rule.py OUT.npy      (uses the program etr-lesson, which writes down what the rule sees and does)"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from courses import PRACTICE

HIDDEN, ACTIONS, INPUTS = 24, 4, 85
RUN = Path(os.environ.get("ETR_RUN", "/dev/shm/etr/run.sh"))


def lessons(part):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
        words = "".join(f"load {g} {c} 0 {m}\nplay rule {s}\n" for g, c in PRACTICE[part::3] for m, s in ((0, 0.0), (1, 0.7), (0, -1.3), (1, -0.6), (0, 1.9), (1, 1.5)))
        subprocess.run(["bash", "-c", f"sed 's#etr-agent#etr-lesson#' {RUN} > {d}/run.sh; bash {d}/run.sh"], input=words + "quit\n", text=True, capture_output=True,
                       env={**os.environ, "ETR_LESSON": f"{d}/l"})
        return np.fromfile(f"{d}/l", np.float32).reshape(-1, 2 * INPUTS + 2)


with ThreadPoolExecutor(3) as pool:
    data = np.concatenate(list(pool.map(lessons, range(3))))
rng = np.random.default_rng(0)
data = data[rng.permutation(len(data))].astype(np.float64)
o, m, turn, paddle = data[:, :INPUTS], data[:, INPUTS:2 * INPUTS], data[:, -2], data[:, -1]
held = len(data) // 10
p = [rng.normal(0, INPUTS**-0.5, (HIDDEN, INPUTS)), np.zeros(HIDDEN), np.zeros((ACTIONS, HIDDEN)), np.zeros(ACTIONS)]
p[2][:2] = rng.normal(0, 0.1, (2, HIDDEN))
am, av, step = [np.zeros_like(x) for x in p], [np.zeros_like(x) for x in p], 0


def run(a, b):
    ha, hb = np.tanh(a @ p[0].T + p[1]), np.tanh(b @ p[0].T + p[1])
    return ha, hb, np.tanh(ha @ p[2][0] - hb @ p[2][0]), ha @ p[2][1] + hb @ p[2][1] + 2 * p[3][1]


for epoch in range(30):
    for i in range(held, len(data) - 256, 256):
        a, b, t, q = o[i:i + 256], m[i:i + 256], turn[i:i + 256], paddle[i:i + 256]
        ha, hb, yt, yp = run(a, b)
        gt = 2 * (yt - t) * (1 - yt**2) / 256
        gp = (1 / (1 + np.exp(-yp)) - q) / 256 * 0.5
        ga = (np.outer(gt, p[2][0]) + np.outer(gp, p[2][1])) * (1 - ha**2)
        gb = (np.outer(-gt, p[2][0]) + np.outer(gp, p[2][1])) * (1 - hb**2)
        g = [ga.T @ a + gb.T @ b, ga.sum(0) + gb.sum(0), np.zeros_like(p[2]), np.zeros_like(p[3])]
        g[2][0], g[2][1], g[3][1] = gt @ ha - gt @ hb, gp @ ha + gp @ hb, 2 * gp.sum()
        step += 1
        for k in range(4):
            am[k] = 0.9 * am[k] + 0.1 * g[k]
            av[k] = 0.999 * av[k] + 0.001 * g[k] ** 2
            p[k] -= 0.003 * (am[k] / (1 - 0.9**step)) / (np.sqrt(av[k] / (1 - 0.999**step)) + 1e-8)
_, _, yt, yp = run(o[:held], m[:held])
print(f"{len(data)} choices seen; on kept-back ones: steering error {np.abs(yt - turn[:held]).mean():.3f} (doing nothing {np.abs(turn[:held]).mean():.3f}), "
      f"paddling right {((yp > 0) == (paddle[:held] > 0.5)).mean():.1%}")
np.save(sys.argv[1], np.concatenate([x.ravel() for x in p]))
