"""Dev-only test worlds: labels come from the game itself and are fair (no game needed)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SIM_DIR = Path(__file__).resolve().parents[1] / "devtools" / "sim_games"
sys.path.insert(0, str(SIM_DIR))

np = pytest.importorskip("numpy")
pytest.importorskip("PIL")


def test_carracing_bend_signs_and_gap():
    import carracing_run as cr

    # track tiles: (alpha, beta, x, y); beta rising = turning left (counter-clockwise)
    left = [(0, 0.06 * i, 0, i) for i in range(30)]
    right = [(0, -0.06 * i, 0, i) for i in range(30)]
    flat = [(0, 0.0, 0, i) for i in range(30)]
    assert cr.scene_for(cr.bend(left, 0)) == "left_turn"
    assert cr.scene_for(cr.bend(right, 0)) == "right_turn"
    assert cr.scene_for(cr.bend(flat, 0)) == "straight"
    assert cr.scene_for(0.2) is None  # in-between bends are left out


def test_scene_games_share_one_loader(tmp_path):
    from PIL import Image

    import train_from_sim as tfs

    run = tmp_path / "run"
    run.mkdir()
    rows = [("straight", 0), ("left_turn", 1), (None, 2), ("right_turn", 3)]
    with open(run / "truth.jsonl", "w") as f:
        for scene, i in rows:
            Image.new("RGB", (8, 8)).save(run / f"f{i}.png")
            f.write(json.dumps({"frame": f"f{i}.png", "scene": scene}) + "\n")
    classes, got = tfs.load_rows("carracing", [run], balanced=False)
    assert classes == ["left_turn", "straight", "right_turn"]
    assert [r["label"] for r in got] == ["straight", "left_turn", "right_turn"]
    assert set(tfs.SCENE_CLASSES) <= set(tfs.SIZE) and set(tfs.SIZE) <= set(tfs.BLOCK)


def test_crafter_reads_the_tile_the_player_faces():
    import crafter_run as cf

    class P:
        pos, facing = (5, 5), (1, 0)

    world = {(6, 5): ("tree", None), (4, 5): ("grass", None)}
    assert cf.facing_scene(world, P) == "tree"
    world[(6, 5)] = ("water", object())  # a creature in the way: left out
    assert cf.facing_scene(world, P) is None
    world[(6, 5)] = ("diamond", None)  # rare blocks are left out
    assert cf.facing_scene(world, P) is None


def test_vizdoom_finds_the_biggest_real_monster():
    import vizdoom_run as vd

    class L:
        def __init__(self, name, x, w=20, h=30):
            self.object_name, self.x, self.y, self.width, self.height = (
                name,
                x,
                50,
                w,
                h,
            )

    assert vd.monster_scene([]) == "none"
    assert vd.monster_scene([L("DoomImp", 10)]) == "left"
    assert vd.monster_scene([L("Demon", 150)]) == "center"
    assert vd.monster_scene([L("Demon", 280)]) == "right"
    assert vd.monster_scene([L("Demon", 100)]) is None  # between zones: left out
    assert vd.monster_scene([L("BulletPuff", 150), L("DoomImpBall", 10)]) == "none"
    assert (
        vd.monster_scene([L("DoomImp", 150, 4, 4)]) is None
    )  # too small to see: left out
    assert (
        vd.monster_scene([L("DoomImp", 10, 10, 15), L("Demon", 280, 40, 50)]) == "right"
    )
