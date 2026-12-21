"""Stage 2 of the Google Research Football clean capture: run the approved model on every frame of the
stage-1 recording (gfb_clean_record.py) and write presentation-capture.v1 + presentation-events.v1.

  .venv/bin/python devtools/showcase/gfb_clean_finish.py RAW_DIR OUT_DIR [--bundle LOCAL_BUNDLE]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("raw_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--repo", default="ruslanmv/autoteach-gfootball-ball")
    ap.add_argument("--bundle")
    a = ap.parse_args()
    import presentation as pr
    from showcase import frames_of

    raw = Path(a.raw_dir)
    truth = [
        json.loads(line) for line in (raw / "truth.jsonl").read_text().splitlines()
    ]
    model, man, entry = pr.approved_model(a.repo, a.bundle)
    meta = {
        "game": "Google Research Football", "game_version": "2.10.2", "simulator": "Google Research Football",
        "simulator_version": "2.10.2", "level": "11_vs_11_easy_stochastic", "track": None, "seed": 2001,
        "difficulty": "easy (built-in AI)",
        "driver": "BOT-MMORPG-AI rule-based controller (devtools/gfootball/agent.py v1) plays the yellow team",
        "controller": "our controller plays; the model only observes and classifies each frame",
        "step_size_s": round(1 / 30, 6),
        "timing": "the engine ran two 10 ms physics steps per env step (physics_steps_per_frame=2) and rendered every 20 ms "
                  "step at 1280x720; for each 1/30 s slot the real rendered step nearest in time was kept (at most "
                  "10 ms off), so playback at 30 fps is real time; no interpolated or invented frames",
        "sim_speed": 1.0, "capture_fps_wall": None,
        "measured_game_seconds": truth[-1].get("game_time_s") if truth else None,
        "truth_rule": "BOT-MMORPG-AI devtools/sim_games/gfb_run.py third(): ball x < -1/3 defence, > 1/3 attack, "
                      "else midfield; frames outside normal play (kick-off, set pieces) are not scored (training rule)",
    }  # fmt: skip

    def truth_of(k: int):
        return truth[k]["truth"] if k < len(truth) else None

    prov = pr.write_capture(
        frames_of(raw / "raw.mp4"),
        Path(a.out_dir),
        a.repo,
        entry,
        model,
        man,
        truth_of,
        meta,
        len(truth),
    )
    print(
        json.dumps(
            {
                k: prov[k]
                for k in (
                    "frames",
                    "scored_frames",
                    "right",
                    "distinct_frames_mpdecimate",
                    "video_sha256",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
