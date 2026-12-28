"""Chains of rocks: what lies between two of them."""

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "wall_incidents")
)
import chains  # noqa: E402


def row(t, at, way, target=None):
    return {"t": t, "at": at, "way": way, "camera": way, "target": target}


def test_links_and_first_ones():
    rocks = [
        {"t": 10.0, "scores": [0.2, 0.9]},
        {"t": 17.0, "scores": [0.5, 0.9]},
        {"t": 21.0, "scores": [0.1, 0.9]},
        {"t": 60.0, "scores": [0.1, 0.9]},
    ]
    notes = [
        row(9, [0, 0], 0, [0, -40]),
        row(15, [0, 2], 0, [0, -40]),
        row(59, [50, 50], 90),
    ]
    rows, long, first = chains.links(rocks, notes)
    assert long == [3, 1] and [f["aim"] for f in first] == ["to_target", "none"]
    assert rows[0] == {
        "gap": 4.5,
        "between": "walked",
        "score": "near",
        "aim": "to_target",
        "turned": "same",
        "moved": "under 3",
    }
    assert rows[1]["between"] == "nothing" and "turned" not in rows[1]


def test_whole_folder_prints_counts_only(tmp_path, capsys):
    (tmp_path / "not_walking.jsonl").write_text(
        "\n".join(
            json.dumps({"t": t, "scores": [0.1, 0.9], "left": True}) for t in (5, 10)
        )
    )
    (tmp_path / "steps.jsonl").write_text(
        "\n".join(json.dumps(row(t, [t, 0], w)) for t, w in ((4, 0), (9, 180)))
    )
    say = chains.main([str(tmp_path), str(tmp_path / "missing")])
    assert (
        say["links"] == 1
        and say["turned"] == {"back": 1}
        and say["chain_lengths"] == {2: 1}
    )
    assert str(tmp_path) not in capsys.readouterr().out
