"""One line per round: what cost time, better or worse, and an alarm only when it matters."""

import importlib.util
import json
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "run_watch_for_test", ROOT / "devtools" / "run_watch" / "watch.py"
)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)


def rows(seconds, place, way=lambda t: 0, squares=lambda t: t // 5, start=0, **more):
    return [
        {"t": t, "way": way(t), "at": list(place(t)), "keys": "w", "health": 0.9}
        | {"squares": squares(t)}
        | more
        for t in range(start, start + seconds)
    ]


def test_a_good_walk_has_no_problem():
    assert w.walking(rows(120, lambda t: (2.0 * t, 0.0))) == {}


def test_each_problem_is_found_once_and_has_its_time():
    stuck = w.walking(rows(40, lambda t: (0.02 * t, 0.0), squares=lambda t: 3))
    assert list(stuck) == ["stuck"] and stuck["stuck"]["s"] == 39
    zigzag = w.walking(
        rows(40, lambda t: (2.0 * t, 0.0), way=lambda t: t // 2 % 2 * 90)
    )
    assert list(zigzag) == ["zigzag"]
    square = [(0, 0), (12, 0), (12, 12), (0, 12)]
    circles = w.walking(
        rows(
            60,
            lambda t: square[t // 8 % 4],
            way=lambda t: t // 8 % 4 * 90,
            squares=lambda t: 3,
        )  # fmt: skip
    )
    assert "circles" in circles
    old = w.walking(rows(60, lambda t: (2.0 * t, 0.0), squares=lambda t: 3))
    assert list(old) == ["old_ground"]


def test_getting_off_a_rock_is_paused_and_not_called_stuck():
    a = rows(20, lambda t: (2.0 * t, 0.0))
    b = rows(20, lambda t: (2.0 * t - 60, 0.0), start=50)
    got = w.walking(a + b)
    assert list(got) == ["paused"] and got["paused"]["s"] == 31


def write(folder, name, data, end=None):
    d = folder / name
    d.mkdir(parents=True)
    (d / "steps.jsonl").write_text("\n".join(json.dumps(r) for r in data) + '\n{"half')
    if end:
        (d / "log.txt").write_text("hello\n" + json.dumps({"stopped": end}) + "\n")
    return d


def args(tmp_path, *more):
    return ["--runs", str(tmp_path / "runs"), "--audit", str(tmp_path / "audit.jsonl"), "--fights", str(tmp_path / "fights.jsonl"),
            "--history", str(tmp_path / "rounds.jsonl"), *more]  # fmt: skip


def test_the_line_is_short_and_names_the_worst_first(tmp_path, capsys):
    for i in range(12):
        write(tmp_path / "runs", f"explore-{i}", rows(60, lambda t: (0.0, 0.0), squares=lambda t: 1), "time is up")  # fmt: skip
    now = datetime.now()
    log = [
        (60, {"action": "mouse", "why": "levelup: turn to the red mark"}),
        (58, {"action": "mouse", "why": "levelup: turn to the red mark"}),
        (50, {"action": "click", "why": "hunt: attack"}),
        (30, {"action": "mouse", "why": "levelup: turn to the red mark"}),
        (20, {"action": "mouse", "why": "levelup: turn to the chest marker"}),
        (10, {"action": "key", "key": "f", "why": "levelup: pick up (item)"}),
    ]
    (tmp_path / "audit.jsonl").write_text(
        "\n".join(
            json.dumps(r | {"ts": f"{now - timedelta(seconds=s):%Y-%m-%dT%H:%M:%S}"})
            for s, r in log
        )  # fmt: skip
    )
    (tmp_path / "fights.jsonl").write_text(
        json.dumps({"at": now.timestamp(), "end": "won", "hit_seen": False})
        + "\n"
        + json.dumps({"at": now.timestamp() - 1e5, "end": "won"})  # fmt: skip
    )
    assert w.main(["round", "--save", *args(tmp_path)]) == 0
    line = capsys.readouterr().out.strip()
    assert "\n" not in line and len(line) <= w.MOST_CHARS
    assert "LOST: stuck" in line and "marks 2 -> fights 1" in line
    assert "fights 1 won 1 (hit seen 0)" in line
    assert "chests 1 -> F at a chest 0" in line  # a flower is no chest
    assert len(w.lines(tmp_path / "rounds.jsonl")) == 1


def test_alarm_only_when_it_matters(tmp_path, capsys):
    write(tmp_path / "runs", "explore-1", rows(60, lambda t: (2.0 * t, 0.0)), "time is up")  # fmt: skip
    assert w.main(["alarm", *args(tmp_path)]) == 0 and not capsys.readouterr().out
    write(tmp_path / "runs", "explore-2", rows(9, lambda t: (2.0 * t, 0.0), health=0.2))
    assert w.main(["alarm", *args(tmp_path)]) == 1
    assert "health was down to 0.2" in capsys.readouterr().out


def test_better_or_worse_needs_enough_rounds():
    now = {"per_minute": 20, "minutes": 20}
    old = [{"per_minute": x, "minutes": 20} for x in (10, 12, 16)]
    assert w.against(now, old[:2]) == "too little to compare"
    assert w.against(now, old) == "best of 4 rounds"
    assert w.against(now | {"per_minute": 13}, old).startswith("as usual")
    assert w.against(now | {"minutes": 2}, old) == "too little to compare"


def test_the_close_look_is_at_most_25_rows(tmp_path, capsys):
    write(tmp_path / "runs", "explore-1", rows(300, lambda t: (0.0, 0.0), squares=lambda t: 1))  # fmt: skip
    w.main(["show", "explore-1", "stuck", *args(tmp_path)])
    assert 10 < len(capsys.readouterr().out.splitlines()) <= 25


def test_only_unread_messages_once(tmp_path):
    s = importlib.util.spec_from_file_location(
        "messages_for_test", ROOT / "devtools" / "video_handoff" / "messages.py"
    )
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    msgs = [{"to": "bot", "text": "a"}, {"to": "pc", "text": "b"}]
    f = tmp_path / "seen.json"
    assert [x["text"] for x in m.unread("bot", msgs, f)] == ["a"]
    assert m.unread("bot", msgs, f) == []
    assert m.unread("bot", [], f) == []  # not readable for a moment
    msgs.append({"to": "bot", "text": "c"})
    assert [x["text"] for x in m.unread("bot", msgs, f)] == ["c"]
    assert [x["text"] for x in m.unread("pc", msgs, f)] == ["b"]
