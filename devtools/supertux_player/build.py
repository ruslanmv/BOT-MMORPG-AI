"""Build a windowless SuperTux 0.6.3 that a program can play (dev only, nothing ships in Git).

    BOTMMO_DEV=1 python -m devtools.supertux_player.build

Needs the official source (GPL-3.0) in .dev-data/supertux/src; fetch() gets and checks it.
"""

import hashlib
import os
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
ROOT = Path(".dev-data/supertux").resolve()
SOURCE = ROOT / "src/SuperTux-v0.6.3-Source"
DATA = Path("/usr/share/games/supertux2")  # from the Ubuntu package supertux-data
PROGRAM = ROOT / "tux-agent"
URL = (
    "https://github.com/SuperTux/supertux/releases/download/v0.6.3/SuperTux-v0.6.3-Source.tar.gz"
)
SHA = "f7940e6009c40226eb34ebab8ffb0e3a894892d891a07b35d0e5762dd41c79f6"


def fetch():
    if (SOURCE / "CMakeLists.txt").exists():
        return
    (ROOT / "src").mkdir(parents=True, exist_ok=True)
    pack = ROOT / "source.tar.gz"
    urllib.request.urlretrieve(URL, pack)
    if hashlib.sha256(pack.read_bytes()).hexdigest() != SHA:
        raise SystemExit("the SuperTux source is not the expected file")
    with tarfile.open(pack) as tar:
        keep = [m for m in tar if "/data/" not in m.name and "/.git" not in m.name]
        tar.extractall(ROOT / "src", members=keep, filter="data")
    pack.unlink()


def patch(name, *changes):
    """Change a file of the game's source, always starting from the original."""
    file = SOURCE / name
    keep = file.with_name(file.name + ".original")
    if not keep.exists():
        shutil.copy(file, keep)
    text = keep.read_text()
    for old, new in changes:
        if text.count(old) != 1:
            raise SystemExit(f"{name} is not the expected version")
        text = text.replace(old, new)
    if text != file.read_text():
        file.write_text(text)


def moving_pictures():
    """Without a window nothing is drawn, and the game moves its animations on only while drawing.

    Enemies that wait for the end of an animation would then wait for ever: another game than people play.
    So every animation that exists is moved on once per tick (found by the AI Video Studio session).
    """
    patch("src/sprite/sprite.hpp", ("  ~Sprite();\n", "  ~Sprite();\n  static void update_all();\n"))
    patch(
        "src/sprite/sprite.cpp",
        ('#include "video/surface.hpp"\n', '#include "video/surface.hpp"\n#include <unordered_set>\n\nstatic std::unordered_set<Sprite*> s_all;\n\nvoid\nSprite::update_all()\n{\n  for (Sprite* one : s_all) one->update();\n}\n'),
        ('  m_action(m_data.get_action("normal"))\n{\n', '  m_action(m_data.get_action("normal"))\n{\n  s_all.insert(this);\n'),
        ("  m_action(other.m_action)\n{\n", "  m_action(other.m_action)\n{\n  s_all.insert(this);\n"),
        ("Sprite::~Sprite()\n{\n", "Sprite::~Sprite()\n{\n  s_all.erase(this);\n"),
    )


def build():
    if os.environ.get("BOTMMO_DEV") != "1":
        raise SystemExit("set BOTMMO_DEV=1: this is a developer tool")
    fetch()
    menu = SOURCE / "data/levels/misc/menu.stl.in"
    if not menu.exists():
        menu.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(DATA / "levels/misc/menu.stl", menu)
    main = SOURCE / "src/supertux/main.cpp"
    keep = main.with_suffix(".original")
    if not keep.exists():
        shutil.copy(main, keep)
    text = keep.read_text()
    first, last = "Main::launch_game(", "  if (!args.filenames.empty())\n  {\n    for(const auto& start_level"
    for mark in (first, last):
        if text.count(mark) != 1:
            raise SystemExit("main.cpp is not the expected version")
    text = text.replace(last, '  if (getenv("TUX_AGENT")) return agent::run(*m_savegame);\n\n' + last)
    text = text.replace("void\n" + first, f'#include "{HERE.resolve()}/agent.cpp"\n\nvoid\n' + first)
    main.write_text(text)
    moving_pictures()
    made = SOURCE / "build"
    made.mkdir(exist_ok=True)
    flags = ["-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_CXX_FLAGS=-w -include memory", "-DENABLE_OPENGL=OFF"]
    subprocess.run(["cmake", "..", *flags], cwd=made, check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["nice", "-n", "15", "make", "-j4"], cwd=made, check=True)
    shutil.copy(made / "supertux2", PROGRAM.with_suffix(".new"))
    PROGRAM.with_suffix(".new").replace(PROGRAM)  # a running game keeps its old file
    print("ready:", PROGRAM)


if __name__ == "__main__":
    build()
