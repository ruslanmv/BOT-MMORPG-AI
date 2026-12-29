"""Neural football rule: whole numbers, refused without all 120 final matches."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "gfootball"))

import neural_verdict as nv  # noqa: E402


def rows(score_by_level, drop=0, error=False):
    out = [{"level": lv, "seed": s, "ours": score_by_level[lv](i)[0], "theirs": score_by_level[lv](i)[1],
            "error": "x" if error and i == 0 else None}
           for lv in nv.LEVELS for i, s in enumerate(nv.FINAL)]  # fmt: skip
    return out[: len(out) - drop]


NOTHING = {lv: (lambda i: (0, 0)) for lv in nv.LEVELS}


def test_players_that_do_nothing_do_not_pass():
    v = nv.verdict(rows(NOTHING), rows(NOTHING))
    assert v["verdict"] == "FAIL" and v["beats_teacher"] == "no"


def test_missing_or_broken_matches_give_no_verdict():
    assert nv.verdict(rows(NOTHING, drop=1), rows(NOTHING))["verdict"] == "NO VERDICT"
    assert (
        nv.verdict(rows(NOTHING), rows(NOTHING, error=True))["verdict"] == "NO VERDICT"
    )
    assert (
        nv.verdict(rows(NOTHING) + rows(NOTHING)[:1], rows(NOTHING))["verdict"]
        == "NO VERDICT"
    )


def test_exact_limits():
    def make(easy_wins, medium_gd):
        return {"easy": lambda i: (1, 0) if i < easy_wins else (0, 1),
                "medium": lambda i: (medium_gd, 0) if i == 0 else (0, 0), "hard": lambda i: (0, 0)}  # fmt: skip

    assert nv.verdict(rows(make(14, 1)), rows(NOTHING))["verdict"] == "PASS"
    assert nv.verdict(rows(make(13, 5)), rows(NOTHING))["verdict"] == "FAIL"
    assert (
        nv.verdict(rows(make(20, 0)), rows(NOTHING))["verdict"] == "FAIL"
    )  # level is not above 0
    assert nv.verdict(rows(make(14, 10)), rows(NOTHING))["beats_teacher"] == "yes"
    assert nv.verdict(rows(make(14, 9)), rows(NOTHING))["beats_teacher"] == "no"


def test_football_network_loads_through_the_safe_bundle_loader(tmp_path):
    import hashlib
    import json

    import torch

    from bot_mmorpg.plugins.ai_training import export as ex
    from bot_mmorpg.plugins.gameplay import football_net

    net = football_net.build_model()
    torch.save({"model_state_dict": net.state_dict()}, tmp_path / "model.pth")
    sha = hashlib.sha256((tmp_path / "model.pth").read_bytes()).hexdigest()
    (tmp_path / "student_manifest.json").write_text(
        json.dumps(
            {
                "architecture": "gfootball_mlp",
                "weights_file": "model.pth",
                "weights_sha256": sha,
            }
        )
    )
    back, man = ex.load_bundle(tmp_path)
    x = torch.zeros(1, football_net.N_IN)
    assert (
        torch.equal(back(x), net.eval()(x)) and man["architecture"] == "gfootball_mlp"
    )
    (tmp_path / "student_manifest.json").write_text(
        json.dumps(
            {
                "architecture": "gfootball_mlp",
                "weights_file": "model.pth",
                "weights_sha256": "0" * 64,
            }
        )
    )
    try:
        ex.load_bundle(tmp_path)
        raise AssertionError("a wrong hash must be refused")
    except ex.ExportError:
        pass


def test_planner_net_verdict_refuses_and_counts_exactly():
    import planner_net_verdict as pv

    def make(easy_wins, medium_gd, hard_gd=0):
        return [{"level": lv, "seed": s, "error": None,
                 "ours": (1 if (lv == "easy" and i < easy_wins) else medium_gd if (lv == "medium" and i == 0)
                          else hard_gd if (lv == "hard" and i == 0) else 0),
                 "theirs": (1 if (lv == "easy" and i >= easy_wins) else 0)}
                for lv in ("easy", "medium", "hard") for i, s in enumerate(pv.FINAL)]  # fmt: skip

    nothing = make(0, 0)
    assert pv.verdict(nothing, nothing, nothing)["verdict"] == "FAIL"
    assert pv.verdict(nothing[:-1], nothing, nothing)["verdict"] == "NO VERDICT"
    v = pv.verdict(make(14, 1, 9), nothing, nothing)
    assert (
        v["verdict"] == "PASS"
        and v["beats_v6"] == "yes"
        and v["beats_version1"] == "yes"
    )
    v = pv.verdict(make(14, 1, 8), nothing, nothing)
    assert v["beats_v6"] == "no" and v["beats_version1"] == "no"  # 9 more is not 10
    assert pv.verdict(make(13, 5), nothing, nothing)["verdict"] == "FAIL"
