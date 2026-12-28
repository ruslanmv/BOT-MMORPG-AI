"""A helper that runs as administrator and carries out pc_control steps for ONE game, for a session that is not.

Genshin Impact runs as administrator, and Windows lets keys reach it only from a program that does too. The owner starts
this helper once and confirms Windows' question; the session then hands it steps through a folder:

    powershell Start-Process -Verb RunAs <python> -ArgumentList 'devtools/pc_control/host.py --exe GenshinImpact.exe'
    python devtools/pc_control/host.py send screenshot                    # from the session (no administrator needed)
    python devtools/pc_control/host.py send hold --keys w --seconds 1.5
    python devtools/pc_control/host.py stop

Only control.py's own steps (key, hold, mouse, move_window; pictures are taken without administrator rights) and only for the game named at the start. The owner's
switches (BOTMMO_PC_CONTROL, BOTMMO_PC_GAMES) are read from the owner's Windows settings and checked by control.py for
every step; everything is logged by control.py. It stops on the stop file, after 12 quiet hours, 15 minutes after the game was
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
    "drive",
    "click",  # the attack is a left click
    "drag",  # move the big map
)  # what needs administrator rights, and nothing more
# Pictures need no administrator: the session takes them itself (``send`` does it). So the helper never writes a file to a
# place somebody names and never starts another program (ffmpeg) as administrator.
LONGEST_HOLD = 5.0
LONGEST_DRIVE = (
    1.5  # "drive" keys are let go by the helper itself unless renewed within this time
)
MOST_TURN = 1800  # mouse counts in one "drive": about 160 degrees
# One Yes a day (owner, 2026-12-27): the helper stays through quiet times and through new versions of everything else; the explorer runs
# in the session, not in here. It never loads new code by itself: a program with administrator rights that runs whatever lies in a
# normal folder would hand those rights to every other program on the PC. So only a new VERSION of this file needs a new Yes.
# 2: "turn" inside "drive"; 3: stays on, beats, reads the owner's switches again; 4: quick when already in front; 5: "drag"
VERSION = 5
QUIET_S = 12 * 3600
GONE_S = 15 * 60  # the game's window is gone for so long: leave
BEAT_S = 5.0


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


class Driver:
    """Keys held while the session keeps renewing them: walking without stopping between looks (2026-12-27: stopping for
    every look cost more time than the walking). The helper lets go by itself when no renewal comes in time, on Stop, on
    the Pause key and when it ends, so a crashed or slow session can never leave a key pressed. It also lets go when another
    window comes to the front (``in_front`` says no): renewed keys must not land there. The next ``drive`` is then refused
    once, so the session hears about it."""

    def __init__(self, press, release, in_front=lambda: True):
        self.press, self.release, self.in_front = press, release, in_front
        self.held, self.until, self.lost = [], 0.0, False

    def drive(self, keys: list, seconds: float, now: float) -> list:
        keys = [k.lower() for k in keys]
        for k in [k for k in self.held if k not in keys]:
            self.held.remove(k)
            self.release(k)
        for k in [k for k in keys if k not in self.held]:
            self.held.append(
                k
            )  # first noted, then pressed: a failure can never leave a key behind
            self.press(k)
        self.until = now + max(0.0, min(LONGEST_DRIVE, float(seconds)))
        return self.held

    def tick(self, now: float) -> bool:
        """Let go when the time is up or another window is in front; True when it did."""
        if not self.held:
            return False
        lost = not self.in_front()
        if lost or now >= self.until:
            self.stop()
            self.lost = lost
            return True
        return False

    def stop(self) -> None:
        for k in reversed(self.held):
            self.release(k)
        self.held = []


def pause_pressed() -> bool:
    import ctypes

    return bool(ctypes.windll.user32.GetAsyncKeyState(0x13) & 0x8000)  # the Pause key


def turn_seconds(counts: int) -> float:
    """45 degrees in 0.4 s, half round in 0.8 s: like a hand on the mouse, smooth on a video (owner, 2026-12-27)."""
    return 0.25 + abs(counts) / 3400


def serve(exe: str) -> int:
    for k, v in owner_switches().items():
        os.environ[k] = v
    import control

    control.check(exe, "input")  # refuses at once when the owner has not switched it on
    QUEUE.mkdir(parents=True, exist_ok=True)
    for old in QUEUE.glob("*"):
        old.unlink()
    (QUEUE / "ready.json").write_text(
        json.dumps(
            {"exe": exe, "pid": os.getpid(), "since": time.time(), "version": VERSION}
        )
    )
    control.audit({"action": "host start", "exe": exe})
    last = seen = beat = time.time()
    game = {"hwnd": None}  # the window the driven keys were meant for
    driver = Driver(
        lambda k: control._send(control.vk_of(k), True),
        lambda k: control._send(control.vk_of(k), False),
        lambda: control._win()[2].GetForegroundWindow() == game["hwnd"],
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
            # also in the middle of a walk: the owner's "off" counts at once, and nobody starts a second helper
            if time.time() - beat > BEAT_S:
                beat = time.time()
                os.utime(QUEUE / "ready.json")  # still here
                new = owner_switches()  # switched off by the owner: from now on
                for k in ("BOTMMO_PC_CONTROL", "BOTMMO_PC_GAMES"):
                    os.environ.pop(k, None)
                os.environ.update(new)
                try:
                    control.check(exe, "input")
                except control.ControlError:
                    return 0
                try:
                    control._find(exe)
                    seen = beat
                except control.ControlError:
                    if beat - seen > GONE_S:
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
                if step["action"] == "drive":
                    keys = args.get("keys") or []
                    keys = keys.split("+") if isinstance(keys, str) else list(keys)
                    for k in keys:
                        control.vk_of(
                            k
                        )  # refuses Alt, the Windows key and unknown keys
                    if keys and driver.lost:
                        driver.lost = False
                        raise control.ControlError(
                            "another window came to the front; the keys were let go"
                        )
                    if keys and {k.lower() for k in keys} != set(driver.held):
                        # input only into the game window in front
                        game["hwnd"] = control._front(exe)[0]["hwnd"]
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
                    turn = max(-MOST_TURN, min(MOST_TURN, int(args.get("turn") or 0)))
                    if turn and driver.held:  # turn the camera while walking on
                        control.mouse(
                            exe, turn, 0, turn_seconds(turn), "turn while walking"
                        )
                        out["turned"] = turn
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


def running() -> dict | None:
    """The helper that runs now, or None. ``current``: it has everything this version of the code needs, no new Yes."""
    f = QUEUE / "ready.json"
    try:
        r = json.loads(f.read_text())
        version = int(r.get("version", 1))
        # after a crash or a restart of the PC the file is still there, but nobody touches it any more
        if version >= 3 and time.time() - f.stat().st_mtime > 12 * BEAT_S:
            return None
    except (OSError, ValueError):
        return None
    return {**r, "current": version >= VERSION}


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
            try:
                out = json.loads(done.read_text())
            except (
                OSError,
                ValueError,
            ):  # an old helper may still be writing it: look again
                time.sleep(0.02)
                continue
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
