"""The ten pairs: order, notes and the rule. No game: only made-up run notes."""

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "wall_incidents")
)
import ten_pairs as t  # noqa: E402


@pytest.fixture(autouse=True)
def ten(monkeypatch):
    for k, v in t.SETUP.items():
        monkeypatch.setattr(t.six, k, v)


def played(
    folder, climbs, new=(60, 60), minutes=6.0, rocks=None, notes=True, stop="time is up"
):
    """All ten pairs; climbs(pair, eyes)."""
    k, out = 0, []
    while (now := t.six.coming(out)) is not None:
        k += 1
        out.append(
            now
            | {
                "run": k,
                "minutes": minutes,
                "climbs": climbs(now["pair"], now["eyes"]),
                "new": new[now["eyes"]],
                "stopped": stop,
            }
        )
        d = folder / f"run-{k:02d}"
        d.mkdir()
        n = (rocks or (0, 0))[now["eyes"]]
        (d / "steps.jsonl").write_text(
            "\n".join(
                json.dumps({"t": 10 * i, "at": [0, 0], "way": 0}) for i in range(n + 1)
            )
        )
        (d / "not_walking.jsonl").write_text(
            "\n".join(json.dumps({"t": 10 * i + 1}) for i in range(n + 1))
        )
    (folder / "runs.jsonl").write_text("\n".join(map(json.dumps, out)) + "\n")
    for r in out if notes else ():
        t.note(folder, r["run"], 0, False)
    return out


def test_order_is_balanced_and_every_place_twice(tmp_path):
    assert sum(t.EYES_FIRST) == 5 and len(t.EYES_FIRST) == 10
    out = played(tmp_path, lambda p, e: 1)
    assert len(out) == 20 and {
        r["place"]: sum(q["place"] == r["place"] for q in out) for r in out
    } == dict.fromkeys("ABCDE", 4)


def test_passes_and_each_point_can_fail(tmp_path):
    a = tmp_path / "a"
    a.mkdir()
    played(a, lambda p, e: 2 if e else 6, rocks=(1, 0))
    v = t.verdict(a)
    assert v["passed"] and v["without"]["again"] == 10 and v["with"]["again"] == 0
    t.note(a, 3, 1, True)
    assert not t.verdict(a)["passed"] and t.verdict(a)["killed_by_fall"] == 1
    for name, kw, point in (
        ("b", {"new": (60, 50), "rocks": (1, 0)}, "95 % of the new ground"),
        ("c", {"rocks": (1, 1)}, "a quarter of the known places"),
    ):
        d = tmp_path / name
        d.mkdir()
        played(d, lambda p, e: 2 if e else 6, **kw)
        v = t.verdict(d)
        assert not v["passed"] and [
            k for k, x in v["points"].items() if x is False
        ] == [point]


def test_few_known_places_cannot_be_judged_and_seven_better_pairs_fail(tmp_path):
    played(tmp_path, lambda p, e: (0 if p < 7 else 5) if e else 4)
    v = t.verdict(tmp_path)
    assert v["points"]["a quarter of the known places"] == "too few to say"
    assert v["better_pairs"] == 7 and not v["passed"] and v["verdict"] == "failed"


def test_standing_still_never_passes(tmp_path):
    """Found 2026-12-29 before any run: two versions that walk nowhere passed."""
    for name, new in (("both", (0, 0)), ("only with the eyes", (60, 0))):
        d = tmp_path / name
        d.mkdir()
        played(d, lambda p, e: 0 if e else (6 if new[0] else 0), new=new, rocks=(1, 0))
        v = t.verdict(d)
        assert not v["passed"] and v["better_pairs"] == 0
        assert v["verdict"] == ("failed" if new[0] else "cannot be said")


def test_no_rocks_in_either_run_is_a_tie(tmp_path):
    played(tmp_path, lambda p, e: 0, rocks=(1, 0))
    v = t.verdict(tmp_path)
    assert (v["better_pairs"], v["ties"]) == (0, 10)
    assert v["verdict"] == "cannot be said" and v["too_little"]


def test_a_missing_note_or_too_few_known_places_is_no_pass(tmp_path):
    for name, kw in (("n", {"notes": False, "rocks": (1, 0)}), ("k", {})):
        d = tmp_path / name
        d.mkdir()
        played(d, lambda p, e: 2 if e else 6, **kw)
        v = t.verdict(d)
        assert v["verdict"] == "cannot be said" and not v["passed"]


def test_it_stops_after_a_deadly_fall_and_after_low_health_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(t.six, "play", lambda *x: pytest.fail("it played on"))
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    out = played(a, lambda p, e: 1)[:3]
    (a / "runs.jsonl").write_text("\n".join(map(json.dumps, out)) + "\n")
    (a / "notes.jsonl").unlink()
    assert t.must_stop(a) is None
    t.note(a, 1, 0, True)
    t.note(a, 1, 0, False)  # a later note does not wake the dead
    assert "fall" in t.must_stop(a)
    with pytest.raises(SystemExit, match="fall"):
        t.main(["run", "--folder", str(a)])
    low = "health is low (0.3), health went down (0.5 -> 0.3): an enemy?"
    played(b, lambda p, e: 1, stop=low)
    assert "health" in t.must_stop(b) and t.verdict(b)["verdict"] == "failed"


def test_no_verdict_before_all_pairs(tmp_path):
    (tmp_path / "runs.jsonl").write_text(
        json.dumps(
            {
                "pair": 0,
                "place": "A",
                "eyes": True,
                "run": 1,
                "minutes": 6,
                "climbs": 0,
                "new": 3,
                "stopped": "x",
            }
        )
        + "\n"
    )
    assert "passed" not in t.verdict(tmp_path)
    with pytest.raises(SystemExit):
        t.note(tmp_path, 9, 1, False)
