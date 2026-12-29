import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "game_knowledge")
)
import game_brief as gb  # noqa: E402


def test_the_smallest_action_space_that_holds_what_the_game_needs():
    assert gb.space_for(gb.needs({"W", "A", "S", "D"}, {})) == "basic"
    assert gb.space_for(gb.needs({"W", "Space"}, {})) == "standard"
    assert gb.space_for(gb.needs({"W", "E", "Q", "LMB"}, {"fighting": [1]})) == "combat"


def test_keys_are_read_from_the_controls_text():
    assert set(
        gb.KEY.findall("Press W to walk, Space to jump and E for the skill")
    ) == {"W", "Space", "E"}
