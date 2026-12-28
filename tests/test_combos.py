import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_map" / "night")
)
import combos  # noqa: E402

KEQING = {
    "name": "Keqing",
    "e": {"cooldown_s": 7.5},
    "q": {"cooldown_s": 12, "energy": 40},
    "twice": True,
    "role": "damage",
}


def test_the_skill_opens_and_waits_for_its_cooldown():
    c = combos.Combo(KEQING)
    assert c.next_keys(0.0) == ["e", "e", "click", "click", "click", "click", "q"]
    assert c.next_keys(3.0) == ["click"] * 4  # skill and burst cooling down
    assert c.next_keys(8.0)[:2] == ["e", "e"]  # 7.5 s later the skill again
    assert "q" in c.next_keys(12.5)
