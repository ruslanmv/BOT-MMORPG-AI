"""End-to-end check of the in-app MMORPG chain on Linux, in Flare (free, GPL) under Xvfb. Dev only.

The app's own code paths, nothing faked: "I'm the teacher" recording (real screen capture, real pynput key listener,
real mouse capture), the MMORPG trainer behind the approved plan hash, then ▶ Play my game with real key presses.
The "player" is a script (xdotool) with a rule the AI can SEE: inventory panel closed -> walk forward (W) and tap Tab now
and then; inventory open -> walk back (S) and tap Space. Then the trained AI plays; we log which keys it presses with
the panel open vs closed. A pipeline check, not a model to publish.
  python devtools/play/mmorpg_chain_check.py --display :94 --out .dev-data/play/mmorpg-chain
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def play(res, data, fl, set_panel, out) -> int:
    """The trained AI plays with the panel closed, then open (state read from the screen); log the keys it presses."""
    from bot_mmorpg.plugins.gameplay import run_mine as rm

    log = []
    press, release = rm._system_keys()
    state = {"open": False}
    keys = rm.KeySender(lambda k: (log.append(("down", k, state["open"])), press(k)), lambda k: (log.append(("up", k, state["open"])), release(k)))  # fmt: skip
    ref = "mmo:" + Path(res["trained"]["bundle"]).name
    runs = []
    for want in (False, True):
        set_panel(want)
        state["open"] = want
        r = rm.RunMine(data, keys=keys)
        fl._x("windowfocus", fl.wid)
        r.start(ref, "flare", 1, accept_responsibility=True)
        time.sleep(
            4
        )  # shorter than a teaching phase: stay in places the AI saw while learning
        fl.shot(out / f"play-{'open' if want else 'closed'}.png")
        r.stop()
        r._thread.join(timeout=10)
        runs.append(r.status())

    def held(open_):
        return sorted({e[1] for e in log if e[0] == "down" and e[2] == open_})

    res["play"] = {"closed_panel_keys": held(False), "open_panel_keys": held(True),
                   "states": [x.get("state") for x in runs], "decisions": [x.get("decisions") for x in runs], "last_move": [x.get("move") for x in runs]}  # fmt: skip
    ok = (
        "W" in held(False)
        and "S" not in held(False)
        and "S" in held(True)
        and "W" not in held(True)
    )
    res["verdict"] = "PASS" if ok else "PLAYED (did not copy the rule)"
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--display", default=":94")
    ap.add_argument("--out", default=".dev-data/play/mmorpg-chain")
    ap.add_argument("--seconds", type=int, default=150)
    ap.add_argument("--phase", type=float, default=6.0)
    ap.add_argument("--effort", default="quick")
    ap.add_argument(
        "--data",
        default=None,
        help="reuse an app data folder with a trained model (skip record + train)",
    )
    ap.add_argument(
        "--bundle",
        default=None,
        help="name of the trained run in <data>/premium/mmorpg_runs",
    )
    a = ap.parse_args()
    os.environ["DISPLAY"] = a.display  # before pynput starts its listeners
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "devtools" / "sim_games")]
    import flare_run

    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    fl = flare_run.Flare(display=a.display, home=out / "flare")
    res: dict = {"game": "Flare"}
    stop = threading.Event()
    try:
        fl.start()
        fl.load_character()
        from bot_mmorpg.plugins.gameplay import teach_mmo as tmo
        from bot_mmorpg.plugins.gameplay import teach_play as tp

        def player():  # the scripted teacher
            open_ = False
            fl._x("windowfocus", fl.wid)
            while not stop.is_set():
                if open_:
                    fl._x("keydown", "s")
                else:
                    fl._x("keydown", "w")
                t_end = time.time() + a.phase
                while time.time() < t_end and not stop.is_set():
                    time.sleep(1.0)
                    fl._x("key", "--delay", "150", "space" if open_ else "Tab")
                fl._x("keyup", "s")
                fl._x("keyup", "w")
                fl._x("key", "i")  # toggle the inventory panel
                open_ = not open_
                time.sleep(0.4)

        def panel_open() -> (
            bool
        ):  # the inventory's red close button (top right of the panel)
            import numpy as np
            from PIL import Image

            fl.shot(out / "probe-panel.png")
            im = np.asarray(
                Image.open(out / "probe-panel.png").convert("RGB").resize((640, 480))
            ).astype(int)
            r, g, _ = im[42:54, 618:630].reshape(-1, 3).mean(0)
            return r > 80 and r > 2 * g

        def set_panel(want: bool) -> None:
            for _ in range(3):
                if panel_open() == want:
                    return
                fl._x("windowfocus", fl.wid)
                fl._x("key", "i")
                time.sleep(1.0)
            raise RuntimeError("could not set the inventory panel")

        data = Path(a.data).resolve() if a.data else out / "app"
        if a.bundle:
            res["trained"] = {
                "accepted": True,
                "bundle": str(data / "premium" / "mmorpg_runs" / a.bundle),
                "reused": True,
            }
            return play(res, data, fl, set_panel, out)
        t = tp.TeachPlay(data, countdown_s=1.0)
        th = threading.Thread(target=player, daemon=True)
        t.start_record_me("Flare", seconds=a.seconds, layout="mmorpg")
        th.start()
        while t.busy():
            time.sleep(2)
        stop.set()
        th.join(timeout=10)
        fl._x("keyup", "w")
        fl._x("keyup", "s")
        st = t.status()
        res["recorded"] = {
            k: st.get(k) for k in ("phase", "dataset_id", "frames", "counts", "error")
        }
        if st.get("phase") != "recorded":
            raise RuntimeError(f"recording failed: {st}")
        plan = tmo.make_plan(data, st["dataset_id"], "Flare", a.effort)
        m = tmo.MmoTrainer(data)
        m.start(plan, plan["plan_hash"])
        m._thread.join()
        res["trained"] = m.status()
        if not res["trained"].get("accepted"):
            res["verdict"] = "TRAINED, NOT ACCEPTED (no Play)"
            return 0
        return play(res, data, fl, set_panel, out)
    except Exception as e:  # noqa: BLE001
        res["verdict"] = "ERROR"
        res["error"] = f"{type(e).__name__}: {e}"
    finally:
        stop.set()
        for p in (fl.game, fl.xvfb):
            if p:
                p.kill()
        (out / "result.json").write_text(json.dumps(res, indent=1, default=str))
        print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
