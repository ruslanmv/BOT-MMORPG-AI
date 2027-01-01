"""The one-time final on roads nobody has driven. See docs/trigger-rally-new-roads.md.

    python -m devtools.trigger_rally.road_final freeze MODEL.npz TEACHER.json
    python -m devtools.trigger_rally.road_final run
"""

import hashlib
import json
import math
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from bot_mmorpg.plugins.gameplay import trigger_rally as old

from .fetch import HERE, PROJECT, ROOT, require_dev
from .road_drive import drive, line
from .road_practice import keys, road
from .road_student import SIZES, see, think, unpack
from .road_teacher import teacher

WORK = ROOT.parent / "trigger-rally-final"
OLD = ROOT.parent / "trigger-rally-student" / "model.json"
DRIVERS = ("student", "teacher", "old", "untrained")


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _state():
    rule = (PROJECT / "docs/trigger-rally-new-roads.md").read_text()
    files = sorted(HERE.glob("road*.py")) + [HERE / "drive_road.cpp", HERE / "build.py"]
    return dict(
        rule=hashlib.sha256(rule.split("## What we learned")[0].encode()).hexdigest(),
        code={p.name: _sha(p) for p in files},
        physics=_sha(ROOT / "drive-road"),
        roads=_sha(ROOT / "roads" / "roads.json"),
        model=_sha(WORK / "model.npz"),
        teacher=_sha(WORK / "teacher.json"),
        old=_sha(OLD),
        final=keys("final"),
    )


def freeze(model, rules):
    WORK.mkdir(parents=True, exist_ok=True)
    if (WORK / "started").exists():
        raise SystemExit("The final was already run. It runs only once.")
    shutil.copyfile(model, WORK / "model.npz")
    shutil.copyfile(rules, WORK / "teacher.json")
    (WORK / "freeze.json").write_text(json.dumps(_state(), indent=1))
    print("frozen:", len(keys("final")), "roads, model", _sha(WORK / "model.npz")[:16])


def _old_driver():
    model = old.load_model(OLD)

    def policy(rd, i, s):
        j = i
        while j < len(rd.route) - 1 and math.dist(s[:2], rd.route[j]) < 15:
            j += 1
        tx, ty = rd.route[j] - s[:2]
        angle = math.atan2(s[3] * ty - s[4] * tx, s[3] * tx + s[4] * ty)
        return old.predict(model, (angle, s[7], (math.hypot(s[5], s[6]) - 14) / 3))

    return policy


def _lap(job):
    who, key = job
    with np.load(WORK / "model.npz", allow_pickle=False) as data:
        flat, car = data["flat"], str(data["car"])
    if who == "teacher":
        policy = teacher(json.loads((WORK / "teacher.json").read_text())["params"])
    elif who == "old":
        policy = _old_driver()
    else:
        if who == "untrained":
            rng = np.random.default_rng(int(hashlib.sha256(key.encode()).hexdigest()[:8], 16))
            flat = np.concatenate(
                [
                    np.r_[rng.normal(0, a**-0.5, a * b), np.zeros(b)]
                    for a, b in zip(SIZES, SIZES[1:])
                ]
            )
        layers = unpack(flat)

        def policy(rd, i, s):
            return think(layers, see(rd, i, s))

    return who, drive(road(key), policy, car=car)


def run():
    if json.loads((WORK / "freeze.json").read_text()) != _state():
        raise SystemExit("Something changed after the freeze. Nothing was run.")
    (WORK / "started").touch(exist_ok=False)
    jobs = [(who, key) for who in DRIVERS for key in keys("final")]
    with ProcessPoolExecutor() as pool:
        laps = list(pool.map(_lap, jobs, chunksize=2))
    rows = {who: [lap for w, lap in laps if w == who] for who in DRIVERS}
    passed = {who: sum(lap["passed"] for lap in rows[who]) for who in DRIVERS}
    n = len(keys("final"))
    ok = (
        passed["student"] - max(passed["old"], passed["untrained"]) >= n / 2
        and passed["student"] >= passed["teacher"] - 2
    )
    report = dict(roads=n, passed=passed, ai_passed_the_test=ok, laps=rows)
    (WORK / "report.json").write_text(json.dumps(report, indent=1))
    for who in DRIVERS:
        print(who, line(rows[who]))
    print("THE AI PASSED THE TEST" if ok else "the AI did not pass the test")


if __name__ == "__main__":
    require_dev()
    if sys.argv[1] == "freeze":
        freeze(*sys.argv[2:4])
    elif sys.argv[1] == "run":
        run()
