"""One private last-nine shot. Choose once, then play the native motion trace."""

from __future__ import annotations

import base64
import io
import time
from functools import lru_cache

from .. import foobillard_shots as game
from ..adapter import ActionSpec, AdapterError, GameAdapter, Observation

MAX_STEPS = 450
AIM_TICKS = 22
FRAME_SECONDS = 0.04


@lru_cache(maxsize=1)
def _probe(path, modified, size):
    # Small fixed practice fixture, independent of all scored layouts. Cache
    # only until the configured helper changes. No controls or teacher code.
    straight, angled = game.shoot([((-0.34 + 0j, 0j), 0), ((-0.34j, 0j), 0)])
    return straight.won and straight.pocket == 0 and not angled.won


def ready() -> bool:
    try:
        path = game.engine_path()
        stamp = path.stat()
        if not _probe(path, stamp.st_mtime_ns, stamp.st_size):
            return False
        import PIL.Image  # noqa: F401
    except (AdapterError, ImportError, OSError):
        return False
    return True


def make_policy(student_dict):
    from ..neural_ranker import NeuralRanker

    net = NeuralRanker(student_dict, actions=game.ACTIONS, features=game.FEATURES)

    def policy(obs):
        if obs.frame_id:
            return {}
        return {"strike": True, "pocket": net.predict(game.features(obs.info["table"]))}

    return policy


class FoobillardAdapter(GameAdapter):
    game_id = "foobillard"

    def reset(self, seed, challenge):
        self.table = game.layout("practice", seed)
        self.tick = 0
        self.choice = self.result = None
        self.stopped = False
        return self.observe()

    def observe(self):
        return Observation(self.tick, time.monotonic(), info={"table": self.table})

    def allowed_actions(self):
        return [ActionSpec("strike", boolean=True), ActionSpec("pocket", low=0, high=5)]

    def step(self, action):
        # The control loop sends a neutral action on every exit, even after errors.
        if getattr(self, "stopped", True) or self.done:
            return
        if not self.tick:
            if not action.get("strike"):
                return
            choice = int(action["pocket"])
            if choice != action["pocket"] or choice not in range(len(game.POCKETS)):
                raise AdapterError("Unknown pocket")
            self.choice = choice
            self.result = game.shoot([(self.table, self.choice)], trace=True)[0]
        self.tick += 1
        time.sleep(FRAME_SECONDS)

    @property
    def index(self):
        return max(0, self.tick - AIM_TICKS) * 2

    @property
    def done(self):
        return self.result is not None and self.index >= len(self.result.frames) - 1

    def live(self):
        result = self.result
        if result is None:
            return {}
        last = len(result.frames) - 1
        idx = min(self.index, last)
        return {
            "image": _image(
                result.frames,
                idx,
                self.choice,
                result.scratch,
                result.potted,
            )
        }

    def status(self):
        if not self.done:
            return {"done": False}
        if self.result.scratch:
            outcome = "Scratch! The cue ball went in."
        elif self.result.won:
            outcome = "Nine down!"
        elif not self.result.contact:
            outcome = "Missed the nine."
        else:
            outcome = "The nine stayed on the table."
        return dict(done=True, success=self.result.won, outcome=outcome, **self.live())

    def stop(self):
        self.stopped = True


# The app draws only coordinates returned by the local engine. No game assets.
_SCALE = 660


def _xy(p):
    return round(800 + p.imag * _SCALE), round(448 - p.real * _SCALE)


def _disc(draw, center, radius, fill, **kwargs):
    x, y = center
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill, **kwargs)


@lru_cache(maxsize=1)
def _felt():
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (1600, 896), "#0d1e26")
    d = ImageDraw.Draw(image)
    for pad, radius, color in (
        (14, 78, "#070f14"),
        (20, 72, "#ab8057"),
        (24, 68, "#613f30"),
        (31, 60, "#855941"),
        (59, 42, "#39271e"),
        (63, 38, "#145549"),
        (75, 28, "#0e483e"),
        (93, 20, "#107966"),
    ):
        d.rounded_rectangle(
            (pad, pad, 1599 - pad, 895 - pad), radius=radius, fill=color
        )
    for y in range(96, 801):
        light = 1 - abs(448 - y) / 353
        d.line((96, y, 1504, y), (15, 113 + int(21 * light), 96 + int(16 * light)))
    # Small inlaid sights along the rails.
    for sign in (-1, 1):
        for i in (-3, -2, -1, 1, 2, 3):
            _disc(d, (800 + i * 176, 448 + sign * 405), 5, "#f1d7a8")
        for i in (-1, 0, 1):
            _disc(d, (800 + sign * 755, 448 + 176 * i), 5, "#f1d7a8")
    for p in game.POCKETS:
        _disc(d, _xy(p), 41, "#392e26")
        _disc(d, _xy(p), 35, "#06161c")
    return image


def _visible_trail(frames, index, ball, sunk):
    # Pocket liners extend beyond the playing surface. Clip the trace of a
    # removed ball at the rail instead of drawing it rolling on the wood.
    trail = []
    for frame in frames[: index + 1]:
        p = frame[ball]
        if sunk and (abs(p.real) >= game.HALF_WIDTH or abs(p.imag) >= game.HALF_LENGTH):
            return trail, False
        trail.append(_xy(p))
    return trail, not (sunk and index == len(frames) - 1)


def _image(frames, index, choice, scratch, potted):
    from PIL import Image, ImageDraw

    image = _felt().copy()
    draw = ImageDraw.Draw(image)
    center = _xy(game.POCKETS[choice])
    _disc(draw, center, 47, None, outline="#f9da77", width=5)
    for ball, color in ((0, "#a4d5c9"), (1, "#e3cf83")):
        trail, visible = _visible_trail(frames, index, ball, (scratch, potted)[ball])
        if len(trail) > 1:
            draw.line(trail, fill=color, width=3)
        if not visible:
            continue
        x, y = trail[-1]
        _disc(draw, (x + 4, y + 6), 20, "#064a3e")
        _disc(draw, (x, y), 20, "#bdc9c4")
        _disc(draw, (x - 1, y - 2), 18, "#fffdf3")
        if ball:
            draw.rounded_rectangle(
                (x - 18, y - 12, x + 18, y + 12), radius=8, fill="#ffc340"
            )
            _disc(draw, (x, y), 11, "#fffee9")
            _disc(draw, (x, y - 3), 5, None, outline="#162531", width=3)
            draw.line(
                (x + 4, y - 4, x + 4, y + 3, x, y + 7, x - 3, y + 7),
                fill="#162531",
                width=3,
            )
        _disc(draw, (x - 7, y - 11), 4, "white")
    buf = io.BytesIO()
    image.resize((800, 448), getattr(Image, "Resampling", Image).LANCZOS).save(
        buf, "PNG"
    )
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
