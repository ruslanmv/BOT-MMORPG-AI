"""Are the way eyes right about the way straight ahead? 50 times "closed" and 50 times "open", judged by a person who does not see the answer. No game, no keys; pictures stay on the PC.

    python looked_at.py pick --weights way_eyes.pt --out .dev-data/eyes_check FOLDER [FOLDER ...]     # saved pictures or recordings; makes page_01.jpg, ...
    python looked_at.py mark --out .dev-data/eyes_check --page 1 "ccoo?coc"                           # c closed, o open, ? cannot be said; in the order of the numbers
    python looked_at.py count --out .dev-data/eyes_check                                              # the four numbers; only then what the eyes had said

    python looked_at.py pick --sides ... FOLDER [FOLDER ...]    # the ways 45 degrees left and right, from runs of the explorer with --pictures; a second --out
    ... --videos FOLDER_WITH_RECORDINGS --calibration calibration.json                         # the same from runs without pictures: RUN.mp4 belongs to the folder RUN

--sides: nobody can judge a way at the edge of a picture. So it takes moments where she turned by 45 degrees nearly on the spot: the eyes judge the side in one picture, the person sees the other one, where the
same way lies straight ahead. The person's work, the count and the rule are the same.

The question for every picture: she walks straight ahead, towards the yellow arrow, for about two seconds (6 to 8 steps). CLOSED when she would stop, climb, fall or swim. OPEN when she just walks.
Rule, written 2026-12-28 before any picture was picked: at least 40 of 50 right for "closed" AND 40 of 50 for "open", from at least 8 runs. It approves nothing by itself."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
PICTURE, VIDEO = {".jpg", ".jpeg", ".png"}, {".mp4", ".mkv", ".mov", ".webm"}
NEED, SPARE, RIGHT, RUNS = 50, 10, 40, 8
TURN_APART_S = 4.0  # between two turns shown of one run
APART_S, MOST = (
    8.0,
    12,
)  # seconds between two pictures of one run; pictures of one run for one answer
# the two pictures of a turn: seconds and map pixels (2 s of walking) apart; degrees the camera may move in a pause; degrees off 45 (the explorer takes 23 for the same way)
TURN_S, SPOT_PX, STEADY, OFF = 6.0, 4.0, 10, 15
WORDS = {"c": True, "o": False, "?": None}


def private(out) -> Path:
    out = Path(out).resolve()
    if ".dev-data" not in out.parts:
        raise SystemExit("game pictures are private: --out must be under .dev-data")
    return out


def sources(folders) -> dict:
    """{run: [files]}. A run is a recording, or a folder with pictures in it."""
    runs: dict = {}
    for top in map(Path, folders):
        for p in sorted([top] if top.is_file() else top.rglob("*")):
            kind = p.suffix.lower()
            if kind in VIDEO:
                runs[str(p)] = [p]
            elif kind in PICTURE and "page_" not in p.name and "corner" not in p.name:
                runs.setdefault(str(p.parent), []).append(p)
    return runs


def camera(calibration):
    """Reads the way the camera looks from the small map of a whole picture, as the explorer does."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_map"))
    import calibrate
    import explore_live

    cal = calibrate.Calibration.load(calibration)

    def read(im):
        if im.shape[1] != cal.frame[0]:
            im = cv2.resize(im, tuple(cal.frame), interpolation=cv2.INTER_AREA)
        return explore_live.heading(cal.crop(im))

    return read


def in_time(seen, ts, cam):
    """Seconds from the start of the video to the start of the run's clock, or None when that is not clear. ``seen``: (seconds in the video, camera read from its small map)."""
    seen = np.array(seen, float).reshape(-1, 2)
    offs, wrong = np.arange(-15, 40.01, 0.25), []
    for o in offs:
        t = seen[:, 0] - o
        k = np.abs(ts[None] - t[:, None]).argmin(1)
        ok = np.abs(ts[k] - t) <= 0.6
        e = np.minimum(
            np.abs((cam[k] - seen[:, 1] + 180) % 360 - 180), 60
        )  # one wrong reading must not decide
        wrong.append(float(e[ok].mean()) if ok.sum() >= 30 else 60.0)
    wrong = np.array(wrong)
    best = float(offs[wrong.argmin()])
    other = wrong[np.abs(offs - best) > 2.5].min(initial=60.0)
    # practice runs: 2 degrees at the right place, 8 to 16 elsewhere
    return best if wrong.min() <= 8 and other >= 1.8 * wrong.min() + 2 else None


def film(video, read, every: float = 0.5):
    """(seconds, picture as JPEG, camera) twice a second of a recording."""
    v = cv2.VideoCapture(str(video))
    fps, k, due = v.get(cv2.CAP_PROP_FPS) or 30, 0, 0.0
    while v.grab():
        if k / fps >= due:
            ok, im = v.retrieve()
            if ok:
                small = (
                    cv2.resize(im, (1280, 720), interpolation=cv2.INTER_AREA)
                    if im.shape[1] > 1280
                    else im
                )
                yield (
                    k / fps,
                    cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 95])[1],
                    read(im),
                )
            due += every
        k += 1
    v.release()


def turned(run, dice, video=None, read=None):
    """(picture for the eyes, name, side, picture for the person): two pictures of one run, the camera 45 degrees apart, nearly the same place. Camera and place from steps.jsonl; the pictures from
    the run's own folder or its video."""
    run = Path(run)
    lines = (run / "steps.jsonl").read_text(encoding="utf-8").splitlines()
    steps = [json.loads(x) for x in lines if x.strip()]
    steps = [r for r in steps if r.get("camera") is not None and r.get("at")]
    if not steps:
        return
    ts = np.array([r["t"] for r in steps], float)
    raw = np.array([r["camera"] for r in steps], float)
    cam = raw + np.array([r.get("camera_fix", 0) for r in steps], float)
    if video:
        shots = list(film(video, read))
        late = in_time([(t, c) for t, _, c in shots], ts, raw)
        if late is None:
            print(
                f"{run.name}: the video and the notes could not be laid over each other, left out",
                file=sys.stderr,
            )
            return
        have = [
            (t - late, f"{Path(video).name}@{t:.1f}s", jpg, c) for t, jpg, c in shots
        ]
    else:
        have = [
            (int(f.stem) / 10, str(f), f, None)
            for f in sorted((run / "pictures").glob("*.png"))
        ]
    # the notes come once a second; a picture out of a video also tells itself where the camera looks, so shorter pauses between two turns are enough
    calm = 0.7 if video else 1.2
    pics = []
    for t, name, src, own in have:
        k, near = int(np.abs(ts - t).argmin()), np.abs(ts - t) <= calm
        if (
            not near.any()
            or own is not None
            and abs((own - raw[k] + 180) % 360 - 180) > 12
        ):
            continue
        if (
            np.abs((cam[near] - cam[k] + 180) % 360 - 180).max() <= STEADY
        ):  # not in the middle of a turn
            pics.append((t, name, cam[k], np.array(steps[k]["at"], float), src))
    pairs = []
    for a in pics:
        for b in pics:
            side = (b[2] - a[2] + 180) % 360 - 180
            if (
                0 < abs(b[0] - a[0]) <= TURN_S
                and abs(abs(side) - 45) <= OFF
                and np.hypot(*(b[3] - a[3])) <= SPOT_PX
            ):
                pairs.append((a, b, 45 if side > 0 else -45))
    dice.shuffle(pairs)

    def picture(src):
        return (
            cv2.imread(str(src))
            if isinstance(src, Path)
            else cv2.imdecode(src, cv2.IMREAD_COLOR)
        )

    shown: list = []
    for a, b, side in pairs:
        if any(abs(b[0] - t) < TURN_APART_S for t in shown):
            continue
        im, show = picture(a[4]), picture(b[4])
        if im is not None and show is not None:
            shown.append(b[0])
            yield im, f"{a[1]} side {side} -> {b[1]}", side, show


def looks(files, dice):
    """(picture, name) of one run in a mixed order, never two within APART_S: by the clock in a recording, every fifth of saved pictures."""
    if files[0].suffix.lower() in VIDEO:
        v = cv2.VideoCapture(str(files[0]))
        fps, n = v.get(cv2.CAP_PROP_FPS) or 30, int(v.get(cv2.CAP_PROP_FRAME_COUNT))
        at = list(range(int(fps * 3), n, max(1, int(fps * APART_S))))
        dice.shuffle(at)
        for k in at[:60]:
            v.set(cv2.CAP_PROP_POS_FRAMES, k)
            ok, im = v.read()
            if ok:
                yield im, f"{files[0]}@{k / fps:.0f}s", 0, im
        v.release()
    else:
        some = files[:: 5 if len(files) > 25 else 1]
        dice.shuffle(some)
        for p in some[:60]:
            if (im := cv2.imread(str(p))) is not None:
                yield im, str(p), 0, im


def draw(im, n: int):
    im = cv2.resize(im, (640, 360), interpolation=cv2.INTER_AREA)
    cv2.arrowedLine(
        im, (320, 352), (320, 268), (0, 0, 0), 7, cv2.LINE_AA, tipLength=0.3
    )
    cv2.arrowedLine(
        im, (320, 352), (320, 268), (0, 230, 255), 3, cv2.LINE_AA, tipLength=0.3
    )
    cv2.putText(im, str(n), (8, 40), 0, 1.2, (0, 0, 0), 7, cv2.LINE_AA)
    cv2.putText(im, str(n), (8, 40), 0, 1.2, (0, 255, 255), 2, cv2.LINE_AA)
    return cv2.copyMakeBorder(im, 3, 3, 3, 3, cv2.BORDER_CONSTANT)


def pick(a, eyes=None) -> dict:
    out = private(a.out)
    if (out / "key.json").exists():
        raise SystemExit(
            f"{out} has pictures already: take a new folder, or mark and count these"
        )
    if eyes is None:
        import torch
        from advice import Advice

        torch.set_num_threads(min(4, torch.get_num_threads()))  # as the explorer
        eyes = Advice(a.weights)
    dice, took, ms = random.Random(a.seed), {True: [], False: []}, []
    if a.sides:
        runs = {
            str(f.parent): f
            for top in a.folders
            for f in sorted(Path(top).rglob("steps.jsonl"))
        }
        if a.videos:
            read, films = (
                camera(a.calibration),
                {
                    p.stem: p
                    for p in Path(a.videos).rglob("*")
                    if p.suffix.lower() in VIDEO
                },
            )
            runs = {name: f for name, f in runs.items() if Path(name).name in films}
            todo = {
                name: turned(name, dice, films[Path(name).name], read) for name in runs
            }
        else:
            todo = {name: turned(name, dice) for name in runs}
    else:
        runs = sources(a.folders)
        todo = {name: looks(files, dice) for name, files in runs.items()}
    used = {name: {True: 0, False: 0} for name in runs}
    while todo and any(
        len(v) < NEED + SPARE for v in took.values()
    ):  # one picture of every run in turn
        for name in list(todo):
            got = next(todo[name], None)
            if got is None:
                del todo[name]
                continue
            t = time.perf_counter()
            said = eyes.advice(got[0])
            ms.append((time.perf_counter() - t) * 1000)
            if said is None:
                continue
            shut = bool(said["ways"][got[2]]["says_closed"])
            if used[name][shut] < MOST and len(took[shut]) < NEED + SPARE:
                used[name][shut] += 1
                took[shut].append(
                    {
                        "said": shut,
                        "run": name,
                        "from": got[1],
                        "side": got[2],
                        "im": draw(got[3], 0)[3:-3, 3:-3],
                    }
                )
    rows = took[True] + took[False]
    dice.shuffle(rows)
    out.mkdir(parents=True, exist_ok=True)
    ims = [draw(r.pop("im"), i + 1) for i, r in enumerate(rows)]
    pages = [ims[k : k + 6] for k in range(0, len(ims), 6)]
    for k, page in enumerate(pages):
        page += [np.zeros_like(page[0])] * (6 - len(page))
        cv2.imwrite(
            str(out / f"page_{k + 1:02d}.jpg"),
            np.vstack([np.hstack(page[i : i + 2]) for i in (0, 2, 4)]),
        )
    key = {
        "sides": bool(a.sides),
        "weights": str(a.weights),
        "sha256": hashlib.sha256(Path(a.weights).read_bytes()).hexdigest(),
        "ms": round(float(np.median(ms)), 1) if ms else None,
        "rows": [r | {"n": i + 1} for i, r in enumerate(rows)],
    }
    (out / "key.json").write_text(json.dumps(key, indent=0), encoding="utf-8")
    say = {
        "pages": len(pages),
        "pictures": len(rows),
        "runs": len({r["run"] for r in rows}),
        "ms_a_look": key["ms"],
    }
    short = [
        w for w, v in (("closed", took[True]), ("open", took[False])) if len(v) < NEED
    ]
    if short:
        say["too_few"] = (
            f"fewer than {NEED} pictures where they say {' and '.join(short)}: add more folders to a new --out"
        )
    print(json.dumps(say))
    return say


def mark(a) -> dict:
    out = private(a.out)
    rows = json.loads((out / "key.json").read_text(encoding="utf-8"))["rows"]
    here = [r["n"] for r in rows[(a.page - 1) * 6 : a.page * 6]]
    word = a.answers.replace(" ", "").replace(",", "").lower()
    if len(word) != len(here) or set(word) - set(WORDS):
        raise SystemExit(
            f"page {a.page} has the pictures {here}: one letter for each, c, o or ?"
        )
    f = out / "marks.json"
    have = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    have |= {str(n): w for n, w in zip(here, word)}
    f.write_text(json.dumps(have), encoding="utf-8")
    say = {
        "marked": len(have),
        "to_do": sorted(
            {(r["n"] - 1) // 6 + 1 for r in rows if str(r["n"]) not in have}
        ),
    }
    print(json.dumps(say))
    return say


def count(a) -> dict:
    out = private(a.out)
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    f = out / "marks.json"
    have = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    rest = [r["n"] for r in key["rows"] if str(r["n"]) not in have]
    if rest:
        raise SystemExit(
            f"{len(rest)} pictures are not marked yet (first: number {rest[0]}); the answers stay hidden until all are"
        )
    say: dict = {}
    runs = set()
    for shut, name in ((True, "closed"), (False, "open")):
        use = [
            r
            for r in key["rows"]
            if r["said"] is shut and WORDS[have[str(r["n"])]] is not None
        ][:NEED]
        runs |= {r["run"] for r in use}
        say[f"said_{name}"], say[f"really_{name}"] = (
            len(use),
            sum(WORDS[have[str(r["n"])]] is shut for r in use),
        )
    say |= {
        "cannot_be_said": sum(w == "?" for w in have.values()),
        "runs": len(runs),
        "ms_a_look": key["ms"],
    }
    say["ways"] = "45 degrees left and right" if key.get("sides") else "straight ahead"
    say["PASS"] = (
        say["said_closed"] == say["said_open"] == NEED
        and min(say["really_closed"], say["really_open"]) >= RIGHT
        and len(runs) >= RUNS
    )
    print(json.dumps(say))
    if say["PASS"]:
        print(
            "Passed. Nothing is switched on. Send these numbers to the BOT session; it decides. For its file: "
            + json.dumps({"pass": True, "sha256": key["sha256"], "ways": say["ways"]})
        )
    else:
        print("Not passed: the eyes stay off.")
    return say


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("pick")
    p.add_argument("folders", nargs="+")
    p.add_argument("--weights", required=True)
    p.add_argument("--sides", action="store_true")
    p.add_argument(
        "--videos",
        help="with --sides: the folder of the runs' recordings, each named like its run",
    )
    p.add_argument("--calibration", help="with --videos: the game's calibration.json")
    p.add_argument("--seed", type=int, default=1)
    m = sub.add_parser("mark")
    m.add_argument("answers")
    m.add_argument("--page", type=int, required=True)
    c = sub.add_parser("count")
    for q in (p, m, c):
        q.add_argument("--out", required=True)
    a = ap.parse_args()
    {"pick": pick, "mark": mark, "count": count}[a.what](a)


if __name__ == "__main__":
    main()
