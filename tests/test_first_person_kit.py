"""The first-person kit: a new project starts complete, and nothing existing is ever overwritten."""

import importlib.util
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1] / "devtools" / "first_person_kit"


def load(name):
    spec = importlib.util.spec_from_file_location(f"first_person_kit_{name}", KIT / f"{name}.py")  # fmt: skip
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ARGS = ["luanti_stone", "--game", "Luanti", "--task", "mine 5 stone"]


def test_new_project_is_complete_and_valid(tmp_path):
    kit = load("new_game")
    assert kit.main([*ARGS, "--root", str(tmp_path)]) == 0
    out = tmp_path / "devtools" / "luanti_stone"
    for f in ("game.py", "record.py", "eyes.py", "player.py", "play.py", "batch.py", "film.py", "aiwood/init.lua"):  # fmt: skip
        assert (out / f).is_file(), f
    for f in out.glob("*.py"):
        text = f.read_text()
        compile(text, str(f), "exec")
        assert "luanti_wood" not in text
    rule = (tmp_path / "docs" / "luanti-stone-task.md").read_text()
    assert "mine 5 stone" in rule and "Pass rule" in rule


def test_never_overwrites(tmp_path):
    kit = load("new_game")
    kit.main([*ARGS, "--root", str(tmp_path)])
    mine = tmp_path / "devtools" / "luanti_stone" / "player.py"
    mine.write_text("my work")
    with pytest.raises(SystemExit):
        kit.main([*ARGS, "--root", str(tmp_path)])
    assert mine.read_text() == "my work"


def test_bad_names_are_refused(tmp_path):
    kit = load("new_game")
    for name in ("../x", "A", "with space"):
        with pytest.raises(SystemExit):
            kit.main([name, *ARGS[1:], "--root", str(tmp_path)])


@pytest.mark.skipif(sys.platform != "linux", reason="needs a Linux screen")
def test_the_screen_stops_when_there_is_no_window():
    import shutil

    pytest.importorskip("Xlib")
    pytest.importorskip("mss")
    if not shutil.which("Xvfb"):
        pytest.skip("no Xvfb")
    s = load("screen").Screen(["sleep", "30"], "no such window", display=":149", wait=1)
    with pytest.raises(RuntimeError, match="no window"):
        s.start()
    s.close()
    assert s.game.poll() is not None and s.xvfb.poll() is not None
