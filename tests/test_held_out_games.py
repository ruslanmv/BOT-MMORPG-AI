"""Held-out games: the rule and the first list never change, and work on them cannot be started."""

import json
import sys
from pathlib import Path

import pytest

NEXT = Path(__file__).resolve().parents[1] / "devtools" / "next_games"


@pytest.fixture
def held(monkeypatch):
    monkeypatch.syspath_prepend(str(NEXT))
    for name in ("held_out", "registry"):
        sys.modules.pop(name, None)
    import held_out

    yield held_out
    for name in ("held_out", "registry"):
        sys.modules.pop(name, None)


def test_the_first_list_follows_the_rule_and_old_games_keep_their_state(held):
    ids = list(
        json.loads((NEXT / "game_ids.json").read_text(encoding="utf-8")).values()
    )
    assert len(held.FIRST) == 10 and set(held.FIRST) <= set(ids[: held.OLD])
    assert all(held.rule(i) and held.held_out(i) for i in held.FIRST)
    assert not held.held_out("speed-dreams")
    started = [i for i in ids[: held.OLD] if held.rule(i) and i not in held.FIRST]
    assert not any(
        held.held_out(i) for i in started
    )  # had work, or were not free, before the rule


def test_a_new_game_goes_through_the_rule(held):
    new = [f"new-game-{n}" for n in range(500)]
    assert 70 < sum(map(held.held_out, new)) < 130


def test_work_on_a_held_out_game_is_refused(held):
    import registry

    before = (NEXT / "activity.json").read_bytes()
    with pytest.raises(SystemExit, match="held-out"):
        registry.activity_cmd(["start", "openra", "train a player"])
    assert (NEXT / "activity.json").read_bytes() == before
