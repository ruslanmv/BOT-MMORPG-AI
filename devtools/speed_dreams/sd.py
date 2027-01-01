"""Speed Dreams 2.3.0 without graphics: build our driver and run races (dev only; docs/speed-dreams-task.md).

    python devtools/speed_dreams/sd.py build
    python devtools/speed_dreams/sd.py race TRACK DRIVER:INDEX[:NET.txt] ... [--laps 3]

The game is built from its official source (SourceForge, speed-dreams-src-base-2.3.0-r8786) into .dev-data/speed-dreams/game. Our driver is the one made
for TORCS: both games come from the same family and ask a robot driver the same questions.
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
ROOT = HERE.parents[1] / ".dev-data" / "speed-dreams"
GAME = ROOT / "game"
SHARE, LIB = GAME / "share/games/speed-dreams-2", GAME / "lib64/games/speed-dreams-2"
DRIVER = HERE.parent / "torcs" / "driver" / "botmmo.cpp"
CAR = "sc-boxer-96"
SETUP = f"drivers/simplix_sc/{CAR}/default.xml"  # the setup one of the game's own drivers uses for this car
XML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE params SYSTEM "../../libs/tgf/params.dtd">
<params name="botmmo" type="robotdef"><section name="Robots"><section name="index"><section name="0">
<attstr name="name" val="BOT-MMORPG-AI"/><attstr name="short name" val="BOT"/><attstr name="code name" val="BOT"/><attstr name="desc" val="learned driver"/>
<attstr name="team" val="BOT-MMORPG-AI"/><attstr name="author" val="Ruslan Magana Vsevolodovna"/><attstr name="car name" val="{car}"/>
<attnum name="race number" val="1"/><attnum name="red" val="1.0"/><attnum name="green" val="0.5"/><attnum name="blue" val="0.0"/>
</section></section></section></params>
"""


def build() -> Path:
    """Our driver goes into the game's own folder of drivers, which is a private copy."""
    text = DRIVER.read_text()
    old = '"drivers/bt/2/default.xml"'
    if text.count(old) != 1:
        raise SystemExit("the TORCS driver changed: look at the car's setup")
    code = ROOT / "botmmo.cpp"
    code.write_text("#define TRACE_LEVEL 3\n" + text.replace(old, f'"{SETUP}"'))
    inc = GAME / "include/speed-dreams-2"
    (LIB / "drivers/botmmo").mkdir(exist_ok=True)
    (SHARE / "drivers/botmmo").mkdir(exist_ok=True)
    out = LIB / "drivers/botmmo/botmmo.so"
    subprocess.run(["g++", "-O2", "-fPIC", "-shared", "-w", "-o", str(out), str(code), f"-I{inc}", f"-I{inc}/tmath"], check=True)
    (SHARE / "drivers/botmmo/botmmo.xml").write_text(XML.format(car=CAR))
    if not (ROOT / "home/.speed-dreams-2").exists():  # one race fills a home folder, every worker gets a copy of it
        env = {k: v for k, v in os.environ.items() if k != "DISPLAY"} | {"HOME": str(ROOT / "home")}
        (ROOT / "home").mkdir(exist_ok=True)
        subprocess.run([str(GAME / "games/speed-dreams-2"), "-s", "quickrace", "-x"], env=env, capture_output=True, timeout=90)
    return out


class Bench:
    """One player's home folder, so several races can run at once."""

    def __init__(self, folder: Path):
        self.home = Path(folder)
        self.home.mkdir(parents=True, exist_ok=True)
        self.env = {k: v for k, v in os.environ.items() if k != "DISPLAY"} | {"HOME": str(self.home)}
        self.user = self.home / ".speed-dreams-2"

    def _race(self, track, cat, drivers, laps):
        """The game's own quick race file with our track, drivers and laps."""
        text = (SHARE / "config/raceman/quickrace.xml").read_text()
        text = re.sub(r"(<section name=\"Drivers\">).*?(\n  </section>\s*<section name=\"Configuration|\n  </section>\s*</params>)", lambda m: m[1]
                      + f'<attnum name="maximum number" val="40"/><attstr name="focused module" val="{drivers[0][0]}"/><attnum name="focused idx" val="{drivers[0][1]}"/>'
                      + "".join(f'<section name="{i + 1}"><attnum name="idx" val="{n}"/><attstr name="module" val="{d}"/></section>' for i, (d, n) in enumerate(drivers))
                      + m[2], text, count=1, flags=re.S)  # fmt: skip
        text = re.sub(r'(<section name="Tracks">.*?<attstr name="name" val=")[^"]*(".*?<attstr name="category" val=")[^"]*', rf"\g<1>{track}\g<2>{cat}", text, count=1, flags=re.S)
        text = re.sub(r'<attnum name="laps" val="\d+"/>', f'<attnum name="laps" val="{laps}"/>', text)
        # a version the game never shipped: otherwise it puts its own file back
        text = re.sub(r'(<params name="Quick Race"[^>]*version=")[^"]*', r"\g<1>99.0", text, count=1)
        f = self.user / "config/raceman/quickrace.xml"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def run(self, track, cat, drivers, laps, env=None, timeout=90) -> str:
        if not self.user.exists():  # a first start would put the game's own race file over ours
            shutil.copytree(ROOT / "home/.speed-dreams-2", self.user)
            v = self.user / "version.xml"  # it names every file with its full path
            v.write_text(v.read_text().replace(str(ROOT / "home"), str(self.home)))
        self._race(track, cat, drivers, laps)
        shutil.rmtree(self.user / "results", ignore_errors=True)
        p = subprocess.run([str(GAME / "games/speed-dreams-2"), "-s", "quickrace", "-x"], env={**self.env, **(env or {})}, capture_output=True, text=True, errors="replace", timeout=timeout)
        return p.stdout + p.stderr

    def stock(self, track, cat, driver, index, laps=3) -> dict:
        """One of the game's own drivers alone on the track; its time comes from the game's result file."""
        r = {"track": track, "driver": driver}
        try:
            log = self.run(track, cat, [(driver, index)], laps)
        except subprocess.TimeoutExpired:
            return {**r, "why": "did not finish"}
        files = sorted((self.user / "results").rglob("*.xml"))
        if not files:
            return {**r, "why": "no result", "log": log[-300:]}
        text = re.sub(r"<!DOCTYPE.*?(\]>|>)", "", files[-1].read_text(encoding="latin1"), count=1, flags=re.S)
        about = (SHARE / "tracks" / cat / track / f"{track}.xml").read_text(encoding="latin1")
        name = (re.search(r'name="name"\s+val="([^"]*)"', about) or re.search(r'<params name="([^"]*)"', about))[1]
        if f'val="{driver}"' not in text or f'<section name="{name}">' not in text:
            raise RuntimeError("the game drove another race than the one we asked for")
        rank = next(x for x in ET.fromstring(text).iter("section") if x.get("name") == "Rank")
        n = {a.get("name"): a.get("val") for a in rank[0].iter() if a.tag in ("attnum", "attstr")}
        done = int(float(n["laps"])) >= laps
        return {**r, "why": "finished" if done else "did not finish", "car": n["car name"], "laps": int(float(n["laps"])), "time": round(float(n["time"]), 3),
                "best": float(n["best lap time"]), "damage": int(float(n["damages"]))}  # fmt: skip

    def ours(self, track, cat, net=None, laps=3, trace=None) -> dict:
        out = self.home / "out.jsonl"
        out.unlink(missing_ok=True)
        env = {"BOTMMO_OUT": str(out), "BOTMMO_LAPS": str(laps)}
        env |= {"BOTMMO_NET": str(net)} if net else {}
        env |= {"BOTMMO_TRACE": str(trace)} if trace else {}
        try:
            log = self.run(track, cat, [("botmmo", 0)], laps + 1, env)
        except subprocess.TimeoutExpired:
            log = "timeout"
        try:
            return {"track": track, "driver": "ours", **json.loads(out.read_text().splitlines()[-1])}
        except (OSError, ValueError, IndexError):
            return {"track": track, "driver": "ours", "why": "error", "log": log[-400:]}


def many(jobs, workers=4):
    """jobs: functions of a Bench; keeps the order."""
    with tempfile.TemporaryDirectory(prefix="speed-dreams-") as root:
        free = [Bench(Path(root) / str(i)) for i in range(workers)]

        def one(job):
            b = free.pop()
            try:
                return job(b)
            finally:
                free.append(b)

        with ThreadPoolExecutor(workers) as ex:
            return list(ex.map(one, jobs))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    r = sub.add_parser("race")
    r.add_argument("track", help="CATEGORY/NAME, for example circuit/espie")
    r.add_argument("driver", nargs="+", help="a game driver NAME:INDEX, or ours, or ours:NET.txt")
    r.add_argument("--laps", type=int, default=3)
    r.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    if a.cmd == "build":
        print(build())
        return 0
    cat, track = a.track.split("/")
    jobs = []
    for d in a.driver:
        name, _, more = d.partition(":")
        if name == "ours":
            jobs.append(lambda b, n=more: b.ours(track, cat, Path(n).resolve() if n else None, a.laps))
        else:
            jobs.append(lambda b, n=name, i=more: b.stock(track, cat, n, int(i or 0), a.laps))
    for x in many(jobs, a.workers):
        print(json.dumps(x))
    return 0


if __name__ == "__main__":
    sys.exit(main())
