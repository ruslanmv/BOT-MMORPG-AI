"""One entrance to all ways of finding enemies: joining, trusting, and the teacher for the network."""

import json
import sys
from pathlib import Path

import pytest

np, cv2 = pytest.importorskip("numpy"), pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "foes"))
import foes  # noqa: E402
import teach  # noqa: E402
from foes import Group, Sign  # noqa: E402

BOX = (0.4, 0.4, 0.5, 0.5)


def with_bar(x=640, y=300, n=50):
    im = np.full((720, 1280, 3), (90, 140, 90), np.uint8)
    im[y : y + 5, x : x + n] = (40, 40, 235)
    return im


def test_one_look_is_not_believed_two_are():
    g = Group()
    assert not g.look(0.0, 0, {"bar": [Sign(5, BOX)]})
    assert len(g.look(0.25, 0, {"bar": [Sign(6, BOX)]})) == 1


def test_two_ways_at_once_are_one_enemy_and_believed():
    (f,) = Group().look(0.0, 0, {"bar": [Sign(5, BOX)], "body": [Sign(7, BOX)]})
    assert set(f.by) == {"bar", "body"}


def test_a_mark_alone_must_stay_a_second():
    g = Group()
    known = [len(g.look(i * 0.25, 0, {"mark": [Sign(120)]})) for i in range(6)]
    assert known[2] == 0 and known[5] == 1


def test_an_enemy_stays_known_when_the_camera_turns_away():
    g = Group()
    for i in range(3):
        g.look(i * 0.25, 0, {"bar": [Sign(10, BOX)]})
    (f,) = g.look(3.0, 180, {})
    assert f.way == 10 and f.box is None
    assert not g.look(9.0, 180, {})


def test_two_near_each_other_stay_two():
    g = Group()
    for i in range(3):
        g.look(i * 0.25, 0, {"bar": [Sign(-15, BOX), Sign(15, BOX)]})
    assert len(g.known) == 2


def test_friends_never_count_as_enemies():
    f = foes.Foes("genshin", ways=["bar"], trust=["bar"])
    for i in range(3):
        f.group.look(i * 0.25, 0, {"people": [Sign(0, BOX, "friend")]}, ("people",))
    assert f.friends() and not f.near(0.5)


def test_without_a_pass_it_is_only_a_hint():
    for trust, sure in (([], 0), (["bar"], 1)):
        f = foes.Foes("genshin", ways=["bar"], trust=trust)
        for i in range(3):
            f.look(i * 0.25, with_bar(), 0, health=1.0)
        assert len(f.near(0.5)) == sure and len(f.near(0.5, hints=True)) == 1


def test_missing_weights_do_not_stop_the_others():
    f = foes.Foes("genshin", trust=["bar"])
    assert "bar" in f.ways and ("body" in f.ways or "body" in f.why_not)


def test_the_teacher_from_pictures_to_labels(tmp_path):
    src, out = tmp_path / "run-1", tmp_path / ".dev-data" / "t"
    src.mkdir()
    cv2.imwrite(str(src / "a.png"), with_bar())
    cv2.imwrite(str(src / "b.png"), with_bar(n=0))
    assert teach.main(["propose", "--pictures", str(src), "--out", str(out)]) == 0
    teach.main(["sheet", "--out", str(out)])
    assert (out / "sheet-01.png").exists()
    teach.main(["keep", "--out", str(out), "--yes", "1", "--no", "2"])
    teach.main(["write", "--out", str(out)])
    rows = [json.loads(x) for x in (out / "labels.jsonl").read_text().splitlines()]
    assert [len(r["boxes"]) for r in rows] == [1, 0]
    x0, y0, x1, y1 = rows[0]["boxes"][0]
    assert x0 < 665 / 1280 < x1 and y0 > 305 / 720


def test_the_teacher_refuses_a_public_folder(tmp_path):
    with pytest.raises(SystemExit):
        teach.main(
            ["propose", "--pictures", str(tmp_path), "--out", str(tmp_path / "x")]
        )
