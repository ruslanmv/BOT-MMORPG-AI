"""Why she ended up on a rock: every incident gets the first cause that fits."""

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "wall_incidents")
)
import incidents as inc  # noqa: E402


def note(t, at=(0, 0), way=0, camera=0):
    return {"t": t, "at": list(at), "way": way, "camera": camera, "camera_fix": 0}


def looks(end, closed_from=None, sides=(0,)):
    """Twice a second for 8 s; ``closed_from``: seconds before the end when the warning begins."""
    return [
        (
            end - k / 2,
            0,
            {
                s: closed_from is not None and k / 2 <= closed_from and s in sides
                for s in (-45, 0, 45)
            },
        )
        for k in range(16, -1, -1)
    ]


@pytest.mark.parametrize(
    "notes, seen, why",
    [
        ([note(19)], looks(20, 4.0), "warned"),
        ([note(19)], looks(20, 1.0), "late"),
        ([note(19)], looks(20), "missed"),
        (
            [note(19)],
            looks(20, 4.0, sides=(45,)),
            "missed",
        ),  # a warning about another way is none
        ([note(19)], looks(20, 4.0, sides=(-45, 0, 45)), "all_closed"),
        ([note(19, way=180)], looks(20, 4.0), "not_looking"),
        ([note(19)], None, "no_evidence"),
        ([note(5)], looks(20, 4.0), "no_evidence"),
    ],
)
def test_one_incident(notes, seen, why):
    assert inc.causes([{"t": 20, "scores": [0.2, 0.9], "left": True}], notes, seen) == [
        why
    ]


def test_again_and_after_a_recovery():
    e = [{"t": t, "scores": [0.2, 0.9], "left": True} for t in (20, 26, 60, 100)]
    notes = [note(19), note(25, (3, 0), 90), note(59, (4, 4), 20), note(99, (40, 0), 0)]
    seen = looks(20, 4.0) + looks(60, 4.0) + looks(100, 4.0)
    assert inc.causes(e, notes, seen) == [
        "warned",
        "after_recovery",
        "known_place",
        "warned",
    ]


def test_counts_only_and_a_chart(tmp_path, capsys):
    run = tmp_path / "explore-1"
    run.mkdir()
    (run / "not_walking.jsonl").write_text(
        json.dumps({"t": 20, "scores": [0.2, 0.9], "left": True}) + '\n{"half'
    )
    (run / "steps.jsonl").write_text(json.dumps(note(19, (123.4, 567.8))))
    say = inc.main([str(run), "--chart", str(tmp_path / "c.png")])
    assert (
        say["incidents"] == 1
        and say["causes"] == {"no_evidence": 1}
        and say["off_at_once"] == 1
    )
    assert (tmp_path / "c.png").exists() and "123" not in capsys.readouterr().out
