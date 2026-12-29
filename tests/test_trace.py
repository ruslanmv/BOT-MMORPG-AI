import json
import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map" / "night")
)
import trace as tr  # noqa: E402


def _rows(tmp_path, items):
    f = tmp_path / "audit.jsonl"
    f.write_text("\n".join(json.dumps(x) for x in items), encoding="utf-8")
    return tr.rows(f, tr.datetime(2026, 1, 1))


def test_spinning_and_a_chest_given_up_are_found(tmp_path):
    rs = _rows(tmp_path, [{"ts": f"2026-12-28T16:00:0{i}", "action": "mouse", "dx": 500, "why": "hunt: look around"} for i in range(5)]
               + [{"ts": "2026-12-28T16:01:00", "action": "mouse", "dx": -300, "why": "levelup: turn to the chest marker"}])  # fmt: skip
    kinds = {k for _, k, _ in tr.issues(rs)}
    assert "spinning" in kinds and "chest_given_up" in kinds and "standing" in kinds


def test_topics_come_from_the_reason():
    assert tr.topic({"why": "levelup: turn to the red mark"}) == "mark"
    assert tr.topic({"why": "levelup: pick up (item)"}) == "loot"


def test_keys_are_read_as_the_helper_writes_them(tmp_path):
    rs = _rows(tmp_path, [{"ts": "2026-12-28T16:00:00", "action": "mouse", "dx": -300, "why": "levelup: turn to the chest marker"},
                          {"ts": "2026-12-28T16:00:10", "action": "key", "key": "f", "why": "levelup: pick up (chest)"},
                          {"ts": "2026-12-28T16:00:12", "action": "key", "key": "4", "why": "heal"},
                          {"ts": "2026-12-28T16:00:20", "action": "key", "key": "1", "why": "back"}])  # fmt: skip
    assert not {k for _, k, _ in tr.issues(rs)} & {"chest_given_up", "healer_in_front"}


def test_turning_while_the_explorer_walks_is_not_spinning(tmp_path):
    rs = _rows(tmp_path, [{"ts": f"2026-12-28T16:00:0{i}", "action": "mouse" if i % 2 else "drive", "keys": ["w"], "why": "x"} for i in range(9)])  # fmt: skip
    assert "spinning" not in {k for _, k, _ in tr.issues(rs)}
