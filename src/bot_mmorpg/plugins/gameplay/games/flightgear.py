"""FlightGear player for ▶ Play (FlightGear, GPL-2.0; free, offline, local only).

The same set-up as the tested FlightGear pilot (devtools/play/flightgear_play.py: wings level 57% of each minute
vs hands-off 6%): Cessna 172P in the air at 3,000 ft, 800x450 window, chase view. The published model looks at
the screenshot and moves the ailerons (bank left / level / bank right); the elevator follows a simple height hold.
Like in the test, a seeded wind gust pushes the wings for 2 s of every 8 s, so you can see the AI level them again.

FlightGear is started on this PC with its property server on loopback only (``--httpd`` on 127.0.0.1); nothing
here touches another program or any online service. The game is installed by the player from flightgear.org.
"""

from __future__ import annotations

import io
import json
import os
import random
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..adapter import ActionSpec, GameAdapter, Observation

RUN_S, GUST_EVERY, GUST_S, LEVEL_DEG = 60.0, 8.0, 2.0, 10.0
AIRPORT, TIME_OF_DAY, GEOMETRY = "KSQL", "noon", "800x450"
AILERON = {"bank_left": 0.35, "level": 0.0, "bank_right": -0.35}
GET_URL = "https://www.flightgear.org/download/"


def find_fgfs() -> Optional[str]:
    """Where FlightGear is installed on this PC, or None."""
    found = shutil.which("fgfs")
    if found:
        return found
    cands = ["/usr/games/fgfs", "/Applications/FlightGear.app/Contents/MacOS/fgfs"]
    if sys.platform == "win32":
        for base in (
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        ):
            p = Path(base)
            if p.is_dir():
                cands += [str(d / "bin" / "fgfs.exe") for d in p.glob("FlightGear*")]
    return next((c for c in cands if Path(c).is_file()), None)


def gust_plan(seed: int) -> list:
    """(start second, aileron) for each gust: the same plan as the tested runs."""
    rnd = random.Random(seed)
    return [
        (t, rnd.choice([-0.5, 0.5])) for t in range(4, int(RUN_S) - 2, int(GUST_EVERY))
    ]


def gust_at(plan: list, t: float):
    for start, a in plan:
        if start <= t < start + GUST_S:
            return a
    return None


def height_hold(pitch: float, alt: float) -> float:
    want = max(-4.0, min(8.0, 3.0 + 0.004 * (3000 - alt)))
    return round(max(-0.4, min(0.4, 0.05 * (pitch - want))), 3)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FlightGearAdapter(GameAdapter):
    game_id = "flightgear"

    def __init__(
        self, log_dir: Optional[Path] = None, start_timeout_s: float = 240
    ) -> None:
        super().__init__()
        fgfs = find_fgfs()
        if not fgfs:
            raise RuntimeError(
                "FlightGear is not installed (get it from flightgear.org)"
            )
        self.port = _free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        cmd = [fgfs, "--launcher=false", "--disable-sound", f"--geometry={GEOMETRY}",
               f"--timeofday={TIME_OF_DAY}", "--aircraft=c172p", f"--airport={AIRPORT}", "--in-air",
               "--altitude=3000", "--vc=100", f"--httpd={self.port}", "--disable-random-objects",
               "--fog-fastest"]  # fmt: skip
        if sys.platform.startswith("linux") and shutil.which("dbus-run-session"):
            cmd = ["dbus-run-session", "--"] + cmd
        log = (
            open(Path(log_dir or ".") / "flightgear-play.log", "w")
            if log_dir
            else subprocess.DEVNULL
        )
        kw: Dict[str, Any] = {"start_new_session": True} if os.name != "nt" else {}
        self.proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, **kw)
        deadline = time.time() + start_timeout_s
        while True:
            try:
                self.get("position/altitude-ft")
                break
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError("FlightGear stopped while starting") from None
                if time.time() > deadline:
                    self.stop()
                    raise RuntimeError("FlightGear did not start in time") from None
                time.sleep(3)
        time.sleep(8)  # scenery and aircraft finish loading
        self.set("sim/menubar/visibility", False)
        self.set(
            "sim/current-view/view-number", 1
        )  # outside chase view, as in the test
        self.set("controls/engines/engine/throttle", 0.9)
        self.frame, self.t0, self.done, self.samples, self.level = 0, 0.0, False, 0, 0
        self.plan: list = []
        self.gust = None

    # -- local property server (loopback) --------------------------------------------
    def get(self, path: str):
        with urllib.request.urlopen(f"{self.base}/json/{path}", timeout=5) as r:
            return json.loads(r.read()).get("value")

    def set(self, path: str, value) -> None:
        req = urllib.request.Request(f"{self.base}/json/{path}", data=json.dumps({"value": value}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")  # fmt: skip
        try:
            urllib.request.urlopen(req, timeout=5).read()
        except OSError:
            pass

    def _orientation(self) -> Dict[str, float]:
        with urllib.request.urlopen(f"{self.base}/json/orientation", timeout=5) as r:
            d = {
                c["name"]: c.get("value")
                for c in json.loads(r.read()).get("children", [])
            }
        return {
            "roll": float(d.get("roll-deg") or 0),
            "pitch": float(d.get("pitch-deg") or 0),
        }

    # -- adapter ----------------------------------------------------------------------
    def reset(self, seed: int, challenge: str) -> Observation:
        self.plan = gust_plan(seed)
        t_end = time.monotonic() + 6  # calm start: simple levelling, as in the test
        while time.monotonic() < t_end:
            o = self._orientation()
            alt = float(self.get("position/altitude-ft") or 3000)
            self.set("controls/flight/elevator", height_hold(o["pitch"], alt))
            self.set(
                "controls/flight/aileron",
                round(max(-0.35, min(0.35, -0.03 * o["roll"])), 3),
            )
            time.sleep(0.1)
        self.frame, self.done, self.samples, self.level = 0, False, 0, 0
        self.t0 = time.monotonic()
        return self.observe()

    def observe(self) -> Observation:
        """Same order as the tested loop: attitude and height first (that sample is scored), then the picture,
        except while a gust holds the ailerons (the test takes no picture then either)."""
        from PIL import Image

        o = self._orientation()
        alt = float(self.get("position/altitude-ft") or 3000)
        self.samples += 1
        self.level += abs(o["roll"]) <= LEVEL_DEG
        self.gust = gust_at(self.plan, time.monotonic() - self.t0)
        img = None
        if self.gust is None:
            with urllib.request.urlopen(
                f"{self.base}/screenshot?type=jpg", timeout=30
            ) as r:
                img = Image.open(io.BytesIO(r.read())).convert("RGB")
        self.frame += 1
        return Observation(
            self.frame,
            time.monotonic(),
            img,
            {
                "pitch": o["pitch"],
                "altitude": alt,
                "roll": o["roll"],
                "gust": self.gust is not None,
            },
        )

    def allowed_actions(self) -> List[ActionSpec]:
        return [ActionSpec("aileron", -0.35, 0.35), ActionSpec("elevator", -0.4, 0.4)]

    def step(self, action: Dict[str, float]) -> None:
        if self.done:
            return
        g = getattr(self, "gust", None)  # the wind, not the AI: same plan as the test
        self.set("controls/flight/elevator", action["elevator"])
        self.set("controls/flight/aileron", g if g is not None else action["aileron"])
        if g is not None:
            time.sleep(0.1)
        self.done = time.monotonic() - self.t0 >= RUN_S

    def status(self) -> Dict[str, Any]:
        share = round(self.level / max(1, self.samples), 3)
        return {"done": self.done, "level_share": share,
                "outcome": f"wings level {round(share * 100)}% of the flight" if self.done else ""}  # fmt: skip

    def stop(self) -> None:
        try:
            self.set("controls/flight/aileron", 0.0)
        except Exception:  # noqa: BLE001
            pass
        proc = getattr(self, "proc", None)
        if proc is None or proc.poll() is not None:
            return
        try:
            if os.name != "nt":
                import signal

                os.killpg(proc.pid, signal.SIGTERM)
            else:
                proc.terminate()
            proc.wait(15)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass


def make_policy(
    folder: Path, manifest: Dict[str, Any]
) -> Callable[[GameAdapter], Callable[[Observation], Dict[str, float]]]:
    """Factory: load the package's model (hash-checked, weights_only) and return the pilot policy."""
    spec = (manifest.get("action_space") or [{}])[0]
    values = spec.get("classes") if isinstance(spec.get("classes"), dict) else AILERON

    def factory(adapter: GameAdapter) -> Callable[[Observation], Dict[str, float]]:
        import numpy as np
        import torch

        from ...ai_training import export as ex

        model, man = ex.load_bundle(folder)
        model.eval()
        classes = man["label_schema"]["classes"]
        h, w = man["preprocessing"]["input_shape"][:2]
        with torch.no_grad():
            model(torch.zeros(1, 3, h, w))  # warm-up

        def policy(obs: Observation) -> Dict[str, float]:
            elevator = height_hold(obs.info["pitch"], obs.info["altitude"])
            if obs.image is None:  # a gust holds the ailerons; nothing to decide
                return {"aileron": 0.0, "elevator": elevator}
            x = np.asarray(obs.image.resize((w, h)))
            with torch.no_grad():
                t = (
                    torch.from_numpy(x.copy()[None])
                    .permute(0, 3, 1, 2)
                    .float()
                    .div(255)
                )
                cls = classes[int(model(t)[0].argmax())]
            return {"aileron": float(values.get(cls, 0.0)), "elevator": elevator}

        return policy

    return factory
