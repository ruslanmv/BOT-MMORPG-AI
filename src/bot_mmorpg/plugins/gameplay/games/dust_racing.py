"""Private Dust Racing 2D time trial. Play sees the same state as the driver."""

from __future__ import annotations

import base64
import io
import math
import os
import threading
import time
from functools import lru_cache

from ..adapter import ActionSpec, AdapterError, GameAdapter, Observation

MAX_STEPS = 2700  # 90 seconds of game time, two physics ticks per decision
HZ = 60


def make_policy(student):
    from PIL import Image, ImageDraw, ImageFont  # noqa: F401

    from .. import dust_driver

    if not os.environ.get("DISPLAY"):
        raise ValueError("Dust Racing 2D needs a display or Xvfb")
    dust_driver.engine_path()
    model = dust_driver.load_model(student)

    def policy(obs):
        steer, gas, brake = dust_driver.predict(model, obs.info)
        return dict(drive=True, steer=steer, gas=gas, brake=brake)

    return policy


class DustAdapter(GameAdapter):
    game_id = "dust_racing"

    def __init__(self):
        super().__init__()
        self.session = self.state = None
        self.cancelled = threading.Event()

    def request_cancel(self):
        self.cancelled.set()

    def reset(self, seed, challenge):
        from .. import dust_driver

        self.stop()
        if self.cancelled.is_set():
            raise AdapterError("Cancelled")
        try:
            self.session = dust_driver.Session(
                seed,
                show=os.environ.get("BOTMMO_DUST_HEADLESS") != "1",
                cancel=self.cancelled.is_set,
            )
        except RuntimeError as exc:
            raise AdapterError(str(exc)) from exc
        self.state = dict(self.session.state)
        self.started = time.monotonic()
        return self.observe()

    def observe(self):
        return Observation(self.state["tick"], time.monotonic(), info=self.state)

    def allowed_actions(self):
        return [
            ActionSpec("drive", boolean=True),
            ActionSpec("steer"),
            ActionSpec("gas", low=0),
            ActionSpec("brake", low=0),
        ]

    def step(self, action):
        # The release action must not accidentally advance the native simulation.
        session = self.session
        if session is None or not action.get("drive") or self.state["done"]:
            return
        try:
            state = session.step(action["steer"], action["gas"], action["brake"])
        except RuntimeError as exc:
            raise AdapterError(str(exc)) from exc
        self.state = dict(state)
        # Match the game clock. Never let a slow start delay Stop.
        delay = self.started + state["tick"] / HZ - time.monotonic()
        if delay > 0:
            self.cancelled.wait(min(delay, 2 / HZ))

    def stop(self):
        session, self.session = self.session, None
        if session is not None:
            session.close()

    def live(self):
        # Only draw on UI requests, off the driving thread.
        state = self.state
        return _display(state) if state else {}

    def status(self):
        state = self.state
        if not state or not state["done"]:
            return {"done": False}
        success = state["lap"] == 1
        info = _display(state)
        summary = "Lap complete" if success else "Lap unfinished"
        return dict(
            done=True,
            success=success,
            outcome=f"{summary} · {info['track']} · {info['seconds']:.2f} s",
            **info,
        )


def _display(state):
    track = state["track"].replace("_", " ").title()
    progress = state["progress"]
    total = len(state["route"])
    seconds = round(state["tick"] / HZ, 2)
    image = render(state)
    data = io.BytesIO()
    image.save(data, "PNG", compress_level=1)
    return dict(
        image="data:image/png;base64,"
        + base64.b64encode(data.getvalue()).decode("ascii"),
        track=track,
        tick=state["tick"],
        seconds=seconds,
        progress=progress,
        checkpoints=total,
        progress_label=f"{track} · {progress} of {total} checkpoints",
    )


@lru_cache(maxsize=6)
def _font(size):
    from PIL import ImageFont

    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def render(state):
    """Live telemetry map. Draw the supplied checkpoints and the actual car pose."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (880, 456), "#0d1728")
    draw = ImageDraw.Draw(image)
    route = state["route"]
    xs, ys = zip(*route)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    scale = min(496 / max(1, max(xs) - min(xs)), 352 / max(1, max(ys) - min(ys)))

    def point(x, y):
        return (round(292 + (x - cx) * scale), round(228 - (y - cy) * scale))

    path = [point(x, y) for x, y in route]
    path.append(path[0])
    for width, color in ((32, "#7286a4"), (28, "#26384d")):
        draw.line(path, fill=color, width=width, joint="curve")
    draw.line(path[: state["progress"] + 1], fill="#4bebcd", width=5, joint="curve")
    for x, y in path[:-1]:
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill="#e1ebff")
    x, y = path[0]
    for i in range(4):
        for j in range(4):
            a, b = x + 5 * i - 10, y + 5 * j - 10
            draw.rectangle(
                (a, b, a + 4, b + 4), fill="white" if (i + j) % 2 else "black"
            )
    x, y = point(state["x"], state["y"])
    angle = math.radians(state["angle"])
    dx, dy = math.cos(angle), -math.sin(angle)
    car = [
        (x + dx * a - dy * b, y + dy * a + dx * b)
        for a, b in [(20, 0), (-13, 13), (-7, 0), (-13, -13)]
    ]
    draw.polygon(car, fill="#ffd158", outline="#0a1121", width=2)
    draw.rounded_rectangle((584, 20, 860, 436), radius=20, fill="#182842")
    speed = state["kmh"]
    warning = state["offroad"]
    for y, label, size, color in (
        (54, "LAP MAP" if state["done"] else "LIVE MAP", 22, "#4bebcd"),
        (121, f"{speed} km/h", 42, "#ffffff"),
        (
            190,
            "OFF ROAD" if warning else "ON TRACK",
            21,
            "#ff9866" if warning else "#9cb6d2",
        ),
        (278, "LAP TIME", 22, "#9cb6d2"),
        (320, f"{state['tick'] / HZ:.2f} s", 42, "#ffffff"),
    ):
        draw.text((611, y), label, font=_font(size), fill=color)
    return image
