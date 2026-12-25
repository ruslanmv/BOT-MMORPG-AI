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


def test_training_data_is_read_per_game_and_split_by_game(tmp_path):
    import gzip
    import json

    import train

    for g in range(6):
        rows = [{"t": 4.0 * i, "snap": snap(time=4.0 * i), "won": g % 2 == 0,
                 "decision": D.teacher(snap(time=4.0 * i)).to_dict()} for i in range(8)]  # fmt: skip
        with gzip.open(tmp_path / f"g{g}.decisions.jsonl.gz", "wt") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))
    games = train.load_games([tmp_path])
    assert len(games) == 6 and games[0]["scalars"].shape == (8, len(F.SCALARS))
    assert set(games[0]["targets"]) == set(D.HEADS) and games[0]["won"] == 1.0
    fit, check = train.split(games, 0.34, seed=0)
    assert {g["name"] for g in fit}.isdisjoint(
        {g["name"] for g in check}
    )  # a game is never on both sides
    assert len(check) == 2


def test_improve_jobs_cover_maps_races_and_refuse_final_maps():
    import improve

    jobs = improve.play_jobs(
        ["AcropolisLE", "TritonLE"], ["Harder", "VeryHard"], 12, 500
    )
    assert len(jobs) == 12 and len({j["seed"] for j in jobs}) == 12
    assert {j["race"] for j in jobs} == {"Terran", "Zerg", "Protoss"}
    assert {j["difficulty"] for j in jobs} == {"Harder", "VeryHard"}
    import pytest

    with pytest.raises(SystemExit):
        improve.main(["--start", "x", "--out", "y", "--maps", "EphemeronLE"])


def test_commander_bot_keeps_playing_after_losing_every_base():
    """A lost game must end with a result: with no townhall left, army() rallied via townhalls.closest_to and
    crashed (AssertionError: Units object is empty), so lost games went missing from the checks (PC, 2026-12-24)."""
    from pathlib import Path

    src = (
        Path(__file__).resolve().parents[1]
        / "devtools"
        / "sc2"
        / "commander"
        / "bot.py"
    ).read_text(encoding="utf-8")
    army = src[src.index("async def army") :]
    army = (
        army[: army.index("\n    async def ", 10)]
        if "\n    async def " in army[10:]
        else army
    )
    assert "if self.townhalls" in army and "self.start_location" in army


def test_commander_l2_final_plan_and_freeze(tmp_path):
    import sys

    sys.path.insert(
        0, str(Path(__file__).resolve().parents[1] / "devtools" / "sc2" / "commander")
    )
    import final
    from gen_data import FINAL_MAPS, TRAIN_MAPS

    g = final.games()
    assert (
        len(g) == 48
        and {x["map"] for x in g} == set(FINAL_MAPS)
        and not {x["map"] for x in g} & set(TRAIN_MAPS)
    )
    assert [x["seed"] for x in g] == list(range(9101, 9149))
    rows = [
        dict(x, who="model", won=i % 24 < 16) for i, x in enumerate(g)
    ]  # 16/24 each: below 70 %
    assert final.verdict(rows)["verdict"] == "FAIL"
    (tmp_path / "model.pth").write_bytes(b"not the champion")
    with pytest.raises(SystemExit, match="refused"):
        final.main(
            [
                "--model",
                str(tmp_path),
                "--frozen",
                "ebc18a524c154b47",
                "--out",
                str(tmp_path / "o"),
            ]
        )
    rule = (
        Path(__file__).resolve().parents[1] / "docs" / "starcraft2-task.md"
    ).read_text(encoding="utf-8")
    assert "ebc18a524c154b4785899a82577d03bfe949068cb56730d9fe9b49fe44759405" in rule


def test_commander_final_resolves_the_output_folder():
    """PC worker (2026-12-24): a relative --out nested per-game folders under out/out (games run with cwd=out)."""
    src = (
        Path(__file__).resolve().parents[1]
        / "devtools"
        / "sc2"
        / "commander"
        / "final.py"
    ).read_text(encoding="utf-8")
    assert "out = Path(a.out).resolve()" in src
