"""The experience recorder (devtools/nav_data/experience.py): what came of a decision, corrections, privacy, and that it never changes a walk."""

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "nav_data"))
from experience import Experience, judged  # noqa: E402

PIC = np.zeros((72, 128, 3), np.uint8)


def row(t, x, y=0.0, way=90, **k):
    return {"t": t, "at": [x, y], "way": way, "cam": way} | k


def results(rows, events=()):
    return [r["result"] for r in judged(rows, events)]


def test_good_is_getting_that_way_and_the_end_of_a_run_is_unclear():
    assert results([row(t, 2.0 * t) for t in range(6)]) == ["good"] * 4 + ["unclear"] * 2  # fmt: skip
    assert results([row(t, -2.0 * t) for t in range(6)])[0] == "unclear"  # another way
    assert results([row(0, 0), row(9, 20)])[0] == "unclear"  # a gap says nothing


@pytest.mark.parametrize("what", ["let_go", "hurt"])
def test_three_seconds_before_trouble_is_bad_even_when_she_moved(what):
    rows = judged([row(t, 2.0 * t) for t in range(10)], [(6.0, what)])
    assert [r["t"] for r in rows if r["result"] == "bad"] == [3, 4, 5, 6]
    assert rows[4]["why"] == what and rows[2]["why"] == ""


def test_standing_still_and_losing_health_are_bad():
    assert [r["why"] for r in judged([row(t, 0) for t in range(5)])][0] == "stood"
    rows = judged([row(t, 2.0 * t, health=1.0 if t < 3 else 0.8) for t in range(5)])
    assert rows[1]["why"] == "hurt" and rows[3]["why"] == ""


def test_a_jump_cuts_the_story():
    rows = [row(t, 2.0 * t) for t in range(8)]
    assert results(rows, [(1.5, "cut")])[:3] == ["unclear", "unclear", "good"]
    assert results(rows, [(1.5, "cut"), (2.0, "let_go")])[0] == "unclear"


def test_the_way_that_worked_afterwards_is_the_correction():
    wall = [row(t, 0) for t in range(4)]
    out = [row(4 + t, 0, -2.0 * t, way=0) for t in range(6)]
    r = judged(wall + out)[0]
    assert (r["result"], r["better"], r["better_rel"]) == ("bad", 0, -90)
    far = [row(4 + t, 30, -2.0 * t, way=0) for t in range(6)]
    assert "better" not in judged(wall + far)[0]
    assert "better" not in judged(wall + out, [(3.5, "cut")])[0]


def test_it_writes_pictures_and_answers_only_in_a_private_folder(tmp_path):
    with pytest.raises(ValueError):
        Experience(tmp_path / "public")
    out = tmp_path / ".dev-data" / "e"
    d = Experience(out)
    for t in range(6):
        d.look(t, PIC, PIC, 350, (2.0 * t, 0), 90, "w", health=1.0)
    d.look(7, PIC, PIC, 0, (9, 0), None, "")  # nothing decided
    assert d.close() == {"looks": 6, "good": 4, "bad": 0, "unclear": 2, "corrected": 0}
    rows = [json.loads(x) for x in (out / "experience.jsonl").read_text().splitlines()]
    assert rows[0]["rel"] == 100 and (out / "view" / rows[5]["n"]).exists() and (out / "map" / rows[5]["n"]).exists()  # fmt: skip
    with pytest.raises(ValueError):
        Experience(out)  # never over an older one


def test_an_error_ends_the_recorder_and_not_the_walk(tmp_path):
    d = Experience(tmp_path / ".dev-data" / "e")
    d.look(0, PIC, PIC, 0, (0, 0), 90, "w")
    d.look(1, None, PIC, 0, (0, 0), 90, "w")
    d.look(2, PIC, PIC, 0, (0, 0), 90, "w")
    s = d.close()
    assert s["looks"] == 1 and "error" in s


def test_a_recorded_walk_is_the_same_walk_and_test_lands_are_refused(tmp_path):
    # in a Python of its own: other tests load other files that are also called bench.py
    code = """
import json, sys
import practice_record as p
out = sys.argv[1]
a, b = p.walk(1804, seconds=20), p.walk(1804, out, seconds=20)
try:
    p.walk(1901, out)
    refused = False
except ValueError:
    refused = True
print(json.dumps([a["steps"] == b["steps"], b["experience"]["looks"], refused]))
"""
    r = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / ".dev-data")],
        capture_output=True,
        text=True,
        timeout=300,
        env=os.environ
        | {
            "PYTHONPATH": os.pathsep.join(
                [str(ROOT / "devtools" / "nav_data"), str(ROOT / "src")]
            )
        },
    )
    assert r.returncode == 0, r.stderr[-2000:]
    same, looks, refused = json.loads(r.stdout.splitlines()[-1])
    assert same and looks >= 10 and refused
