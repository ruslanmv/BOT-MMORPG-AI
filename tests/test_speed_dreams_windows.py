"""The double-click installer for Windows, tried on a real Windows computer (GitHub's) with a pretend game folder."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

BAT = Path(__file__).resolve().parents[1] / "devtools/speed_dreams/install-windows.bat"
NEEDED = ("botmmo.xml", "driver-weights.txt", "car-setup.xml", "windows/botmmo.dll")
on_windows = pytest.mark.skipif(sys.platform != "win32", reason="a Windows installer")


@pytest.fixture
def pc(tmp_path):
    pack, programs = tmp_path / "my pack", tmp_path / "Program Files (x86)"
    for f in NEEDED:
        (pack / "driver" / f).parent.mkdir(parents=True, exist_ok=True)
        (pack / "driver" / f).write_text(f)
    text = BAT.read_text(encoding="utf-8")
    for name in ("INSTALL", "REMOVE"):
        (pack / f"{name}-windows.bat").write_bytes(text.replace("\n", "\r\n").encode())
    game = programs / "Speed Dreams (2.4.2)"
    for d in (
        "bin",
        "share/games/speed-dreams-2/drivers",
        "lib/games/speed-dreams-2/drivers",
    ):
        (game / d).mkdir(parents=True)
    (game / "bin/speed-dreams-2.exe").write_text("x")
    return pack, programs, game


def start(pack, programs, name="INSTALL", *dropped):
    # capitals: Windows names have no upper and lower case, but a Python dict does
    env = {**os.environ, "BOTMMO_NO_PAUSE": "1", "PROGRAMFILES(X86)": str(programs)}
    r = subprocess.run(
        ["cmd", "/c", f"{name}-windows.bat", *map(str, dropped)],
        cwd=pack,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return r.stdout


@on_windows
def test_it_finds_the_game_and_leaves_nothing_behind(pc):
    pack, programs, game = pc
    before = sorted(game.rglob("*"))
    for _ in range(2):  # a second time is fine too
        out = start(pack, programs)
        assert "Done!" in out, out
    drivers = "games/speed-dreams-2/drivers/botmmo"
    assert sorted(p.name for p in (game / "share" / drivers).iterdir()) == sorted(
        NEEDED[:3]
    )
    assert (game / "lib" / drivers / "botmmo.dll").read_text() == "windows/botmmo.dll"
    assert "gone" in start(pack, programs, "REMOVE")
    assert sorted(game.rglob("*")) == before


@on_windows
def test_the_game_folder_can_be_dropped_on_it(pc, tmp_path):
    pack, _, game = pc
    nowhere = tmp_path / "empty"
    nowhere.mkdir()
    assert "can't find" in start(pack, nowhere)
    assert "Done!" in start(pack, nowhere, "INSTALL", game)


@on_windows
def test_it_says_what_is_wrong(pc):
    pack, programs, game = pc
    (pack / "driver/car-setup.xml").unlink()
    before = sorted(game.rglob("*"))
    assert "Unpack the whole zip" in start(pack, programs)
    assert sorted(game.rglob("*")) == before


def test_it_only_touches_its_own_folder():
    text = BAT.read_text(encoding="utf-8")
    assert text.isascii()  # other letters look broken in a Windows console
    lines = [x for x in text.splitlines() if "rmdir" in x or "del /q" in x]
    assert lines and all('"%A%' in x or '"%B%' in x for x in lines)
    assert all(
        x.rstrip('"').endswith("botmmo")
        for x in text.splitlines()
        if x.startswith(('set "A=', 'set "B='))
    )
