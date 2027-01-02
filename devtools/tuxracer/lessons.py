"""Lessons for the picture player: practice courses only, the game's own physics, drawn as the player will see it.

The teacher looks ahead: at every moment it copies the game's state, tries about thirty short futures in the real physics and says the best first
step (agent.inc, plan). Round 0 the teacher drives (with pushes off the good way), later the picture player drives and the teacher only corrects.

    python lessons.py OUT --teacher best.npy [--student net.pt] [--tag r1] [--share 0.5]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("ETR_TASK", "tux-racer")
sys.path.insert(0, str(HERE.parent / "extreme_tux_racer"))
import look  # noqa: E402
from courses import PRACTICE  # noqa: E402

RUN = os.environ.get("ETR_RUN", "/dev/shm/etr/run.sh")
SIZE = 640 * 360 * 3


class World:
    """One game without a window for people: gives pictures, takes keys."""

    def __init__(self, teacher, quiet=False):
        self.dir = tempfile.TemporaryDirectory(dir="/dev/shm")
        fifo = f"{self.dir.name}/eyes"
        os.mkfifo(fifo)
        env = {**os.environ, "ETR_EYES": fifo, "ETR_NOJUMP": "1", "ETR_TEACHER": "straight" if quiet else "plan" if teacher == "plan" else "net", "LP_NUM_THREADS": "1"}
        self.p = subprocess.Popen([RUN], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)  # fmt: skip
        self.fifo, self.eyes = fifo, None
        self.until("ready")
        with open(f"{self.dir.name}/w", "wb") as f:
            f.write(np.load(teacher).astype(np.float32).tobytes() if teacher != "plan" else b"")
        if teacher != "plan":
            self.ask(f"weights {self.dir.name}/w", "ok")

    def until(self, *starts):
        while line := self.p.stdout.readline():
            if line.startswith(starts):
                return line.strip()
        raise RuntimeError("the game stopped")

    def ask(self, text, *starts):
        self.say(text)
        return self.until(*starts)

    def say(self, text):
        self.p.stdin.write(text + "\n")
        self.p.stdin.flush()

    def read(self, n):
        data = b""
        while len(data) < n:
            part = self.eyes.read(n - len(data))
            if not part:
                raise RuntimeError("no more pictures")
            data += part
        return data

    def drive(self, course, mirror, shift, driver, limit=200, start=0.0, patience=25, late=1):
        """driver(picture, teacher's choice, race time) -> (turn, paddle, brake); gives what was seen and what the teacher said."""
        length = float(self.ask(f"load {course[0]} {course[1]} 0 {mirror}", "loaded 1").split()[-1])
        self.say(f"see {shift} {patience} {limit} {start * length:.1f}")
        if self.eyes is None:
            self.eyes = open(self.fifo, "rb")
        backs = 0
        seen, said, waiting = [], [], [(0.0, 0, 0)] * late  # keys arrive a picture or two later, as in the real game
        while True:
            head = np.frombuffer(self.read(76), np.float32)
            img = np.frombuffer(self.read(SIZE), np.uint8).reshape(360, 640, 3)[::-1]
            if head[0]:
                break
            if head[9] > backs and hasattr(driver, "put_back"):  # the player knows when it pressed that key
                driver.put_back()
            backs = head[9]
            small, act = look.small(img), head[6:9]
            turn, paddle, brake = driver(small, act, float(head[2]))
            if len(said) % 2 == 0:  # keeps ten of the twenty pictures a second
                seen.append(small)
            said.append((*act, head[2], head[5], turn, *head[10:19]))
            waiting.append((turn, int(paddle), int(brake)))
            self.say("{:.3f} {} {}".format(*waiting.pop(0)))
        return np.array(seen, np.uint8), np.array(said, np.float32)[::2], json.loads(self.until("{"))


class Teacher:
    """The teacher drives, but now and then something pushes the penguin aside, so that the lessons also show the way back."""

    def __init__(self, rng):
        self.rng, self.push, self.until = rng, 0.0, 0.0

    def __call__(self, img, act, t):
        if t > self.until:
            self.push = float(self.rng.choice([0, 0, 0, -1, 1])) * self.rng.uniform(0.6, 1.6)
            self.until = t + self.rng.uniform(0.3, 1.2)
        return float(np.clip(act[0] + self.push, -1, 1)), act[1], act[2]


class Student:
    def __init__(self, net, rng, share):
        self.eye, self.rng, self.share, self.mine, self.until = look.Eye(net), rng, share, True, 0.0
        self.pulse = look.Pulse()

    def put_back(self):
        self.eye.put_back()

    def __call__(self, img, act, t):
        if t > self.until:  # takes turns with the teacher
            self.mine, self.until = self.rng.random() < self.share, t + self.rng.uniform(1, 4)
        turn, paddle, brake = self.eye(img)
        key = self.pulse(turn)  # presses keys as in the real game
        return (key, paddle, brake) if self.mine else tuple(act)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("--teacher", default="plan", help="plan: tries short futures in the game's own physics; or a brain from practice.py")
    ap.add_argument("--student")
    ap.add_argument("--share", type=float, default=0.7)
    ap.add_argument("--tag", default="r0")
    ap.add_argument("--runs", type=int, default=2, help="of every practice course")
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--limit", type=float, default=60)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(abs(hash(a.tag)) % 2**31 if not a.tag[1:].isdigit() else int(a.tag[1:]))
    jobs = [(c, int(rng.integers(2)), round(float(rng.uniform(-2, 2)), 2), int(rng.integers(1e9)), k, float(rng.uniform(0, 0.9)) * (k > 0)) for k in range(a.runs) for c in PRACTICE]  # fmt: skip

    def work(s):
        w = World(a.teacher)
        for course, mirror, shift, seed, k, start in jobs[s :: a.procs]:
            r = np.random.default_rng(seed)
            t0 = time.time()
            seen, said, end = w.drive(course, mirror, shift, Student(a.student, r, a.share) if a.student else Teacher(r), a.limit, start, late=int(r.choice([1, 1, 2])))  # fmt: skip
            np.save(out / f"{a.tag}-{course[1]}-{k}.seen.npy", seen)
            np.save(out / f"{a.tag}-{course[1]}-{k}.said.npy", said)
            print(json.dumps({"course": course[1], "mirror": mirror, "pictures": len(seen), "s": round(time.time() - t0), **end}), flush=True)  # fmt: skip
        w.say("quit")

    with ThreadPoolExecutor(a.procs) as ex:
        list(ex.map(work, range(a.procs)))


if __name__ == "__main__":
    main()
