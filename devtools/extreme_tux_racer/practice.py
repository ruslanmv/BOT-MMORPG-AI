"""Practice: small random changes of the brain race down practice mountains; changes that bring more points stay.

    python practice.py OUT --minutes 60 [--start brain.npy] [--sigma 0.05] [--rate 0.02]

Evolution strategy with mirrored changes. Only practice courses, half of them mirrored, with a slightly shifted start.
The check courses are run once in a while to choose the best brain; the final courses are never touched here."""
import argparse
import json
import os
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from courses import CHECK, PRACTICE

GAME = os.environ.get("ETR_RUN", "/dev/shm/etr/run.sh")
HIDDEN, ACTIONS = 24, 4
WAY = bool(os.environ.get("ETR_NOJUMP"))  # the task of docs/tux-racer-task.md: short pieces of a course, with the "put me back" key


class Game:
    def __init__(self):
        self.p = subprocess.Popen([GAME], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.params = int(self.until("ready").split()[1])
        self.at, self.length = None, 0

    def until(self, *starts):
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("the game stopped")
            if line.startswith(starts):
                return line.strip()

    def ask(self, text, *starts):
        self.p.stdin.write(text + "\n")
        self.p.stdin.flush()
        return self.until(*starts)

    def load(self, course, mirror=0):
        if self.at != (course, mirror):
            self.length = float(self.ask(f"load {course[0]} {course[1]} 0 {mirror}", "loaded 1").split()[-1])
            self.at = (course, mirror)

    def play(self, who="net", shift=0.0):
        return json.loads(self.ask(f"play {who} {shift}", "{"))

    def _file(self, command, numbers, rest, answer):
        with tempfile.NamedTemporaryFile(dir="/dev/shm") as f:
            f.write(numbers.astype(np.float32).tobytes())
            f.flush()
            return self.ask(f"{command} {f.name} {rest}", answer)

    def batch(self, brains, shift, limit, start=0):
        return np.array(json.loads(self._file("batch", brains, f"{len(brains)} {shift} {limit} {start}", "[")), float)

    def weights(self, brain):
        self._file("weights", brain, "", "ok")


def value(r, length):
    """The game's points; a run that gets stuck also pays for the way it did not do."""
    done, seconds, fish, way = r.T
    return fish * 10 - seconds * 10 + way - (1 - done) * 2.5 * (length - way)


def way_value(r, start, limit):
    """Used with the "put me back" key: metres gained in the time given, and 8 metres for every fish. A finish is worth the time left."""
    done, seconds, fish, way = r.T
    gained = way - start
    return gained + 8 * fish + done * (limit - seconds) * 12


def ranks(x):
    return np.argsort(np.argsort(x)) / (len(x) - 1) - 0.5


def exam(games, courses, who="net", brain=None):
    def one(k):
        out = {}
        if brain is not None:
            games[k].weights(brain)
        for c in courses[k :: len(games)]:
            games[k].load(c)
            out[c[1]] = games[k].play(who)
        return out

    with ThreadPoolExecutor(len(games)) as pool:
        return {k: v for d in pool.map(one, range(len(games))) for k, v in d.items()}


def brief(d):
    return f"{np.mean([r['points'] for r in d.values()]):.0f} points, {sum(r['finished'] for r in d.values())}/{len(d)} finished, {sum(r['fish'] for r in d.values())} fish, {sum(min(1, r['dist'] / r['length']) for r in d.values()) / len(d):.0%} of the way"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--start")
    ap.add_argument("--sigma", type=float, default=0.05)
    ap.add_argument("--rate", type=float, default=0.02)
    ap.add_argument("--pairs", type=int, default=40)
    ap.add_argument("--courses", type=int, default=8)
    ap.add_argument("--seconds", type=float, default=45, help="length of a practice piece")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    games = [Game() for _ in range(4)]
    n = games[0].params
    if a.start:
        brain = np.load(a.start)
    else:
        brain = np.zeros(n)
        inputs = (n - HIDDEN * ACTIONS - ACTIONS) // HIDDEN - 1
        brain[: inputs * HIDDEN] = rng.normal(0, 1 / np.sqrt(inputs), inputs * HIDDEN)
        brain[-3] = 0.3  # starts as a penguin that likes to paddle
    log = open(out / "log.txt", "a")

    def say(*t):
        print(*t, flush=True)
        print(*t, file=log, flush=True)

    rule = {k: exam(games, c, "rule") for k, c in (("practice", PRACTICE), ("check", CHECK))}
    say("hand-written rule: practice", brief(rule["practice"]), "| check", brief(rule["check"]))
    old = {**rule["practice"], **rule["check"]}
    limit = {k: 1.4 * r["time"] + 10 if r["finished"] else 300 for k, r in old.items()}  # a practice run much slower than the rule is stopped
    m, v, t0, best, g, bag = np.zeros(n), np.zeros(n), time.time(), -1e9, 0, []
    while time.time() - t0 < a.minutes * 60:
        if g % 10 == 0:
            p, c = exam(games, PRACTICE, "net", brain), exam(games, CHECK, "net", brain)
            both = {**p, **c}
            wins = sum(both[k]["points"] > old[k]["points"] for k in both)
            score = sum(r["finished"] * 300 - r["time"] + 2 * r["fish"] + 300 * r["dist"] / r["length"] for r in both.values()) if WAY else np.mean([r["points"] for r in c.values()]) + np.mean([r["points"] for r in p.values()])
            say(f"{(time.time() - t0) / 60:.1f} min, round {g}: practice {brief(p)} | check {brief(c)} | better than the rule on {wins} of {len(both)}")
            np.save(out / "last.npy", brain)
            if score > best:
                best = score
                np.save(out / "best.npy", brain)
        if len(bag) < a.courses:
            bag = [PRACTICE[i] for i in rng.permutation(len(PRACTICE))]
        jobs = [(bag.pop(), int(rng.integers(2)), round(float(rng.uniform(-2, 2)), 2), float(rng.uniform(0, 0.9)) * (rng.random() < 0.8)) for _ in range(a.courses)]
        eps = rng.normal(size=(a.pairs, n))
        pop = np.concatenate([brain + a.sigma * eps, brain - a.sigma * eps])
        todo = list(jobs)

        def work(k):
            s = np.zeros(len(pop))
            while todo:  # the next free game takes the next mountain
                try:
                    course, mirror, shift, part = todo.pop()
                except IndexError:
                    break
                games[k].load(course, mirror)
                if WAY:
                    start = round(part * games[k].length, 1)
                    s += ranks(way_value(games[k].batch(pop, shift, a.seconds, start), start, a.seconds))
                else:
                    s += ranks(value(games[k].batch(pop, shift, limit[course[1]]), games[k].length))
            return s

        with ThreadPoolExecutor(4) as pool:
            total = sum(pool.map(work, range(4)))
        w = (total[: a.pairs] - total[a.pairs :]) / a.courses
        grad = w @ eps / (a.pairs * a.sigma) - 0.002 * brain
        g += 1
        m = 0.9 * m + 0.1 * grad
        v = 0.99 * v + 0.01 * grad**2
        brain = brain + a.rate * (m / (1 - 0.9**g)) / (np.sqrt(v / (1 - 0.99**g)) + 1e-8)
    for x in games:
        x.p.stdin.write("quit\n")
        x.p.stdin.flush()


if __name__ == "__main__":
    main()
