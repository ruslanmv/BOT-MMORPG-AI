"""The importer of free Minecraft recordings (devtools/open_datasets/basalt.py), without the internet."""

import json
import sys
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "open_datasets")
)
import basalt  # noqa: E402


def step(dx=0.0, keys=("w",), gui=False):
    return {
        "mouse": {"dx": dx},
        "keyboard": {"keys": [f"key.keyboard.{k}" for k in keys]},
        "isGuiOpen": gui,
    }


def test_a_row_says_what_came_after_the_picture():
    steps = [step() for _ in range(20)] + [
        step(10.0, ("w", "space")) for _ in range(40)
    ]
    r = {x["i"]: x for x in basalt.rows(steps, 60)}
    assert r[0]["turn"] == 0 and r[0]["walk"] == 1 and r[0]["jump"] == 0
    assert r[20]["turn"] == pytest.approx(20 * 10 * 0.15) and r[20]["jump"] == 1
    assert r[10]["turn"] == pytest.approx(15.0) and max(r) <= 40


def test_menus_are_left_out():
    steps = [step(gui=30 <= i < 35) for i in range(80)]
    assert [x["i"] for x in basalt.rows(steps, 80)] == [0, 10, 40, 50]


def test_every_session_gets_its_turn():
    u = [f"{basalt.HOST}data/find-cave/Player1-aa-2022-{i}.mp4" for i in range(9)]
    u += [f"{basalt.HOST}data/find-cave/Player2-bb-2022-1.mp4"]
    first = basalt.in_turn(u)[:2]
    assert {basalt.names(x)[1] for x in first} == {"Player1-aa", "Player2-bb"}
    assert basalt.in_turn(u[::-1]) == basalt.in_turn(u)


def test_only_small_pictures_stay(tmp_path):
    src = tmp_path / "Player7-cc-20220101-1.mp4"
    v = cv2.VideoWriter(str(src), cv2.VideoWriter_fourcc(*"mp4v"), 20, (640, 360))
    for i in range(60):
        v.write(np.full((360, 640, 3), i * 4, np.uint8))
    v.release()
    src.with_suffix(".jsonl").write_text(
        "\n".join(json.dumps(step()) for _ in range(60))
    )
    out = tmp_path / ".dev-data"
    _, n = basalt.one(src.as_uri(), out)
    rows = [
        json.loads(x) for x in (out / src.stem / "rows.jsonl").read_text().splitlines()
    ]
    assert n == len(rows) == 4 and rows[0]["player"] == "Player7"
    assert not list(out.rglob("*.mp4"))
    assert cv2.imread(str(out / src.stem / rows[2]["picture"])).shape == (180, 320, 3)
    assert basalt.one(src.as_uri(), out) == (0.0, 0)  # not fetched twice


def test_recordings_never_go_into_git(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["basalt.py", "--out", str(tmp_path / "x")])
    with pytest.raises(SystemExit):
        basalt.main()
