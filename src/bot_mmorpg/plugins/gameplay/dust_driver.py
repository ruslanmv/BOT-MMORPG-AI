"""Small data-only Dust Racing policy and a bounded local time-trial session.

Only the operator can select a locally built executable. The weights contain
neither executable code nor filesystem paths. No desktop input is sent.
"""

import hashlib
import math
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time

PRACTICE = (
    "ring",
    "infinity",
    "Figure 8",
    "triangle",
    "monza",
    "suzuka",
    "Desert Storm",
    "Twineburg",
)
LIMIT = 5400
WIDTHS = (7, 32, 32, 6)


def engine_path() -> Path:
    raw = os.environ.get("BOTMMO_DUST_ENGINE", "")
    engine = Path(raw)
    if not engine.is_absolute() or engine.is_symlink() or engine.name != "dustrac-game":
        raise ValueError("Set BOTMMO_DUST_ENGINE to the locally built dustrac-game")
    expected = engine.with_name("engine.sha256").read_text().strip()
    if (
        not os.access(engine, os.X_OK)
        or hashlib.sha256(engine.read_bytes()).hexdigest() != expected
    ):
        raise ValueError("Dust Racing engine failed local integrity check")
    return engine


def delta(angle):
    return (angle + 180) % 360 - 180


def features(state):
    """Local checkpoint geometry only. No track identity, progress or lap labels."""
    route = state["route"]
    i = state["target"]
    x, y = route[i]
    dx, dy = x - state["x"], y - state["y"]
    nx, ny = route[(i + 1) % len(route)]
    heading = math.degrees(math.atan2(dy, dx))
    error = delta(heading - state["angle"])
    corner = delta(math.degrees(math.atan2(ny - y, nx - x)) - heading)
    return (
        max(-2, min(2, error / 30)),
        abs(error) / 90,
        state["kmh"] / 100,
        state["yaw"] / 5,
        min(math.hypot(dx, dy), 800) / 400,
        corner / 90,
        abs(corner) / 90,
    )


def load_model(student):
    """Parse just three dense layers with bounded finite coefficients."""
    import numpy as np

    if student.get("format") != "dust-mlp.v1" or len(student["layers"]) != 3:
        raise ValueError("Wrong Dust Racing policy format")
    layers = []
    for layer, n_in, n_out in zip(student["layers"], WIDTHS, WIDTHS[1:]):
        weights, bias = (np.asarray(layer[key], dtype=np.float32) for key in ("w", "b"))
        if weights.shape != (n_out, n_in) or bias.shape != (n_out,):
            raise ValueError("Wrong layer shape")
        if not (np.all(np.abs(weights) <= 100) and np.all(np.abs(bias) <= 100)):
            raise ValueError("Invalid weight")
        layers.append((weights, bias))
    return layers


def predict(model, state):
    import numpy as np

    values = np.asarray(features(state), dtype=np.float32)
    for index, (weights, bias) in enumerate(model):
        values = weights @ values + bias
        if index < 2:
            values = np.maximum(0, values)
    steer = int(values[:3].argmax()) - 1
    pedal = int(values[3:].argmax()) - 1
    return steer, int(pedal > 0), int(pedal < 0)


class Session:
    """One native process per start. Caller owns close, including on early stop."""

    def __init__(self, seed=17, *, track=None, video_fd=None, show=False, cancel=None):
        self._cancel = cancel
        self.track = (
            track if track is not None else PRACTICE[(seed - 17) % len(PRACTICE)]
        )
        if not os.environ.get("DISPLAY"):
            raise ValueError("Dust Racing needs a display or Xvfb")
        engine = engine_path()
        self._tmp = tempfile.TemporaryDirectory()
        self._proc = None
        try:
            env = {
                k: os.environ[k]
                for k in (
                    "PATH",
                    "DISPLAY",
                    "XAUTHORITY",
                    "LD_LIBRARY_PATH",
                    "MESA_SHADER_CACHE_DIR",
                )
                if k in os.environ
            }
            env.update(
                HOME=self._tmp.name,
                TMPDIR=self._tmp.name,
                XDG_RUNTIME_DIR=self._tmp.name,
                LC_ALL="C",
                ALSOFT_DRIVERS="null",
                LIBGL_ALWAYS_SOFTWARE="1",
                LP_NUM_THREADS="1",
                DUST_TRACK=self.track,
                QT_QPA_PLATFORM="xcb",
                QT_SCALE_FACTOR="1",
            )
            if show:
                env["DUST_SHOW"] = "1"
            if video_fd is not None:
                env["DUST_VIDEO"] = str(video_fd)
            self._proc = subprocess.Popen(
                [str(engine), "--no-vsync"],
                cwd=engine.parent / "engine",
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                pass_fds=(video_fd,) if video_fd is not None else (),
                bufsize=0,
            )
            self._buf = b""
            xy = [float(v) for v in self._line(b"@R", 25)]
            if len(xy) < 6 or len(xy) % 2:
                raise ValueError("Invalid circuit")
            self._route = [list(pair) for pair in zip(xy[::2], xy[1::2])]
            self.state = self._read(None)
        except BaseException:
            self.close()
            raise

    def _line(self, prefix, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._cancel and self._cancel():
                raise RuntimeError("Session cancelled")
            if b"\n" not in self._buf:
                if not select.select([self._proc.stdout], [], [], 0.1)[0]:
                    continue
                data = os.read(self._proc.stdout.fileno(), 8192)
                if not data:
                    raise RuntimeError(f"Native game closed on {self.track}")
                self._buf += data
                if len(self._buf) > 65536:
                    raise ValueError("Oversized game response")
                continue
            line, self._buf = self._buf.split(b"\n", 1)
            if line.startswith(prefix + b" "):
                return line.split()[1:]
        raise RuntimeError("Timed out waiting for Dust Racing")

    def _read(self, old):
        t, x, y, a, v, i, off, lap = self._line(b"@D")
        angle, target, tick = float(a), int(i), int(t)
        if tick != (old["tick"] + 2 if old else 0) or not 0 <= target < len(
            self._route
        ):
            raise ValueError("Invalid game state")
        progress = old["progress"] if old else 0
        if old and old["target"] != target and (progress or old["target"] != 0):
            progress += 1
        return dict(
            track=self.track,
            route=self._route,
            tick=tick,
            x=float(x),
            y=float(y),
            angle=angle,
            yaw=delta(angle - old["angle"]) if old else 0,
            kmh=int(v),
            target=target,
            progress=len(self._route) if int(lap) else progress,
            offroad=bool(int(off)),
            lap=int(lap),
            done=bool(int(lap)) or tick >= LIMIT,
        )

    def step(self, steer, gas, brake):
        if self._proc is None or self.state["done"]:
            raise RuntimeError("Session finished")
        if (
            steer not in (-1, 0, 1)
            or gas not in (0, 1)
            or brake not in (0, 1)
            or (gas and brake)
        ):
            raise ValueError("Invalid car controls")
        self._proc.stdin.write(f"{int(steer)} {int(gas) - int(brake)}\n".encode())
        self.state = self._read(self.state)
        return self.state

    def close(self):
        p, self._proc = self._proc, None
        if p is not None:
            p.stdin.close()
            try:
                p.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            p.stdout.close()
        self._tmp.cleanup()
