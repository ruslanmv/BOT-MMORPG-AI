"""Film our Xonotic player for the videos (development only): clean game picture, plus a separate copy with what it sees.

  python devtools/xonotic_fighter/film.py --player memory --model temporal.pt --map catharsis --out <folder> --seconds 60
  python devtools/xonotic_fighter/film.py --draw <folder>/<name>.mp4        (writes <name>-seen.mp4; the clean one stays)

Only the game window's own pixels, 1920 x 1080 at 60 a second, no sound. The player plays exactly as in its matches. Next to
the video: what it saw and did at every video frame (.events.jsonl) and a description (.json) with the result, also a bad one.
A demonstration, never the final test: the final arenas are refused.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import fight_env as fe  # noqa: E402
import fighter as fr  # noqa: E402
import game_record  # noqa: E402
import gentle  # noqa: E402
import play  # noqa: E402

SIZE = (1920, 1080)
GREEN, RED, WHITE = (90, 230, 120), (255, 90, 80), (255, 255, 255)


def seen_by(who) -> list:
    """What the new eyes found in the last picture: middle, size, how sure it is somebody, how sure an enemy."""
    return [[round(float(v), 4) for v in (d.x, d.y, d.w, d.h, d.confidence, d.enemy)] for d in getattr(getattr(who, "motor", None), "view", [])]  # fmt: skip


def events(frames: int, start: float, times: list, answers: list, fps: int) -> list:
    """One line for each video frame: the answer that was in force then; None before the first and after the last."""
    out, k = [], -1
    for i in range(frames):
        t = i / fps - start
        while k + 1 < len(times) and times[k + 1] <= t:
            k += 1
        a = answers[k] if k >= 0 and t < times[-1] + 0.2 else None
        out.append({"frame": i, "answer": a})
    return out


def offset(video: Path, times: list, pics: list, fps: int = 60) -> float:
    """Seconds from the start of the video to the clock of the player, found by comparing the pictures."""
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-v", "error", "-t", "25", "-i", str(video), "-vf", f"fps={fps},scale=80:45:flags=area", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout  # fmt: skip
    return match_pictures(np.frombuffer(raw, np.uint8).reshape(-1, 45, 80), times, pics, fps)  # fmt: skip


def match_pictures(film, times: list, small: list, fps: int) -> float:
    import numpy as np

    pick = [i for i in range(5, len(small), 3) if times[i] < 15][:40]
    best = (1e9, 0)
    for shift in range(len(film)):
        at = [shift + round(times[i] * fps) for i in pick]
        if not at or at[-1] >= len(film):
            break
        apart = np.mean([np.abs(film[a].astype(np.int16) - small[i]).mean() for a, i in zip(at, pick)])  # fmt: skip
        best = min(best, (float(apart), shift))
    return best[1] / fps


def grey(pic):
    """80 x 45 in grey, as the video is made for comparing."""
    import numpy as np

    g = pic.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    return g.reshape(45, 4, 80, 4).mean((1, 3))


def probe(video: Path) -> tuple:
    say = lambda *w: subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", *w, "-of", "csv=p=0:s=x", str(video)], capture_output=True, text=True, check=True).stdout.strip().strip("x,")  # noqa: E731  # fmt: skip
    return int(say("-count_packets", "-show_entries", "stream=nb_read_packets")), say("-show_entries", "stream=width,height")  # fmt: skip


def draw(video: Path) -> Path:
    """A copy with the boxes of what the player saw: red enemy, green ally, and how sure it was."""
    from PIL import Image, ImageDraw, ImageFont

    lines = [json.loads(x) for x in video.with_suffix(".events.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    info = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))
    (w, h), fps, out = SIZE, info["fps"], video.with_name(f"{video.stem}-seen.mp4")
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 30)
    read = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)  # fmt: skip
    write = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-c:v",
                              "h264_nvenc", "-cq", "20", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)  # fmt: skip
    for line in lines:
        raw = read.stdout.read(w * h * 3)
        if len(raw) < w * h * 3:
            break
        if (a := line["answer"]) and a["seen"]:
            im = Image.frombytes("RGB", (w, h), raw)
            d = ImageDraw.Draw(im)
            for x, y, bw, bh, sure, enemy in a["seen"]:
                colour, name = (RED, "enemy") if enemy >= 0.5 else (GREEN, "ally")
                box = ((x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h)  # fmt: skip
                d.rectangle(box, outline=colour, width=4)
                d.text((box[0], max(0, box[1] - 40)), f"{name} {max(enemy, 1 - enemy):.0%}", fill=WHITE, font=font, stroke_width=2, stroke_fill=(0, 0, 0))  # fmt: skip
            raw = im.tobytes()
        write.stdin.write(raw)
    write.stdin.close()
    read.wait(30)
    if write.wait(60):
        raise SystemExit("the video could not be written")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--draw", type=Path)
    ap.add_argument("--player", choices=(*play.OURS, *play.SIMPLE), default="memory")
    ap.add_argument("--model", type=Path)
    ap.add_argument("--map", default="catharsis")
    ap.add_argument("--team", choices=("red", "blue"), default="blue")
    ap.add_argument("--seed", type=int, default=7001)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument(
        "--aim", type=float, default=0.65, help="the same marks as in the matches"
    )
    ap.add_argument("--fire", type=float, default=0.80)
    ap.add_argument("--fps", type=int, default=60, help="at least 30 for tutorials (owner)")  # fmt: skip
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.draw:
        gentle.begin("drawing on a Xonotic film")
        print(draw(a.draw))
        return 0
    if a.fps < 30:
        raise SystemExit("tutorial videos need at least 30 pictures a second")
    if a.map in play.FINAL_MAPS:
        raise SystemExit("the final arenas are only for the final")
    if a.out is None or (a.player in play.OURS and a.model is None):
        raise SystemExit("--out is needed, and --model for a player of ours")
    gentle.begin("filming Xonotic")
    if why := gentle.unsafe(*gentle.power()):
        raise SystemExit(f"stopped: {why}")
    a.out.mkdir(parents=True, exist_ok=True)
    who = play.make(
        a.player,
        {a.player: a.model},
        a.seed,
        {"aim": a.aim, "fire": a.fire},
        quick=True,
    )
    video = a.out / f"xonotic-{a.player}-{a.map}-{a.team}-{a.seed}.mp4"
    times, answers, small, last, deaths, was_dead = [], [], [], None, 0, False
    with fe.Match(
        a.map, a.out / "match", team=a.team, minutes=10, size=SIZE, fps=15, fresh=True
    ) as m:
        cmd = game_record.window_cmd("(?i)xonotic\\.exe", True, video, a.fps, f"{SIZE[0]}x{SIZE[1]}", a.seconds + 4)  # fmt: skip
        film = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        time.sleep(2)
        me = first = m.labels()[0]
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < a.seconds:
            pic = m.picture()
            change, last = fr.changed(last, pic), pic
            act, _ = who.act(pic, m.stamp, change)
            keys = dataclasses.asdict(act)
            m.act(**keys)
            times.append(m.stamp - t0)
            answers.append({**keys, "yaw": round(act.yaw, 1), "pitch": round(act.pitch, 1), "seen": seen_by(who)})  # fmt: skip
            small.append(grey(pic))
            me = m.labels()[0] or me
            deaths, was_dead = deaths + (me.dead and not was_dead), me.dead
        m.act()
        film.wait(a.seconds + 40)
    start = offset(video, times, small)
    n, size = probe(video)
    lines = events(n, start, times, answers, a.fps)
    video.with_suffix(".events.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")  # fmt: skip
    info = {"schema": "pc-game-capture.v1", "purpose": "demonstration, not the final test", "game": "Xonotic 0.8.6", "licence": "GPL-3.0-or-later",
            "mode": "team deathmatch, 3 against 3, computer players of skill 4", "map": a.map, "team": a.team, "seed": a.seed, "player": a.player,
            "kills": me.kills - first.kills, "team_kills": me.team_kills - first.team_kills, "deaths": deaths,
            "hurt_enemies": round(me.hurt_enemies - first.hurt_enemies), "hurt_allies": round(me.hurt_allies - first.hurt_allies),
            "play_starts_at_s": round(start, 3), "fps": a.fps, "frames": n, "size": size, "overlay": "none (clean capture)",
            "model_input": "320x180 pictures of the game window, ten times a second, and our own last turning",
            "weights_sha256": hashlib.sha256(a.model.read_bytes()).hexdigest() if a.model else None,
            "events": video.with_suffix(".events.jsonl").name, "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest()}  # fmt: skip
    video.with_suffix(".json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print(json.dumps({k: info[k] for k in ("kills", "team_kills", "deaths", "hurt_enemies", "hurt_allies", "frames", "size", "play_starts_at_s")} | {"video": str(video)}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
