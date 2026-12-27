"""Demonstration video of one made-up trial: the three strategies on the same pictures, side by side with the truth.

    python devtools/outdoor_map/film.py <replay folder> --area 9003 --group other_road --k 0 --out demo.mp4

Left: the area from above (truth in white, freeze blue, continuous red, temporary green, their search circles, links written
in a fight as red lines). Right: the minimap and the scene the mapper saw. Played four times faster than the game.
Made-up area only: nothing of a real game is in it."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score  # noqa: E402
import synth  # noqa: E402

COLOURS = {
    "freeze": (230, 160, 60),
    "continuous": (60, 60, 235),
    "temporary": (80, 200, 90),
}  # BGR
W, H, FPS, FAST = 1280, 720, 30, 4


def film(folder: Path, area: int, group: str, k: int, out: Path, cache: Path) -> Path:
    rows = [json.loads(x) for x in (folder / "trials.jsonl").read_text().splitlines()]
    mine = {
        r["strategy"]: r
        for r in rows
        if (r["area"], r["group"], r["k"]) == (area, group, k)
    }
    ans = next(r for r in map(json.loads, (folder / "answers.jsonl").read_text().splitlines()) if (r["area"], r["group"], r["k"]) == (area, group, k))  # fmt: skip
    truth = score.Truth(
        area,
        json.loads(
            (cache / mine["temporary"]["map"].replace(".npz", ".json")).read_text()
        ),
    )
    a = truth.a
    frames, events, _ = synth.trial(a, group, k)
    track = np.array(ans["track"] + [ans["place"]] * (len(frames) - len(ans["track"])))
    lo, hi = track.min(0) - 60, track.max(0) + 60
    side = max(hi - lo) * synth.SCALE
    zoom = 700 / side
    ground = a.ground[int(lo[1] * synth.SCALE) : int(lo[1] * synth.SCALE + side), int(lo[0] * synth.SCALE) : int(lo[0] * synth.SCALE + side)]  # fmt: skip
    base = cv2.resize(ground, (700, 700), interpolation=cv2.INTER_AREA)

    def px(m):
        return tuple(int(v) for v in ((np.asarray(m) - lo) * synth.SCALE * zoom))

    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", str(out)]  # fmt: skip
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    per = synth.HZ / (FPS / FAST)  # game pictures per video picture
    fs, fe = events["fight"]
    for vi in range(int(len(frames) / per)):
        i = min(int(vi * per), len(frames) - 1)
        f = frames[i]
        im = np.full((H, W, 3), 24, np.uint8)
        im[10:710, 10:710] = base
        canvas = im[10:710, 10:710]
        for j in range(1, i + 1):
            cv2.line(canvas, px(track[j - 1]), px(track[j]), (240, 240, 240), 2)
        for s, r in mine.items():
            d = r["decisions"][i]
            for lk in r["new_links"]:
                if lk[4] is None or lk[4] > i:
                    continue
                cv2.line(
                    canvas,
                    px(truth.to_m(lk[2][:2])),
                    px(truth.to_m(lk[3][:2])),
                    (40, 40, 220),
                    2,
                )
            if d["at"]:
                c = px(truth.to_m(d["at"]))
                cv2.circle(
                    canvas,
                    c,
                    {"freeze": 11, "continuous": 8, "temporary": 5}[s],
                    COLOURS[s],
                    -1 if s == "temporary" else 3,
                )
                if d["circle"]:
                    cv2.circle(
                        canvas,
                        c,
                        max(2, int(d["circle"] / synth.SCALE * synth.SCALE * zoom)),
                        COLOURS[s],
                        1,
                    )
                if d["advice"]:
                    cv2.arrowedLine(
                        canvas,
                        c,
                        px(truth.to_m(d["advice"]["go_to"])),
                        COLOURS[s],
                        3,
                        tipLength=0.3,
                    )
        if f.map is not None:
            im[10:202, 730:922] = f.map
        if f.scene is not None:
            im[10:280, 940:1270] = cv2.resize(f.scene, (330, 270))[:, :, :3]
        mode = (
            "FIGHT"
            if fs <= f.t < fe
            else ("after the fight" if f.t >= fe else "walking")
        )
        y = 320
        cv2.putText(
            im,
            f"{group}  area {area}  t={f.t:5.1f}s  {mode}",
            (730, y),
            0,
            0.7,
            (240, 240, 240),
            2,
        )
        for s, r in mine.items():
            y += 40
            d = r["decisions"][i]
            txt = (
                f"{s:11s} "
                + ("ADVICE" if d["advice"] else (d["why"] or d["mode"]))[:44]
            )
            cv2.putText(im, txt, (730, y), 0, 0.6, COLOURS[s], 2)
        cv2.putText(im, "white: true path   lines in red: links written during the fight", (730, 690), 0, 0.5, (200, 200, 200), 1)  # fmt: skip
        p.stdin.write(im.tobytes())
    p.stdin.close()
    p.wait()
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--area", type=int, required=True)
    ap.add_argument("--group", required=True)
    ap.add_argument("--k", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--cache",
        type=Path,
        default=HERE.parents[1] / ".dev-data" / "outdoor_map" / "maps",
    )
    a = ap.parse_args(argv)
    print(film(a.folder, a.area, a.group, a.k, a.out, a.cache))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
