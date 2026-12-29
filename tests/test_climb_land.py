"""Land where slopes make her climb, and the change that makes her listen to the way eyes."""

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
for _folder in (
    "outdoor_map",
    "rocky",
):  # climb_land uses the explorer from outdoor_map
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / _folder))
import climb_land as c  # noqa: E402
import climb_patch  # noqa: E402


def test_she_starts_on_open_ground_and_climbs_when_she_walks_into_a_slope():
    w = c.Climb(1205)
    assert not w.slope(w.start) and w.steep.any()
    ys, xs = np.nonzero(w.steep[300:1100, 300:1100])
    k = int(np.argmin(np.hypot(xs + 300 - w.pos[0], ys + 300 - w.pos[1])))
    d = np.array([xs[k] + 300, ys[k] + 300]) - w.pos
    for _ in range(600):
        w._t += 0.1
        w.walk(np.arctan2(d[0], -d[1]), 0.1)
        if w.climb:
            break
    assert w.climb and w.swim and w.climbs == 1
    foot = w.foot.copy()
    w.send("key", name="x")
    assert not w.climb and np.allclose(w.pos, foot)


def test_perfect_eyes_say_the_truth():
    w = c.Climb(1205)
    said = c.Told(w, 1.0, 0.0).advice(None)["ways"]
    for side, v in said.items():
        a = np.radians(w.cam + side)
        near = any(
            w.slope(w.pos + k * np.array([np.sin(a), -np.cos(a)]))
            for k in np.arange(1, c.SEES + 0.1)
        )
        assert v["says_closed"] == near


def test_the_change_fits_or_is_in_already():
    text = c.FILE.read_text(encoding="utf-8")
    if "def remembered(" not in text:
        text = climb_patch.changed(text)
    space = {"np": np}
    exec(text[text.index("def remembered(") : text.index("def run(a, cal")], space)
    remembered = space["remembered"]
    seen = [(np.array([0.0, 0.0]), 350.0, True)]
    assert remembered(seen, np.array([3.0, 3.0]), 0)
    assert not remembered(seen, np.array([3.0, 3.0]), 45)
    assert not remembered(seen, np.array([30.0, 0.0]), 0)
    assert not remembered(
        seen + [(np.array([1.0, 0.0]), 0.0, False)], np.array([0.0, 0.0]), 0
    )  # the newest counts


def test_every_change_still_finds_its_lines():
    for name in [*c.CHANGES, "look+scan"]:
        c.explorer(name)
