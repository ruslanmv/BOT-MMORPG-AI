"""The with-and-without comparison: same map for both, order fixed, and the verdict follows the written rule."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map" / "checks"))  # fmt: skip
import way_eyes_pairs as w  # noqa: E402


def _play(tmp_path, climbs, minutes=lambda k: 5.0, trusted=True):
    mem = tmp_path / "memory"
    mem.mkdir(exist_ok=True)
    (mem / "main.json").write_text("old")
    seen = []

    def start(cmd, cwd, stdout, stderr):
        eyes, at = "--way-eyes" in cmd, Path(cmd[cmd.index("--memory") + 1])
        seen.append((eyes, (at.parent / "main.json").read_text()))
        (at.parent / "main.json").write_text("changed by this run")
        stdout.write("noise\n" + json.dumps({"stopped": "time is up", "minutes": minutes(len(seen)), "recoveries": climbs(eyes), "new_squares_this_run": 40, "way_eyes": {"only_watching": not trusted} if eyes else None}) + "\n")  # fmt: skip

    while w.coming(w.rows(tmp_path / "p")):
        w.play(tmp_path / "p", tmp_path / "e.pt", mem / "main", ["--exe", "x"], start)
    return seen, w.verdict(w.rows(tmp_path / "p"))


def test_twelve_runs_same_map_and_fewer_climbs_pass(tmp_path):
    seen, v = _play(tmp_path, lambda eyes: 4 if eyes else 10)
    assert len(seen) == 12 and sum(e for e, _ in seen) == 6
    assert {m for _, m in seen} == {"old"}  # no run knows what another one found
    assert v["eyes_stay_on"] is True and v["fewer_recoveries_with_eyes"] == 6
    assert (tmp_path / "memory" / "main.json").read_text() == "old"


def test_no_difference_does_not_pass(tmp_path):
    assert _play(tmp_path, lambda eyes: 8)[1]["eyes_stay_on"] is False


def test_a_short_pair_is_played_again_and_is_reported(tmp_path):
    seen, v = _play(tmp_path, lambda e: 4 if e else 10, lambda k: 1.0 if k == 1 else 5.0)  # fmt: skip
    assert len(seen) == 14 and v["pairs"] == 6
    assert len(v["with"]["ended_early"]) + len(v["without"]["ended_early"]) == 1


def test_repeats_end_and_untrusted_eyes_do_not_count(tmp_path):
    seen, v = _play(tmp_path, lambda e: 1, lambda k: 1.0)
    assert len(seen) == 16 and v["pairs"] == 0 and "eyes_stay_on" not in v
    with pytest.raises(SystemExit, match="not trusted"):
        _play(tmp_path / "b", lambda e: 1, trusted=False) if (tmp_path / "b").mkdir() is None else None  # fmt: skip


def test_options_that_would_spoil_it_are_refused(tmp_path):
    with pytest.raises(SystemExit, match="teleport"):
        w.play(tmp_path, tmp_path, tmp_path / "m", ["--teleport"])
