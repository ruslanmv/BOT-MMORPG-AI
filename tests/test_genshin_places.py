"""Teleporting only to quiet places: in doubt the answer is no."""

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "genshin_finder"))
import places as p  # noqa: E402


def test_every_quiet_place_is_allowed_and_no_other():
    for n in p.QUIET:
        assert p.safe_place(n) and p.safe_place(f"{n}, Mondstadt"), n
        assert p.safe_place(f"{n} Mondstadt"), n  # the comma was not read
    for n in p.OTHER:
        assert not p.safe_place(n) and not p.safe_place(f"{n}, Mondstadt"), n


def test_doubt_is_no():
    for t in ("", "Mondstadt", "Teleport Waypoint", "Liyue Harbor, Liyue", "Wind", "Windr", "rise, Mondstadt", "???", None, 7):  # fmt: skip
        assert not p.safe_place(t), t


def test_reading_mistakes_never_make_a_dangerous_place_quiet():
    dice, right, n = random.Random(3), 0, 0
    for _ in range(4000):
        name = dice.choice(p.QUIET + p.OTHER)
        t = list(f"{name}, Mondstadt")
        for _ in range(dice.choice((1, 1, 2, 3, 5))):
            i = dice.randrange(len(t))
            t[i] = dice.choice(("", " ", dice.choice("abcdefghijklmnopqrstuvwxyz,'1l0")))  # fmt: skip
        got = p.safe_place("".join(t))
        if name in p.OTHER:
            assert not got, (name, "".join(t))
        else:
            n += 1
            right += got
    assert right > 0.5 * n  # useful all the same


def test_the_whole_panel():
    assert p.safe_lines(["Teleport Waypoint", "Windrise, Mondstadt", "Teleport"])
    assert not p.safe_lines(["Teleport Waypoint", "Stormterror's Lair, Mondstadt"])
    assert not p.safe_lines(["Windrise, Mondstadt", "Wolvendom, Mondstadt"])
    assert not p.safe_lines(["Windrise", "near Stormterror's Lair in the north"])
    assert not p.safe_lines(["Teleport Waypoint"])
    assert not p.safe_lines(None)


def test_the_picture_side_asks_the_reader_and_says_no_when_it_fails():
    import numpy as np

    img, seen = np.zeros((720, 1280, 3), np.uint8), []

    def read(crop):
        seen.append(crop.shape)
        return ["Statue of The Seven", "Windrise, Mondstadt"]

    def broken(_):
        raise RuntimeError("no reader")

    assert p.safe_panel(img, read) and p.safe_panel(np.zeros((1080, 1920, 3), np.uint8), read)  # fmt: skip
    assert seen == [(1080, 660, 3), (1080, 660, 3)]
    assert not p.safe_panel(img, None) and not p.safe_panel(img, broken)
    assert not p.safe_panel(img, lambda _: None) and not p.safe_panel(None, read)
    assert not p.safe_panel(img, read, where=(1280, 0, 1280, 720))
