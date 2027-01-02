"""Private Debian 13 x86-64 build of Blobby Volley 2's headless practice driver.

From a trusted checkout, with BOTMMO_DEV=1:

  python -m devtools.blobby_volley.build --fetch
  python -m devtools.blobby_volley.build

Set BOTMMO_BLOBBY_ENGINE to the printed absolute path (both commands accept
--work PATH). The first command downloads pinned upstream sources and SDK
inputs. The second rebuilds offline. Requires GCC/G++ 14, binutils, curl,
dpkg-deb, libSDL2-2.0.so.0 and libtinyxml2.so.11. No package installation,
window, network play, music, graphics or executable from the game download.
Run only in a private local workspace. The binary checksum detects changes
after a trusted build, it is not a signature authenticating third-party builds.

DuelMatch uses the original default.lua (win by two), ScriptedInputSource and
PhysicWorld. CLI arguments: opponent side seed points server difficulty.
Sides are absolute 0/1, points 3/5/15, difficulty 0 (strongest) through 25.
Read one initial state, then send one digit + newline per simulated tick
(75 Hz, bits left=1, right=2, jump=4). Each reply has 24 space-separated
numbers: tick, (x y vx vy) for left, right and ball, scores L/R, server,
touches L/R, active, down, winner (-1 until won), rotation and animations L/R.
EOF cancels. No score, timing or collision rules are replaced.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import subprocess
import tarfile
import tempfile

DEFAULT = Path(__file__).resolve().parents[2] / ".dev-data" / "blobby-volley"
SOURCE = (
    "pool/main/b/blobby/blobby_1.1.1+ds.orig.tar.xz",
    "bcd6be78762ef6d1cb076a14939189e59d56d86a6ef824fb392a60d20e4e9852",
)
PHYSFS = (
    "pool/main/libp/libphysfs/libphysfs_3.0.2.orig.tar.bz2",
    "304df76206d633df5360e738b138c94e82ccf086e50ba84f456d3f8432f9f863",
)
PACKAGES = (
    (
        "pool/main/l/lua5.3/liblua5.3-dev_5.3.6-2+b4_amd64.deb",
        "2f775594f42e661b90ba2ca8f63185127a4049c31a494aeff9cc2bd560dbd573",
    ),
    (
        "pool/main/t/tinyxml2/libtinyxml2-dev_11.0.0+dfsg-1+b1_amd64.deb",
        "e0c4ab5f64de4238d31603ee13ebb185b32353feb150d1832ec70bf9d948b783",
    ),
    (
        "pool/main/libs/libsdl2/libsdl2-dev_2.32.4+dfsg-1_amd64.deb",
        "277dc6373473df2079ed44ac8661575b97b39fa263bfa424b0324c1501d21413",
    ),
    (
        "pool/main/b/boost1.83/libboost1.83-dev_1.83.0-4.2_amd64.deb",
        "1f11fc6fb2ffe9378a0f0ebc8f2fd9223fb958b4a40bb9381c67a8857d947ca3",
    ),
)
TREES = {
    "engine": "b596fa95f16d90533dfb55754cfb4bdd0fc254f270da5e4688fec3475949fde7",
    "physfs": "7702e96107b1fd91fb7b17b325378499c032d69819f0547a46ea8fcce28a0193",
    "sdk": "3127cb3828fd6a833081c457c6f3bd2d111923b5f7f11f0d427ab7d43247ee5a",
}
ASSETS = "615d2ca86917e5077b57ce7c35eae9ff0c256592dd1dac825952cca91689aa61"
LUA = (
    "api.lua bot_api.lua rules_api.lua rules/default.lua scripts/Union.lua "
    "scripts/axji-0-2.lua scripts/com_11.lua scripts/gintonicV9.lua "
    "scripts/hyp014.lua scripts/reduced.lua"
).split()
UNITS = (
    "BlobbyDebug Clock DuelMatch DuelMatchState GameLogic GameLogicState "
    "PhysicWorld PhysicState InputSource ScriptedInputSource IScriptableComponent "
    "UserConfig PlayerIdentity PlayerInput Color FileRead File FileSystem"
).split()
BOOST = set(
    (
        "algorithm array.hpp assert assert.hpp bind concept concept_check.hpp config "
        "config.hpp core crc.hpp cstdint.hpp current_function.hpp detail exception "
        "exception_ptr.hpp function function.hpp function_equal.hpp get_pointer.hpp "
        "integer.hpp integer_fwd.hpp integer_traits.hpp iterator limits.hpp make_shared.hpp "
        "mem_fn.hpp move mpl next_prior.hpp preprocessor range ref.hpp shared_ptr.hpp "
        "smart_ptr static_assert.hpp throw_exception.hpp tuple type_traits utility "
        "utility.hpp version.hpp"
    ).split()
)
LUA_LIB = "usr/lib/x86_64-linux-gnu/liblua5.3.a"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def download(name, expected):
    data = subprocess.check_output(
        [
            "curl",
            "-q",
            "--proto",
            "=https",
            "--max-time",
            "180",
            "-fsS",
            "https://deb.debian.org/debian/" + name,
        ]
    )
    if digest(data) != expected:
        raise ValueError(f"Bad SHA-256 for {name}")
    return data


def wanted(tree, rel):
    if tree == "engine":
        return (
            rel in ("COPYING", "AUTHORS")
            or (rel.startswith("src/") and rel.endswith((".h", ".cpp")))
            or (rel.startswith("data/") and rel[5:] in LUA)
        )
    if tree == "physfs":
        return rel == "LICENSE.txt" or (
            rel.startswith("src/") and rel.endswith((".c", ".h"))
        )
    if rel.startswith("usr/include/boost/"):
        return rel.split("/")[3] in BOOST
    return rel.startswith("usr/include/") or rel == LUA_LIB


def unpack(work, tree, data):
    if tree == "sdk":
        data = subprocess.run(
            ["dpkg-deb", "--fsys-tarfile", "-"],
            input=data,
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            if not member.isfile():
                continue
            # Tar paths always use POSIX separators, even on a Windows host.
            # Reject drive names and backslashes before joining to a local path.
            path = PurePosixPath(member.name)
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in member.name
                or ":" in member.name
            ):
                raise ValueError("Unsafe archive entry")
            rel = (path if tree == "sdk" else PurePosixPath(*path.parts[1:])).as_posix()
            if not wanted(tree, rel):
                continue
            dst = work / tree / rel
            if dst.resolve() != dst:
                raise ValueError("Unsafe local build path")
            raw = archive.extractfile(member).read()
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                if dst.read_bytes() != raw:
                    raise ValueError(f"Refusing to overwrite {dst}")
            else:
                with dst.open("xb") as f:
                    f.write(raw)


def verify_inputs(work):
    for tree, pin in TREES.items():
        base = work / tree
        if base.is_symlink():
            raise ValueError(f"Linked {tree}")
        contents = []
        for p in base.rglob("*"):
            if p.is_symlink():
                raise ValueError(f"Linked file {p}")
            if p.is_file():
                contents.append(
                    f"{digest(p.read_bytes())}  {p.relative_to(base).as_posix()}\n"
                )
        if digest("".join(sorted(contents)).encode()) != pin:
            raise ValueError(
                f"Missing or modified {tree}. Use --fetch in a fresh directory."
            )


def manifest(work):
    lines = []
    for name in LUA:
        file = work / "engine/data" / name
        if file.resolve() != file or not file.is_file():
            raise ValueError(f"Missing or linked stock Lua file {name}")
        lines.append(f"{digest(file.read_bytes())}  {name}\n")
    data = "".join(lines).encode()
    if digest(data) != ASSETS:
        raise ValueError("Unexpected stock rules or opponent")
    return data


def ready(work: Path) -> Path:
    work = Path(os.path.abspath(work))
    binary = work / "blobby-play"
    engine_sha = work / "engine.sha256"
    assets = work / "assets.sha256"
    for path in (binary, engine_sha, assets):
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Missing or linked artifact {path}")
    if (
        not os.access(binary, os.X_OK)
        or digest(binary.read_bytes()) != engine_sha.read_text().strip()
    ):
        raise ValueError("Unexpected Blobby Volley 2 build")
    if manifest(work) != assets.read_bytes():
        raise ValueError("Unexpected Lua manifest")
    return binary


def prepare_units(src, build):
    """Apply build-only edits to a disposable copy. No changes to physics or Lua."""
    shutil.copytree(src, build)
    # One translation unit avoids parsing Boost in every source file.
    header = build / "GameConstants.h"
    header.write_bytes(b"#pragma once\n" + header.read_bytes())
    for name, old, new in (
        ("IScriptableComponent.cpp", b"lua_to_int", b"script_to_int"),
        (
            "ScriptedInputSource.h",
            b"void setWaitTime",
            b"void setSeed(unsigned int seed){ mRandom.seed(seed); }\n void setWaitTime",
        ),
        # Upstream silently substitutes a built-in rule set on Lua load errors.
        (
            "GameLogic.cpp",
            b"catch( std::exception& exp)\n\t{",
            b"catch( std::exception& exp)\n\t{ throw;",
        ),
    ):
        file = build / name
        data = file.read_bytes()
        if old not in data:
            raise ValueError(f"Unexpected source in {name}")
        file.write_bytes(data.replace(old, new))
    (build.parent / "all.cpp").write_text(
        "".join(f'#include "{name}.cpp"\n' for name in UNITS)
    )


def compile_game(work, tmp):
    prepare_units(work / "engine/src", tmp / "build")
    # Debian's stripped static PhysFS archive lacks symbols. Build the original
    # PhysFS source instead, so no additional runtime search path is needed.
    physics = tmp / "physfs"
    shutil.copytree(work / "physfs", physics)
    units = sorted(p.relative_to(physics) for p in (physics / "src").glob("*.c"))
    subprocess.run(["gcc", "-fPIC", "-O2", "-c", *units], cwd=physics, check=True)
    subprocess.run(
        ["ar", "rcsD", "libphysfs.a", *(p.name for p in sorted(physics.glob("*.o")))],
        cwd=physics,
        check=True,
    )
    common = [
        "g++",
        "-std=c++17",
        "-ffunction-sections",
        "-fdata-sections",
        "-DNDEBUG",
        # Boost embeds the path of its exception headers in both objects.
        f"-ffile-prefix-map={work}/sdk=sdk",
        "-Ibuild",
        "-Iphysfs/src",
        "-I" + str(work / "sdk/usr/include"),
    ]
    subprocess.run(
        [
            *common,
            "-O2",
            *(
                "-I" + str(work / "sdk/usr/include" / d)
                for d in ("SDL2", "x86_64-linux-gnu", "lua5.3")
            ),
            "-c",
            "all.cpp",
            "-o",
            "all.o",
        ],
        cwd=tmp,
        check=True,
    )
    subprocess.run(
        [
            *common,
            "-Wl,--gc-sections",
            "-O1",
            Path(__file__).resolve().with_name("bridge.cpp"),
            "all.o",
            work / "sdk" / LUA_LIB,
            "physfs/libphysfs.a",
            "-l:libSDL2-2.0.so.0",
            "-l:libtinyxml2.so.11",
            "-o",
            "blobby-play",
        ],
        cwd=tmp,
        check=True,
    )


def build(work, fetch=False):
    if (
        os.environ.get("BOTMMO_DEV") != "1"
        or platform.system() != "Linux"
        or platform.machine() != "x86_64"
    ):
        raise RuntimeError("Private Debian x86-64 build. Set BOTMMO_DEV=1.")
    work = Path(os.path.abspath(work))
    if work.resolve() != work:
        raise ValueError("Choose a local build directory without links")
    work.mkdir(parents=True, exist_ok=True)
    if fetch:
        for tree, package in (
            ("engine", SOURCE),
            ("physfs", PHYSFS),
            *(("sdk", p) for p in PACKAGES),
        ):
            unpack(work, tree, download(*package))
    verify_inputs(work)
    if fetch:
        return work
    with tempfile.TemporaryDirectory(dir=work) as folder:
        tmp = Path(folder)
        compile_game(work, tmp)
        (tmp / "assets.sha256").write_bytes(manifest(work))
        sha = digest((tmp / "blobby-play").read_bytes())
        (tmp / "engine.sha256").write_text(sha + "\n")
        for name in ("blobby-play", "engine.sha256", "assets.sha256"):
            (tmp / name).replace(work / name)
    return ready(work)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--work", type=Path, default=DEFAULT)
    parser.add_argument(
        "--fetch", action="store_true", help="Prepare pinned inputs only"
    )
    args = parser.parse_args()
    print(build(args.work, args.fetch))
