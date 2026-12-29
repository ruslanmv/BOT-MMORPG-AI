"""Endless Sky duel rule: whole-number verdict, refused without full evidence; the state line parses."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "endless_sky")
)

import compare  # noqa: E402
import duel  # noqa: E402

DUELS = [(r, s) for r in ("A", "B", "C", "D") for s in ("s1", "s2", "s3", "s4", "s5")]


def rows(won: int, error_at=None, drop=0):
    return [{"rival": r, "system": s, "result": "won" if i < won else "lost", "error": "x" if (r, s) == error_at else None}
            for i, (r, s) in enumerate(DUELS[: len(DUELS) - drop])]  # fmt: skip


def test_two_players_that_do_nothing_do_not_pass():
    assert compare.verdict(rows(0), rows(0), rows(0), DUELS)["verdict"] == "FAIL"


def test_no_verdict_without_every_clean_duel():
    assert (
        compare.verdict(rows(20, drop=1), rows(0), rows(0), DUELS)["verdict"]
        == "NO VERDICT"
    )
    assert (
        compare.verdict(rows(20, error_at=("B", "s2")), rows(0), rows(0), DUELS)[
            "verdict"
        ]
        == "NO VERDICT"
    )
    assert (
        compare.verdict(rows(20) + rows(20)[:1], rows(0), rows(0), DUELS)["verdict"]
        == "NO VERDICT"
    )
    assert (
        compare.verdict(rows(20), rows(0), rows(0, drop=3), DUELS)["verdict"]
        == "NO VERDICT"
    )


def test_exact_limits():
    assert compare.verdict(rows(12), rows(8), rows(0), DUELS)["verdict"] == "PASS"
    assert compare.verdict(rows(11), rows(0), rows(0), DUELS)["verdict"] == "FAIL"
    assert (
        compare.verdict(rows(12), rows(9), rows(0), DUELS)["verdict"] == "FAIL"
    )  # only 3 more than assist
    assert (
        compare.verdict(rows(12), rows(0), rows(12), DUELS)["verdict"] == "FAIL"
    )  # not more than idle


def test_state_line_with_spaces_in_model_names():
    s = duel.parse(
        "BOTSTATE 10 Sol|F 1 2 0.5 -0.5 90 1.000 0.500 0|S Hauler II 0 3 4 0 0 10 1 1 0|S Bulk Freighter 1 -5 6 1 1 0 0.2 0.1 1\n"
    )
    assert s["step"] == 10 and s["me"]["hu"] == 0.5
    assert [x["model"] for x in s["ships"]] == ["Hauler II", "Bulk Freighter"]
    assert duel.rival_of(s)["st"] == 1 and duel.rival_of(s)["hostile"] == 1


def test_final_pairings_are_kept_out_of_practice():
    assert all(duel.is_final_system(s) for s in duel.FINAL_SYSTEMS)
    assert not set(duel.FINAL_RIVALS) & set(duel.PRACTICE_RIVALS)
    assert (
        abs(duel.bearing({"x": 0, "y": 0, "a": 0}, 10, 0) - 90) < 1e-9
    )  # east is a quarter turn clockwise from up
