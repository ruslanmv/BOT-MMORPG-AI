"""Train the Veloren quest walker alone through the night, gently (development only).

python devtools/veloren/overnight.py --prefix v --first 4 --hours 9

One small step after the other, never two together: 2 practice worlds and 6 characters record for a while, the worlds
close, the PC rests, the network trains, rests, and walks in the 2 check worlds next to the straight line. The best
network by that walking test is noted in state.json. Every finished step is saved there, so after a shutdown the same
command goes on where it stopped; it never starts again by itself. It stops for good when the PC is unplugged, when the
battery drains although it is plugged in, when the GPU stays warm, at the time limit, when three rounds bring nothing
new, or as soon as the file STOP exists in the work folder. It never touches the final-test worlds.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "windows_pc"))
import gentle  # noqa: E402
import quest_env as q  # noqa: E402

PRACTICE = [(1101, 1104), (1102, 1105), (1103, 1106)]
CHECK = (1201, 1202)
FINAL = {1301, 1302, 1303, 1304}


class Stop(Exception):
    pass


def better(best: dict | None, new: dict) -> bool:
    """A new network replaces the best one only when it reached a clearly larger share of at least 20 walks."""
    if new["walks"] < 20:
        return False
    return best is None or new["share"] > best["share"] + 0.02


class Night:
    def __init__(self, a):
        self.a, self.work = a, Path(a.work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.file = self.work / "state.json"
        self.state = (
            json.loads(self.file.read_text(encoding="utf-8"))
            if self.file.exists()
            else {"done": [], "tests": {}}
        )
        self.end = time.time() + a.hours * 3600

    def save(self) -> None:
        part = self.file.with_suffix(".part")
        part.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        part.replace(self.file)

    def say(self, **k) -> None:
        line = json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), **k})
        print(line, flush=True)
        with open(self.work / "night.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def ok(self) -> None:
        why = gentle.unsafe(*gentle.power())
        if (self.work / "STOP").exists():
            why = "the STOP file is there"
        if time.time() > self.end:
            why = "the time is up"
        t = gentle.gpu_temp()
        if t is not None and t >= 82:
            why = f"the GPU is at {t} C"
        if why:
            raise Stop(why)

    def run(self, cmd: list, out: Path | None = None) -> str:
        """One program at a time, watched every few seconds; everything it started ends with it when we must stop."""
        self.ok()
        log = open(self.work / "last-step.log", "w+", encoding="utf-8")
        p = subprocess.Popen(
            [sys.executable, *map(str, cmd)],
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            while p.poll() is None:
                time.sleep(5)
                self.ok()
        finally:
            if p.poll() is None:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/PID", str(p.pid), "/T", "/F"],
                        capture_output=True,
                    )
                else:
                    p.kill()
                p.wait()
            log.seek(0)
            text = log.read()
            log.close()
        if p.returncode:
            raise Stop(f"a step failed ({p.returncode}): {text.strip()[-300:]}")
        return text

    def rest(self) -> None:
        for _ in range(int(self.a.rest_s // 5)):
            time.sleep(5)
            self.ok()

    def worlds(self, seeds, base: int) -> list:
        assert not FINAL & set(seeds), (
            "the final-test worlds are only made for the final test"
        )
        gentle.check_size(worlds=len(seeds))
        got = []
        try:
            for i, s in enumerate(seeds):
                got.append(q.Server(s, base + i, Path(self.a.worlds) / f"w{s}"))
        except BaseException:
            for s in got:
                s.close()
            raise
        return got

    def step(self, name: str, fn) -> None:
        if name in self.state["done"]:
            return
        self.say(start=name, power=gentle.power(), gpu=gentle.gpu_temp())
        fn()
        self.state["done"].append(name)
        self.save()
        self.say(done=name, power=gentle.power(), gpu=gentle.gpu_temp())
        self.rest()

    def night(self) -> None:
        a, r = self.a, self.a.first
        while True:
            data, models = Path(a.data), Path(a.models)
            new, model = (
                data / f"{a.prefix}{r}",
                models / f"{a.prefix}{r}" / "walker.pt",
            )

            def record():
                old = models / f"{a.prefix}{r - 1}" / "walker.pt"
                seeds, ports = PRACTICE[r % len(PRACTICE)], "14200,14201"
                for f in new.glob("*"):  # an interrupted recording of this very round
                    f.unlink()
                servers = self.worlds(seeds, 14200)
                try:
                    self.run([HERE / "quest_collect.py", "--ports", ports, "--bots", 3, "--minutes", a.minutes, "--beta", 0.15,
                              "--model", old, "--seed", 100 + r, "--out", new])  # fmt: skip
                finally:
                    for s in servers:
                        s.close()

            def train():
                folders = [data / f"{a.prefix}{k}" for k in range(r + 1)]
                self.run(
                    [
                        HERE / "quest_train.py",
                        "--data",
                        *folders,
                        "--out",
                        model.parent,
                        "--epochs",
                        12,
                    ]
                )

            def test():
                rows = {}
                servers = self.worlds(CHECK, 14210)
                try:
                    for name in (f"learned:{model.as_posix()}", "straight"):
                        text = self.run([HERE / "quest_walktest.py", "--ports", "14210,14211", "--bots", 3, "--minutes", 6,
                                         "--walkers", name])  # fmt: skip
                        rows["network" if name != "straight" else name] = json.loads(
                            text.strip().splitlines()[-1]
                        )
                finally:
                    for s in servers:
                        s.close()
                self.state["tests"][str(r)] = rows
                if better(self.state.get("best"), rows["network"]):
                    self.state["best"] = {
                        **rows["network"],
                        "round": r,
                        "model": str(model),
                    }
                self.say(round=r, network=rows["network"]["share"], straight=rows["straight"]["share"],
                         best=self.state.get("best", {}).get("round"))  # fmt: skip

            self.step(f"record {r}", record)
            self.step(f"train {r}", train)
            self.step(f"test {r}", test)
            if r - self.state.get("best", {}).get("round", r) >= 3:
                raise Stop("three rounds without a better network")
            r += 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--prefix", default="v")
    ap.add_argument(
        "--first",
        type=int,
        required=True,
        help="first round to record; the one before must be trained",
    )
    ap.add_argument("--hours", type=float, default=9)
    ap.add_argument("--minutes", type=float, default=20, help="recording per round")
    ap.add_argument("--rest-s", type=float, default=120)
    ap.add_argument("--work", default="E:/botmmo-results/vel/night")
    ap.add_argument("--data", default="E:/botmmo-data/veloren-quest")
    ap.add_argument("--models", default="H:/botmmo/vel-models")
    ap.add_argument("--worlds", default="H:/botmmo/vel-worlds")
    a = ap.parse_args(argv)
    n = Night(a)
    try:
        while True:  # another heavy job may still be finishing
            try:
                gentle.begin("the overnight training")
                break
            except SystemExit as e:
                n.ok()
                print(e, file=sys.stderr, flush=True)
                time.sleep(60)
        n.night()
    except Stop as e:
        n.say(stopped=str(e), best=n.state.get("best"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
