"""Build our TORCS driver and run races without graphics (dev only; docs/torcs-task.md).

    python devtools/torcs/torcs.py build
    python devtools/torcs/torcs.py stock --split practice check     # the game's own drivers
    python devtools/torcs/torcs.py drive --net NET.txt --split check

Needs Ubuntu's ``torcs`` and ``libplib-dev``, and the game's source headers in ``.dev-data/games/torcs/src`` (``apt-get
source torcs``). Nothing is written into the system: every worker has its own folder with links to the installed game.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1] / ".dev-data" / "games" / "torcs"
GEN = GAME / "gen" / "tracks" / "road"  # our generated practice tracks (tracks.py)
LIB, DATA = Path("/usr/lib/x86_64-linux-gnu/torcs"), Path("/usr/share/games/torcs")
SPLIT = {
    "final": ["aalborg", "brondehach", "e-track-2", "e-track-6", "g-track-1", "ole-road-1", "street-1"],
    "check": ["g-track-2", "ruudskogen", "wheel-1"],
    "practice": ["alpine-1", "alpine-2", "corkscrew", "e-track-1", "e-track-3", "e-track-4", "eroad", "forza",
                 "g-track-3", "spring", "wheel-2"],
}  # fmt: skip
STOCK = {
    "bt": 2,
    "olethros": 2,
    "berniw": 3,
    "inferno": 3,
}  # all: car1-trb1; lliaw and tita drive exactly like inferno
RACE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE params SYSTEM "params.dtd">
<params name="Quick Race">
<section name="Header"><attstr name="name" val="Quick Race"/><attstr name="description" val="r"/><attnum name="priority" val="10"/></section>
<section name="Tracks"><attnum name="maximum number" val="1"/><section name="1"><attstr name="name" val="{track}"/><attstr name="category" val="{cat}"/></section></section>
<section name="Races"><section name="1"><attstr name="name" val="Quick Race"/></section></section>
<section name="Quick Race"><attnum name="distance" unit="km" val="0"/><attstr name="type" val="race"/><attstr name="starting order" val="drivers list"/><attstr name="restart" val="yes"/><attstr name="display mode" val="normal"/><attnum name="laps" val="{laps}"/>
<section name="Starting Grid"><attnum name="rows" val="2"/><attnum name="distance to start" val="25"/><attnum name="distance between columns" val="20"/><attnum name="offset within a column" val="10"/><attnum name="initial speed" val="0"/><attnum name="initial height" val="0.2"/></section></section>
<section name="Drivers"><attnum name="maximum number" val="40"/><attstr name="focused module" val="{focus}"/><attnum name="focused idx" val="{fidx}"/>
{drivers}</section>
<section name="Configuration"><attnum name="current configuration" val="4"/></section>
</params>
"""


def build() -> Path:
    src = GAME / "src" / "src"
    inc = [src / d for d in ("interfaces", "libs/tgf", "libs/robottools", "libs/math", "libs/portability", "libs/txml", "linux")]  # fmt: skip
    links = (
        GAME / "include"
    )  # the headers say <tmath/...>, the source folder is called libs/math
    links.mkdir(exist_ok=True)
    if not (links / "tmath").exists():
        (links / "tmath").symlink_to(src / "libs" / "math")
    inc.append(links)
    out = GAME / "botmmo.so"
    subprocess.run(["g++", "-O2", "-fPIC", "-shared", "-Wall", "-o", str(out), str(HERE / "driver" / "botmmo.cpp"),
                    *[f"-I{i}" for i in inc]], check=True)  # fmt: skip
    return out


class Bench:
    """One private copy of the game's folders (links only), so several races can run at once."""

    def __init__(self, folder: Path):
        self.dir = Path(folder)
        self.lib, self.data, self.home = (
            self.dir / "lib",
            self.dir / "data",
            self.dir / "home",
        )
        for real, mine in ((LIB, self.lib), (DATA, self.data)):
            (mine / "drivers" / "botmmo" / "0").mkdir(parents=True, exist_ok=True)
            for p in real.iterdir():
                if p.name != "drivers" and not (mine / p.name).exists():
                    (mine / p.name).symlink_to(p)
            for p in (real / "drivers").iterdir():
                if not (mine / "drivers" / p.name).exists():
                    (mine / "drivers" / p.name).symlink_to(p)
        # our own practice tracks next to the game's road tracks
        for top in ("tracks", "tracks/road"):
            if (self.data / top).is_symlink():
                (self.data / top).unlink()
                (self.data / top).mkdir()
                for p in (DATA / top).iterdir():
                    (self.data / top / p.name).symlink_to(p)
        if GEN.exists():
            for p in GEN.iterdir():
                (self.data / "tracks" / "road" / p.name).symlink_to(p)
        shutil.copy(GAME / "botmmo.so", self.lib / "drivers" / "botmmo" / "botmmo.so")
        shutil.copy(HERE / "driver" / "botmmo.xml", self.data / "drivers" / "botmmo")
        self.home.mkdir(exist_ok=True)
        self.env = {k: v for k, v in os.environ.items() if k != "DISPLAY"} | {
            "LD_LIBRARY_PATH": str(LIB / "lib")
        }
        subprocess.run(["bash", str(LIB / "setup_linux.sh"), str(self.home)], cwd=DATA, env=self.env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip

    def race_file(self, track, drivers, laps, cat="road") -> Path:
        rows = "".join(f'<section name="{i + 1}"><attnum name="idx" val="{x}"/><attstr name="module" val="{m}"/></section>\n'
                       for i, (m, x) in enumerate(drivers))  # fmt: skip
        f = self.dir / "race.xml"
        f.write_text(RACE.format(track=track, cat=cat, laps=laps, focus=drivers[0][0], fidx=drivers[0][1], drivers=rows))  # fmt: skip
        return f

    def run(self, track, drivers, laps, env=None, timeout=120) -> str:
        f = self.race_file(track, drivers, laps)
        p = subprocess.run([str(self.lib / "torcs-bin"), "-l", str(self.home), "-L", str(self.lib), "-D", str(self.data), "-r", str(f)],
                           cwd=self.data, env={**self.env, **(env or {})}, capture_output=True, text=True, timeout=timeout)  # fmt: skip
        return p.stdout + p.stderr

    def stock(self, track, name, laps=3) -> dict:
        """A built-in driver alone on the track; its time comes from the game's own result file."""
        res = self.home / "results"
        for old in res.rglob("*.xml"):
            old.unlink()
        r = {"track": track, "driver": name}
        try:
            self.run(track, [(name, STOCK.get(name, 0))], laps)
        except subprocess.TimeoutExpired:
            return {**r, "why": "did not finish"}
        files = sorted(res.rglob("*.xml"))
        if not files:
            return {**r, "why": "no result"}
        text = re.sub(r"<!DOCTYPE.*?(\]>|>)", "", files[-1].read_text(encoding="latin1"), count=1, flags=re.S)  # fmt: skip
        rank = next(x for x in ET.fromstring(text).iter("section") if x.get("name") == "Rank")  # fmt: skip
        n = {a.get("name"): a.get("val") for a in rank[0].iter() if a.tag in ("attnum", "attstr")}  # fmt: skip
        done = int(float(n["laps"])) >= laps
        return {**r, "why": "finished" if done else "did not finish", "laps": int(float(n["laps"])), "time": round(float(n["time"]), 3),
                "best": float(n["best lap time"]), "damage": int(float(n["dammages"]))}  # fmt: skip

    def ours(self, track, net, laps=3, trace=None) -> dict:
        out = self.dir / "out.jsonl"
        out.unlink(missing_ok=True)
        env = {"BOTMMO_OUT": str(out), "BOTMMO_LAPS": str(laps)}
        if net:
            env["BOTMMO_NET"] = str(net)
        if trace:
            env["BOTMMO_TRACE"] = str(trace)
        try:
            log = self.run(track, [("botmmo", 0)], laps + 1, env)
        except subprocess.TimeoutExpired:
            log = "timeout"
        if not out.exists():
            return {"track": track, "why": "error", "log": log[-300:]}
        try:
            return {"track": track, **json.loads(out.read_text().splitlines()[-1])}
        except (
            ValueError,
            IndexError,
        ):  # a broken line counts as a failed race, never stops practice
            return {"track": track, "why": "error", "log": out.read_text()[-300:]}


def many(jobs, workers=4):
    """jobs: functions of a Bench; keeps the order."""
    root = Path(tempfile.mkdtemp(prefix="torcs-"))
    try:
        free = [Bench(root / str(i)) for i in range(workers)]

        def one(job):
            b = free.pop()
            try:
                return job(b)
            finally:
                free.append(b)

        with ThreadPoolExecutor(workers) as ex:
            return list(ex.map(one, jobs))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["build", "stock", "drive"])
    ap.add_argument("--split", nargs="+", default=["check"], choices=["practice", "check"], help="final tracks: only final.py")  # fmt: skip
    ap.add_argument("--net")
    ap.add_argument("--laps", type=int, default=3)
    a = ap.parse_args()
    if a.cmd == "build":
        print(build())
        return 0
    tracks = [t for s in a.split for t in SPLIT[s]]
    if a.cmd == "stock":
        jobs = [
            lambda b, t=t, d=d: b.stock(t, d, a.laps)
            for t in tracks
            for d in sorted(STOCK)
        ]
    else:
        net = str(Path(a.net).resolve()) if a.net else None
        jobs = [lambda b, t=t: b.ours(t, net, a.laps) for t in tracks]
    for r in many(jobs):
        print(json.dumps(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
