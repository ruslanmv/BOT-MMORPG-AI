"""Teleporting only to quiet places: in doubt the answer is no."""

import random
import sys
from pathlib import Path

import numpy as np
import pytest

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


def test_asking_another_environment_says_no_when_anything_is_wrong(tmp_path):
    img = np.zeros((720, 1280, 3), np.uint8)
    assert p.outside(tmp_path / "no-python")(img) is False
    assert p.outside(sys.executable)(None) is False


@pytest.mark.parametrize("says,want", [("True", True), ("False", False), ("", False)])
def test_asking_another_environment_passes_the_answer_on(monkeypatch, says, want):
    import subprocess

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 0, f"- {says}\n".encode()),
    )
    assert p.outside("python")(np.zeros((720, 1280, 3), np.uint8)) is want


def test_names_on_the_map_behind_the_panel_do_not_count():
    """Read on the PC in the night of 2026-12-28: the place line was right, and the map's own names made it a "no"."""
    seen = ["Statues of The Seven -", "X", "Anemo", "lLak", "Starfell Lake,Mondstadt", "Woods", "Windrise", "Teleport"]  # fmt: skip
    assert p.safe_lines(seen)
    assert p.safe_lines(
        [*seen, "Stormterror's Lair"]
    )  # a name on the map beside the panel
    for line in ("WindwailHighland,Mondstadt", "Stormterror's Lair, Mondstadt", "Dihua Marsh,Liyue", "Somewhere New,Mondstadt", "Windrise,Liyue"):  # fmt: skip
        assert not p.safe_lines([line if "Starfell" in t else t for t in seen]), line
        assert not p.safe_lines([*seen, line]), line
    # no place line was read: names on the map alone are never enough when there are two, or a bad one
    assert not p.safe_lines(["200/200", "Stormbearer Point", "housandWinds"])
    assert not p.safe_lines(["Statues of The Seven -", "Windrise", "Starfell Lake"])


def test_a_region_alone_is_only_near(monkeypatch):
    # tried once, she was hit at once: no longer on the list
    assert p.safe_lines(["Teleport Waypoint", "Starfell Valley,Mondstadt"]) is False
    monkeypatch.setattr(p, "BESIDE", ("Starfell Valley",))
    assert p.safe_lines(["Teleport Waypoint", "Starfell Valley,Mondstadt"]) == "near"  # fmt: skip
    assert p.safe_lines(["Windwail Highland,Mondstadt"]) is False
    assert p.safe_lines(["Starfell Lake,Mondstadt", "Woods"]) is True
    assert p.safe_lines(["Starfell Valley"]) is False  # a name on the map itself
    assert p.safe_lines(["Starfell Valley,Mondstadt", "Cape Oath,Mondstadt"]) is False  # fmt: skip
