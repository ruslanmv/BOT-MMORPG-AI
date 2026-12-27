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
