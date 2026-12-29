"""Milestone 3: play saved observations to the mapper, one strategy at a time, exactly the same pictures for all three.

    python devtools/outdoor_map/replay.py dev  --out .dev-data/outdoor_map/dev  [--areas 1-20]
    python devtools/outdoor_map/replay.py scored --out .dev-data/outdoor_map/scored     # once, after freeze.py
    python devtools/outdoor_map/replay.py folder <recording folder> --map <map.npz> --out <folder>

The replay hears what the protocol allows (pictures, time, capture state, goal, fight start and end when it reaches them).
It never opens ``answers.json``: answers of made-up trials are written by the trial maker straight into the scorer's file.
One JSON line per trial and strategy: every decision, the links written, the config hash and the code hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import mapper as mp  # noqa: E402
import recording  # noqa: E402
import synth  # noqa: E402

CODE = (
    "calibrate.py",
    "register.py",
    "recording.py",
    "mapper.py",
    "synth.py",
    "replay.py",
)
MAP_CODE = CODE[
    :4
]  # what a survey map depends on, besides the made-up area itself (map_hash)
# Protocol: 5 trials per group, teleport 10. Spread over ten areas.
SCORED = [(g, k) for g in synth.GROUPS for k in range(10 if g == "teleport" else 5)]
SCORED_AREAS = range(9201, 9211)  # round 2; round 1 was 9001-9010 (frozen-1.json)
# The fight-length sweep (protocol.md): one trial per area, group and length; k says which length. Scored apart, no gate.
SWEEP_S = (60, 120, 240, 480)
SWEEP_AREAS = range(9301, 9306)  # round 2; round 1 was 9101-9105


def sweep_plan(areas=SWEEP_AREAS) -> list:
    return [
        (a, g, k)
        for a in areas
        for g in ("other_road", "twin_mist")
        for k in range(len(SWEEP_S))
    ]


def code_hash(files=CODE) -> str:
    h = hashlib.sha256()
    for n in files:
        h.update((HERE / n).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def map_hash() -> str:
    """Code that a survey map depends on: the mapper's files and the parts of synth.py that draw the area and the survey
    (a change to the trials alone must not rebuild every map)."""
    import inspect

    parts = [inspect.getsource(o) for o in (synth.Area, synth.survey, synth.walk, synth.along, synth._route, synth._noise,
                                            synth._about, synth._meet, synth._name)]  # fmt: skip
    parts.append(
        repr(
            (
                synth.SCALE,
                synth.CROP,
                synth.RING,
                synth.STEP,
                synth.WALK,
                synth.P,
                synth.Q,
            )
        )
    )
    return hashlib.sha256((code_hash(MAP_CODE) + "".join(parts)).encode()).hexdigest()[
        :12
    ]


def plan(areas, trials=SCORED) -> list:
    """(area, group, k): trial i goes to area i mod len(areas)."""
    areas = list(areas)
    return [(areas[i % len(areas)], g, k) for i, (g, k) in enumerate(trials)]


def area_map(seed: int, cache: Path, settings=mp.Settings(), rules=mp.Rules()):
    """The survey map of one made-up area, built once and kept (keyed by area, config and code)."""
    cache.mkdir(parents=True, exist_ok=True)
    key = f"area{seed}-{mp.config_hash(settings, rules)}-{map_hash()}"
    path, info = cache / f"{key}.npz", cache / f"{key}.json"
    if not path.exists():
        area = synth.Area(seed)
        frames, events, truth = synth.survey(area, turning=settings.turning)
        t = time.perf_counter()
        m, log = mp.build(frames, events, settings, rules)
        # the scorer's file (truth), never read by the mapper
        info.write_text(json.dumps({"seed": seed, "build_s": round(time.perf_counter() - t, 1), "log": log, "truth": truth,
                                    "lost": sum(x is None for x in log)}))  # fmt: skip
        m.save(path)
    return path, info


def replay(
    frames,
    events,
    m: mp.RouteMap,
    strategy: str,
    settings=mp.Settings(),
    rules=mp.Rules(),
) -> dict:
    """Every decision of one strategy. ``m`` is changed only by ``continuous`` (that is the point of the comparison)."""
    x = mp.Mapper(m, strategy, settings, rules)
    if events.get("goal"):
        x.set_goal(events["goal"])
    start, end = (events.get("fight") or [None, None])[:2]
    before = set(m.edges)
    out, started, ended, ms, when = [], False, False, [], {}
    for f in frames:
        if start is not None and not started and f.t >= start - 1e-9:
            x.fight_starts()
            started = True
        if end is not None and started and not ended and f.t >= end - 1e-9:
            x.fight_ends()
            ended = True
        t = time.perf_counter()
        n = len(m.edges)
        out.append(x.step(f))
        ms.append((time.perf_counter() - t) * 1000)
        for e in list(m.edges)[n:]:  # links are kept in the order they were made
            when.setdefault(e, len(out) - 1)
    new = sorted(e for e in m.edges if e not in before)
    ms.sort()
    return {"strategy": strategy, "decisions": out, "new_links": [[a, b, list(m.nodes[a]), list(m.nodes[b]), when.get((a, b))] for a, b in new],
            "ms_mean": round(sum(ms) / len(ms), 2), "ms_p95": round(ms[int(0.95 * (len(ms) - 1))], 2)}  # fmt: skip


def run(
    trials,
    out: Path,
    cache: Path,
    settings=mp.Settings(),
    rules=mp.Rules(),
    say=print,
    lengths=None,
) -> Path:
    """All trials, all three strategies. Writes trials.jsonl (for the scorer, with answers kept in answers.jsonl)."""
    out.mkdir(parents=True, exist_ok=True)
    log, keys = out / "trials.jsonl", out / "answers.jsonl"
    done = set()
    if log.exists():
        done = {(r["area"], r["group"], r["k"], r["strategy"]) for r in map(json.loads, log.read_text().splitlines())}  # fmt: skip
    cfg, code = mp.config_hash(settings, rules), code_hash()
    for area, group, k in trials:
        if all((area, group, k, s) in done for s in mp.STRATEGIES):
            continue
        path, info = area_map(area, cache, settings, rules)
        a = synth.Area(area)
        frames, events, answers = synth.trial(
            a, group, k, turning=settings.turning, fight=lengths[k] if lengths else None
        )
        with keys.open("a") as f:
            f.write(
                json.dumps({"area": area, "group": group, "k": k, **answers}) + "\n"
            )
        for s in mp.STRATEGIES:
            if (area, group, k, s) in done:
                continue
            t = time.perf_counter()
            r = replay(
                frames, events, mp.RouteMap.load(path), s, settings, rules
            )  # the same map, restored every time
            r |= {"area": area, "group": group, "k": k, "events": events, "config": cfg, "code": code,
                  "map": str(path.name), "seconds": round(time.perf_counter() - t, 1)}  # fmt: skip
            with log.open("a") as f:
                f.write(json.dumps(r) + "\n")
            say(
                json.dumps(
                    {
                        k2: r[k2]
                        for k2 in (
                            "area",
                            "group",
                            "k",
                            "strategy",
                            "seconds",
                            "ms_p95",
                        )
                    }
                ),
                flush=True,
            )
    return log


def replay_folder(folder, map_path, strategy) -> dict:
    """A saved recording (recording.py format). Only manifest, blocks and events are read."""
    return replay(
        recording.frames(folder),
        recording.events(folder),
        mp.RouteMap.load(map_path),
        strategy,
    )


def _areas(text: str):
    a, _, b = text.partition("-")
    return range(int(a), int(b or a) + 1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("dev", "scored", "sweep", "folder"))
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument(
        "--cache",
        type=Path,
        default=HERE.parents[1] / ".dev-data" / "outdoor_map" / "maps",
    )
    ap.add_argument("--areas", default="1-20")
    ap.add_argument("--map")
    a = ap.parse_args(argv)
    import cv2

    cv2.setNumThreads(4)  # gentle on the owner's PC
    if a.what == "folder":
        a.out.mkdir(parents=True, exist_ok=True)
        for s in mp.STRATEGIES:
            r = replay_folder(a.folder, a.map, s)
            (a.out / f"{s}.json").write_text(json.dumps(r))
        return 0
    if a.what in ("scored", "sweep"):
        frozen = json.loads((HERE / "frozen.json").read_text())
        now = {"config": mp.config_hash(), "code": code_hash()}
        if {k: frozen[k] for k in now} != now:
            raise SystemExit(
                f"the code or the numbers changed since the freeze: {frozen} != {now}"
            )
        trials = plan(SCORED_AREAS) if a.what == "scored" else sweep_plan()
    else:
        areas = [x for x in _areas(a.areas) if x < 200]  # development areas only
        trials = plan(areas, [(g, k) for g in synth.GROUPS for k in range(2)])
    run(trials, a.out, a.cache, lengths=SWEEP_S if a.what == "sweep" else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
