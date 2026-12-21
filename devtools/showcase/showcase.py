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
from typing import Any, Callable, Optional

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


def record(
    display: str, seconds: float, out: Path, fps: int = FPS, size=(W, H), offset=(0, 0)
) -> dict:
    """Grab the display at ``fps`` for ``seconds`` of wall-clock time (near-lossless).

    A game that can't render 30 fps here runs its simulation slower and is captured at
    15 fps; played back at 30 fps it is real game speed again (said in the manifest)."""
    t0 = time.monotonic()
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "x11grab",
         "-framerate", str(fps), "-video_size", f"{size[0]}x{size[1]}", "-draw_mouse", "0",
         "-i", f"{display}.0+{offset[0]},{offset[1]}", "-t", f"{seconds:.3f}", "-c:v", "libx264",
         "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv444p", str(out)],
        check=True, timeout=seconds + 60,
    )  # fmt: skip
    return {"file": out.name, "wall_seconds": round(time.monotonic() - t0, 2),
            "capture_fps": fps, "size": list(size)}  # fmt: skip


def record_playing(display, seconds, out, play, size=(W, H), offset=(0, 0)) -> dict:
    """Record while ``play(now, stop, label)`` plays the game in a thread; ``label(x)``
    logs what is on screen (or None while it changes) every 0.1 s as the truth."""
    import threading

    stop, track, cur, t0 = threading.Event(), [], [None], [time.monotonic()]

    def label(x):
        cur[0] = x

    def sampler():
        while not stop.is_set():
            track.append((round(time.monotonic() - t0[0], 2), cur[0]))
            time.sleep(0.1)

    th = [threading.Thread(target=play, args=(lambda: time.monotonic() - t0[0], stop, label),
                           daemon=True), threading.Thread(target=sampler, daemon=True)]  # fmt: skip
    t0[0] = time.monotonic()
    for t in th:
        t.start()
    info = record(display, seconds, out, size=size, offset=offset)
    stop.set()
    for t in th:
        t.join(10)
    return {**info, "truth_track": track}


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


def gym_driver(game: str) -> Callable[..., list[dict]]:
    """Driver for a Python test world: ``gym_capture.py`` (in the test-world venv) steps
    the game in game time and saves the big picture, the model's view and the truth.
    Two segments with new seeds, never the training or test seeds."""

    def drive(display: str, seconds: float, work: Path, seed: int) -> list[dict]:
        venv = REPO / ".dev-data" / "sims" / "venv-metadrive" / "bin" / "python"
        segs = []
        for i in range(2):
            v, m, tj = (
                work / f"seg{i:02d}{x}" for x in (".mkv", "-model.mkv", ".json")
            )
            t0 = time.monotonic()
            r = subprocess.run(
                [str(venv), str(HERE / "gym_capture.py"), game, "--seconds",
                 f"{seconds / 2 + 0.5:.2f}", "--seed", str(4242 + seed * 10 + i),
                 "--out", str(v), "--model-out", str(m), "--truth", str(tj)],
                env=dict(os.environ, DISPLAY=display),
                capture_output=True, text=True, timeout=3600,
            )  # fmt: skip
            if r.returncode != 0 or not v.exists():
                print(f"skip segment {i}: {(r.stderr or r.stdout)[-400:]}", flush=True)
                continue
            info = json.loads(tj.read_text())
            segs.append({"file": v.name, "model_file": m.name, "size": info["video_size"],
                         "model_size": info["model_size"], "map": f"seed {info['seed']}",
                         "capture_fps": FPS, "clock": info["clock"], "note": info["note"],
                         "wall_seconds": round(time.monotonic() - t0, 1),
                         "truth_track": info["truth_track"]})  # fmt: skip
            print(f"recorded {game} seed {info['seed']}, {segs[-1]['wall_seconds']} s wall",
                  flush=True)  # fmt: skip
        return segs

    return drive


def _gym(game, title, question, **kw):
    return {"drive": gym_driver(game), "title": title, "question": question,
            "crop": (0, 0, W, H), "footer_y": H - 52, **kw}  # fmt: skip


def drive_flare(display: str, seconds: float, work: Path, seed: int) -> list[dict]:
    """Flare: the saved character walks around and opens one panel at a time (the label
    is the panel the script opened). Flare's window is 640x480 on a 1280x720 screen."""
    import flare_run as fr

    rng = random.Random(seed)
    g = fr.Flare(display, work / "flarehome")
    try:
        g.start()
        g.load_character()
        order = ["inventory", "character", "powers", "log", "game_menu"]
        rng.shuffle(order)

        def play(now, stop, label):
            for panel in order + [None]:
                end = now() + 3.0
                label("walking")
                while now() < end and not stop.is_set():
                    g.key(rng.choice(fr.WALK_KEYS), hold=0.6)
                if panel is None or stop.is_set():
                    continue
                label(None)
                g.key(fr.PANELS[panel])
                time.sleep(0.5)
                label(panel)
                time.sleep(2.0)
                label(None)
                g.key(fr.PANELS[panel])
                time.sleep(0.4)
            label("walking")
            while not stop.is_set():
                g.key(rng.choice(fr.WALK_KEYS), hold=0.6)

        seg = record_playing(display, seconds + 0.5, work / "seg00.mkv", play,
                             size=(640, 480), offset=g.origin)  # fmt: skip
        return [{**seg, "map": "saved character"}]
    finally:
        g.stop()


def drive_supertux(display: str, seconds: float, work: Path, seed: int) -> list[dict]:
    """SuperTux: one level the model never saw from each world; Tux runs right and jumps."""
    import stx_run as sx

    rng = random.Random(seed)
    by: dict[str, list] = {}
    for label, path in sx.levels("test"):
        by.setdefault(label, []).append(path)
    picks = [(lab, rng.choice(ps)) for lab, ps in sorted(by.items())]
    g = sx.Game(display, work / "home")
    log = open(work / "game.log", "w")
    segs = []
    try:
        for i, (lab, path) in enumerate(picks):
            try:
                g.open_level(path, log)
            except RuntimeError as e:
                print(e, flush=True)
                continue
            g.key("keydown", "Right")

            def play(now, stop, label, lab=lab):
                label(lab)
                while not stop.is_set():
                    if rng.random() < 0.5:
                        g.key("key", "--delay", "350", "space")
                    time.sleep(rng.uniform(0.4, 1.0))

            seg = record_playing(display, seconds / len(picks) + 0.5, work / f"seg{i:02d}.mkv",
                                 play, size=(800, 600))  # fmt: skip
            g.key("keyup", "Right")
            segs.append({**seg, "map": path.stem})
            print(f"recorded {path.stem} ({lab})", flush=True)
    finally:
        g.close()
        log.close()
    return segs


def drive_luanti(display: str, seconds: float, work: Path, seed: int) -> list[dict]:
    """Luanti: two new worlds (seeds never used), the player walks and hops; the truth is
    the game's own raycast under the crosshair, written by the dev-only truth mod."""
    import mt_run as mt

    rng = random.Random(seed)
    segs = []
    for i, (wseed, tod) in enumerate([(7700 + seed, 0.45), (7800 + seed, 0.6)]):
        g = mt.Luanti(work / f"world-{wseed}", wseed, display, tod, 30100 + i)
        try:
            g.key("keydown", "w")

            def play(now, stop, label):
                while not stop.is_set():
                    if rng.random() < 0.08:
                        g.key("key", "space")
                    r = g.last_truth(1)
                    label(
                        mt.scene_of(str(r[-1].get("node")), r[-1].get("pitch"))
                        if r
                        else None
                    )
                    time.sleep(0.1)

            seg = record_playing(display, seconds / 2 + 0.5, work / f"seg{i:02d}.mkv", play,
                                 size=(800, 450))  # fmt: skip
            segs.append({**seg, "map": f"world seed {wseed}"})
            print(f"recorded world {wseed}", flush=True)
        finally:
            g.key("keyup", "w")
            g.close()
    return segs


def drive_openttd(display: str, seconds: float, work: Path, seed: int) -> list[dict]:
    """OpenTTD: a brand-new random map (seeds never used) for each climate; the camera
    scrolls smoothly (arrow key held)."""
    import ottd_run as ot

    rng = random.Random(seed)
    env = dict(
        os.environ, DISPLAY=display, SDL_AUDIODRIVER="dummy", HOME=str(work / "home")
    )
    xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "1024x768x24"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
    time.sleep(1.5)
    log, segs = open(work / "game.log", "w"), []
    try:
        for i, climate in enumerate(ot.LABELS):
            cfg = work / f"game-{i}.cfg"
            ot.config(cfg, climate)
            proc = subprocess.Popen(
                [ot.OPENTTD, "-g", "-G", str(880000 + seed * 10 + i), "-c", str(cfg),
                 "-s", "null", "-m", "null", "-r", "1024x768"],
                env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            )  # fmt: skip
            try:
                probe = work / "probe.jpg"
                time.sleep(8)
                for _ in range(30):
                    subprocess.run(
                        ["import", "-window", "root", str(probe)], env=env, timeout=20
                    )
                    if ot.usable(probe):
                        break
                    time.sleep(2)
                key = rng.choice(["Left", "Right", "Up", "Down"])

                def play(now, stop, label, climate=climate, key=key):
                    label(climate)
                    subprocess.run(["xdotool", "keydown", key], env=env, timeout=10)
                    stop.wait()
                    subprocess.run(["xdotool", "keyup", key], env=env, timeout=10)

                seg = record_playing(display, seconds / 4 + 0.5, work / f"seg{i:02d}.mkv",
                                     play, size=(1024, 768))  # fmt: skip
                segs.append({**seg, "map": f"{climate} map"})
                print(f"recorded {climate}", flush=True)
            finally:
                os.killpg(proc.pid, 15)
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, 9)
    finally:
        log.close()
        xvfb.terminate()
    return segs


def drive_endless_sky(
    display: str, seconds: float, work: Path, seed: int
) -> list[dict]:
    """Endless Sky: landed on a planet from a star system the model never saw, then the
    info screen, take-off, flying and the galaxy map (keyboard only, as in training)."""
    import es_run as es

    rng = random.Random(seed)
    system, planet = rng.choice(es.planets("test"))
    cfg = work / "cfg"
    cfg.mkdir(parents=True, exist_ok=True)
    es.write_save(cfg, system, planet)
    env = dict(os.environ, DISPLAY=display, SDL_AUDIODRIVER="dummy",
               LIBGL_ALWAYS_SOFTWARE="1", HOME=str(work / "home"))  # fmt: skip
    xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "1600x900x24"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
    time.sleep(1.5)
    proc = subprocess.Popen([es.ES, "-c", str(cfg) + "/"], env=env,
                            stdout=open(work / "game.log", "w"), stderr=subprocess.STDOUT,
                            start_new_session=True)  # fmt: skip

    def key(*keys, hold=0.0):
        w = subprocess.run(["xdotool", "search", "--class", "endless"], env=env,
                           capture_output=True, text=True, timeout=10).stdout.split()  # fmt: skip
        if not w:
            return
        if hold:
            subprocess.run(
                ["xdotool", "keydown", "--window", w[-1], *keys], env=env, timeout=10
            )
            time.sleep(hold)
            subprocess.run(
                ["xdotool", "keyup", "--window", w[-1], *keys], env=env, timeout=10
            )
        else:
            subprocess.run(
                ["xdotool", "key", "--window", w[-1], *keys], env=env, timeout=10
            )

    try:
        time.sleep(20)
        key("e")  # enter the ship: landed
        time.sleep(5)

        def play(now, stop, label):
            label("landed")
            time.sleep(3.5)
            label(None)
            key("i")
            time.sleep(0.8)
            label("info")
            time.sleep(3.5)
            label(None)
            key("Escape")
            time.sleep(1)
            key("d")  # depart: take-off animation, then space
            time.sleep(6)
            key("Return")
            label("flying")
            for _ in range(3):
                key(rng.choice(["Left", "Right"]), hold=rng.uniform(0.3, 0.8))
                key("Up", hold=rng.uniform(0.8, 1.5))
            label(None)
            key("m")
            time.sleep(1.2)
            key("Return")
            label("map")
            time.sleep(4)
            label(None)
            key("Escape")
            time.sleep(1)
            label("flying")
            while not stop.is_set():
                key(rng.choice(["Left", "Right", "Up"]), hold=0.6)

        seg = record_playing(
            display, seconds + 0.5, work / "seg00.mkv", play, size=(1600, 900)
        )
        return [{**seg, "map": f"{planet} ({system})"}]
    finally:
        os.killpg(proc.pid, 15)
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, 9)
        xvfb.terminate()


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
    "flare": {
        "drive": drive_flare,
        "title": "Flare",
        "question": "Which screen is open?",
        "crop": (0, 0, 640, 480),
        "footer_y": H - 52,
        "own_display": True,
    },
    "supertux": {
        "drive": drive_supertux,
        "title": "SuperTux",
        "question": "Which world is this?",
        "crop": (0, 0, 800, 600),
        "footer_y": H - 52,
        "own_display": True,
    },
    "luanti": {
        "drive": drive_luanti,
        "title": "Luanti",
        "question": "What am I looking at?",
        "crop": (0, 0, 800, 450),
        "footer_y": H - 52,
        "own_display": True,
    },
    "openttd": {
        "drive": drive_openttd,
        "title": "OpenTTD",
        "question": "Which climate?",
        "crop": (0, 24, 1024, 752),
        "footer_y": H - 52,
        "own_display": True,
    },
    "endless_sky": {
        "drive": drive_endless_sky,
        "title": "Endless Sky",
        "question": "Which screen is open?",
        "crop": (50, 50, 1550, 850),
        "footer_y": H - 52,
        "own_display": True,
    },
    "carracing": _gym("carracing", "CarRacing", "Which way does the road go?"),
    "lunar": _gym("lunar", "LunarLander", "Where is the landing pad?"),
    "metadrive": _gym("metadrive", "MetaDrive", "Car close ahead?"),
    "highway": _gym("highway", "highway-env", "Which lane am I in?"),
    "kaz": _gym(
        "kaz",
        "Knights Archers Zombies",
        "Danger or safe?",
        min_unique=0.45,
        motion="the game runs at 15 steps/s: each step shown for 2 frames",
    ),
    "vizdoom": _gym("vizdoom", "ViZDoom", "Where is the monster?", pixel=True),
    "miniworld": _gym(
        "miniworld",
        "Miniworld",
        "Where is the red box?",
        min_unique=0.3,
        motion="step-based: each move shown for 3 frames",
    ),
    "crafter": _gym(
        "crafter",
        "Crafter",
        "What is in front of me?",
        pixel=True,
        min_unique=0.15,
        motion="turn-based: each move shown for 5 frames",
    ),
    "nethack": _gym(
        "nethack",
        "NetHack",
        "What is next to the hero?",
        pixel=True,
        min_unique=0.07,
        motion="turn-based: each turn shown for 10 frames",
    ),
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


def frames_of(path: Path, w: int = W, h: int = H):
    """Yield RGB frames (h, w, 3 uint8) of a recorded segment at 30 fps."""
    import numpy as np

    p = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path),
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )  # fmt: skip
    n = w * h * 3
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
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
    head = f"{title} · {question}"
    right = max(470, 44 + int(d.textlength(head, font=f_mid)) + 24)  # fit the question
    d.rounded_rectangle((24, 24, right, 132), 18, fill=(12, 14, 22, 200))
    d.text((44, 38), head, font=f_mid, fill=(170, 180, 200, 255))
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


def fit(frame, pixel: bool = False):
    """Place a game picture on the 1280x720 canvas without distortion. Smaller pictures
    are scaled up to fit (sharp pixels for pixel-art games); the manifest says so."""
    from PIL import Image

    img = Image.fromarray(frame)
    if img.size == (W, H):
        return img
    s = min(W / img.width, H / img.height)
    size = (round(img.width * s), round(img.height * s))
    img = img.resize(size, Image.NEAREST if pixel else Image.LANCZOS)
    canvas = Image.new("RGB", (W, H), (12, 14, 22))
    canvas.paste(img, ((W - size[0]) // 2, (H - size[1]) // 2))
    return canvas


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
        vw, vh = seg.get("size", (W, H))
        frames = frames_of(work / seg["file"], vw, vh)
        mframes = (
            frames_of(work / seg["model_file"], *seg["model_size"])
            if seg.get("model_file")
            else None
        )
        for frame in frames:
            if k >= take:
                break
            view = next(mframes) if mframes is not None else frame[y0:y1, x0:x1]
            if k % PREDICT_EVERY == 0:
                x = np.asarray(Image.fromarray(view).resize((size[1], size[0])))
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
            img = overlay(fit(frame, driver.get("pixel", False)), driver["title"],
                          driver["question"],
                          answer, conf, foot, driver.get("footer_y", H - 52))  # fmt: skip
            enc.stdin.write(img.tobytes())
            written += 1
            k += 1
        frames.close()
        if mframes is not None:
            mframes.close()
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
    if args.clean:  # presentation capture for AI Video Studio (separate outputs)
        import presentation

        if args.game not in presentation.CLEAN:
            raise SystemExit(f"--clean is not available for {args.game} yet")
        name = args.repo.split("/")[-1]
        out = (
            Path(args.out).parent / "presentation" / name
            if args.out_default
            else Path(args.out) / name
        )
        prov = presentation.CLEAN[args.game](args.repo, out, args.seconds, args.seed,
                                             args.display, args.bundle)  # fmt: skip
        return {k: prov[k] for k in ("frames", "fps", "size", "scored_frames", "right",
                                     "distinct_frames_mpdecimate", "video_sha256")}  # fmt: skip
    driver = DRIVERS[args.game]
    model, man, src = load_model(args.repo, args.bundle)
    classes = man["label_schema"]["classes"]
    size = tuple(man["preprocessing"]["input_shape"][:2])
    name = args.repo.split("/")[-1]
    out = Path(args.out) / name
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="showcase-", dir=str(out)))
    disp = None if driver.get("own_display") else Display(args.display)
    t0 = time.monotonic()
    try:
        segs = driver["drive"](f":{args.display}", args.seconds, work, args.seed)
    finally:
        if disp:
            disp.close()
    if not segs:
        raise SystemExit("no gameplay was recorded")
    mp4 = out / "showcase.mp4"
    stats = render(
        segs, work, mp4, args.seconds, driver, model, classes, size, args.repo
    )
    p = probe(mp4)
    problems = qa(p, args.seconds)
    min_unique = driver.get("min_unique", MIN_UNIQUE_SHARE)
    smooth = stats["unique_frame_share"] >= min_unique
    manifest = {
        "schema": SCHEMA,
        "game": args.game,
        "model": {"repo_id": args.repo, **src, "classes": classes},
        "source": "live gameplay captured with FFmpeg x11grab on a private Xvfb display "
        "(not training or test pictures)",
        "capture": {
            "resolution": f"{W}x{H} output; game drawn at "
            + ", ".join(
                sorted({"x".join(map(str, sg.get("size", (W, H)))) for sg in segs})
            )
            + (
                " (scaled to fit)"
                if any(tuple(sg.get("size", (W, H))) != (W, H) for sg in segs)
                else " (native, not upscaled)"
            ),  # fmt: skip
            "motion": driver.get("motion", "continuous"),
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
            "min_unique_frame_share": min_unique,
        },  # fmt: skip
        "overlay": "AI answer smoothed over 1 s (majority of 5 answers at 5 Hz)",
        "made_by": "BOT-MMORPG-AI devtools/showcase/showcase.py",
    }
    (out / "showcase.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (out / "timeline.json").write_text(json.dumps(stats["timeline"]) + "\n")
    if not args.keep_raw:
        shutil.rmtree(work, ignore_errors=True)
    return {k: manifest[k] for k in ("video", "qa", "render")}


def ssim(a: Path, b: Path) -> float:
    """Average SSIM of video ``a`` against ``b`` (1.0 = identical)."""
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(a), "-i", str(b), "-lavfi", "ssim", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    line = [x for x in r.stderr.splitlines() if "SSIM" in x and "All:" in x][-1]
    return float(line.split("All:")[1].split()[0])


def compress(args) -> dict:
    """Re-encode a showcase smaller. The original stays next to it as
    ``showcase-original.mp4`` (uploaded under ``showcase/originals/``) and the exact
    settings, sizes, hashes and SSIM go in the manifest, so it can be redone later."""
    d = Path(args.dir)
    man = json.loads((d / "showcase.json").read_text())
    orig = d / "showcase-original.mp4"
    if not orig.exists():
        (d / "showcase.mp4").rename(orig)
    out = d / "showcase.mp4"
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(orig),
           "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-r", str(FPS), str(out)]  # fmt: skip
    subprocess.run(cmd, check=True)
    p = probe(out)
    problems = qa(p, round(p["duration"]))
    if problems:
        raise SystemExit(f"compressed video fails QA: {problems}")
    q = ssim(out, orig)
    man["video"] = {**p, "sha256": sha256_file(out)}
    man["encodes"] = {
        "original": {"file": "showcase-original.mp4", "bytes": orig.stat().st_size,
                     "sha256": sha256_file(orig), "settings": "libx264 preset slow crf 20 yuv420p",
                     "hf_path": f"showcase/originals/{d.name}.mp4"},
        "compressed": {"file": "showcase.mp4", "bytes": out.stat().st_size,
                       "settings": f"libx264 preset {args.preset} crf {args.crf} yuv420p +faststart",
                       "command": " ".join(cmd[:6] + ["showcase-original.mp4"] + cmd[7:-1]
                                           + ["showcase.mp4"]),
                       "ssim_vs_original": round(q, 4)},
    }  # fmt: skip
    (d / "showcase.json").write_text(json.dumps(man, indent=1) + "\n")
    return man["encodes"]


def upload(args) -> dict:
    from huggingface_hub import HfApi

    d = Path(args.dir)
    man = json.loads((d / "showcase.json").read_text())
    if not man["qa"]["passed"]:
        raise SystemExit(f"QA did not pass: {man['qa']}")
    name = d.name
    api = HfApi()
    files = [("showcase.mp4", f"showcase/{name}.mp4"),
             ("showcase.json", f"showcase/{name}.json")]  # fmt: skip
    if (d / "showcase-original.mp4").exists():  # kept so a smaller encode can be redone
        files.append(("showcase-original.mp4", f"showcase/originals/{name}.mp4"))
    for f, dest in files:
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
    m.add_argument(
        "--clean",
        action="store_true",
        help="presentation capture for AI Video Studio: clean 30 fps video + per-frame "
        "presentation-events.v1 + presentation-capture.v1 (in .dev-data/presentation/)",
    )
    u = sub.add_parser(
        "upload", help="upload a QA-passed showcase to the videos dataset"
    )
    u.add_argument("dir")
    c = sub.add_parser(
        "compress", help="re-encode smaller; keeps the original for later"
    )
    c.add_argument("dir")
    c.add_argument("--crf", type=int, default=26)
    c.add_argument("--preset", default="slower")
    a = p.parse_args(argv)
    if a.cmd == "make":
        a.out_default = a.out == str(REPO / ".dev-data" / "showcase")
    res = {"make": make, "upload": upload, "compress": compress}[a.cmd](a)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
