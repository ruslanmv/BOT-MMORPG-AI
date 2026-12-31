"""Small synthetic roads and telemetry, no game downloads or stage data needed."""

import json
import math

import pytest

from devtools.trigger_rally import fetch, smoke, teacher


def test_astar_rejects_corner_cutting_and_off_grid_goals():
    def road(x, y):
        return (x, y) in {(0, 0), (1, 1)}

    with pytest.raises(ValueError, match="continuous"):
        smoke.search((0, 0), (1, 1), 1, road)
    with pytest.raises(ValueError, match="grid"):
        smoke.search((0, 0), (1, 0.3), 1, road)
    with pytest.raises(ValueError, match="outside"):
        smoke.search((0, 0), (2, 1), 1, road)


def test_astar_goes_around_barrier_and_preserves_checkpoint_order():
    cells = bytearray([255] * 25)
    cells[2 * 5 + 2] = 0

    def road(x, y):
        return 0 <= x < 5 and 0 <= y < 5 and cells[y * 5 + x] == 255

    start, end = (0, 80), (160, 80)
    route = smoke.search(start, end, 40, road)
    assert route == smoke.search(start, end, 40, road)
    assert smoke.evaluate(route, [end], cells, 5, 200)["offroad_samples"] == 0
    direct = smoke.evaluate([start, end], [end, start], cells, 5, 200)
    assert direct["offroad_samples"] > 0
    assert direct["checkpoints_after_start"] == 1


def test_spawn_does_not_count_as_driving(monkeypatch):
    start, end = (0, -80), (160, -80)
    cells = bytes([255] * 25)
    monkeypatch.setattr(smoke, "read", lambda: (start, [start, end], 5, cells, 200))
    summary = smoke.smoke()
    assert summary["mandatory"] == 2 and summary["credited_at_spawn"] == 1
    assert summary["road"]["checkpoints_after_start"] == 1
    # A perfectly straight road supplies no evidence that planning helped.
    assert not summary["planned_route_pass"]


def test_driving_commands_are_bounded_and_no_steer_keeps_speed_controller():
    state = (0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    route = [(0, 0), (20, 20)]
    _, (turn, gas, brake) = teacher.action(route, 0, state)
    assert -1 <= turn < 0 and gas == 1 and brake == 0
    assert teacher.action(route, 0, state, steer=False)[1] == (0, gas, brake)
    fast = (*state[:5], 30, 0, 100, 1, 0)
    assert teacher.action(route, 0, fast)[1] == (-1, 0, 1)
    with pytest.raises(ValueError, match="finite"):
        teacher.action(route, 0, (math.nan, *state[1:]))


@pytest.mark.parametrize("failure", ["reset", "penalty", "gate", "repeat", "control"])
def test_scripted_probe_rejects_incomplete_or_unconvincing_drives(monkeypatch, failure):
    goals = [(0, 0)] * 4
    monkeypatch.setattr(
        teacher, "course", lambda: ([(444, -300)], [], goals, 1, b"", 0, 0)
    )
    good = dict(times=[10, 20, 30, 40], reset=False, adjusted_s=40)
    bad = dict(good, times=good["times"][:-1])
    run = dict(good)
    if failure == "reset":
        run["reset"] = True
    if failure == "penalty":
        run["adjusted_s"] = 85.1
    if failure == "gate":
        run = bad
    results = iter(
        [
            run,
            bad if failure == "repeat" else run,
            good if failure == "control" else bad,
        ]
    )
    monkeypatch.setattr(teacher, "drive", lambda *args, **kwargs: next(results))
    assert not teacher.compare()["ok"]


def test_private_assets_cannot_escape_or_silently_change(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "ROOT", tmp_path.resolve())
    with pytest.raises(ValueError):
        fetch.write("../outside", b"invalid")
    fetch.write("warmup/r.png", b"wrong")
    with pytest.raises(FileExistsError):
        fetch.write("warmup/r.png", b"replacement")
    with pytest.raises(ValueError, match="Modified"):
        fetch.verify_asset("warmup/r.png")
    monkeypatch.delenv("BOTMMO_DEV", raising=False)
    with pytest.raises(SystemExit):
        fetch.require_dev()


def test_local_build_has_pinned_inputs_without_any_download():
    packages = json.loads((fetch.HERE / "packages.json").read_text())
    assert {"libtinyxml2-dev", "libtinyxml2-11", "libsdl2-dev"} <= packages.keys()
    for path, digest in packages.values():
        assert path.startswith("pool/main/") and path.endswith("_amd64.deb")
        assert len(bytes.fromhex(digest)) == 32
