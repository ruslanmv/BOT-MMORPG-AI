"""One called shot against four balls. The neural ranker picks all three controls."""

from __future__ import annotations

import base64
import io
import time
from functools import lru_cache

from .. import foobillard_multi_shots as game
from ..adapter import ActionSpec, AdapterError
from ..foobillard_shots import DIAMETER
from . import foobillard as table

MAX_STEPS = table.MAX_STEPS
POCKET_NAMES = (
    "Top middle",
    "Bottom middle",
    "Top right",
    "Bottom right",
    "Bottom left",
    "Top left",
)
POWER_NAMES = ("Soft", "Medium", "Firm")


@lru_cache(maxsize=1)
def _probe(path, modified, size):
    fixture = (-0.34 + 0j, 0j, 0.3 + 0.8j, 0.3 - 0.8j, -0.25 - 0.8j)
    result = game.shoot([(fixture, 1)], trace=True)[0]
    return (
        result.won and result.pockets == (-1, 0, -1, -1, -1) and len(result.frames) > 1
    )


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
        return {"strike": True, "shot": net.predict(game.features(obs.info["table"]))}

    return policy


class FoobillardAdapter(table.FoobillardAdapter):
    def reset(self, seed, challenge):
        self.table = game.layout("practice", seed)
        self.tick = 0
        self.choice = self.result = None
        self.stopped = False
        return self.observe()

    def allowed_actions(self):
        return [
            ActionSpec("strike", boolean=True),
            ActionSpec("shot", low=0, high=len(game.ACTIONS) - 1),
        ]

    def step(self, action):
        if getattr(self, "stopped", True) or self.done:
            return
        if not self.tick:
            if not action.get("strike"):
                return
            choice = int(action["shot"])
            if choice != action["shot"] or choice not in range(len(game.ACTIONS)):
                raise AdapterError("Unknown called shot")
            self.choice = choice
            self.result = game.shoot([(self.table, choice)], trace=True)[0]
        self.tick += 1
        time.sleep(table.FRAME_SECONDS)

    def live(self):
        result = self.result
        if result is None:
            return {}
        index = min(self.index, len(result.frames) - 1)
        image = render(result, index, self.choice)
        buf = io.BytesIO()
        image.save(buf, "PNG")
        return {
            "image": "data:image/png;base64,"
            + base64.b64encode(buf.getvalue()).decode("ascii")
        }

    def status(self):
        if not self.done:
            return {"done": False}
        result = self.result
        target, pocket, power = game.decode(self.choice)
        if -2 in result.pockets:
            number = game.BALLS[result.pockets.index(-2)]
            ball = f"Ball {number}" if number else "The cue ball"
            outcome = f"Foul! {ball} flew off the table."
        elif result.scratch:
            outcome = "Scratch! The cue ball went in."
        elif result.won:
            outcome = f"Ball {target} in the {POCKET_NAMES[pocket].lower()} pocket!"
        elif any(p != -1 for p in result.pockets[3:]):
            outcome = "Foul! A blocker left the table."
        elif result.first != target:
            outcome = f"Missed ball {target} on first contact."
        elif result.pockets[target] == -1:
            outcome = f"Ball {target} stayed on the table."
        elif result.pockets[target] != pocket:
            outcome = f"Ball {target} missed the called pocket."
        else:
            outcome = "Foul. The shot didn’t count."
        return dict(
            done=True,
            success=result.won,
            outcome=outcome,
            target=target,
            pocket=pocket,
            power=power,
            **self.live(),
        )


# Amber, blue, purple, black. All positions are from the local engine.
COLORS = {0: "#fffdf2", 1: "#ffcb28", 2: "#2673ff", 4: "#b55af6", 8: "#23243a"}
GOLD = "#ffe586"


@lru_cache(maxsize=8)
def _font(size):
    from PIL import ImageFont

    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Older Pillow
        return ImageFont.load_default()


def _text(draw, center, text, size, color="#f0faf9"):
    font = _font(size)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    x, y = center
    draw.text(
        (x - (right + left) // 2, y - (bottom + top) // 2), text, color, font=font
    )


def _ball(draw, xy, number):
    x, y = xy
    table._disc(draw, (x + 4, y + 6), 20, "#073734")
    table._disc(draw, xy, 20, "#161f34" if number else "#b8d3d2")
    table._disc(draw, (x - 1, y - 1), 18, COLORS[number])
    if number:
        table._disc(draw, xy, 12, "#fffef5")
        _text(draw, xy, str(number), 21, "#07192a")
    table._disc(draw, (x - 10, y - 11), 3, "white")


def _hud(draw, target, pocket, power):
    y = 944
    for x in (454, 1086):
        draw.line((x, y - 24, x, y + 24), "#345361", width=2)
    for x, label in ((140, "BALL"), (600, "POCKET"), (1210, "POWER")):
        _text(draw, (x, y), label, 30, "#9dbbc4")
    table._disc(draw, (270, y), 32, COLORS[target])
    table._disc(draw, (270, y), 22, "#fffdf8")
    _text(draw, (270, y), str(target), 34, "#081624")
    _text(draw, (864, y), POCKET_NAMES[pocket], 36)
    strength = game.POWERS.index(power)
    for i in range(3):
        x = 1300 + 26 * i
        draw.rounded_rectangle(
            (x, y - 16, x + 19, y + 16), 5, GOLD if i <= strength else "#355563"
        )
    _text(draw, (1484, y), POWER_NAMES[strength], 34)


def _dash(draw, start, end, color):
    length = max(1, round(abs(end - start) * table._SCALE))
    delta = (end - start) / length
    for i in range(0, length, 29):
        draw.line(
            (
                table._xy(start + i * delta),
                table._xy(start + min(i + 15, length) * delta),
            ),
            fill=color,
            width=4,
        )


def render(result, index, choice, *, width=800):
    """Render a native trace sample. Dashed intended paths appear only before the strike."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (1600, 992), "#0d1e26")
    image.paste(table._felt())
    draw = ImageDraw.Draw(image)
    target, pocket, power = game.decode(choice)
    called = game.POCKETS[pocket]
    table._disc(draw, table._xy(called), 47, None, outline=GOLD, width=6)
    if index == 0:
        cue, ball = result.frames[0][0], result.frames[0][target]
        path = called - ball
        ghost = ball - DIAMETER * path / abs(path)
        _dash(draw, cue, ghost, "#e1fbfe")
        _dash(draw, ball, called, GOLD)
        table._disc(draw, table._xy(ghost), 19, None, outline="#e1fbfe", width=3)
    balls = []
    for i, number in enumerate(game.BALLS):
        trail, visible = table._visible_trail(
            result.frames, index, i, result.pockets[i] != -1
        )
        if len(trail) > 1:
            draw.line(
                trail,
                fill=GOLD if i == target else "#a5d6cc",
                width=4 if i == target else 3,
            )
        if visible:
            if i == target:
                table._disc(draw, trail[-1], 30, None, outline=GOLD, width=4)
            balls.append((trail[-1], number))
    for pos, number in balls:
        _ball(draw, pos, number)
    _hud(draw, target, pocket, power)
    if width == image.width:
        return image
    return image.resize(
        (width, round(width * 0.62)), getattr(Image, "Resampling", Image).LANCZOS
    )
