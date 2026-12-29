"""Offline geometry, frame pairing and Luanti-compatible labels. No server needed."""

import io
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_obstacles")
)
import veloren_ground as vg  # noqa: E402
import picture_env as pe  # noqa: E402

POS = (0.5, 0.5, 0.0)


def terrain():
    grid = np.full((vg.SIDE,) * 3, b".", dtype="S1")
    grid[: vg.R] = b"#"
    return grid


def ways(grid, heading=0, pos=POS):
    return vg.Ground(POS, grid.tobytes().decode()).answers(pos, heading)


def test_directions_and_earliest_contact_after_turn():
    g = terrain()
    r = vg.R
    g[r : r + 2, r + 2 :, :r] = b"#"
    g[r - 4 : r, r + 2 :, r + 1 :] = b"."
    rows = ways(g)
    assert [(w["rel"], w["label"]) for w in rows] == [
        (-45, "wall"),
        (0, "open"),
        (45, "edge"),
    ]
    assert ways(g, math.pi / 4)[1]["label"] == "edge"
    assert ways(g, -math.pi / 4)[1]["label"] == "wall"


@pytest.mark.parametrize("depth,kind", [(3, "open"), (4, "edge")])
def test_depth_is_one_step_not_total_descent(depth, kind):
    g, r = terrain(), vg.R
    g[r - depth : r, r + 2 :, :] = b"."
    assert ways(g)[1]["label"] == kind
    for i in range(1, 7):
        g[r - i : r, r + i, :] = b"."
    assert ways(g)[1]["label"] == "open"


@pytest.mark.parametrize("block", ["~", "?"])
def test_wet_or_unknown_is_never_an_open_way(block):
    g, r = terrain(), vg.R
    g[r - 1, r + 2 :, r] = block
    assert 0 not in {row["rel"] for row in ways(g)}
    assert not ways(g, pos=(0.5, 0.5, 0.4))


def test_side_of_body_low_ceiling_and_distance_cutoff():
    g, r = terrain(), vg.R
    g[r, r + 3 :, r + 1] = b"#"  # can step up
    pos = (0.85, 0.5, 0.0)
    assert ways(g, pos=pos)[1]["label"] == "open"
    g[r + 2, r + 3, r + 1] = b"#"
    assert ways(g, pos=pos)[1]["label"] == "wall"
    g = terrain()
    g[r : r + 2, r + 5 :, :] = b"#"
    assert 0 not in {row["rel"] for row in ways(g)}


def test_pilot_record_is_self_contained():
    grid = terrain().tobytes().decode()
    data = bytes(256 * 448 * 3)
    msg = dict(
        t="frame",
        tick=67,
        bytes=len(data),
        pos=POS,
        teacher=None,
        dead=False,
        vel=[0, 0, 0],
        fwd=[1, 0],
        ground=grid,
    )
    f = pe.read_frame(io.BytesIO(json.dumps(msg).encode() + b"\n" + data))
    assert f.picture.shape == (256, 448, 3) and f.ground == grid
    assert f.heading == pytest.approx(math.pi / 2)
    with pytest.raises(ValueError):
        vg.Ground(POS, grid[:-1])


def test_collector_rechecks_terrain_after_placement(tmp_path, monkeypatch):
    frame = SimpleNamespace(
        pos=POS,
        heading=0,
        dead=False,
        speed=0,
        ground=terrain().tobytes().decode(),
        picture=np.random.default_rng(42).integers(
            0, 255, (256, 448, 3), dtype=np.uint8
        ),
    )
    g, r = terrain(), vg.R
    g[r : r + 2, r + 3 :, :] = b"#"
    frames = iter(
        [SimpleNamespace(**vars(frame), tick=i) for i in (0, 1, 2)]
        + [
            SimpleNamespace(**(vars(frame) | dict(ground=g.tobytes().decode())), tick=i)
            for i in (3, 4)
        ]
    )
    window = SimpleNamespace(next=lambda _: next(frames), send=lambda **k: None)
    monkeypatch.setattr(vg, "candidates", lambda f, r: [(POS, 0)])
    vg.collect(window, tmp_path, 1, None)
    rows = [
        json.loads(line) for line in (tmp_path / "tries.jsonl").read_text().splitlines()
    ]
    assert len(rows) == 3 and rows[1] == dict(
        file="000000.jpg", at=list(POS), label="wall", rel=0, metres=2.5
    )
    assert cv2.imread(str(tmp_path / rows[0]["file"])).shape == (256, 448, 3)


def test_never_pair_old_view_with_new_direction():
    image = np.zeros((256, 448, 3), dtype=np.uint8)
    image[100:] = 240
    grid = terrain().tobytes().decode()

    def frame(tick, heading):
        return pe.Frame(image, POS, heading, None, 0, False, tick, grid)

    frames = iter([frame(0, 0), frame(1, 0), frame(2, 1.3), frame(3, 1.3)])
    window = SimpleNamespace(next=lambda _: next(frames))
    assert vg.settled(window, POS, 1.3).tick == 3


def test_no_guess_beyond_sample():
    g = vg.Ground(POS, terrain().tobytes().decode())
    assert g.get(-vg.R - 1, 0, 0) == "?"
    assert g.get(0, 0, vg.R + 1) == "?"
    assert g.answers((0.5, vg.R + 0.5, 0), 0) == []


def test_survey_reproducible_poses_are_standable_and_have_all_three_labels():
    import random

    grid = terrain()
    grid[vg.R - 5 : vg.R, :, : vg.R] = b"."
    grid[vg.R : vg.R + 3, vg.R + 3 :, vg.R + 5 :] = b"#"
    frame = SimpleNamespace(pos=POS, ground=grid.tobytes().decode())
    pairs = list(vg.candidates(frame, random.Random(41)))
    assert pairs == list(vg.candidates(frame, random.Random(41)))
    ground = vg.Ground(POS, frame.ground)
    labels = set()
    for pos, angle in pairs:
        rows = ground.answers(pos, angle)
        assert [r["rel"] for r in rows] == [-45, 0, 45]
        labels.update(r["label"] for r in rows)
    assert labels == {"wall", "edge", "open"}


def test_dedicated_mesh_build_only_replaces_the_dispatch_and_is_reversible():
    sys.path.insert(0, str(vg.HERE.parent / "veloren" / "pilot"))
    import patch_client as pc

    snippet = (
        "keep the active cap\nscene_data\n                .state\n"
        '                .slow_job_pool()\n                .spawn("TERRAIN_MESHING", move || {'
        "generate();});"
    )
    new = pc.mesh_dispatch(snippet, True)
    assert "std::thread::spawn" in new and "generate();" in new
    assert pc.mesh_dispatch(new, True) == new
    assert pc.mesh_dispatch(new, False) == snippet
    assert pc.mesh_dispatch(snippet, False) == snippet
    with pytest.raises(SystemExit):
        pc.mesh_dispatch("an incompatible upstream implementation", True)
