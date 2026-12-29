"""How well does OpenAI's VPT foundation model (1x, 71 M parameters, MIT code) predict real players, with no training of ours?
The same unseen BASALT FindCave recordings as learning_lab/basalt_walk.py (every fifth). Offline, GPU; nothing is published.

    python devtools/learning_lab/vpt_check.py --data H:/botmmo/basalt/FindCave --vpt H:/botmmo/basalt --out .dev-data/learning-lab/vpt-check

Needs the VPT files under --vpt: vpt/foundation-model-1x.{model,weights}, code/ (minerllabs/basalt-benchmark), pydeps/ (gym3, gym,
cffi, imageio, installed apart from the app with uv --target) and stubs/minerl (the one name the code needs from MineRL).
VPT is fed the recording frame by frame at 20 a second with its own memory, as it was trained. For every tick: does it press forward
like the player, and on ticks where the player turns the camera clearly, does it turn the same way? Sampling, not argmax, as VPT acts.
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--vpt", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--ticks",
        type=int,
        default=1200,
        help="at most so many ticks per recording (1200 = one minute)",
    )
    a = ap.parse_args(argv)
    sys.path[:0] = [str(a.vpt / d) for d in ("pydeps", "stubs", "code", "code/basalt")]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows_pc"))
    import gentle
    from basalt.vpt_lib.agent import MineRLAgent

    gentle.begin("VPT checked on unseen BASALT recordings")
    d = pickle.load(open(a.vpt / "vpt" / "foundation-model-1x.model", "rb"))
    pk, hk = d["model"]["args"]["net"]["args"], d["model"]["args"]["pi_head_opts"]
    hk["temperature"] = float(hk["temperature"])
    agent = MineRLAgent(device="cuda", policy_kwargs=pk, pi_head_kwargs=hk)
    agent.load_weights(str(a.vpt / "vpt" / "foundation-model-1x.weights"))
    vids = [v for v in sorted(a.data.glob("*.mp4")) if v.with_suffix(".jsonl").exists()]
    unseen = [v for n, v in enumerate(vids) if n % 5 == 4]
    fw_same = fw_n = turn_same = turn_n = 0
    for v in unseen:
        acts = [
            json.loads(x) if x.strip() else None
            for x in v.with_suffix(".jsonl").read_text(encoding="utf-8").splitlines()
        ]
        agent.reset()
        cap, i = cv2.VideoCapture(str(v)), 0
        while i < min(len(acts), a.ticks):
            ok, im = cap.read()
            if not ok:
                break
            act = acts[i] or {}
            i += 1
            if act.get("isGuiOpen"):
                continue
            out = agent.get_action({"pov": cv2.cvtColor(im, cv2.COLOR_BGR2RGB)})
            keys = set((act.get("keyboard") or {}).get("keys") or [])
            fw_same += int(
                bool(np.asarray(out["forward"]).ravel()[0])
                == ("key.keyboard.w" in keys)
            )
            fw_n += 1
            dx = (act.get("mouse") or {}).get("dx") or 0.0
            if abs(dx) >= 5:  # a clear turn by the player this tick
                yaw = float(np.asarray(out["camera"]).reshape(-1, 2)[0, 1])
                turn_n += 1
                turn_same += int(np.sign(yaw) == np.sign(dx))
        cap.release()
        print(json.dumps({"recording": v.stem[:30], "ticks": i}), flush=True)
    report = {"recordings": len(unseen), "ticks": fw_n, "forward_same_as_player": round(fw_same / max(1, fw_n), 3),
              "clear_turns": turn_n, "turn_same_way": round(turn_same / max(1, turn_n), 3),
              "compare_small_net_big_turns_right": 0.558}  # fmt: skip
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
