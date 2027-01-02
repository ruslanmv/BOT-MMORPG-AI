"""One decision per native tick. No training code or scripted actions in Play."""

import hashlib
import math
import os
from pathlib import Path
import select
import subprocess
import time

import numpy as np

PRACTICE = ("reduced", "hyp014", "axji-0-2")
MAX_TICKS = 13500
FIELDS = (
    "ball dx",
    "absolute dx",
    "home dx",
    "intercept dx",
    "near intercept",
    "near ball",
    "ball vx",
    "ball vy",
    "flight time",
    "serving",
    "rally",
    "self height",
    "distance from centre",
    "distance from net",
    "ball to net",
    "vertical speed",
    "our touches",
    "forecast on our side",
    "ball height",
    "short range home dx",
    "player above floor",
    "low approach distance",
    "high approach distance",
    "high approach time",
    "horizontal set speed",
    "horizontal set origin error",
    "high contact relative to net",
    "low approach horizontal velocity",
    "low approach horizontal separation",
    "height above baseline",
    "first touch available",
    "time to apex",
    "high contact forecourt",
)
ASSETS = "615d2ca86917e5077b57ce7c35eae9ff0c256592dd1dac825952cca91689aa61"


def engine_path():
    path = Path(os.environ.get("BOTMMO_BLOBBY_ENGINE", ""))
    if (
        not path.is_absolute()
        or path.is_symlink()
        or path.name != "blobby-play"
        or not path.is_file()
        or not os.access(path, os.X_OK)
    ):
        raise ValueError("Configure a local Blobby Volley 2 build first")
    return path


def checked_engine():
    p = engine_path()
    manifest = p.with_name("assets.sha256")
    if (
        hashlib.sha256(p.read_bytes()).hexdigest()
        != "02c3acad540275109e6ad6ebfe16b95c63f631dc98790f75915920ce1d615ece"
        or hashlib.sha256(manifest.read_bytes()).hexdigest() != ASSETS
    ):
        raise ValueError("Unexpected Blobby Volley 2 build")
    for line in manifest.read_text().splitlines():
        digest, name = line.split("  ")
        if (
            hashlib.sha256((p.parent / "engine/data" / name).read_bytes()).hexdigest()
            != digest
        ):
            raise ValueError("Unexpected stock rules or opponent")
    return p


def ready():
    from . import volley_render

    checked_engine()
    volley_render.ready()


def render(state):
    from . import volley_render

    return volley_render.render(state)


class Session:
    @staticmethod
    def _checked_engine():
        return checked_engine()

    def __init__(
        self,
        seed,
        cancel=None,
        *,
        opponent=None,
        player=0,
        server=0,
        delay=18,
        points=3,
    ):
        if opponent is None:
            seed = 17 + (int(seed) - 17) % 83
            opponent = PRACTICE[(seed - 15) % 3]
        self.player = player
        self.opponent = opponent
        self.points = points
        self.limit = 75 * 900 if points == 15 else MAX_TICKS
        self.cancel = cancel
        self.tick = 0
        path = self._checked_engine()
        self.process = subprocess.Popen(
            [
                path,
                opponent,
                str(player),
                str(seed),
                str(points),
                str(server),
                str(delay),
            ],
            cwd=path.parent,
            env={"LC_ALL": "C"},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        try:
            self.state = self._read()
        except BaseException:
            self.close()
            raise

    def _read(self):
        pipe = self.process.stdout
        end = time.monotonic() + 3
        while not select.select([pipe], [], [], 0.05)[0]:
            if (self.cancel and self.cancel()) or time.monotonic() >= end:
                raise RuntimeError("Blobby Volley 2 stopped responding")
        line = pipe.readline(1024)
        raw = tuple(map(float, line.split()))
        if len(raw) != 24 or raw[0] != self.tick or not all(map(math.isfinite, raw)):
            raise RuntimeError("Invalid native observation")
        winner = raw[20]
        timeout = winner == -1 and self.tick >= self.limit
        return dict(
            raw=raw,
            tick=self.tick,
            done=timeout or winner != -1,
            won=winner == self.player,
            timeout=timeout,
            score=int(raw[13 + self.player]),
            rival=int(raw[14 - self.player]),
            opponent=self.opponent,
            side=("left", "right")[self.player],
            points=self.points,
        )

    def step(self, move, jump):
        if self.state["done"] or move not in (-1, 0, 1) or jump not in (0, 1):
            raise ValueError("Invalid action")
        mask = (1 if move < 0 else 2 if move > 0 else 0) + 4 * jump
        self.process.stdin.write(bytes([48 + mask, 10]))
        self.process.stdin.flush()
        self.tick += 1
        self.state = self._read()
        return self.state

    def close(self):
        proc = self.process
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        proc.stdin.close()
        proc.stdout.close()


def situation(state):
    """Reflect the right court and forecast one free-flight ground approach."""
    raw = state["raw"]
    right = state["side"] == "right"
    x, y = raw[5:7] if right else raw[1:3]
    bx, by, vx, vy = raw[9:13]
    if right:
        x, bx, vx = 800 - x, 800 - bx, -vx
    live = bool(raw[18] and not raw[19])
    serve = not raw[18] and not raw[19] and raw[15] == right
    t = max(0, (math.sqrt(max(0, vy * vy + 0.574 * (383 - by))) - vy) / 0.287)
    # Fold out-of-bounds flight back into the 737px between the two rails.
    landing = 768.5 - abs((bx + vx * t - 31.5) % 1474 - 737)
    return x, y, bx, by, vx, vy, t, landing, serve, live


def approaches(bx, by, vx, vy):
    # A tick-rounded low contact and an upper contact near jump apex.
    low = math.ceil((math.sqrt(max(0, vy * vy + 0.574 * (381 - by))) - vy) / 0.287)
    at_floor = 768.5 - abs((bx + vx * low - 31.5) % 1474 - 737)
    high = (math.sqrt(max(0, vy * vy + 0.574 * (175 - by))) - vy) / 0.287
    return at_floor, bx + vx * high, high


def features(state):
    x, y, bx, by, vx, vy, t, landing, serve, live = situation(state)
    raw = state["raw"]
    low, high, when = approaches(bx, by, vx, vy)
    return (
        (bx - x) / 200,
        abs(bx - x) / 200,
        (200 - x) / 200,
        (landing - x) / 200,
        max(-2, min(2, (landing - x) / 25)),
        max(-2, min(2, (bx - x) / 25)),
        vx / 13,
        vy / 13,
        t / 80,
        float(serve),
        float(live),
        (455.5 - y) / 250,
        (x - 200) / 50,
        (360 - x) / 32,
        (400 - bx) / 45,
        raw[4 if state["side"] == "left" else 8] / 15,
        raw[16 if state["side"] == "left" else 17],
        float(landing < 400),
        (300.5 - by) / 200,
        max(-2, min(2, (200 - x) / 9)),
        min(2, (455.5 - y) / 20),
        max(-2, min(2, (low - x) / 16)),
        max(-2, min(2, (high - x) / 45)),
        when / 40,
        min(2, abs(vx - 2.45)),
        min(2, abs(bx - 200 - (vy + 12.89) / 0.287 * vx) / 25),
        max(-2, min(2, (high - 400) / 50)),
        max(-2, min(2, vx / 3)),
        max(-2, min(2, (low - x) / 6)),
        (455.5 - y) / 50,
        float(raw[16 if state["side"] == "left" else 17] == 0),
        max(-2, min(2, vy / 2)),
        float(135 < high < 390),
    )


SHAPES = ((len(FIELDS), 64), (64,), (64, 64), (64,), (64, 5), (5,))


def load_model(student):
    if student.get("schema") != "blobby-volley.mlp.v1" or student.get(
        "features"
    ) != list(FIELDS):
        raise ValueError("Invalid volley policy")
    layers = tuple(np.array(a, dtype=np.float32) for a in student["layers"])
    if tuple(a.shape for a in layers) != SHAPES or any(
        not np.isfinite(a).all() or np.max(np.abs(a)) > 100 for a in layers
    ):
        raise ValueError("Invalid volley parameters")
    return layers


def predict(model, state):
    a, b, c, d, e, f = model
    x = np.asarray(features(state), dtype=np.float32)
    y = np.maximum(x @ a + b, 0)
    logits = np.maximum(y @ c + d, 0) @ e + f
    direction = int(logits[:3].argmax()) - 1
    return (-direction if state["side"] == "right" else direction), int(
        logits[4] > logits[3]
    )
