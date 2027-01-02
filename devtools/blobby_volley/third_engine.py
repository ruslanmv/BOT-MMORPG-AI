"""Private Debian 13 build for the third Blobby Volley challenge.

Use BOTMMO_DEV=1, PYTHONPATH=src and the toolchain documented in build.py.
Prepare the original source tree with python -m devtools.blobby_volley.build --fetch
then run python -m devtools.blobby_volley.third_engine --fetch to get the
two additional stock scripts from the same pinned upstream archive.

For an offline build, omit --fetch and set --source to a trusted v1 tree
including engine/data/scripts/old/{com_04d,com_10}.lua. Choose a fresh
--work directory. Set BOTMMO_BLOBBY_ENGINE to the printed path.
"""

import argparse
import io
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import tempfile

from bot_mmorpg.plugins.gameplay import volley_third
from bot_mmorpg.plugins.gameplay.volley_third import (
    ASSETS as ASSETS,
    ENGINE as ENGINE,
    Session as Session,
    checked_engine as checked_engine,
    read_file as _read,
)

from . import build as original, preflight
from .second_engine import RECIPE, _stage_inputs

DEFAULT = original.DEFAULT.with_name("blobby-volley-v3")
BRIDGE = "5da11ee108a5a54ef6812f98247e79b11dd7cafb222a51ce70ce28441edcc8b1"
OPPONENTS = ("old/com_04d", "old/com_10")
REPLACE = dict(zip(("com_11", "gintonicV9"), OPPONENTS))
LUA = tuple(
    f"scripts/{REPLACE[Path(name).stem]}.lua" if Path(name).stem in REPLACE else name
    for name in original.LUA
)


def _stock_scripts():
    wanted = {f"scripts/{bot}.lua" for bot in OPPONENTS}
    data = original.download(*original.SOURCE)
    scripts = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for entry in archive:
            parts = PurePosixPath(entry.name).parts
            if not entry.isfile() or parts[1:2] != ("data",):
                continue
            name = "/".join(parts[2:])
            if name in wanted:
                scripts[name] = archive.extractfile(entry).read()
    if scripts.keys() != wanted:
        raise ValueError("Missing stock scripts in pinned archive")
    return scripts


def _stage_assets(source, output, fetch):
    scripts = _stock_scripts() if fetch else {}
    lines = []
    for name in LUA:
        data = (
            scripts[name] if name in scripts else _read(source / "engine/data" / name)
        )
        dest = output / "engine/data" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        lines.append(f"{original.digest(data)}  {name}\n")
    manifest = "".join(lines).encode()
    if original.digest(manifest) != ASSETS:
        raise ValueError("Unexpected stock rules or opponent")
    (output / "assets.sha256").write_bytes(manifest)


def _stage_recipe(tmp):
    # Only the two stock script names differ. Reuse the pinned compiler recipe.
    path = Path(original.__file__).resolve()
    recipe = _read(path)
    bridge = _read(path.with_name("bridge.cpp"))
    for old, new in REPLACE.items():
        bridge = bridge.replace(f'"{old}"'.encode(), f'"{new}"'.encode())
    if original.digest(recipe) != RECIPE or original.digest(bridge) != BRIDGE:
        raise ValueError("Unexpected Blobby build recipe or bridge")
    (tmp / "bridge.cpp").write_bytes(bridge)
    (tmp / "build.py").write_bytes(recipe)


def build(source, work, fetch=False):
    if os.environ.get("BOTMMO_DEV") != "1":
        raise RuntimeError("Private build. Set BOTMMO_DEV=1.")
    source, work = Path(os.path.abspath(source)), Path(os.path.abspath(work))
    if work.resolve() != work or work.exists():
        raise ValueError("Choose a fresh third build directory without links")
    work.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work.parent) as folder:
        tmp = Path(folder)
        output = tmp / "output"
        _stage_recipe(tmp)
        _stage_inputs(source, tmp)
        _stage_assets(source, output, fetch)
        subprocess.run(
            [sys.executable, "-I", "-B", tmp / "build.py", "--work", tmp],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        for name in ("blobby-play", "engine.sha256"):
            (tmp / name).rename(output / name)
        volley_third.verify(output / "blobby-play")
        output.rename(work)
    return work / "blobby-play"


def compatibility():
    """Probe only the idle receiver on reserved seed 51 before registration."""
    return [
        {
            "opponent": opponent,
            "receiver": player,
            "delay": delay,
            "seed": 51,
            **preflight.probe(checked_engine(), opponent, player, delay),
        }
        for opponent in OPPONENTS
        for player in (0, 1)
        for delay in (8, 17, 24)
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--source", type=Path, default=original.DEFAULT)
    parser.add_argument("--work", type=Path, default=DEFAULT)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    print(build(args.source, args.work, args.fetch))
