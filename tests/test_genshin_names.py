"""From the text of a prompt to one item: right, or nothing. Never a guess."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "genshin_finder"))  # fmt: skip
import finder  # noqa: E402
import names  # noqa: E402

if not (Path(finder.__file__).with_name("items.json")).exists():
    pytest.skip("items.json is not made on this computer (build.py)", allow_module_level=True)  # fmt: skip


@pytest.mark.parametrize(
    "text,item",
    [("Sweet Flower", "Sweet Flower"), ("SweetFlower x3", "Sweet Flower"), ("White lron Chunk", "White Iron Chunk"), ("Iron Chunk", "Iron Chunk"),
     ("Swee Flower", "Sweet Flower"), ("Cor Lapis ", "Cor Lapis"), ("Violetgras", "Violetgrass"),
     ("Chunk", None), ("Slime", None), ("Agate", None), ("Teleport Waypoint", None), ("Katheryne", None), ("Open", None), ("", None), ("F", None),
     ("Agnidus Agate", None), ("Crystal", None)],
)  # fmt: skip
def test_text_to_item(text, item):
    assert names.item_of(text) == item


def test_every_item_is_itself_and_never_another_when_letters_are_missing():
    for key, name in list(names.known().items())[::9]:
        assert names.item_of(name) in (name, names.known()[key])
        assert names.item_of(name[: len(name) // 2]) in (None, name) or names.letters(name[: len(name) // 2]) in names.known()  # fmt: skip
        for i in range(0, len(name), 3):
            assert names.item_of(name[:i] + name[i + 1 :]) in (None, name)


def test_the_rule():
    good = [("Mint", "Mint")] * 99 + [("Mint", None)]
    assert names.score(good + [(None, None)])["pass"]
    assert not names.score(good + [(None, "Mint")])["pass"]
    assert not names.score(good[:-3] + [("Mint", "Apple")] * 3)["pass"]


def test_finds_get_names_only_when_sure(tmp_path):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    import json

    (tmp_path / "run").mkdir()
    for k in range(4):
        cv2.imwrite(str(tmp_path / f"{k}.png"), np.full((48, 320, 3), k, np.uint8))
    f = [{"kind": k, "pos": [i * 20, 0], "seen": 5.0, "pressed": p, "row": r}
         for i, (k, p, r) in enumerate([("item", 9.0, "0.png"), ("item", None, "1.png"), ("item", None, "2.png"), ("chest", None, "3.png"), ("item", None, None)])]  # fmt: skip
    file = tmp_path / "run" / "m.finds.jsonl"
    file.write_text("".join(json.dumps(x) + "\n" for x in f))
    say = ["Mint", None, "Common Chest", "Common Chest"]
    places = finder.Places(tmp_path / ".dev-data")
    n = names.fill(file, "m", places, read=lambda im: (say[int(im[0, 0, 0])], ""))
    assert n == {"finds": 5, "named": 2, "no_picture": 1, "no_name": 2}
    assert [(p["item"], p["taken"]) for p in places.all] == [("Mint", 9.0), ("Common Chest", None)]  # fmt: skip
    names.fill(file, "m", places, read=lambda im: (say[int(im[0, 0, 0])], ""))
    assert len(places.all) == 2  # twice changes nothing


def test_a_check_belongs_to_one_reader(tmp_path):
    import json

    f = tmp_path / "names_checked.json"
    assert not names.passed(tmp_path)
    ok = {"version": names.version(), "pass": True, "enough": True}
    f.write_text(json.dumps(ok))
    assert names.passed(tmp_path)
    f.write_text(json.dumps(ok | {"version": "old"}))
    assert not names.passed(tmp_path)
