"""Forward or still camera in the pretend worlds, 2 pretend minutes each (about 20 s of real time a world):

    python devtools/outdoor_map/checks/camera_compare.py forward|still|hi|lo|old FIRST END [slow] [known]

hi and lo: the camera turns 1.6 or 0.6 times as much as measured. old: a helper that cannot turn while walking.
slow: every look and every turn takes as long as on the real PC (2026-12-27: half a second a step while turning).
jumpy: the chosen way changes every 3.8 s, as in the first live run (47 changes in 179 s).
mirror: for 5 of every 12 seconds the ground on the other side of the small map is brighter than the view cone (first live run).
known: 4 minutes in the same place first, so that little is new and the way changes often, as in the first live run.
"""

import json
import pathlib
import sys
import tempfile
import types

import numpy as np

R = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R.parent / "pc_control")]
import drive_explore  # noqa: E402
import host  # noqa: E402
import pretend  # noqa: E402

FULL = np.full((10, 200, 3), (60, 230, 150), np.uint8)


def main(mode: str, first: str, end: str, *more) -> None:
    for seed in range(int(first), int(end)):
        w = pretend.World(seed)
        w.gain, w.can_turn = {"hi": 1.6, "lo": 0.6}.get(mode, 1.0), mode != "old"
        crop = w.crop

        def mirrored(_f=None, _w=w, _crop=crop):
            c = _crop()
            if _w.t % 12 > 7:
                yy, xx = np.mgrid[-96:96, -96:96] + 0.5
                a = (np.degrees(np.arctan2(xx, -yy)) - _w.cam) % 360 - 180
                m = (np.abs(a) < 45) & (np.hypot(xx, yy) < 80)
                c[m] = np.clip(c[m] * 1.4, 0, 255).astype(np.uint8)
            return c

        if "mirror" in more:
            w.crop = mirrored
        cal = types.SimpleNamespace(
            crop=w.crop, boxes=lambda _f: {"health": FULL}, layout=None
        )
        out = pathlib.Path(tempfile.mkdtemp())
        look, send, travel = 0.3 if "slow" in more else 0.1, w.send, [0.0]

        def sent(what, watch=None, _w=w, _send=send, _travel=travel, **k):
            before = _w.cam
            r = _send(what, watch, **k)
            if k.get("turn"):
                _travel[0] += abs((_w.cam - before + 180) % 360 - 180)
                _w.t += 0.3 + host.turn_seconds(k["turn"]) if "slow" in more else 0.0
            return r

        choose = drive_explore.ex.choose
        if "jumpy" in more:
            r, now = np.random.default_rng(seed), {}

            def jumpy(crop, *a, _w=w, _r=r, _now=now, _choose=choose, **k):
                best, n = _choose(crop, *a, **k), int(_w.t / 3.8)
                if best is not None and n not in _now:
                    free = [v for v in drive_explore.ex.WAYS if drive_explore.ex.look_ahead(crop, v)[1] <= 0.2]  # fmt: skip
                    _now[n] = int(_r.choice(free)) if free else best[1]
                return best if best is None else (best[0], _now[n])

            drive_explore.ex.choose = jumpy
        if "known" in more:
            old = types.SimpleNamespace(memory=str(out / "area"), seconds=240, out=out, still_camera=True)  # fmt: skip
            drive_explore.run(old, cal, w.send, pretend.Stream(w, 0.1), clock=lambda: w.t, sleep=lambda x: setattr(w, "t", w.t + x))  # fmt: skip
        a = types.SimpleNamespace(
            memory=str(out / "area") if "known" in more else None,
            seconds=120,
            out=out,
            still_camera=mode == "still",
        )
        s = drive_explore.run(a, cal, sent, pretend.Stream(w, look), clock=lambda: w.t,
                              sleep=lambda x: setattr(w, "t", w.t + x))  # fmt: skip
        drive_explore.ex.choose = choose
        keep = ("stopped", "new_squares_per_minute", "recoveries", "camera")
        row = {k: s.get(k) for k in keep} | {"degrees_turned": round(travel[0])}
        rows = [json.loads(x) for x in (out / "steps.jsonl").read_text().splitlines()]
        t0, wrong, side = w.t - 60 * s.get("minutes", 2), 0, 0
        for x in rows:
            true = min(w.seen, key=lambda v: abs(v[0] - t0 - x["t"]))[2]
            wrong += abs((x["camera"] + x["camera_fix"] - true + 180) % 360 - 180) > 60
            side += abs((x["way"] - true + 180) % 360 - 180) > 45
        row |= {"read_wrong": round(wrong / len(rows), 2), "really_sideways": round(side / len(rows), 2)}  # fmt: skip
        print(json.dumps({"mode": mode, "world": seed, **row}), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:]) if len(sys.argv) >= 4 else sys.exit(__doc__)
