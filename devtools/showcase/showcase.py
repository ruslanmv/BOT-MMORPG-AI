"""Showcase worker: a smooth 30 fps presentation video of a published model (development only).

Separate from the model factory and from the evidence videos: it changes nothing there.
The evidence video (``evidence.mp4``) shows the model on its fresh *test pictures*; this
worker makes a clean video for people and the Game Library: it starts the free game on a
private virtual display, records **live gameplay at 30 fps** with FFmpeg (never training or
test pictures), runs the published model on the recorded frames and draws its answer in a
small, readable overlay. Output follows AI Video Studio's media rules: native resolution
(no upscaling), H.264 yuv420p, +faststart, exact frame count checked with ffprobe, and the
real recording clock logged separately from any simulation clock.

    python3 devtools/showcase/showcase.py make widelands \\
        --repo ruslanmv/autoteach-widelands-world --seconds 30 --out .dev-data/showcase

Each run writes ``<out>/<model-name>/showcase.mp4`` and ``showcase.json`` (schema
``showcase.v1``). ``upload`` puts them in the videos dataset under ``showcase/`` without
touching the evidence files there.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Optional

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "devtools" / "sim_games"))

SCHEMA = "showcase.v1"
FPS = 30
W, H = 1280, 720
DATASET = "ruslanmv/bot-mmorpg-ai-videos"
FONT = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"
FONT_FALLBACK = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
PREDICT_EVERY = 6  # model runs at 5 Hz on the 30 fps recording
SMOOTH = 5  # majority over the last 5 answers (1 s) so the label does not flicker
MIN_UNIQUE_SHARE = 0.85  # below this the capture is called "not smooth" in the manifest


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ------------------------------------------------------------------ capture


class Display:
    """A private Xvfb display at the video size."""

    def __init__(self, num: int):
        self.name = f":{num}"
        self.proc = subprocess.Popen(
            ["Xvfb", self.name, "-screen", "0", f"{W}x{H}x24", "-nolisten", "tcp"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        time.sleep(1.5)

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def record(display: str, seconds: float, out: Path, fps: int = FPS) -> dict:
    """Grab the display at ``fps`` for ``seconds`` of wall-clock time (near-lossless).

    A game that can't render 30 fps here runs its simulation slower and is captured at
    15 fps; played back at 30 fps it is real game speed again (said in the manifest)."""
    t0 = time.monotonic()
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "x11grab",
         "-framerate", str(fps), "-video_size", f"{W}x{H}", "-draw_mouse", "0",
         "-i", f"{display}.0", "-t", f"{seconds:.3f}", "-c:v", "libx264",
         "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv444p", str(out)],
        check=True, timeout=seconds + 60,
    )  # fmt: skip
    return {"file": out.name, "wall_seconds": round(time.monotonic() - t0, 2),
            "capture_fps": fps}  # fmt: skip


# ------------------------------------------------------------------ game drivers


def drive_widelands(display: str, seconds: float, work: Path, seed: int) -> list[dict]:
    """Open unseen test maps of each land type in the editor and pan the camera smoothly
    (arrow key held down) while recording. Returns one recorded segment per map."""
    import wl_run

    rng = random.Random(seed)
    by_theme: dict[str, list] = {}
    for theme, m in wl_run.maps("test"):
        by_theme.setdefault(theme, []).append(m)
    picks = [(t, rng.choice(ms)) for t, ms in sorted(by_theme.items())]
    rng.shuffle(picks)
    home = work / "home"
    (home / ".local/share/widelands").mkdir(parents=True, exist_ok=True)
    (home / ".config/widelands").mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ, DISPLAY=display, SDL_AUDIODRIVER="dummy",
        LIBGL_ALWAYS_SOFTWARE="1", HOME=str(home),
    )  # fmt: skip
    per = seconds / len(picks)
    segs = []
    log = open(work / "game.log", "w")

    def xdo(*a, timeout=10):
        return subprocess.run(
            ["xdotool", *a], env=env, capture_output=True, text=True, timeout=timeout
        ).stdout

    for i, (theme, m) in enumerate(picks):
        proc = subprocess.Popen(
            [wl_run.WIDELANDS, f"--editor={m}", f"--xres={W}", f"--yres={H}"],
            env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
        )  # fmt: skip
        try:
            time.sleep(25)
            w = (xdo("search", "--class", "widelands").split() or [None])[-1]
            if w is None or proc.poll() is not None:
                print(f"skip {m.stem}: editor did not open", flush=True)
                continue
            xdo("key", "--window", w, "space")  # building hints off
            time.sleep(0.5)
            xdo("key", "--window", w, "g")  # grid off
            time.sleep(1)
            # start on land, like the training recorder (open sea says nothing about the map)
            shot = work / "check.png"
            for _ in range(10):
                subprocess.run(
                    ["import", "-window", "root", str(shot)], env=env, timeout=20
                )
                if not wl_run.mostly_water(shot, 0.35):
                    break
                keys = [rng.choice(["Left", "Right", "Up", "Down"]) for _ in range(10)]
                xdo("key", "--window", w, "--delay", "60", *keys, timeout=30)
                time.sleep(1)
            key = rng.choice(["Right", "Left", "Down", "Up"])
            xdo("keydown", "--window", w, key)
            time.sleep(0.5)  # let the camera reach its speed before recording
            seg = work / f"seg{i:02d}.mkv"
            info = record(display, per + 0.5, seg)
            xdo("keyup", "--window", w, key)
            segs.append({**info, "map": m.stem, "truth": theme, "pan": key})
            print(f"recorded {m.stem} ({theme}), {info['wall_seconds']} s", flush=True)
        finally:
            os.killpg(proc.pid, 15)
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, 9)
    log.close()
    return segs


def drive_flightgear(display: str, seconds: float, work: Path, seed: int) -> list[dict]:
    """Fly the Cessna 172P over airports never used for training or testing, banking gently
    left, level and right (scripted classical pilot), chase view. FlightGear renders ~13 fps here, so the simulation runs at
    half speed and is captured at 15 fps: played at 30 fps it is real game speed. The true
    roll is logged per captured frame so the overlay's answers can be checked."""
    import threading

    import fg_run

    rng = random.Random(seed)
    spots = [("KSQL", "noon"), ("KHWD", "morning"), ("KNUQ", "afternoon")]
    rng.shuffle(spots)
    spots = spots[:2]
    per = seconds / len(spots)
    segs = []
    for i, (apt, tod) in enumerate(spots):
        port = 5560 + i
        env = dict(os.environ, DISPLAY=display)
        proc = subprocess.Popen(
            ["dbus-run-session", "--", fg_run.FGFS, "--launcher=false", "--disable-sound",
             f"--geometry={W}x{H}", f"--timeofday={tod}", "--aircraft=c172p",
             f"--airport={apt}", "--in-air", "--altitude=3000", "--vc=100",
             f"--httpd={port}", "--disable-random-objects", "--fog-fastest"],
            env=env, stdout=open(work / f"fg{i}.log", "w"), stderr=subprocess.STDOUT,
            start_new_session=True,
        )  # fmt: skip
        fg = fg_run.FG.__new__(fg_run.FG)  # reuse its property helpers, own window size
        fg.base, fg.proc = f"http://127.0.0.1:{port}", proc
        try:
            deadline = time.time() + 240
            while time.time() < deadline:
                try:
                    fg.get("position/altitude-ft")
                    break
                except OSError:
                    time.sleep(3)
            else:
                print(f"skip {apt}: FlightGear did not start", flush=True)
                continue
            time.sleep(10)
            fg.set("sim/menubar/visibility", False)
            fg.set("sim/current-view/view-number", 1)
            fg.set("controls/engines/engine/throttle", 0.9)
            fg.set("sim/speed-up", 0.5)
            time.sleep(4)
            stop, track = threading.Event(), []
            t_rec = [None]

            def fly():
                # scripted pilot (classical, uses the true roll): left, level, right, level,
                # each held ~3.5 s of game time. The AI only says what it sees.
                targets = [-28.0, 0.0, 28.0, 0.0]
                start = rng.randrange(4)
                while not stop.is_set():
                    try:
                        st = float(fg.get("sim/time/elapsed-sec") or 0)
                        o = fg.node("orientation")
                        roll = float(o.get("roll-deg") or 0)
                        pitch = float(o.get("pitch-deg") or 0)
                        alt = float(fg.get("position/altitude-ft") or 3000)
                    except (OSError, ValueError, TypeError):
                        continue
                    want_roll = targets[(start + int(st / 3.5)) % 4]
                    fg.set("controls/flight/aileron",
                           round(max(-0.4, min(0.4, 0.03 * (want_roll - roll))), 3))  # fmt: skip
                    want = max(-4.0, min(8.0, 3.0 + 0.004 * (3000 - alt)))
                    fg.set("controls/flight/elevator",
                           round(max(-0.4, min(0.4, 0.05 * (pitch - want))), 3))  # fmt: skip
                    if t_rec[0] is not None:
                        track.append(
                            (time.monotonic() - t_rec[0], fg_run.bank_scene(roll), roll)
                        )
                    time.sleep(0.1)

            th = threading.Thread(target=fly, daemon=True)
            th.start()
            time.sleep(6)  # let the banking start before recording
            seg = work / f"seg{i:02d}.mkv"
            t_rec[0] = time.monotonic()
            info = record(display, per * 2 + 1.0, seg, fps=FPS // 2)
            stop.set()
            th.join(5)
            segs.append({**info, "map": f"{apt} {tod}", "sim_speed": 0.5,
                         "playback": "15 fps capture of a 0.5x simulation, played at 30 fps = 1.0x",
                         "truth_track": [(round(t, 2), lab) for t, lab, _ in track]})  # fmt: skip
            print(f"recorded {apt} ({tod}), {info['wall_seconds']} s", flush=True)
        finally:
            fg.close()
    return segs


def drive_supertuxkart(
    display: str, seconds: float, work: Path, seed: int
) -> list[dict]:
    """Race two tracks the kart model never trained on, among game-AI rivals. pystk2
    renders off-screen, so ``stk_capture.py`` (in the pystk2 venv) steps the game 1/30 s
    per frame and saves every frame: 30 fps of game time, frame-stepped."""
    venv = REPO / ".dev-data" / "sims" / "venv-stk" / "bin" / "python"
    rng = random.Random(seed)
    tracks = rng.sample(
        ["cocoa_temple", "snowmountain", "candela_city", "ravenbridge_mansion"], 2
    )
    per = seconds / len(tracks)
    segs = []
    for i, tr in enumerate(tracks):
        seg, tj = work / f"seg{i:02d}.mkv", work / f"seg{i:02d}.json"
        t0 = time.monotonic()
        r = subprocess.run(
            [str(venv), str(HERE / "stk_capture.py"), "--track", tr, "--seconds",
             f"{per + 0.5:.2f}", "--seed", str(seed * 10 + i), "--out", str(seg),
             "--truth", str(tj)],
            env=dict(os.environ, DISPLAY=display), capture_output=True, text=True,
            timeout=1800,
        )  # fmt: skip
        if r.returncode != 0 or not seg.exists():
            print(f"skip {tr}: {(r.stderr or r.stdout)[-300:]}", flush=True)
            continue
        info = json.loads(tj.read_text())
        segs.append({"file": seg.name, "map": tr, "capture_fps": FPS,
                     "clock": "frame-stepped game time (1/30 s per frame), not wall clock",
                     "wall_seconds": round(time.monotonic() - t0, 1),
                     "truth_track": info["truth_track"]})  # fmt: skip
        print(f"recorded {tr}, {segs[-1]['wall_seconds']} s wall", flush=True)
    return segs


DRIVERS: dict[str, dict[str, Any]] = {
    "widelands": {
        "drive": drive_widelands,
        "title": "Widelands",
        "question": "Which land type is this?",
        "crop": (0, 0, W, H - 28),  # what the model sees: no bottom toolbar
        "footer_y": H - 28 - 44,
    },
    "flightgear": {
        "drive": drive_flightgear,
        "title": "FlightGear",
        "question": "Are the wings level?",
        "crop": (0, 0, W, H),
        "footer_y": H - 52,
    },
    "supertuxkart": {
        "drive": drive_supertuxkart,
        "title": "SuperTuxKart",
        "question": "Kart close ahead?",
        "crop": (0, 0, W, H),
        "footer_y": H - 52,
    },
}


# ------------------------------------------------------------------ overlay + encode


def _font(size: int):
    from PIL import ImageFont

    for f in (FONT, FONT_FALLBACK):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def frames_of(path: Path):
    """Yield RGB frames (H, W, 3 uint8) of a recorded segment at 30 fps."""
    import numpy as np

    p = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path),
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )  # fmt: skip
    n = W * H * 3
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
    finally:  # the caller may stop early: end the decoder quietly
        p.stdout.close()
        p.terminate()
        p.wait()


def overlay(
    img, title: str, question: str, answer: Optional[str], conf: float, foot: str,
    foot_y: int = H - 28 - 44,
):  # fmt: skip
    from PIL import ImageDraw

    d = ImageDraw.Draw(img, "RGBA")
    f_big, f_mid, f_small = _font(34), _font(22), _font(16)
    # top-left card: question + the AI's answer
    d.rounded_rectangle((24, 24, 470, 132), 18, fill=(12, 14, 22, 200))
    d.text((44, 38), f"{title} · {question}", font=f_mid, fill=(170, 180, 200, 255))
    if answer:
        d.text(
            (44, 72),
            f"AI: {answer.replace('_', ' ').capitalize()}",
            font=f_big,
            fill=(255, 255, 255, 255),
        )
        x0, x1 = 300, 450  # confidence bar
        d.rounded_rectangle((x0, 90, x1, 102), 6, fill=(255, 255, 255, 40))
        d.rounded_rectangle((x0, 90, x0 + max(12, int((x1 - x0) * conf)), 102), 6,
                            fill=(88, 214, 141, 255))  # fmt: skip
    # footer
    tw = d.textlength(foot, font=f_small)
    y = foot_y  # above the game's own bottom toolbar, if it has one
    d.rounded_rectangle((W - tw - 48, y, W - 24, y + 30), 12, fill=(12, 14, 22, 170))
    d.text((W - tw - 36, y + 5), foot, font=f_small, fill=(220, 225, 235, 255))
    return img


def truth_at(seg: dict, k: int) -> Optional[str]:
    """The truth for captured frame ``k``: one label for the whole segment, or the
    nearest sample of a logged track (time since recording started)."""
    if "truth_track" not in seg:
        return seg.get("truth")
    t = k / seg.get("capture_fps", FPS)
    track = seg["truth_track"]
    if not track:
        return None
    return min(track, key=lambda e: abs(e[0] - t))[1]


def render(segs: list[dict], work: Path, out_mp4: Path, seconds: int, driver: dict,
           model, classes: list[str], size: tuple, repo: str) -> dict:  # fmt: skip
    import numpy as np
    import torch
    from PIL import Image

    want = seconds * FPS
    per = want // len(segs)
    plan = [per + (1 if i < want - per * len(segs) else 0) for i in range(len(segs))]
    enc = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", "-r", str(FPS), str(out_mp4)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    timeline, written, uniq, prev_hash = [], 0, 0, None
    foot = f"Live gameplay · 30 fps · model {repo} · BOT-MMORPG-AI"
    x0, y0, x1, y1 = driver["crop"]
    for seg, take in zip(segs, plan):
        recent: list[tuple[str, float]] = []
        answer, conf, k = None, 0.0, 0
        frames = frames_of(work / seg["file"])
        for frame in frames:
            if k >= take:
                break
            if k % PREDICT_EVERY == 0:
                x = np.asarray(
                    Image.fromarray(frame[y0:y1, x0:x1]).resize((size[1], size[0]))
                )
                with torch.no_grad():
                    p = torch.softmax(
                        model(torch.from_numpy(x.copy()[None]).permute(0, 3, 1, 2).float().div(255)),
                        1,
                    )[0]  # fmt: skip
                recent = (recent + [(classes[int(p.argmax())], float(p.max()))])[
                    -SMOOTH:
                ]
                names = [r[0] for r in recent]
                answer = max(set(names), key=names.count)
                conf = sum(c for n, c in recent if n == answer) / names.count(answer)
                timeline.append({"frame": written, "answer": answer, "confidence": round(conf, 3),
                                 "truth": truth_at(seg, k)})  # fmt: skip
            h = hashlib.md5(frame.tobytes()).digest()
            uniq += h != prev_hash
            prev_hash = h
            img = overlay(Image.fromarray(frame), driver["title"], driver["question"],
                          answer, conf, foot, driver.get("footer_y", H - 52))  # fmt: skip
            enc.stdin.write(img.tobytes())
            written += 1
            k += 1
        frames.close()
        if k < take:
            raise RuntimeError(
                f"segment {seg['file']} has only {k} frames, needed {take}"
            )
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg encode failed")
    known = [t for t in timeline if t["truth"] is not None]
    right = sum(t["answer"] == t["truth"] for t in known)
    return {
        "frames_written": written,
        "unique_frame_share": round(uniq / max(1, written), 3),
        "predictions": len(timeline),
        "predictions_with_known_truth": len(known),
        "predictions_matching_truth": right,
        "timeline": timeline,
    }


def probe(mp4: Path) -> dict:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries", "stream=codec_name,width,height,pix_fmt,r_frame_rate,nb_read_frames",
         "-show_entries", "format=duration", "-of", "json", str(mp4)],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    d = json.loads(r.stdout)
    s = d["streams"][0]
    return {
        "codec": s["codec_name"], "width": s["width"], "height": s["height"],
        "pix_fmt": s["pix_fmt"], "fps": s["r_frame_rate"],
        "frames": int(s["nb_read_frames"]), "duration": float(d["format"]["duration"]),
    }  # fmt: skip


def qa(p: dict, seconds: int) -> list[str]:
    bad = []
    if (p["codec"], p["pix_fmt"], p["width"], p["height"]) != ("h264", "yuv420p", W, H):
        bad.append(f"format {p}")
    if p["fps"] != f"{FPS}/1":
        bad.append(f"fps {p['fps']}")
    if p["frames"] != seconds * FPS:
        bad.append(f"frames {p['frames']} != {seconds * FPS}")
    if abs(p["duration"] - seconds) > 1.0 / FPS:
        bad.append(f"duration {p['duration']}")
    return bad


# ------------------------------------------------------------------ commands


def load_model(repo: str, bundle: Optional[str]):
    from bot_mmorpg.plugins.ai_training import export as ex

    if bundle:
        path = Path(bundle)
        source = {"bundle": str(path)}
    else:
        from huggingface_hub import snapshot_download

        path = Path(
            snapshot_download(
                repo, allow_patterns=["model.pth", "student_manifest.json"]
            )
        )
        source = {"hf_repo": repo, "hf_snapshot": path.name}
    model, man = ex.load_bundle(path)
    model.eval()
    return model, man, {**source, "weights_sha256": sha256_file(path / "model.pth")}


def make(args) -> dict:
    driver = DRIVERS[args.game]
    model, man, src = load_model(args.repo, args.bundle)
    classes = man["label_schema"]["classes"]
    size = tuple(man["preprocessing"]["input_shape"][:2])
    name = args.repo.split("/")[-1]
    out = Path(args.out) / name
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="showcase-", dir=str(out)))
    disp = Display(args.display)
    t0 = time.monotonic()
    try:
        segs = driver["drive"](disp.name, args.seconds, work, args.seed)
    finally:
        disp.close()
    if not segs:
        raise SystemExit("no gameplay was recorded")
    mp4 = out / "showcase.mp4"
    stats = render(
        segs, work, mp4, args.seconds, driver, model, classes, size, args.repo
    )
    p = probe(mp4)
    problems = qa(p, args.seconds)
    smooth = stats["unique_frame_share"] >= MIN_UNIQUE_SHARE
    manifest = {
        "schema": SCHEMA,
        "game": args.game,
        "model": {"repo_id": args.repo, **src, "classes": classes},
        "source": "live gameplay captured with FFmpeg x11grab on a private Xvfb display "
        "(not training or test pictures)",
        "capture": {
            "resolution": f"{W}x{H} (native, not upscaled)",
            "fps": FPS,
            "segments": [{k: v for k, v in s.items() if k != "file"} for s in segs],
            "recording_clock": "wall clock, real time",
            "total_wall_seconds": round(time.monotonic() - t0, 1),
        },
        "render": {k: v for k, v in stats.items() if k != "timeline"},
        "video": {**p, "sha256": sha256_file(mp4)},
        "qa": {
            "passed": not problems and smooth,
            "problems": problems,
            "smooth": smooth,
            "min_unique_frame_share": MIN_UNIQUE_SHARE,
        },  # fmt: skip
        "overlay": "AI answer smoothed over 1 s (majority of 5 answers at 5 Hz)",
        "made_by": "BOT-MMORPG-AI devtools/showcase/showcase.py",
    }
    (out / "showcase.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (out / "timeline.json").write_text(json.dumps(stats["timeline"]) + "\n")
    if not args.keep_raw:
        shutil.rmtree(work, ignore_errors=True)
    return {k: manifest[k] for k in ("video", "qa", "render")}


def upload(args) -> dict:
    from huggingface_hub import HfApi

    d = Path(args.dir)
    man = json.loads((d / "showcase.json").read_text())
    if not man["qa"]["passed"]:
        raise SystemExit(f"QA did not pass: {man['qa']}")
    name = d.name
    api = HfApi()
    for f, dest in (("showcase.mp4", f"showcase/{name}.mp4"),
                    ("showcase.json", f"showcase/{name}.json")):  # fmt: skip
        api.upload_file(
            path_or_fileobj=str(d / f), path_in_repo=dest, repo_id=DATASET,
            repo_type="dataset", commit_message=f"Showcase video for {name}",
        )  # fmt: skip
    return {
        "url": f"https://huggingface.co/datasets/{DATASET}/resolve/main/showcase/{name}.mp4"
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make", help="record + render one showcase video")
    m.add_argument("game", choices=sorted(DRIVERS))
    m.add_argument(
        "--repo", required=True, help="published model, e.g. ruslanmv/autoteach-..."
    )
    m.add_argument(
        "--bundle", help="local bundle instead of downloading the published model"
    )
    m.add_argument("--seconds", type=int, default=30)
    m.add_argument("--seed", type=int, default=0)
    m.add_argument("--display", type=int, default=97)
    m.add_argument("--out", default=str(REPO / ".dev-data" / "showcase"))
    m.add_argument("--keep-raw", action="store_true")
    u = sub.add_parser(
        "upload", help="upload a QA-passed showcase to the videos dataset"
    )
    u.add_argument("dir")
    a = p.parse_args(argv)
    res = make(a) if a.cmd == "make" else upload(a)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
