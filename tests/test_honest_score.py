"""Honest scores: ranges next to win rates, exact comparisons, crashed or missing games never vanish."""

from __future__ import annotations

import json

from bot_mmorpg.plugins.ai_training import honest_score as hs


def test_ten_game_scores_carry_their_range_and_the_one_in_nine_chance():
    low, high = hs.wilson(8, 10)
    assert (
        0.48 < low < 0.50 and 0.94 < high < 0.95
    )  # 8/10 is consistent with an even pair
    assert (
        hs.binomial_p_even(8, 10) == 0.1094
    )  # "8/10 happens about 1 time in 9" (docs/bar-task.md)
    assert hs.binomial_p_even(5, 10) == 1.0
    assert hs.wilson(0, 0) == (0.0, 1.0)


def test_bar_round_two_gap_is_called_luck_and_a_clear_gap_is_called_real():
    a = hs.score_rows([{"a_won": True}] * 20 + [{"a_won": False}] * 9)
    b = hs.score_rows([{"a_won": True}] * 16 + [{"a_won": False}] * 13)
    assert hs.compare(a, b)["verdict"] == "no real difference (could be luck)"
    strong = hs.score_rows([{"won": True}] * 10)
    weak = hs.score_rows([{"won": False}] * 10)
    c = hs.compare(strong, weak)
    assert (
        c["real_difference"]
        and c["verdict"] == "A is better"
        and c["p_same_rate"] < 0.001
    )


def test_crashed_timed_out_and_missing_games_make_the_score_incomplete():
    rows = [
        {"won": True},
        {"won": False},
        {"won": None, "error": "game crashed"},
        {"a_won": None, "over": False},
    ]
    s = hs.score_rows(rows, expect=6)
    assert (s["wins"], s["played"], s["errors"], s["missing"]) == (1, 2, 2, 2)
    assert not s["complete"] and s["verdict"].startswith("INCOMPLETE")
    other = hs.score_rows([{"won": False}] * 4)
    assert hs.compare(s, other)["verdict"] == "no decision: a score is incomplete"


def test_cli_pools_files_and_exits_non_zero_when_incomplete(tmp_path, capsys):
    f1, f2 = tmp_path / "a1.jsonl", tmp_path / "a2.jsonl"
    f1.write_text(
        "\n".join(json.dumps({"a_won": w}) for w in (True, True, False)) + "\n"
    )
    f2.write_text(json.dumps({"a_won": None, "error": "timeout"}) + "\n")
    assert hs.main([str(f1), "--expect", "3"]) == 0
    assert json.loads(capsys.readouterr().out)["A"]["wins"] == 2
    assert hs.main([str(f1), str(f2)]) == 3
