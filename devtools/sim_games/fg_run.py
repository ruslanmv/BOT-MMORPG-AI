"""FlightGear (free, open source, GPL-2) as a test world for flying (development only).

Starts FlightGear (Cessna 172P, outside chase view, no menus) over an airport, flies
it with gentle random stick movements (a simple pitch hold keeps it in the air), and
every sample saves the picture with true answers read from FlightGear's own property
tree over its built-in local web server:

* ``scene``: ``bank_left`` (roll < -15 deg), ``level`` (|roll| < 5 deg) or
  ``bank_right`` (roll > 15 deg); in-between rolls are left out (``null``).
* ``roll``, ``pitch``, ``heading``, ``altitude_ft``, ``airspeed_kt``.

    xvfb-run -a -s "-screen 0 1280x800x24" python devtools/sim_games/fg_run.py \
        frames --airports KSFO,KOAK --samples 300 --seed 1 --out .dev-data/sims/runs/fg1

Needs FlightGear installed from your system (Ubuntu: ``apt-get install flightgear``,
which includes the San Francisco Bay area scenery), ``dbus-run-session`` and a screen.
Python standard library only. FlightGear is never bundled here.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

FGFS = shutil.which("fgfs") or "/usr/games/fgfs"
TIMES = ["morning", "noon", "afternoon", "dusk"]
LEFT, LEVEL, RIGHT = -15.0, 5.0, 15.0


def bank_scene(roll: float) -> str | None:
    if roll < LEFT:
        return "bank_left"
    if roll > RIGHT:
        return "bank_right"
    if abs(roll) < LEVEL:
        return "level"
    return None


class FG:
    """A FlightGear process and its local property server (loopback only)."""

    def __init__(
        self, airport: str, tod: str, port: int, log: Path, geometry: str = "800x450"
    ):
        self.base = f"http://127.0.0.1:{port}"
        cmd = [
            "dbus-run-session", "--", FGFS, "--launcher=false", "--disable-sound",
            f"--geometry={geometry}", f"--timeofday={tod}", "--aircraft=c172p",
            f"--airport={airport}", "--in-air", "--altitude=3000", "--vc=100",
            f"--httpd={port}", "--disable-random-objects", "--fog-fastest",
        ]  # fmt: skip
        # its own process group, so close() also stops fgfs, not just dbus-run-session
        self.proc = subprocess.Popen(
            cmd, stdout=open(log, "w"), stderr=subprocess.STDOUT, start_new_session=True
        )
        deadline = time.time() + 180
        while time.time() < deadline:
            try:
                self.get("position/altitude-ft")
                break
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"FlightGear stopped (see {log})") from None
                time.sleep(3)
        else:
            raise RuntimeError("FlightGear did not start in time")
        time.sleep(8)  # scenery and aircraft finish loading
        self.set("sim/menubar/visibility", False)
        self.set("sim/current-view/view-number", 1)  # outside chase view
        self.set("controls/engines/engine/throttle", 0.9)

    def get(self, path: str):
        with urllib.request.urlopen(f"{self.base}/json/{path}", timeout=5) as r:
            return json.loads(r.read()).get("value")

    def set(self, path: str, value) -> None:
        req = urllib.request.Request(
            f"{self.base}/json/{path}",
            data=json.dumps({"value": value}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=5).read()
        except OSError:
            pass  # some writes answer oddly but still apply; values are read back

    def node(self, path: str) -> dict:
        """All values under a property node in one request."""
        with urllib.request.urlopen(f"{self.base}/json/{path}", timeout=5) as r:
            d = json.loads(r.read())
        return {c["name"]: c.get("value") for c in d.get("children", [])}

    def screenshot(self) -> bytes:
        with urllib.request.urlopen(
            f"{self.base}/screenshot?type=jpg", timeout=30
        ) as r:
            return r.read()

    def close(self) -> None:
        import os
        import signal

        try:
            os.killpg(self.proc.pid, signal.SIGTERM)
            self.proc.wait(15)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def run_frames(args) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    airports = [a.strip().upper() for a in args.airports.split(",") if a.strip()]
    t0, n, counts = time.monotonic(), 0, {}
    with open(out / "truth.jsonl", "w") as tf:
        for ep, apt in enumerate(airports, start=1):
            tod = (
                rnd.choice(TIMES)
                if not args.times
                else args.times.split(",")[(ep - 1) % len(args.times.split(","))]
            )
            fg = FG(apt, tod, args.port, out / f"fg-{apt}.log")
            target = 0.0
            try:
                for _ in range(args.samples):
                    # fly to a chosen bank angle, hold it a while, then pick another
                    if rnd.random() < 0.2:
                        target = rnd.choice([-35.0, -20.0, 0.0, 0.0, 20.0, 35.0])
                    o = fg.node("orientation")
                    roll, pitch = (
                        float(o.get("roll-deg") or 0),
                        float(o.get("pitch-deg") or 0),
                    )
                    rate = float(fg.get("orientation/roll-rate-degps") or 0)
                    aileron = max(-0.6, min(0.6, 0.025 * (target - roll) - 0.01 * rate))
                    alt = float(fg.get("position/altitude-ft") or 3000)
                    want_pitch = max(-4.0, min(8.0, 3.0 + 0.004 * (3000 - alt)))
                    # FlightGear: positive elevator = stick forward = nose down
                    elevator = max(-0.4, min(0.4, 0.05 * (pitch - want_pitch)))
                    fg.set("controls/flight/aileron", round(aileron, 3))
                    fg.set("controls/flight/elevator", round(elevator, 3))
                    if float(fg.get("position/altitude-agl-ft") or 3000) < 700:
                        fg.set(
                            "position/altitude-ft", 3000
                        )  # climb back instead of crashing
                    time.sleep(args.interval)
                    img = fg.screenshot()
                    o = fg.node("orientation")
                    roll = float(o.get("roll-deg") or 0.0)
                    row = {
                        "frame": f"frame_{n:05d}.jpg",
                        "episode": ep,
                        "airport": apt,
                        "time_of_day": tod,
                        "scene": bank_scene(roll),
                        "roll": round(roll, 1),
                        "pitch": round(float(o.get("pitch-deg") or 0.0), 1),
                        "heading": round(float(o.get("heading-deg") or 0.0), 1),
                        "altitude_ft": round(alt),
                        "target_bank": target,
                        "aileron": round(aileron, 3),
                    }
                    (out / row["frame"]).write_bytes(img)
                    tf.write(json.dumps(row) + "\n")
                    tf.flush()
                    key = row["scene"] or "left_out"
                    counts[key] = counts.get(key, 0) + 1
                    n += 1
            finally:
                fg.close()
    summary = {
        "simulator": "flightgear",
        "frames": n,
        "airports": airports,
        "scenes": counts,
        "seconds": round(time.monotonic() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--airports", default="KSFO")
    p.add_argument(
        "--times", default="", help="comma list of times of day, one per airport"
    )
    p.add_argument("--samples", type=int, default=300, help="pictures per airport")
    p.add_argument(
        "--interval", type=float, default=0.6, help="seconds between pictures"
    )
    p.add_argument("--port", type=int, default=5480)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default=".dev-data/sims/runs/flightgear")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
