"""A helper that runs as administrator and carries out pc_control steps for ONE game, for a session that is not.

Genshin Impact runs as administrator, and Windows lets keys reach it only from a program that does too. The owner starts
this helper once and confirms Windows' question; the session then hands it steps through a folder:

    powershell Start-Process -Verb RunAs <python> -ArgumentList 'devtools/pc_control/host.py --exe GenshinImpact.exe'
    python devtools/pc_control/host.py send screenshot                    # from the session (no administrator needed)
    python devtools/pc_control/host.py send hold --keys w --seconds 1.5
    python devtools/pc_control/host.py stop

Only control.py's own steps (screenshot, key, hold, mouse, move_window) and only for the game named at the start. The owner's
switches (BOTMMO_PC_CONTROL, BOTMMO_PC_GAMES) are read from the owner's Windows settings and checked by control.py for
every step; everything is logged by control.py. It stops on the stop file, after 20 quiet minutes, when the game is
closed, or when the owner presses the Pause key. It never works around the game's protection: if the game ignores the
keys, the session stops.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
QUEUE = HERE.parents[1] / ".dev-data" / "pc_control" / "host"
STEPS = (
    "screenshot",
    "key",
    "hold",
    "mouse",
    "move_window",
    "drive",
    "click",
)  # click: the attack is a left click
LONGEST_HOLD = 5.0
LONGEST_DRIVE = (
    1.5  # "drive" keys are let go by the helper itself unless renewed within this time
)
QUIET_S = 20 * 60


def owner_switches() -> dict:
    """The owner's own settings, as Windows keeps them (a program started as administrator may not see new ones)."""
    import winreg

    out = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        for name in ("BOTMMO_PC_CONTROL", "BOTMMO_PC_GAMES", "Path"):
            try:
                out[name] = winreg.QueryValueEx(k, name)[0]
            except OSError:
                pass
    return out


class Driver:
    """Keys held while the session keeps renewing them: walking without stopping between looks (2026-12-27: stopping for
    every look cost more time than the walking). The helper lets go by itself when no renewal comes in time, on Stop, on
    the Pause key and when it ends, so a crashed or slow session can never leave a key pressed."""

    def __init__(self, press, release):
        self.press, self.release, self.held, self.until = press, release, [], 0.0

    def drive(self, keys: list, seconds: float, now: float) -> list:
        keys = [k.lower() for k in keys]
        for k in [k for k in self.held if k not in keys]:
            self.release(k)
        for k in [k for k in keys if k not in self.held]:
            self.press(k)
        self.held = keys
        self.until = now + max(0.0, min(LONGEST_DRIVE, float(seconds)))
        return self.held

    def tick(self, now: float) -> bool:
        """Let go when the time is up; True when it did."""
        if self.held and now >= self.until:
            self.stop()
            return True
        return False

    def stop(self) -> None:
        for k in reversed(self.held):
            self.release(k)
        self.held = []


def pause_pressed() -> bool:
    import ctypes

    return bool(ctypes.windll.user32.GetAsyncKeyState(0x13) & 0x8000)  # the Pause key


def serve(exe: str) -> int:
    for k, v in owner_switches().items():
        os.environ[k] = (
            v if k != "Path" else v + os.pathsep + os.environ.get("PATH", "")
        )
    import control

    control.check(exe, "input")  # refuses at once when the owner has not switched it on
    QUEUE.mkdir(parents=True, exist_ok=True)
    for old in QUEUE.glob("*"):
        old.unlink()
    (QUEUE / "ready.json").write_text(
        json.dumps({"exe": exe, "pid": os.getpid(), "since": time.time()})
    )
    control.audit({"action": "host start", "exe": exe})
    last = time.time()
    driver = Driver(
        lambda k: control._send(control.vk_of(k), True),
        lambda k: control._send(control.vk_of(k), False),
    )
    try:
        while True:
            driver.tick(time.monotonic())
            if (
                (QUEUE / "stop").exists()
                or pause_pressed()
                or time.time() - last > QUIET_S
            ):
                return 0
            jobs = sorted(QUEUE.glob("*.step.json"))
            if not jobs:
                time.sleep(0.05)
                continue
            job = jobs[0]
            try:
                step = json.loads(job.read_text())
                job.unlink()
            except (OSError, ValueError):
                continue
            last = time.time()
            try:
                if step["action"] not in STEPS:
                    raise control.ControlError(
                        f"not a step this helper does: {step['action']}"
                    )
                args = dict(step.get("args", {}))
                if step["action"] == "hold":
                    args["seconds"] = min(LONGEST_HOLD, float(args.get("seconds", 0.5)))
                if step["action"] == "drive":
                    keys = args.get("keys") or []
                    keys = keys.split("+") if isinstance(keys, str) else list(keys)
                    for k in keys:
                        control.vk_of(
                            k
                        )  # refuses Alt, the Windows key and unknown keys
                    if keys and [k.lower() for k in keys] != driver.held:
                        control._front(exe)  # input only into the game window in front
                        control.audit(
                            {
                                "action": "drive",
                                "exe": exe,
                                "keys": keys,
                                "why": str(args.get("why", ""))[:200],
                            }
                        )
                    out = {
                        "ok": True,
                        "held": driver.drive(
                            keys, args.get("seconds", 1.0), time.monotonic()
                        ),
                    }
                else:
                    driver.stop()  # any other step first lets go of driven keys
                    out = {"ok": True, **getattr(control, step["action"])(exe, **args)}
            except Exception as e:  # noqa: BLE001 - every failure goes back to the session in words
                out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            # written whole, then renamed: the session must never read half an answer (2026-12-27: it read an empty file)
            part = QUEUE / f"{step['id']}.part"
            part.write_text(json.dumps(out))
            part.replace(QUEUE / f"{step['id']}.done.json")
    finally:
        try:
            driver.stop()
        except Exception:  # noqa: BLE001 - leaving must never fail
            pass
        (QUEUE / "ready.json").unlink(missing_ok=True)
        control.audit({"action": "host stop", "exe": exe})


def send(action: str, timeout: float = 60.0, **args) -> dict:
    """From the session: one step, and its answer."""
    if not (QUEUE / "ready.json").exists():
        raise SystemExit(
            "the helper is not running: the owner starts it (see the top of this file)"
        )
    sid = f"{time.time():.6f}-{uuid.uuid4().hex[:6]}"
    tmp = QUEUE / f"{sid}.tmp"
    tmp.write_text(json.dumps({"id": sid, "action": action, "args": args}))
    tmp.replace(QUEUE / f"{sid}.step.json")
    done, end = QUEUE / f"{sid}.done.json", time.time() + timeout
    while time.time() < end:
        if done.exists():
            try:
                out = json.loads(done.read_text())
            except (
                OSError,
                ValueError,
            ):  # an old helper may still be writing it: look again
                time.sleep(0.02)
                continue
            done.unlink()
            return out
        time.sleep(0.05)
    return {"ok": False, "error": "no answer from the helper"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "what", nargs="?", default="serve", choices=("serve", "send", "stop")
    )
    ap.add_argument("action", nargs="?")
    ap.add_argument("--exe", default="GenshinImpact.exe")
    ap.add_argument("--keys")
    ap.add_argument("--name")
    ap.add_argument("--seconds", type=float)
    ap.add_argument("--dx", type=int)
    ap.add_argument("--dy", type=int)
    ap.add_argument("--out")
    ap.add_argument("--width", type=int)
    ap.add_argument("--why", default="")
    a = ap.parse_args(argv)
    if a.what == "serve":
        return serve(a.exe)
    if a.what == "stop":
        QUEUE.mkdir(parents=True, exist_ok=True)
        (QUEUE / "stop").write_text("stop")
        return 0
    args = {k: v for k, v in (("keys", a.keys), ("name", a.name), ("seconds", a.seconds), ("dx", a.dx), ("dy", a.dy),
                               ("out", a.out), ("width", a.width)) if v is not None}  # fmt: skip
    if a.action in ("key", "hold", "mouse"):
        args["why"] = a.why
    print(json.dumps(send(a.action, **args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
