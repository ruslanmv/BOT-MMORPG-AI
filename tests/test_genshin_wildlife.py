import gzip
import json
import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "genshin_finder")
)
import wildlife  # noqa: E402


def test_animals_are_read_with_how_they_are_collected(tmp_path):
    data = {"data": {"English": {"animals": {
        "a": {"name": "Anemo Crystalfly", "categoryText": "Other", "countType": "COUNT_TYPE_CAPTURE"},
        "b": {"name": "Blue-Fin Bass", "categoryText": "Fish", "countType": "COUNT_TYPE_NONE"},
        "c": {"name": "Jade Heartfeather Bass", "categoryText": "Fish", "countType": "COUNT_TYPE_FISH"},
    }}}}  # fmt: skip
    with gzip.open(tmp_path / "english-animals.gz", "wt", encoding="utf-8") as f:
        json.dump(data, f)
    out = wildlife.make(tmp_path)
    how = {a["name"]: a["how"] for a in out["animals"]}
    assert how == {
        "Anemo Crystalfly": "capture",
        "Blue-Fin Bass": "none",
        "Jade Heartfeather Bass": "fish",
    }
    assert "Cook" in out["never_press"] and out["checked_in_the_game"] is False


def test_the_made_file_has_the_creatures_seen_on_the_pc():
    """wildlife.json is made on the PC (like items.json, it is not kept in git)."""
    import pytest

    p = Path(wildlife.__file__).with_name("wildlife.json")
    if not p.exists():
        pytest.skip("wildlife.json is made by wildlife.py on the PC")
    names = {a["name"] for a in json.loads(p.read_text(encoding="utf-8"))["animals"]}
    assert {"Anemo Crystalfly", "Blue Horned Lizard", "Blue-Fin Bass"} <= names
