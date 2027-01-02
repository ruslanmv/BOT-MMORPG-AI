"""Private second Blobby build. Use the same Debian toolchain as build.py.

With BOTMMO_DEV=1 and PYTHONPATH=src, prepare a trusted v1 tree with
python -m devtools.blobby_volley.build --fetch
python -m devtools.blobby_volley.second_engine --fetch

The second command fetches only the pinned game archive for two stock scripts.
For an offline build, omit --fetch and point --source at a v1 tree containing
engine/data/scripts/old/{com_10hB1,gintonicV8}.lua. Use a fresh --work directory.
Set BOTMMO_BLOBBY_ENGINE to the printed path. Never overwrite the first build.
"""

import argparse
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

from bot_mmorpg.plugins.gameplay import volley_driver

from . import build as original

DEFAULT = original.DEFAULT.with_name("blobby-volley-v2")
ENGINE = "df54040a53c7503eccd3337ce5aeee5c054d9d02e601d4810a422e6ff61ff38c"
ASSETS = "2fa8b28723992320e8f0a42e4690e75d4e79f0d1aa5b1388b136c13ccd394bf9"
RECIPE = "4d92b06de0f3b476978fbce51f229d48e2ea484fc714c94281265f13f701a82b"
BRIDGE = "bfaa374872c9ea9876e2993ecce585d902adc0b2cc66f57d26ea44d21d3997e7"
OPPONENTS = ("old/com_10hB1", "old/gintonicV8")
REPLACE = dict(zip(("com_11", "gintonicV9"), OPPONENTS))
LUA = tuple(
    f"scripts/{REPLACE[Path(name).stem]}.lua" if Path(name).stem in REPLACE else name
    for name in original.LUA
)


def _read(file):
    if file.resolve() != file or not file.is_file():
        raise ValueError(f"Missing or linked Blobby file {file}")
    return file.read_bytes()


def _manifest(work):
    lines = []
    for name in LUA:
        data = _read(work / "engine/data" / name)
        lines.append(f"{original.digest(data)}  {name}\n")
    listing = "".join(lines).encode()
    if original.digest(listing) != ASSETS:
        raise ValueError("Unexpected stock rules or opponent")
    return listing


def _ready(binary):
    if (
        not os.access(binary, os.X_OK)
        or original.digest(_read(binary)) != ENGINE
        or _read(binary.with_name("engine.sha256")) != (ENGINE + "\n").encode()
        or _read(binary.with_name("assets.sha256")) != _manifest(binary.parent)
    ):
        raise ValueError("Unexpected second Blobby Volley 2 build")
    return binary


def checked_engine():
    return _ready(volley_driver.engine_path())


class Session(volley_driver.Session):
    @staticmethod
    def _checked_engine():
        return checked_engine()


def _stage_inputs(source, tmp):
    # Isolate only the pinned inputs, even when using a full source checkout.
    for tree in original.TREES:
        base = source / tree
        for file in base.rglob("*"):
            rel = file.relative_to(base).as_posix()
            if not file.is_file() or not original.wanted(tree, rel):
                continue
            if tree == "sdk" and rel == "usr/include/physfs.h":
                continue  # The recipe builds PhysFS from its own source.
            dest = tmp / tree / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(_read(file))
    original.verify_inputs(tmp)


def _stage_assets(source, output, fetch):
    extra = {}
    if fetch:
        raw = original.download(*original.SOURCE)
        wanted = {f"data/scripts/{b}.lua" for b in OPPONENTS}
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            for entry in archive:
                name = Path(*Path(entry.name).parts[1:]).as_posix()
                if entry.isfile() and name in wanted:
                    extra[name] = archive.extractfile(entry).read()
        if extra.keys() != wanted:
            raise ValueError("Missing stock scripts in pinned archive")
    for name in LUA:
        rel = f"data/{name}"
        dest = output / "engine" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(extra[rel] if rel in extra else _read(source / "engine" / rel))
    (output / "assets.sha256").write_bytes(_manifest(output))


def build(source, work, fetch=False):
    if os.environ.get("BOTMMO_DEV") != "1":
        raise RuntimeError("Private build. Set BOTMMO_DEV=1.")
    source, work = Path(os.path.abspath(source)), Path(os.path.abspath(work))
    if work.resolve() != work or work.exists():
        raise ValueError("Choose a fresh second build directory without links")
    work.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work.parent) as folder:
        tmp = Path(folder)
        output = tmp / "output"
        _stage_inputs(source, tmp)
        _stage_assets(source, output, fetch)
        # Reuse the unmodified recipe. Only the two allowlisted names change.
        path = Path(original.__file__).resolve()
        recipe = _read(path)
        bridge = _read(path.with_name("bridge.cpp"))
        for old, new in REPLACE.items():
            bridge = bridge.replace(f'"{old}"'.encode(), f'"{new}"'.encode())
        if original.digest(recipe) != RECIPE or original.digest(bridge) != BRIDGE:
            raise ValueError("Unexpected Blobby build recipe or bridge")
        (tmp / "bridge.cpp").write_bytes(bridge)
        (tmp / "build.py").write_bytes(recipe)
        subprocess.run(
            [sys.executable, "-I", "-B", tmp / "build.py", "--work", tmp],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        for name in ("blobby-play", "engine.sha256"):
            (tmp / name).rename(output / name)
        _ready(output / "blobby-play")
        output.rename(work)
    return work / "blobby-play"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--source", type=Path, default=original.DEFAULT)
    parser.add_argument("--work", type=Path, default=DEFAULT)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    print(build(args.source, args.work, args.fetch))
