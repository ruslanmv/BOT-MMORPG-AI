"""StarCraft II Commander (docs/sc2-commander-design.md): decisions, features, model. No game needed."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "sc2" / "commander")
)

import decisions as D  # noqa: E402
import features as F  # noqa: E402
import model as M  # noqa: E402


def snap(**kw):
    s = {"time": 300.0, "minerals": 400, "vespene": 200, "supply_used": 60, "supply_cap": 78, "workers": 40,
         "bases": 2, "expanding": False, "production": 3, "tech": 1, "threat_near_base": False,
         "enemy_army_seen": True, "army_value": 2000, "enemy_army_value_seen": 1500,
         "army_count": {"voidray": 9, "stalker": 4}, "enemy_seen": {"air": 2, "light_ground": 10},
         "enemy_region": 13, "enemy_start_region": 15, "map_size": [176, 160], "grid": 4,
         "points": {"own_units": [(40.0, 40.0)], "own_structures": [(30.0, 30.0)], "enemy_units": [(150.0, 140.0)],
                    "enemy_structures": [(160.0, 150.0)]},
         "pathable": None}  # fmt: skip
    s.update(kw)
    return s


def test_teacher_follows_skyfleet_plan():
    assert D.teacher(snap(workers=20)).macro == "workers"
    assert (
        D.teacher(snap(time=500, bases=2, workers=44)).macro == "expand"
    )  # third base after 7 minutes
    d = D.teacher(snap())  # 9 void rays >= 8, enemy army seen
    assert d.stance == "attack_army" and d.army == "voidray" and d.target == 13
    assert D.teacher(snap(threat_near_base=True)).stance == "defend"
    assert D.teacher(snap(army_count={"voidray": 3})).stance == "defend"
    assert D.teacher(snap(), "carriers").army == "carrier"
    assert set(D.VARIANTS) >= {
        "skyfleet",
        "early_push",
        "greedy",
        "carriers",
        "ground_mix",
    }


def test_decision_indices_roundtrip_and_regions():
    d = D.Decision("tech", "colossus", "harass", 7)
    assert D.Decision.from_indices(d.indices()) == d
    assert D.region_of(0, 0, 100, 100) == 0 and D.region_of(99, 99, 100, 100) == 15
    assert D.region_of(*D.region_center(6, 100, 100), 100, 100) == 6


def test_encode_shapes_and_values():
    s, p = F.encode(snap())
    assert s.shape == (len(F.SCALARS),) and p.shape == (len(F.PLANES), F.PLANE, F.PLANE)
    assert 0 <= s.min() and s.max() <= 4
    assert (
        p[0].sum() > 0 and p[2].sum() > 0 and p[4].sum() == 0
    )  # own units, enemy units, no pathing given
    assert s[F.SCALARS.index("own_voidray")] == pytest.approx(9 / 50)


def test_model_forward_save_load_and_tamper(tmp_path):
    net = M.Commander()
    n = sum(p.numel() for p in net.parameters())
    assert 0.5e6 < n < 3e6  # small enough for any PC
    s, p = F.encode(snap())
    S = torch.from_numpy(s)[None, None].repeat(1, 3, 1)
    P = torch.from_numpy(p)[None, None].repeat(1, 3, 1, 1, 1)
    logits, value, h = net(S, P)
    assert {k: v.shape[-1] for k, v in logits.items()} == D.HEADS and value.shape == (
        1,
        3,
    )
    M.save(net, tmp_path / "v0", {"model_id": "test"})
    again, man = M.load(tmp_path / "v0")
    assert man["architecture"] == "sc2_commander"
    with torch.no_grad():
        a, _, _ = net.eval()(S, P)
        b, _, _ = again(S, P)
    assert torch.allclose(a["macro"], b["macro"])
    (tmp_path / "v0" / "model.pth").write_bytes(
        (tmp_path / "v0" / "model.pth").read_bytes() + b"x"
    )
    with pytest.raises(ValueError, match="does not match"):
        M.load(tmp_path / "v0")


def test_data_generation_never_uses_final_maps():
    import gen_data

    with pytest.raises(SystemExit, match="never used for training"):
        gen_data.main(["--out", "x", "--maps", "AcropolisLE", "EphemeronLE"])
    js = gen_data.jobs(gen_data.TRAIN_MAPS, ["Hard"], ["skyfleet", "carriers"], 100)
    assert len(js) == 3 * 3 * 2 and len({j["seed"] for j in js}) == len(js)
    assert not {j["map"] for j in js} & set(gen_data.FINAL_MAPS)
