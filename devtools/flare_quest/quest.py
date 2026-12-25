"""Flare quest "Krolan's Missing" — the scripted teacher's run (docs/flare-quest-v2.md, owner's design). Dev only.

M1 (accept): Arrival -> River Trail -> Perdition Harbor, talk to Udana (tile 8,13), "Talk", click through her lines,
then step back onto the harbour's west exit so Flare writes the save file. Score = the save file's campaign flags.
Writes per-step events with times (for the AI Video Studio) to <out>/events.jsonl and the result to <out>/result.json;
with --lessons, each run is also recorded as a lesson (pictures + labels, lesson.py).
  DISPLAY=:96 .venv/bin/python devtools/flare_quest/quest.py --out <folder> [--runs 10] [--lessons <folder>]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import teacher as T  # noqa: E402
from game import QuestFlare, save_and_exit  # noqa: E402
from lesson import Recorder, converse, interact  # noqa: E402

UDANA = (8, 13)
TALK_XY, NEXT_XY = (
    (52, 383),
    (614, 362),
)  # "Talk" in her menu; the dialogue's next arrow (640x480 window)
QUIET = lambda *a: None  # noqa: E731


def run_m1(display: str, out: Path, lesson: Path = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    ev = open(out / "events.jsonl", "w")
    t0 = time.time()

    def event(step, **kw):
        ev.write(
            json.dumps({"t": round(time.time() - t0, 2), "step": step, **kw}) + "\n"
        )
        ev.flush()

    fl = QuestFlare(display, out / "home", {"dev_mode": 1, "dev_hud": 1})
    res = {"milestone": "m1"}
    rec = None

    def click(x, y):
        if rec:
            rec.click(x, y)
        else:
            fl._x(
                "mousemove", str(fl.origin[0] + x), str(fl.origin[1] + y), "click", "1"
            )

    try:
        fl.start()
        fl.load_character()
        rec = Recorder(fl, lesson) if lesson else None
        event("start", map="arrival")
        for mf, goal in (("arrival.txt", (38, 34)), ("river_trail.txt", (78, 26))):
            ok = T.walk(fl, mf, goal, out, timeout_s=200, log=QUIET, rec=rec)
            event("map", reached=T.spawn_map(fl), ok=ok)
        if "perdition" not in T.spawn_map(fl):
            raise RuntimeError("did not reach Perdition Harbor")
        T.walk(
            fl,
            "perdition_harbor.txt",
            (9, 14),
            out,
            timeout_s=120,
            exit_leg=False,
            log=QUIET,
            rec=rec,
        )
        T.settle(
            fl, (9.5, 14.5), out, rec=rec
        )  # stand where Udana is "just in front" (the interact spot)
        pos = T.hero_pos(fl, out)
        event("at_udana", pos=pos)
        if rec:
            rec.dwell("interact")
        event("interact", opened=interact(fl))
        if rec:
            rec.dwell("converse")
        converse(fl)
        event("talked")
        save_and_exit(
            fl
        )  # the harness saves (pause menu); the lesson ends at the conversation
        flags = fl.campaign()
        res.update(
            accepted="emp_krolan_init" in flags, flags=flags, map=T.spawn_map(fl)
        )
        event("saved", accepted=res["accepted"])
    except Exception as e:  # noqa: BLE001
        res.update(accepted=False, error=f"{type(e).__name__}: {e}")
        event("error", error=res["error"])
    finally:
        for p in (fl.game, fl.xvfb):
            if p:
                p.kill()
                try:
                    p.wait(timeout=10)
                except Exception:  # noqa: BLE001
                    pass
        ev.close()
    res["seconds"] = round(time.time() - t0)
    if rec:
        res["lesson_frames"] = rec.n
    (out / "result.json").write_text(json.dumps(res, indent=1))
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--display", default=":96")
    ap.add_argument(
        "--lessons",
        default=None,
        help="also record each run as a lesson (pictures + labels) here",
    )
    ap.add_argument(
        "--first",
        type=int,
        default=0,
        help="number of the first run (lessons with different seeds)",
    )
    a = ap.parse_args()
    rows = []
    for i in range(a.first, a.first + a.runs):
        r = run_m1(
            a.display,
            Path(a.out) / f"run{i:02d}",
            Path(a.lessons) / f"lesson{i:02d}" if a.lessons else None,
        )
        rows.append(r)
        print(
            json.dumps(
                {
                    "run": i,
                    **{
                        k: r.get(k)
                        for k in ("accepted", "seconds", "lesson_frames", "error")
                    },
                }
            ),
            flush=True,
        )
    print(json.dumps({"teacher_m1": f"{sum(r['accepted'] for r in rows)}/{len(rows)}"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
