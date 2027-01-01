"""The look-ahead teacher: it tries out the next seconds in the game's own physics.

Only for practice roads. It writes down good moves, which the neural driver then learns.

    python -m devtools.trigger_rally.road_ahead TEACHER.json practice [EVERY_NTH] [OUT.json]
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .fetch import ROOT
from .road_drive import drive, line
from .road_practice import keys, road
from .road_teacher import speeds

SECONDS = 4


def notes_file(rd, params):
    base, per, gain, damp, grip, brake, top, slide, pedal, ease, air, ramp = params
    want = speeds(rd, grip, brake, top, air, ramp)
    folder = ROOT / "ahead"
    folder.mkdir(exist_ok=True)
    path = folder / f"{rd.key}.txt"
    rows = [f"{len(want)} {SECONDS} {base} {per} {gain} {damp} {slide} {pedal} {ease}"]
    rows += [f"{x:.2f} {y:.2f} {w:.2f}" for (x, y), w in zip(rd.route, want)]
    gates = [f"{at} {x:.2f} {y:.2f}" for at, x, y in gates_of(rd)]
    rows += [str(len(gates)), *gates]
    text = "\n".join(rows) + "\n"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)
    return str(path.resolve())


def gates_of(rd):
    """Where the line passes each checkpoint, in driving order."""
    gates, first = [], 0
    for goal in np.array(rd.info["goals"], float):
        away = np.hypot(*(rd.route[first:] - goal).T)
        near = int(np.argmax(away < 28)) if (away < 28).any() else int(away.argmin())
        end = near + int(np.argmax(np.r_[away[near:] >= 28, True]))
        first += near + int(away[near : max(end, near + 1)].argmin())
        gates.append((first, *goal))
    return gates


def lap(job):
    """One lap, and how fast the teacher drove at each route point (0 = never got there)."""
    params, car, key = job
    rd, frames = road(key), []
    result = drive(
        rd, lambda r, i, s: s[15:18], car=car, slack=1.3, frames=frames,
        ahead=notes_file(rd, params),
    )
    f = np.array(frames)
    at, v = f[:, 13].astype(int), np.hypot(f[:, 5], f[:, 6])
    first = np.r_[True, np.diff(at) > 0]
    speed = np.zeros(len(rd.route))
    reached = at[first]
    speed[: reached[-1] + 1] = np.interp(np.arange(reached[-1] + 1), reached, v[first])
    return dict(result, speed=speed.round(2).tolist(), frames=f.round(3).tolist())


if __name__ == "__main__":
    given = json.loads(open(sys.argv[1]).read())
    names = keys(sys.argv[2])[:: int((sys.argv[3:] or [1])[0])]
    if sys.argv[2] not in ("practice", "check"):
        raise SystemExit("only practice and check roads")
    with ProcessPoolExecutor() as pool:
        laps = list(pool.map(lap, [(given["params"], given["car"], k) for k in names]))
    if len(sys.argv) > 4:
        with open(sys.argv[4], "w") as file:
            json.dump(laps, file)
    print(line(laps))
    for r in laps:
        print(r["road"], r["passed"], r["reset"], r["done"], r["adjusted_s"], r["limit_s"])
