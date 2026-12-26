"""Film our network walking in Veloren, for the videos (docs/veloren-picture-walk-task.md; development only).

  python devtools/veloren/picture_film.py --route route.json --model net.pt --out <folder> --clips 2 --seconds 40

Only the game window's own pixels, 1920 x 1080 at 60 a second, no sound. The network plays exactly as in its test: it sees
its small pictures and nothing else. Next to every video: what it did at every video frame (.events.jsonl) and a
description (.json). These are demonstrations, not the final test: new start places, and every walk is written down,
also a failed one.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import game_record  # noqa: E402
import gentle  # noqa: E402
import picture_lesson as le  # noqa: E402

FILM_SEED = 7001  # never used for learning, practice or a final test


def offset(video: Path, times: list, pics: list) -> float:
    """Seconds between the start of the video and the clock of the walk, found by comparing the pictures."""
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", "fps=30,scale=160:90:flags=area", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout  # fmt: skip
    film = np.frombuffer(raw, np.uint8).reshape(-1, 90, 160, 3)[:, ::3, ::4].astype(np.int16)  # fmt: skip
    pick = range(10, len(pics), max(1, len(pics) // 40))
    small = [pics[i][::3, ::4].astype(np.int16) for i in pick]
    best = (1e9, 0)
    for shift in range(len(film)):
        at = [shift + round(times[i] * 30) for i in pick]
        if at[-1] >= len(film):
            break
        best = min(best, (float(np.mean([np.abs(film[a] - s).mean() for a, s in zip(at, small)])), shift))  # fmt: skip
    return best[1] / 30


def events(n: int, start: float, times: list, acts: list, fps: int = 30) -> list:
    """One line per video frame: the answer that was in force then (none before and after the walk)."""
    out, k = [], -1
    for i in range(n):
        t = i / fps - start
        while k + 1 < len(times) and times[k + 1] <= t:
            k += 1
        a = acts[k] if 0 <= k and t < times[-1] + 0.2 else None
        out.append({"frame": i, "hold_w": bool(a[0]) if a else None, "jump": bool(a[1]) if a else None,
                    "mouse_turn_deg": round(a[2] * 57.3, 2) if a else None})  # fmt: skip
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--route", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--clips", type=int, default=2)
    ap.add_argument("--seconds", type=int, default=40)
    ap.add_argument("--fps", type=int, default=60, help="at least 30 for tutorials (owner)")  # fmt: skip
    ap.add_argument("--name", default="veloren-picture-walk")
    a = ap.parse_args()
    if a.fps < 30:
        raise SystemExit("tutorial videos need at least 30 pictures a second")
    gentle.begin("filming Veloren")
    le.check_pc()
    route, out = json.loads(Path(a.route).read_text(encoding="utf-8")), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    net = le.NetPlayer(Path(a.model))
    sha = hashlib.sha256(Path(a.model).read_bytes()).hexdigest()
    with le.world(route, out, show=True) as walker:
        for i, aside in enumerate(le.starts(FILM_SEED, a.clips)):
            le.check_pc()
            walker.place(aside)
            video = out / f"{a.name}-{i + 1}.mp4"
            cmd = game_record.window_cmd("(?i)veloren-voxygen\\.exe", True, video, a.fps, "1920x1080", a.seconds)  # fmt: skip
            film = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            time.sleep(2.5)
            times, acts, pics, t0 = [], [], [], time.time()

            def player(frames, times=times, acts=acts, pics=pics, t0=t0):
                act = net(frames)
                times.append(time.time() - t0)
                acts.append(act)
                pics.append(frames[-1])
                return act

            r = walker.run(player, a.seconds - 4)
            film.wait(a.seconds + 30)
            start = offset(video, times, pics)
            n = int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v", "-show_entries",
                                    "stream=nb_read_packets", "-of", "csv=p=0", str(video)], capture_output=True,
                                   text=True, check=True).stdout.strip().strip(","))  # fmt: skip
            size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of",
                                   "csv=p=0:s=x", str(video)], capture_output=True, text=True, check=True).stdout.strip()  # fmt: skip
            lines = events(n, start, times, acts, a.fps)
            video.with_suffix(".events.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")  # fmt: skip
            info = {"schema": "pc-game-capture.v1", "purpose": "demonstration, not the final test", "game": "Veloren",
                    "licence": "GPL-3.0", "world_seed": route["seed"], "start_seed": FILM_SEED, "start": i, "arrived": r["arrived"],
                    "end": r["end"], "walk_s": r["s"], "walk_starts_at_s": round(start, 2), "fps": a.fps, "frames": n,
                    "size": size, "overlay": "none (clean capture)", "controller": "our network, picture only: hold W, jump, mouse turn",
                    "model_input": "two 160x90 pictures, now and half a second ago, ten times a second", "weights_sha256": sha,
                    "events": video.with_suffix(".events.jsonl").name, "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest()}  # fmt: skip
            video.with_suffix(".json").write_text(json.dumps(info, indent=1), encoding="utf-8")  # fmt: skip
            print(json.dumps({k: info[k] for k in ("arrived", "end", "walk_s", "walk_starts_at_s", "frames")} | {"video": str(video)}), flush=True)  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
