"""Buttons and pictures of a console lesson are put on one clock. Without a card or a controller."""

import importlib.util
from pathlib import Path

import numpy as np

FILE = Path(__file__).resolve().parents[1] / "devtools/windows_pc/drive_lesson.py"
spec = importlib.util.spec_from_file_location("drive_lesson", FILE)
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


def _pad(r2=0.0, left=(0.0, 0.0), held=()):
    return d.row({"left": left, "right": (0, 0), "l2": 0.0, "r2": r2, "held": list(held)})  # fmt: skip


def test_a_row_has_every_column_in_its_place():
    r = dict(zip(d.COLUMNS, _pad(0.7, (-0.5, 0.1), ["cross", "left"])))
    assert r["gas"] == 0.7 and r["brake"] == 0 and r["left_x"] == -0.5
    assert r["cross"] == r["left"] == 1 and r["circle"] == 0


def test_a_picture_gets_the_buttons_that_caused_it():
    pad_t = np.arange(0, 2, 0.004)
    pad = np.array([_pad(1.0 if t >= 1 else 0.0) for t in pad_t])
    gas = d.buttons_at([1.10, 1.16], pad_t, pad, 0.143)[:, d.COLUMNS.index("gas")]
    assert gas.tolist() == [0.0, 1.0]  # pressed at 1.0, seen from 1.143 on


def test_a_recording_with_a_hole_is_not_sound():
    t, pad_t = np.arange(0, 10, 1 / 30), np.arange(0, 10, 0.004)
    pad, light = np.array([_pad(0.5)] * len(pad_t)), np.full(len(t), 80)
    good = d.report(t, light, pad_t, pad, 0.143)
    assert good["recording_is_sound"] and good["gas_share"] == 1
    late = np.where(t > 5, t + 1, t)
    assert not d.report(late, light, pad_t, pad, 0.143)["recording_is_sound"]
    assert not d.report(t, light * 0, pad_t, pad, 0.143)["recording_is_sound"]  # black
