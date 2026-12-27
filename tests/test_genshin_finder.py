"""The loot finder: right answers for known items, private places, and never a chest when something is unknown."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools" / "genshin_finder"))  # fmt: skip
import finder  # noqa: E402

H = 3600
needs_list = pytest.mark.skipif(
    not (finder.HERE / "items.json").exists(),
    reason="item list not built on this computer",
)


def first(q):
    return finder.find(q)["items"][0]


@needs_list
@pytest.mark.parametrize(
    "asked,name,way,region",
    [("cor lapis", "Cor Lapis", "mine", "Liyue"), ("Sweet flowers", "Sweet Flower", "pick", None), ("slime condensat", "Slime Condensate", "fight", None),
     ("crystal core", "Crystal Core", "catch", None), ("Medaka", "Medaka", "fish", None), ("birch wood", "Birch Wood", "cut", None),
     ("guide to charity", "Guide to Charity", "domain", "Snezhnaya"), ("everflame seed", "Everflame Seed", "boss", None),
     ("electroculus", "Electroculus", "pick", None), ("common chest", "Common Chest", "open", None)],
)  # fmt: skip
def test_known_items(asked, name, way, region):
    x = first(asked)
    assert x["name"] == name and x["how"][0].startswith(way)
    assert region is None or region in x["regions"]


@needs_list
def test_every_item_is_complete():
    for x in finder.items().values():
        assert set(x["ways"]) <= set(finder.HOW) and x["back_after_h"] in (None, 0, 12, 24, 48, 72)  # fmt: skip
        assert not x["kind"].startswith("Local Specialty") or (x["outside"] and x["regions"])  # fmt: skip
    assert len(finder.items()) > 900


@needs_list
def test_unknown_and_empty():
    assert (
        finder.find("a flying pizza")["found"] == 0 and finder.find("  ")["found"] == 0
    )
    assert "error" in finder.listing(way="steal")
    assert "Cor Lapis" in finder.listing("Liyue", "mine")["names"]


@needs_list
def test_resin_is_always_told():
    assert "Resin" in first("emblem of severed fate")["note"] and "note" not in first("cor lapis")  # fmt: skip


@needs_list
def test_places_are_private_and_remember_what_was_taken(tmp_path):
    with pytest.raises(ValueError, match="private"):
        finder.Places(tmp_path)
    p = finder.Places(tmp_path / ".dev-data" / "loot")
    p.note("Cor Lapis", "a", (10, 0), now=0)
    p.note("Cor Lapis", "a", (11, 1), taken=True, now=10)  # the same spot
    p.note("Common Chest", "a", (0, -20), now=0)
    p.note("Sweet Flower", "a", (3, 0), now=0)
    p.note("Cor Lapis", "b", (1, 0), now=0)
    p = finder.Places(p.folder)  # read again
    assert len(p.all) == 4
    got = p.near("a", (0, 0), ["cor lapis"], now=20 * H)
    assert [(q["item"], q["way"]) for q in got] == [("Common Chest", 0)]
    assert [q["item"] for q in p.near("a", (0, 0), ["cor lapis"], now=49 * H)] == ["Cor Lapis", "Common Chest"]  # fmt: skip
    assert len(p.near("a", (0, 0), now=49 * H)) == 3
    p.note("Common Chest", "a", (0, -20), taken=True, now=50 * H)
    assert "Common Chest" not in [q["item"] for q in p.near("a", (0, 0), now=9999 * H)]
    with pytest.raises(ValueError):
        p.note("Gold Bar", "a", (0, 0))


def test_chest_only_when_everything_is_known_and_safe():
    ok = {"away_px": 10, "enemies": 0, "health": 0.9, "walking": True}
    assert finder.chest_now(**ok) == (True, "go there")
    assert finder.chest_now(**ok, prompt="open") == (True, "press F once")
    for bad in ({"enemies": None}, {"enemies": 2}, {"health": None}, {"health": 0.3}, {"walking": False}, {"away_px": 80}, {"prompt": "talk"}):  # fmt: skip
        assert finder.chest_now(**(ok | bad))[0] is False


def test_without_the_list_the_finder_says_what_to_do(tmp_path, monkeypatch):
    finder.items.cache_clear()
    monkeypatch.setattr(finder, "HERE", tmp_path)
    with pytest.raises(FileNotFoundError, match="build.py"):
        finder.items()
    finder.items.cache_clear()
