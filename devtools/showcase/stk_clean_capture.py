"""Clean presentation capture of the Runnable SuperTuxKart Kart Pilot for AI Video Studio (development only).

The **approved** pilot (`ruslanmv/autoteach-supertuxkart-play`, hash-checked against the approved list) really drives
one lap; nothing is scripted. The game runs in 1/30 s steps so the picture is a true 30 fps (no interpolated frames),
and the pilot decides every 3rd step (every 0.1 s, as in its test), holding its steering in between.

Writes, like devtools/showcase/presentation.py (contract: docs/video-tutorials-handoff.md section 2):
* ``autoteach-supertuxkart-play.mp4``           clean 1280x720 30 fps H.264, no overlay
* ``autoteach-supertuxkart-play.events.jsonl``  presentation-events.v1, one line per frame: the pilot's steering
  (prediction, confidence, probabilities over the 7 steering bins); on decision frames ``truth`` is the teacher's
  steering bin (the training-label rule), on the frames in between it is null (not scored)
* ``autoteach-supertuxkart-play.json``          presentation-capture.v1 provenance, with the lap result

    xvfb-run -a -s "-screen 0 1400x900x24" .dev-data/sims/venv-stk/bin/python devtools/showcase/stk_clean_capture.py \
        --track snowmountain --seed 77 --out OUT [--bundle LOCAL_COPY]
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
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE.parents[1] / "devtools" / "sim_games"))

from presentation import (  # noqa: E402
    CAPTURE_SCHEMA, EVENTS_SCHEMA, FPS, H, NOTE, W, approved_model, counters, distinct_mpdecimate, event,
    sha256_file, validate_events,
)  # fmt: skip
from stk_drive import MAX_NODE_JUMP, lookahead_point, pursuit_steer  # noqa: E402

from bot_mmorpg.plugins.gameplay import kart_pilot as kp  # noqa: E402

REPO_ID = "ruslanmv/autoteach-supertuxkart-play"
EVERY = 3  # decide every 3 steps of 1/30 s = every 0.1 s


def main(argv=None) -> int:
    import numpy as np
    import pystk2
    import torch

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--track", default="snowmountain")
    p.add_argument("--seed", type=int, default=77)
    p.add_argument(
        "--bundle",
        help="a local copy of the approved package (checked against the approved hash)",
    )
    p.add_argument("--max-seconds", type=float, default=200.0)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    model, man, entry = approved_model(REPO_ID, a.bundle)
    classes = man["label_schema"]["classes"]
    cfg = pystk2.GraphicsConfig.hd()
    cfg.screen_width, cfg.screen_height = W, H
    pystk2.init(cfg)
    rc = pystk2.RaceConfig(track=a.track, num_kart=1, laps=1, seed=a.seed)
    rc.step_size = 1.0 / FPS
    rc.players[0].controller = pystk2.PlayerConfig.Controller.PLAYER_CONTROL
    race = pystk2.Race(rc)
    race.start()
    tr = pystk2.Track()
    tr.update()
    nodes, dists, widths, length = (
        tr.path_nodes,
        tr.path_distance,
        tr.path_width,
        float(tr.length),
    )
    st, act = pystk2.WorldState(), pystk2.Action()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    name = REPO_ID.split("/")[-1]
    mp4, ev_path, prov_path = (
        out / f"{name}{x}" for x in (".mp4", ".events.jsonl", ".json")
    )
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                            "-movflags", "+faststart", str(mp4)], stdin=subprocess.PIPE)  # fmt: skip
    feats, events, infer_ms, distinct, prev = [], [], [], 0, None
    probs, steer, confirmed, best, finished, lap_time = (
        [1.0 / len(classes)] * len(classes),
        0.0,
        0,
        0.0,
        False,
        None,
    )
    max_frames = int(a.max_seconds * FPS)
    for k in range(max_frames):
        st.update()
        kart = st.karts[0]
        node = int(kart.node)
        if 0 < node - confirmed <= MAX_NODE_JUMP:
            confirmed = node
        best = max(best, float(dists[confirmed][1]) / length if confirmed else 0.0)
        frame = np.ascontiguousarray(np.asarray(race.render_data[0].image))
        truth = None
        if k % EVERY == 0:  # a decision, exactly as in the test (every 0.1 s)
            mmap = kp.minimap(nodes, widths, kart.location, kart.front)
            views, maps = kp.to_tensors([frame], mmap)
            t0 = time.perf_counter()
            with torch.no_grad():
                feats.append(model.features(views)[0, 0])
                del feats[: -kp.FRAMES]
                window = [feats[0]] * (kp.FRAMES - len(feats)) + feats
                probs = torch.softmax(
                    model.forward_features(torch.stack(window)[None], maps), 1
                )[0].tolist()
            infer_ms.append((time.perf_counter() - t0) * 1000)
            steer = kp.STEER_BINS[max(range(len(probs)), key=probs.__getitem__)]
            teacher = pursuit_steer(kart.location, kart.front,
                                    lookahead_point(nodes, dists, length, float(kart.distance_down_track), 12.0))  # fmt: skip
            truth = classes[kp.steer_bin(teacher)]
        events.append(event(k, probs, classes, truth))
        h = hashlib.md5(frame.tobytes()).digest()
        distinct += h != prev
        prev = h
        enc.stdin.write(frame.tobytes())
        accel, brake = kp.speed_rule(float(np.linalg.norm(kart.velocity)))
        act.steer, act.acceleration, act.brake = float(steer), accel, brake
        act.drift = act.nitro = act.rescue = False
        race.step(act)
        if int(kart.finished_laps) >= 1 or kart.has_finished_race:
            finished, lap_time = True, round(float(st.time), 1)
            break
    race.stop()
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("encoding failed")
    problems = validate_events(events, classes, len(events))
    if problems:
        raise SystemExit(f"events invalid: {problems[:5]}")
    ev_path.write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in events))
    infer_ms.sort()
    prov = {
        "schema": CAPTURE_SCHEMA, "purpose": "presentation only; not training or evaluation data",
        "game": "SuperTuxKart", "simulator": "pystk2 (SuperTuxKart engine)", "level": a.track, "track": a.track,
        "seed": a.seed, "difficulty": None,
        "driver": "the AI drives: Kart Pilot (learned) steers from the 3D picture + minimap; speed follows the shared rule",
        "controller": "the approved model really drives (closed loop); one decision every 3 frames, held in between",
        "step_size_s": round(1.0 / FPS, 6),
        "timing": "the game runs in 1/30 s steps, one frame per step (true 30 fps); the pilot decides every 0.1 s as in its test",
        "truth_rule": "on decision frames: the teacher's steering bin (stk_drive.pursuit_steer, the training-label rule); other frames not scored",
        "lap": {"finished": finished, "lap_time_s": lap_time, "progress": 1.0 if finished else round(best, 3)},
        "fps": FPS, "frames": len(events), "interpolated_frames": 0, "size": [W, H],
        "model_input": [kp.VIEW_W, kp.VIEW_H], "repo_id": REPO_ID, "revision": entry["revision"],
        "weights_sha256": entry["weights_sha256"], "model_id": man.get("model_id"), **counters(events, classes),
        "exact_distinct_frames": distinct, "inference_ms_p50": round(infer_ms[len(infer_ms) // 2], 2),
        "inference_ms_p95": round(infer_ms[int(len(infer_ms) * 0.95)], 2), "video_sha256": sha256_file(mp4),
        "overlay": "none (clean capture)", "events": ev_path.name, "events_sha256": sha256_file(ev_path),
        "events_schema": EVENTS_SCHEMA, "classes": classes, "note": NOTE,
        "made_by": "BOT-MMORPG-AI devtools/showcase/stk_clean_capture.py",
    }  # fmt: skip
    prov["distinct_frames_mpdecimate"] = distinct_mpdecimate(mp4)
    prov_path.write_text(json.dumps(prov, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: prov[k]
                for k in ("lap", "frames", "scored_frames", "right", "inference_ms_p50")
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
