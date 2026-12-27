"""A helper that runs as administrator and carries out pc_control steps for ONE game, for a session that is not.

Genshin Impact runs as administrator, and Windows lets keys reach it only from a program that does too. The owner starts
this helper once and confirms Windows' question; the session then hands it steps through a folder:

    powershell Start-Process -Verb RunAs <python> -ArgumentList 'devtools/pc_control/host.py --exe GenshinImpact.exe'
    python devtools/pc_control/host.py send screenshot                    # from the session (no administrator needed)
    python devtools/pc_control/host.py send hold --keys w --seconds 1.5
    python devtools/pc_control/host.py stop

Only control.py's own steps (key, hold, mouse, move_window; pictures are taken without administrator rights) and only for the game named at the start. The owner's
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
    "key",
    "hold",
    "mouse",
    "move_window",
)  # what needs administrator rights, and nothing more
# Pictures need no administrator: the session takes them itself (``send`` does it). So the helper never writes a file to a
# place somebody names and never starts another program (ffmpeg) as administrator.
LONGEST_HOLD = 5.0
QUIET_S = 20 * 60


def owner_switches() -> dict:
    """The owner's own settings, as Windows keeps them (a program started as administrator may not see new ones)."""
    import winreg

    out = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        for name in ("BOTMMO_PC_CONTROL", "BOTMMO_PC_GAMES"):
            try:
                out[name] = winreg.QueryValueEx(k, name)[0]
            except OSError:
                pass
    return out


def pause_pressed() -> bool:
    import ctypes

    return bool(ctypes.windll.user32.GetAsyncKeyState(0x13) & 0x8000)  # the Pause key


def serve(exe: str) -> int:
    for k, v in owner_switches().items():
        os.environ[k] = v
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
    try:
        while True:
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
                    flag = QUEUE / f"{step['id']}.let_go"
                    args["let_go"] = lambda f=flag: (
                        f.exists() or (QUEUE / "stop").exists() or pause_pressed()
                    )
                out = {"ok": True, **getattr(control, step["action"])(exe, **args)}
            except Exception as e:  # noqa: BLE001 - every failure goes back to the session in words
                out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            (QUEUE / f"{step['id']}.done.json").write_text(json.dumps(out))
    finally:
        (QUEUE / "ready.json").unlink(missing_ok=True)
        control.audit({"action": "host stop", "exe": exe})


def picture(exe: str = "", **args) -> dict:
    """The game's picture, with the session's own rights and the owner's switches."""
    import control

    if not exe:
        try:
            exe = json.loads((QUEUE / "ready.json").read_text())["exe"]
        except (OSError, ValueError, KeyError):
            raise SystemExit(
                "the helper is not running: the owner starts it (see the top of this file)"
            ) from None
    os.environ.update(owner_switches())
    try:
        return {"ok": True, **control.screenshot(exe, **args)}
    except Exception as e:  # noqa: BLE001 - every failure goes back in words, like the helper's answers
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def send(action: str, timeout: float = 60.0, watch=None, **args) -> dict:
    """From the session: one step, and its answer. A picture is taken right here, not by the helper.
    ``watch()`` is asked again and again while the step runs; when it gives a reason (or fails), a held key is let go at
    once and the reason is in the answer as ``let_go``."""
    if action == "screenshot":
        return picture(**args)
    if not (QUEUE / "ready.json").exists():
        raise SystemExit(
            "the helper is not running: the owner starts it (see the top of this file)"
        )
    sid = f"{time.time():.6f}-{uuid.uuid4().hex[:6]}"
    tmp = QUEUE / f"{sid}.tmp"
    tmp.write_text(json.dumps({"id": sid, "action": action, "args": args}))
    tmp.replace(QUEUE / f"{sid}.step.json")
    done, end = QUEUE / f"{sid}.done.json", time.time() + timeout
    flag, reason = QUEUE / f"{sid}.let_go", ""
    while time.time() < end:
        if done.exists():
            out = json.loads(done.read_text())
            done.unlink()
            flag.unlink(missing_ok=True)
            return {**out, "let_go": reason} if watch is not None else out
        if watch is not None and not reason:
            try:
                reason = watch() or ""
            except Exception as e:  # noqa: BLE001 - blind is a reason to let go too
                reason = f"cannot see: {e}"
            if reason:
                flag.write_text(reason)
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
