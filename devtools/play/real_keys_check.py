"""Real-window check of "▶ Play my game" (run_mine) on Linux: Flare (free, GPL) under Xvfb, real key presses.

Unit tests use fake keyboards; this checks the real path: pynput presses reach the game window, the front-window
check (xdotool) sees the game, the player moves on screen, and keys stop when another window is in front.
Dev only (offline free game, our own window). Usage:
  python devtools/play/real_keys_check.py --display :93 --out .dev-data/play/real-keys
Prints a JSON verdict.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "devtools" / "sim_games")]


def diff(a: Path, b: Path) -> float:
    import numpy as np
    from PIL import Image

    x = np.asarray(Image.open(a).convert("L"), np.float32)
    y = np.asarray(Image.open(b).convert("L"), np.float32)
    return float(np.abs(x - y).mean())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--display", default=":93")
    ap.add_argument("--out", default=".dev-data/play/real-keys")
    ap.add_argument("--seconds", type=float, default=6.0)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    import flare_run

    fl = flare_run.Flare(display=a.display, home=out / "home")
    os.environ["DISPLAY"] = (
        a.display
    )  # pynput + xdotool in this process use the game's display
    res = {"game": "Flare", "display": a.display}
    try:
        fl.start()
        fl.load_character()
        from bot_mmorpg.config.key_maps import KeyMap
        from bot_mmorpg.plugins.gameplay import run_mine as rm

        res["front_window"] = rm.foreground_title()
        log = []
        press, release = rm._system_keys()
        keys = rm.KeySender(
            lambda k: (log.append(("down", k)), press(k)),
            lambda k: (log.append(("up", k)), release(k)),
        )

        def factory(
            bundle,
        ):  # a stand-in MMORPG model: walk forward-right, use skill 1 now and then
            n = {"i": 0}

            def move(img):
                n["i"] += 1
                acts = {"move_forward_right"} | (
                    {"skill_1"} if n["i"] % 20 == 0 else set()
                )
                return {"actions": acts, "mouse": [0.5, 0.5] + [0.0] * 8}

            move.bindings = KeyMap.for_space("extended").bindings
            return move

        class Src:
            def read(self):
                return (
                    None if False else __import__("numpy").zeros((90, 160, 3), "uint8")
                )

        b = out / "home" / "premium" / "mmorpg_runs" / "check"
        b.mkdir(parents=True, exist_ok=True)
        (b / "student_manifest.json").write_text(
            json.dumps(
                {
                    "task_id": "mmorpg_imitation",
                    "label_schema": {"type": "multi_head"},
                    "dataset_id": "me-check",
                }
            )
        )
        mouse = rm.MouseSender(
            move=lambda dx, dy: None,
            press=lambda b: None,
            release=lambda b: None,
            scroll=lambda n: None,
        )
        r = rm.RunMine(
            out / "home",
            keys=keys,
            mouse=mouse,
            source_factory=Src,
            model_factory=factory,
        )
        # 1) game in front: it should walk
        fl.shot(out / "before.png")
        r.start("mmo:check", "flare", a.seconds / 60, accept_responsibility=True)
        time.sleep(a.seconds)
        r.stop()
        r._thread.join(timeout=20)
        fl.shot(out / "after.png")
        res["in_front"] = {"status": r.status(), "keys_down": sum(1 for e in log if e[0] == "down"),
                           "screen_change": round(diff(out / "before.png", out / "after.png"), 2)}  # fmt: skip
        # 2) another window in front: nothing should be pressed
        other = subprocess.Popen(
            ["xmessage", "-geometry", "300x100+10+10", "other window"], env=fl.env
        )
        time.sleep(1.5)
        wid = fl._x("search", "--name", "xmessage").split("\n")[0]
        if wid:
            fl._x("windowactivate", wid)
            fl._x("windowfocus", wid)
        time.sleep(0.5)
        res["front_window_after_switch"] = rm.foreground_title()
        log.clear()
        r2 = rm.RunMine(
            out / "home",
            keys=keys,
            mouse=mouse,
            source_factory=Src,
            model_factory=factory,
        )
        r2.start("mmo:check", "flare", 3 / 60, accept_responsibility=True)
        time.sleep(3)
        r2.stop()
        r2._thread.join(timeout=20)
        res["not_in_front"] = {
            "status": r2.status(),
            "keys_down": sum(1 for e in log if e[0] == "down"),
        }
        other.kill()
        ok_front = (
            res["in_front"]["keys_down"] > 0 and res["in_front"]["screen_change"] > 1.0
        )
        ok_pause = res["not_in_front"]["keys_down"] == 0
        res["verdict"] = "PASS" if ok_front and ok_pause else "FAIL"
    except Exception as e:  # noqa: BLE001
        res["verdict"] = "ERROR"
        res["error"] = f"{type(e).__name__}: {e}"
    finally:
        for p in (fl.game, fl.xvfb):
            if p:
                p.kill()
    print(json.dumps(res, indent=1, default=str))
    return 0 if res["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
