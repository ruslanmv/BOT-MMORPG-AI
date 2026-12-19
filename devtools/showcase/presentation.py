"""Clean presentation capture for AI Video Studio tutorials (development only).

``showcase.py make <game> --clean`` lands here. Unlike the showcase video (answer burned in,
smoothed), this writes what the Studio needs to draw its own verified overlay:

* ``<repo-name>.mp4``            clean game picture, 30 fps, >= 1280x720 native, H.264 yuv420p,
                                 CRF 18, no overlay, no interpolated or generated frames
* ``<repo-name>.events.jsonl``   ``presentation-events.v1``: one line per frame, in order:
                                 frame, prediction, confidence, probabilities, truth, scored, correct
* ``<repo-name>.json``           ``presentation-capture.v1`` provenance (game, seed, driver, timing,
                                 approved revision + weights hash, truth rule, counters, hashes)

The model is the **approved** one: its revision and weights hash come from the admin's
approved list, and the download must match the hash. The truth comes from the same rule
as the training labels. Presentation only: never training or evaluation data. Contract:
``docs/video-tutorials-handoff.md`` section 2. Check with the Studio before any upload:
``video-studio-models check-presentation <repo-name>.mp4 <repo-name>.json``.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "devtools" / "sim_games"))

CAPTURE_SCHEMA = "presentation-capture.v1"
EVENTS_SCHEMA = "presentation-events.v1"
FPS, W, H = 30, 1280, 720
NOTE = (
    "Consecutive frames are highly correlated; this counter is not comparable to the model "
    "card's score."
)
EVENT_KEYS = (
    "frame",
    "prediction",
    "confidence",
    "probabilities",
    "truth",
    "scored",
    "correct",
)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ------------------------------------------------------------------ pure helpers (tested)


def event(
    frame: int, probs: List[float], classes: List[str], truth: Optional[str]
) -> dict:
    """One presentation-events.v1 line for one frame."""
    c = max(range(len(classes)), key=lambda i: probs[i])
    pred = classes[c]
    return {
        "frame": frame,
        "prediction": pred,
        "confidence": round(float(probs[c]), 4),
        "probabilities": {
            cl: round(float(probs[i]), 4) for i, cl in enumerate(classes)
        },
        "truth": truth,
        "scored": truth is not None,
        "correct": (pred == truth) if truth is not None else None,
    }


def counters(events: List[dict], classes: List[str]) -> dict:
    answers = {c: 0 for c in classes}
    for e in events:
        answers[e["prediction"]] += 1
    scored = [e for e in events if e["scored"]]
    return {
        "scored_frames": len(scored),
        "right": sum(bool(e["correct"]) for e in scored),
        "answers": answers,
    }


def validate_events(events: List[dict], classes: List[str], frames: int) -> List[str]:
    """Problems with an event list (empty = fine): one line per frame, in order, exact keys."""
    bad = []
    if len(events) != frames:
        bad.append(f"{len(events)} events for {frames} frames")
    for i, e in enumerate(events):
        if tuple(sorted(e)) != tuple(sorted(EVENT_KEYS)):
            bad.append(f"frame {i}: keys {sorted(e)}")
            break
        if e["frame"] != i:
            bad.append(f"frame {i}: numbered {e['frame']}")
            break
        if e["prediction"] not in classes or (
            e["truth"] is not None and e["truth"] not in classes
        ):
            bad.append(f"frame {i}: unknown class")
            break
        if not 0.0 <= e["confidence"] <= 1.0 or e["scored"] != (e["truth"] is not None):
            bad.append(f"frame {i}: confidence/scored")
            break
        if e["correct"] != ((e["prediction"] == e["truth"]) if e["scored"] else None):
            bad.append(f"frame {i}: correct flag")
            break
    return bad


def nearest(track: List[Tuple[float, Any]], t: float):
    """Value of the sample closest to time ``t`` (track sorted by time)."""
    import bisect

    if not track:
        return None
    times = [x[0] for x in track]
    i = bisect.bisect_left(times, t)
    best = min(
        (j for j in (i - 1, i) if 0 <= j < len(track)), key=lambda j: abs(times[j] - t)
    )
    return track[best][1]


def distinct_mpdecimate(
    video: Path, start: float = 0, seconds: Optional[float] = None
) -> int:
    """Frames left after FFmpeg's near-duplicate filter: the same measure AI Video Studio's
    ``check-presentation`` uses (it needs >= 90% over a 5 s window)."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", str(start)]
    if seconds:
        cmd += ["-t", str(seconds)]
    cmd += ["-i", str(video), "-an", "-vf", "mpdecimate", "-f", "framemd5", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=True)
    return sum(1 for ln in r.stdout.splitlines() if ln and not ln.startswith("#"))


# ------------------------------------------------------------------ approved model


def approved_model(repo_id: str, bundle: Optional[str] = None):
    """The approved list entry, the model at that revision and a hash check."""
    from bot_mmorpg.plugins.ai_training import export as ex
    from bot_mmorpg.plugins.ai_training import store

    entry = store.approved_list().get(repo_id)
    if not entry:
        raise SystemExit(f"{repo_id} is not on the approved list")
    if bundle:
        path = Path(bundle)
    else:
        from huggingface_hub import snapshot_download

        path = Path(snapshot_download(repo_id, revision=entry["revision"],
                                      allow_patterns=["model.pth", "student_manifest.json"]))  # fmt: skip
    got = sha256_file(path / "model.pth")
    if got != entry["weights_sha256"]:
        raise SystemExit(
            f"weights {got[:12]} differ from the approved {entry['weights_sha256'][:12]}"
        )
    model, man = ex.load_bundle(path)
    model.eval()
    return model, man, entry


# ------------------------------------------------------------------ writer


def write_capture(
    frames: Iterable, out_dir: Path, repo_id: str, entry: dict, model, man: dict,
    truth_of: Callable[[int], Optional[str]], meta: Dict[str, Any], n_frames: int,
) -> dict:  # fmt: skip
    """Encode the clean frames, run the approved model on every one and write the three files."""
    import numpy as np
    import torch
    from PIL import Image

    classes = man["label_schema"]["classes"]
    ih, iw = man["preprocessing"]["input_shape"][:2]
    name = repo_id.split("/")[-1]
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4, ev_path, prov_path = (
        out_dir / f"{name}{x}" for x in (".mp4", ".events.jsonl", ".json")
    )
    enc = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
         "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    events, infer_ms, distinct, prev = [], [], 0, None
    with torch.no_grad():
        model(torch.zeros(1, 3, ih, iw))  # warm-up
        for k, frame in enumerate(frames):
            if k >= n_frames:
                break
            if frame.shape[:2] != (H, W):
                raise SystemExit(
                    f"frame {k} is {frame.shape[1]}x{frame.shape[0]}, need {W}x{H}"
                )
            x = np.asarray(Image.fromarray(frame).resize((iw, ih)), np.uint8)[None]
            t = time.perf_counter()
            p = torch.softmax(
                model(torch.from_numpy(x).permute(0, 3, 1, 2).float().div(255)), 1
            )[0]
            infer_ms.append((time.perf_counter() - t) * 1000)
            events.append(event(k, [float(v) for v in p], classes, truth_of(k)))
            h = hashlib.md5(frame.tobytes()).digest()
            distinct += h != prev
            prev = h
            enc.stdin.write(np.ascontiguousarray(frame).tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("encoding failed")
    problems = validate_events(events, classes, n_frames)
    if problems:
        raise SystemExit(f"events invalid: {problems}")
    ev_path.write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in events))
    infer_ms.sort()
    prov = {
        "schema": CAPTURE_SCHEMA,
        "purpose": "presentation only; not training or evaluation data",
        **meta,
        "fps": FPS, "frames": len(events), "interpolated_frames": 0, "size": [W, H],
        "model_input": [iw, ih], "repo_id": repo_id, "revision": entry["revision"],
        "weights_sha256": entry["weights_sha256"], "model_id": man.get("model_id"),
        **counters(events, classes),
        "exact_distinct_frames": distinct,
        "inference_ms_p50": round(infer_ms[len(infer_ms) // 2], 2),
        "inference_ms_p95": round(infer_ms[int(len(infer_ms) * 0.95)], 2),
        "video_sha256": sha256_file(mp4), "overlay": "none (clean capture)",
        "events": ev_path.name, "events_sha256": sha256_file(ev_path),
        "events_schema": EVENTS_SCHEMA, "classes": classes, "note": NOTE,
        "made_by": "BOT-MMORPG-AI devtools/showcase/presentation.py",
    }  # fmt: skip
    prov["distinct_frames_mpdecimate"] = distinct_mpdecimate(mp4)
    prov_path.write_text(json.dumps(prov, indent=2) + "\n")
    return prov


# ------------------------------------------------------------------ FlightGear


def fg_version() -> str:
    """The installed FlightGear version (from the package; ``fgfs --version`` needs a screen)."""
    r = subprocess.run(["dpkg-query", "-W", "-f", "${Version}", "flightgear"],
                       capture_output=True, text=True, timeout=30)  # fmt: skip
    v = r.stdout.strip().split(":")[-1].split("+")[0]
    return v or "unknown"


def clean_flightgear(repo_id: str, out_dir: Path, seconds: int, seed: int, display: int,
                     bundle: Optional[str] = None) -> dict:  # fmt: skip
    """One continuous take over an airport never used for training or testing. FlightGear
    2020.3 has no fixed-step mode and draws ~13 fps here, so the simulation runs at 1/4
    speed and the screen is grabbed 7.5 times a second: each frame is 1/30 s of game time.
    A scripted classical pilot (true roll) banks left / level / right; the model only
    watches."""
    import fg_run

    model, man, entry = approved_model(repo_id, bundle)
    rng = random.Random(seed)
    apt, tod = rng.choice(
        [("KSQL", "noon"), ("KHWD", "morning"), ("KNUQ", "afternoon")]
    )
    speed, cap_fps = (
        0.25,
        7.5,
    )  # FlightGear draws ~13 fps: ~1.7 draws per grab, no repeats
    work = out_dir / "work"
    work.mkdir(parents=True, exist_ok=True)
    disp = f":{display}"
    xvfb = subprocess.Popen(["Xvfb", disp, "-screen", "0", f"{W}x{H}x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
    time.sleep(1.5)
    port = 5580
    proc = subprocess.Popen(
        ["dbus-run-session", "--", fg_run.FGFS, "--launcher=false", "--disable-sound",
         f"--geometry={W}x{H}", f"--timeofday={tod}", "--aircraft=c172p", f"--airport={apt}",
         "--in-air", "--altitude=3000", "--vc=100", f"--httpd={port}",
         "--disable-random-objects", "--fog-fastest"],
        env=dict(os.environ, DISPLAY=disp), stdout=open(work / "fg.log", "w"),
        stderr=subprocess.STDOUT, start_new_session=True,
    )  # fmt: skip
    fg = fg_run.FG.__new__(fg_run.FG)
    fg.base, fg.proc = f"http://127.0.0.1:{port}", proc
    raw = work / "raw.mkv"
    track: List[Tuple[float, Optional[str]]] = []
    sim_t: List[Tuple[float, float]] = []
    try:
        deadline = time.time() + 300
        while True:
            try:
                fg.get("position/altitude-ft")
                break
            except OSError:
                if time.time() > deadline:
                    raise SystemExit("FlightGear did not start") from None
                time.sleep(3)
        time.sleep(10)
        fg.set("sim/menubar/visibility", False)
        fg.set("sim/current-view/view-number", 1)
        fg.set("controls/engines/engine/throttle", 0.9)
        fg.set("sim/speed-up", speed)
        stop, t0 = threading.Event(), [None]

        def fly():
            targets, start = [-28.0, 0.0, 28.0, 0.0], rng.randrange(4)
            while not stop.is_set():
                try:
                    st = float(fg.get("sim/time/elapsed-sec") or 0)
                    o = fg.node("orientation")
                    roll, pitch = (
                        float(o.get("roll-deg") or 0),
                        float(o.get("pitch-deg") or 0),
                    )
                    alt = float(fg.get("position/altitude-ft") or 3000)
                except (OSError, ValueError, TypeError):
                    continue
                want = targets[(start + int(st / 3.5)) % 4]
                fg.set(
                    "controls/flight/aileron",
                    round(max(-0.4, min(0.4, 0.03 * (want - roll))), 3),
                )
                pw = max(-4.0, min(8.0, 3.0 + 0.004 * (3000 - alt)))
                fg.set(
                    "controls/flight/elevator",
                    round(max(-0.4, min(0.4, 0.05 * (pitch - pw))), 3),
                )
                if t0[0] is not None:
                    now = time.monotonic() - t0[0]
                    track.append((now, fg_run.bank_scene(roll)))
                    sim_t.append((now, st))
                time.sleep(0.03)

        th = threading.Thread(target=fly, daemon=True)
        th.start()
        time.sleep(12)  # banking under way, scenery loaded
        wall = seconds / speed + 2.0
        t0[0] = time.monotonic()
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "x11grab", "-framerate", str(cap_fps),
             "-video_size", f"{W}x{H}", "-draw_mouse", "0", "-i", f"{disp}.0", "-t", f"{wall:.2f}",
             "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", "-pix_fmt", "yuv444p", str(raw)],
            check=True, timeout=wall + 120,
        )  # fmt: skip
        stop.set()
        th.join(10)
    finally:
        fg.close()
        xvfb.terminate()

    n = seconds * FPS

    # frame k was grabbed k/10 s of wall time after the start = k/30 s of game time
    def truth_of(k: int) -> Optional[str]:
        return nearest(track, k / cap_fps)

    from showcase import frames_of  # reuse the decoder

    span = [s for w, s in sim_t if w <= n / cap_fps]
    meta = {
        "game": "FlightGear", "game_version": fg_version(), "simulator": "FlightGear",
        "simulator_version": fg_version(), "aircraft": "Cessna 172P", "level": f"{apt} ({tod})",
        "track": apt, "seed": seed, "difficulty": None,
        "driver": "scripted classical pilot (reads the true roll) banking left, level, right; "
                  "elevator holds height",
        "controller": "a scripted pilot flies; the model only observes and classifies each frame",
        "step_size_s": round(1 / FPS, 6),
        "timing": (f"FlightGear 2020.3 has no fixed-step mode and draws about 13 fps here: the "
                   f"simulation ran at {speed:.3f}x and the screen was grabbed {cap_fps} times a "
                   f"second, so each frame is 1/30 s of game time"),
        "sim_speed": round(speed, 4), "capture_fps_wall": cap_fps,
        "measured_game_seconds": round(span[-1] - span[0], 2) if len(span) > 1 else None,
        "truth_rule": "BOT-MMORPG-AI devtools/sim_games/fg_run.py bank_scene: roll < -15 deg "
                      "bank_left, |roll| < 5 level, roll > 15 bank_right, otherwise not scored "
                      "(the training-label rule)",
    }  # fmt: skip
    return write_capture(
        frames_of(raw), out_dir, repo_id, entry, model, man, truth_of, meta, n
    )


CLEAN = {"flightgear": clean_flightgear}
