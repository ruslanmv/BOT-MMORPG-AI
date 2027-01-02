"""The Speed Dreams download: the installer adds the driver, takes it out again and leaves the rest of the game alone."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="a Linux installer")


@pytest.fixture
def pack(tmp_path):
    d = tmp_path / "pack" / "driver"
    d.mkdir(parents=True)
    (d / "botmmo.cpp").write_text('extern "C" int moduleTerminate() { return 0; }')
    for f in ("botmmo.xml", "driver-weights.txt", "car-setup.xml"):
        (d / f).write_text(f)
    shutil.copy(ROOT / "devtools/speed_dreams/install.py", tmp_path / "pack")
    return tmp_path / "pack"


def game(tmp_path, headers=True):
    top = tmp_path / "game"
    share, lib = (top / x / "games/speed-dreams-2/drivers" for x in ("share", "lib64"))
    for d in (share, lib):
        d.mkdir(parents=True)
    if headers:
        (top / "include/speed-dreams-2").mkdir(parents=True)
    return top, share, lib


def run(pack, *args):
    return subprocess.run(
        [sys.executable, str(pack / "install.py"), *map(str, args)],
        capture_output=True,
        text=True,
    )


@pytest.mark.skipif(not shutil.which("g++"), reason="needs g++")
def test_put_in_and_take_out(pack, tmp_path):
    top, share, lib = game(tmp_path)
    before = sorted(top.rglob("*"))
    assert run(pack, top).returncode == 0
    assert (share / "botmmo/driver-weights.txt").is_file()
    assert (lib / "botmmo/botmmo.so").is_file()
    assert run(pack, "--remove", top).returncode == 0
    assert sorted(top.rglob("*")) == before


def test_a_missing_piece_changes_nothing(pack, tmp_path):
    top, _, _ = game(tmp_path, headers=False)
    before = sorted(top.rglob("*"))
    r = run(pack, top)
    assert r.returncode != 0 and "g++" in r.stderr
    assert sorted(top.rglob("*")) == before
    assert "can't find" in run(pack, tmp_path / "nothing").stderr


def test_only_a_passed_and_unchanged_driver_is_packed(monkeypatch):
    for d in ("devtools/torcs", "devtools/play", "devtools/speed_dreams"):
        monkeypatch.syspath_prepend(str(ROOT / d))
    for m in ("final", "sd", "tracks", "package", "windows", "pack"):
        monkeypatch.delitem(sys.modules, m, raising=False)
    import pack as P

    assert json.loads(P.F.RESULT.read_text())["verdict"]["passed"] is True
    code = P.player_code()
    assert "driver-weights.txt" in code and "drivers/bt/2" not in code
    start = code.split("int moduleInitialize", 1)[1]
    assert "keepOurName();" in start[:60]  # 2.4.2 gives our driver to made-up opponents
    assert "10 * sizeof(tModInfo)" not in code  # this crashed 2.4.2
    for m in ("final", "sd", "tracks", "package", "windows", "pack"):
        sys.modules.pop(m, None)
