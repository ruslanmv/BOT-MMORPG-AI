"""Build the Runnable SuperTuxKart package (Kart Pilot, G02c) from the frozen pilot and the final-test results.

    .dev-data/sims/venv-stk/bin/python devtools/play/stk_play_package.py --pilot .dev-data/sims/runs/g02c/pilot-v0 \
        --final docs/g02c-results --out .dev-data/sims/hf/autoteach-supertuxkart-play

Writes model.pth ({"model_state_dict": ...}, the frozen weights unchanged), student_manifest.json (architecture
kart_pilot, loaded by export.load_bundle with a hash check and weights_only) and play_manifest.json (play-package.v1).
The verdict comes from the pre-declared rule in docs/stk-runnable-design.md; this script only re-checks it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from package import build_package  # noqa: E402

from bot_mmorpg.plugins.gameplay import kart_pilot as kp  # noqa: E402

BIN_NAMES = [
    "hard_left",
    "left",
    "slight_left",
    "straight",
    "slight_right",
    "right",
    "hard_right",
]
TRACKS = [
    "candela_city",
    "cocoa_temple",
    "snowmountain",
    "xr591",
    "ravenbridge_mansion",
    "sandtrack",
]


def main(argv=None) -> int:
    import torch

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--pilot", required=True)
    p.add_argument("--final", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    pilot, pman = kp.load(Path(a.pilot))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    torch.save({"model_state_dict": pilot.state_dict()}, out / "model.pth")
    man = {
        "bundle_version": 1, "architecture": "kart_pilot", "weights_file": "model.pth",
        "weights_sha256": kp.sha256(out / "model.pth"), "frozen_pilot_sha256": pman["weights_sha256"],
        "game_id": "supertuxkart", "task": "drive one lap from the picture + minimap (steering; shared speed rule)",
        "preprocessing": {"input_shape": [kp.VIEW_H, kp.VIEW_W, 3], "frames": kp.FRAMES, "minimap": kp.MAP,
                          "minimap_metres": kp.MAP_METRES},
        "label_schema": {"type": "single_label", "classes": BIN_NAMES, "steer_values": kp.STEER_BINS},
        "speed_target": kp.SPEED_TARGET, "trained_on": pman.get("trained_on"), "steps": pman.get("steps"),
        "intended_use": "offline play of SuperTuxKart (free, GPL-3.0) on your own PC",
        "model_id": "autoteach-supertuxkart-kartpilot-v0", "dataset_id": "g02c-r0", "split_id": "g02-tracks",
        "task_id": "drive-one-lap", "mode": "learned", "parent_model_id": None, "plan_hash": None,
        "epochs_total": pman.get("epochs"), "learning_rate": 1e-3, "batch_size": 256,
        "label_provenance": {"teacher_pursuit_with_injected_mistakes": pman.get("steps")},
        "metrics": {"candidate": {"accuracy": pman.get("check_acc")},
                    "closed_loop_final": {"laps": "3/6", "mean_progress": 0.672, "straight": 0.189}},
        "exported_at": __import__("time").time(),
    }  # fmt: skip
    (out / "student_manifest.json").write_text(json.dumps(man, indent=1))
    back, _ = kp.load(out)  # through export.load_bundle: hash check + weights_only
    same = all(
        torch.equal(x, y)
        for x, y in zip(back.state_dict().values(), pilot.state_dict().values())
    )
    if not same:
        raise SystemExit("repackaged weights differ from the frozen pilot")

    res, laps = {}, {}
    for c, name in (
        ("pilot", "student"),
        ("straight", "straight"),
        ("random", "random"),
        ("teacher", "teacher_reference"),
    ):
        d = json.loads((Path(a.final) / f"summary-{c}.json").read_text())
        res[name] = {r["track"]: float(r["best_progress"]) for r in d["results"]}
        laps[name] = int(d["laps_finished"])
    mean = {k: sum(v.values()) / len(v) for k, v in res.items()}
    verdict = (
        "PASS"
        if laps["student"] >= 3 and mean["student"] >= mean["straight"] + 0.25
        else "FAIL"
    )
    build_package(
        out, bundle=None, game_id="supertuxkart", game="SuperTuxKart (GPL-3.0) via pystk2, 1 lap, no rescue",
        controller_kind="learned",
        controller_note="the Kart Pilot steers from the 3D picture (last 4 frames) and the minimap; speed follows a simple shared rule (same for every driver)",
        metric="best in-order progress of one lap (1.0 = lap finished), no rescue; laps finished",
        pass_rule="student finishes >= 3 of 6 laps AND mean progress >= straight + 0.25 (pre-declared, docs/stk-runnable-design.md)",
        verdict=verdict, results=res, seeds=[f"{t} (seed 77)" for t in TRACKS], logs_dir=None,
        observation={"image": "3D view 224x126, last 4 frames", "minimap": "64x64 top-down, heading up (what the game's minimap shows)",
                     "input_size": [kp.VIEW_H, kp.VIEW_W]},
        action_space=[{"name": "steer", "values": kp.STEER_BINS, "from": "model (7 bins)"},
                      {"name": "speed", "from": "shared rule: throttle below 15 m/s, brake above 19 m/s"}],
        safety={"max_steps": 3000, "stuck_ends_run_after_steps": 150, "local_only": True, "rescue": False},
        rerun="xvfb-run -a .dev-data/sims/venv-stk/bin/python devtools/sim_games/stk_pilot.py drive "
              "--tracks candela_city,cocoa_temple,snowmountain,xr591,ravenbridge_mansion,sandtrack --seed 77 "
              "--controller pilot --bundle <this package> --out out/",
        requirements={"pip": ["pystk2-gymnasium==0.10.1", "torch", "torchvision", "pillow"]},
        extra_evidence={"laps_finished": laps, "frozen_in_commit": "e4620f3"},
        doc="docs/stk-runnable-design.md",
    )  # fmt: skip
    print(
        json.dumps(
            {
                "verdict": verdict,
                "laps": laps,
                "means": {k: round(v, 3) for k, v in mean.items()},
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
