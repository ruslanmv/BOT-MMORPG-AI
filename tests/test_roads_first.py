"""Roads on the small map measured from finished runs (made-up runs, no game)."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [str(ROOT / "roads_first"), str(ROOT / "outdoor_map")]
import measure  # noqa: E402
import pretend  # noqa: E402
import recording  # noqa: E402

GRASS, ROAD = (30, 112, 100), (110, 160, 160)


def _map(across=None, wide=5):
    im = np.full((192, 192, 3), GRASS, np.uint8)
    if across is not None:
        im[96 + across : 96 + across + wide] = ROAD
    return im


def test_a_straight_road_is_measured():
    s = measure.road(_map(0))
    assert s["near"] < 3 and 120 < s["length"] < 170
    assert 4 < s["wide"] < 9 and s["straight"] > 0.9 and s["pieces"] == 1
    assert 38 < measure.road(_map(40))["near"] < 42
    assert measure.road(_map())["near"] is None
    w = pretend.World(3, rocks=0, lakes=0)
    w.im[:] = GRASS
    w.im[698:703] = ROAD
    assert measure.road(w.crop())["length"] > 120  # her arrow does not cut it in two


@pytest.mark.parametrize("late", [0.0, 3.4])
def test_a_run_is_counted_on_and_off_the_road(tmp_path, late):
    """She walks east on a road for 40 s (2 climbs), then 40 s over grass (4 climbs). The run's clock starts ``late`` seconds after the recording's."""
    w = pretend.World(3, rocks=0, lakes=0)
    w.im[:] = GRASS
    w.im[698:703, :780] = ROAD
    run, r = tmp_path / "explore-1228010203", np.random.default_rng(1)
    run.mkdir()
    cams, frames, rows = np.repeat(r.integers(0, 24, 30) * 15.0, 3), [], []
    for i in range(int(90 * 5)):
        t = i / 5
        w.pos = np.array([700 + 2 * min(t, 40), 700.0 if t < 40 else 760.0])
        w.cam = cams[int(t)]
        frames.append(recording.Frame(t, w.crop(), np.zeros((90, 160, 3), np.uint8)))
        if t >= late and i % 5 == 2 and t - late < 80:
            rows.append({"t": round(t - late, 1), "at": w.pos.tolist(), "squares": i // 10, "camera": w.cam})  # fmt: skip
    recording.save(run / "recording", frames, events={})
    (run / "steps.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
    for t in (10, 20, 50, 60, 65, 70):
        (run / f"not_walking_{int(t - late):04d}.jpg").write_bytes(b"")
    s = measure.one(run)
    assert abs(s["clock"] - late) < 0.7 and s["clock_sure"] > 0.6
    assert s["climbs"][0] == 2 and sum(s["climbs"][1:]) == 4
    assert abs(s["seconds"][0] - (40 - late)) < 4
    measure.total([s])
    assert measure.main([str(tmp_path), "--since", "1229", "--out", str(tmp_path / "o")]) == 0  # fmt: skip


def test_a_camera_that_never_turns_or_turns_in_a_circle_proves_no_clock(monkeypatch):
    monkeypatch.setattr(measure.ex, "heading", lambda c: c)
    still = [(i / 5, 90.0) for i in range(400)]
    rows = [{"t": float(t), "camera": 90.0} for t in range(60)]
    assert measure.lag(still, rows)[0] is None
    ring = [
        (i / 5, (i // 5 % 4) * 90.0) for i in range(400)
    ]  # the same again every four seconds
    rows = [{"t": float(t), "camera": (t % 4) * 90.0} for t in range(60)]
    assert measure.lag(ring, rows)[0] is None
