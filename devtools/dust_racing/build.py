"""Private Debian 13 build of Dust Racing 2D 2.1.1.

From a trusted checkout on Linux x86-64, set BOTMMO_DEV=1 and run

    python -m devtools.dust_racing.build --fetch
    python -m devtools.dust_racing.build

The first command verifies the Debian source archive and extracts only the
needed SDK headers plus Qt's moc and rcc. No packages are installed. The
second runs offline, reapplies the local practice patch, recompiles changed
objects and writes dustrac-game plus engine.sha256. Both commands accept
--work PATH, default .dev-data/dust-racing. Use one private directory per
compiler. Do not reuse someone else's object cache.

Requires g++ 14, curl, dpkg-deb, Qt 5.15.15 runtime (Core, Widgets, Gui,
OpenGL, Sql with SQLite driver, Xml and xcb platform), Mesa GL, libopenal1
and libvorbisfile3. Run dustrac-game from WORK/engine to locate ./data.
Use the private driver with a fresh HOME, OpenAL null output and a
1280x720 Xvfb display. The builder never starts a race. No editor, test
programs or translation catalogs are built. No source, assets or binaries
are distributed here. Upstream license and authors stay under engine/.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import os
from pathlib import Path
import platform
import subprocess
import tarfile
import tempfile

DEFAULT = Path(__file__).resolve().parents[2] / ".dev-data" / "dust-racing"
SOURCE = "pool/main/d/dustrac/dustrac_2.1.1.orig.tar.gz"
SOURCE_SHA = "e028a49ad427fb0527b2bf05dad72404cc2d20883da1d330cb1319246bdc423a"
PACKAGES = (
    (
        "pool/main/q/qtbase-opensource-src/qtbase5-dev_5.15.15+dfsg-6+deb13u1_amd64.deb",
        "826476bc3bce54d20e1a168c089b05a27aa7ff153fe892bdc75d629102a48a63",
    ),
    (
        "pool/main/q/qtbase-opensource-src/qtbase5-dev-tools_5.15.15+dfsg-6+deb13u1_amd64.deb",
        "bfe299df4bf1a3654ec58df0a0258f8f44b8bfb578a3fc3c525d212ac5707a67",
    ),
    (
        "pool/main/q/qtbase-opensource-src/libqt5opengl5-dev_5.15.15+dfsg-6+deb13u1_amd64.deb",
        "a03eaaca1ed75673193888c90065cd244c120bc082be50fc4cb7a9ab3cbf3699",
    ),
    (
        "pool/main/libg/libglvnd/libgl-dev_1.7.0-1+b2_amd64.deb",
        "2c5044a44bc7cd7a196d554ca6ff78ae0358fbb98b7d2cce49176bdc6a816fe4",
    ),
    (
        "pool/main/libg/libglvnd/libglx-dev_1.7.0-1+b2_amd64.deb",
        "93d456321c07009491b942783db8c57065b616db713ef5f6a0c629ca078c4ea0",
    ),
    (
        "pool/main/o/openal-soft/libopenal-dev_1.24.2-1_amd64.deb",
        "bf343d95d090e4f5b32bdc6a70a0fba9e6c469d68fbce88757abdcba481c9f8c",
    ),
    (
        "pool/main/libo/libogg/libogg-dev_1.3.5-3+b2_amd64.deb",
        "0f5dee559f8e95a70b24159ebe8c68771157a83a812073a66f83d4e3fe59f5da",
    ),
    (
        "pool/main/libv/libvorbis/libvorbis-dev_1.3.7-3_amd64.deb",
        "bbbd81f69b335ae2eb199881edabb314f751b653c00fccae4d6b483dd8c99984",
    ),
)
PCH = b"""#include <QApplication>
#include <QWidget>
#include <QOpenGLFunctions>
#include <QGLWidget>
#include <QImage>
#include <QFile>
#include <QDir>
#include <QDebug>
#include <QSettings>
#include <QDomDocument>
#include <QSqlDatabase>
#include <vector>
#include <map>
#include <algorithm>
#include <functional>
#include <cmath>
#include <sstream>
"""
GAME = Path("engine/src/game")
CORE = GAME / "MiniCore/src"
QT = Path("sdk/usr/include/x86_64-linux-gnu/qt5")
MODULES = "Core Gui Widgets OpenGL Sql Xml".split()
TOOLS = Path("sdk/usr/lib/qt5/bin")
COMMON = Path("engine/src/common")
CONTRIB = Path("engine/src/contrib")
FOLDERS = [
    GAME,
    COMMON,
    *(GAME / p for p in ("audio", "menu", "MTFH", "STFH")),
    CONTRIB / "SimpleLogger/src",
    CONTRIB / "Argengine/src",
]
MINI = [CORE / p for p in ("Asset", "Core", "Graphics", "Physics", "Text")]
INCLUDES = ["sdk/usr/include", QT, *(QT / ("Qt" + m) for m in MODULES), *FOLDERS, *MINI]
FLAGS = [
    "-std=c++14",
    "-fPIC",
    "-O1",
    "-w",
    '-DVERSION="2.1.1"',
    '-DDATA_PATH="./data"',
    "-DNDEBUG",
    "-DQT_NO_DEBUG",
    "-D__MC_QOPENGLFUNCTIONS__",
    "-D__MC_NO_GLEW__",
    "-DGLEW_STATIC",
    "-DGLEW_NO_GLU",
    *("-I" + str(p) for p in INCLUDES),
]
LIBS = [
    *("Qt5" + m + ".so.5" for m in MODULES),
    "openal.so.1",
    "vorbisfile.so.3",
    "GL.so.1",
]


def changed(dst, *inputs):
    return not dst.is_file() or any(
        p.stat().st_mtime_ns > dst.stat().st_mtime_ns for p in inputs
    )


def update(path, data):
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def compile_game():
    out = Path("build")
    out.mkdir(exist_ok=True)
    pch = out / "qt.hpp"
    update(pch, PCH)
    gch = out / "qt.hpp.gch"
    stamp = out / "flags"
    update(stamp, repr(FLAGS).encode())
    if changed(gch, pch, stamp):
        subprocess.run(["g++", *FLAGS, "-x", "c++-header", pch, "-o", gch], check=True)
    sources = sorted(p for folder in FOLDERS for p in folder.glob("*.cpp"))
    sources.extend(sorted(p for folder in MINI for p in folder.glob("*.cc")))
    if len({src.stem for src in sources}) != len(sources) or any(
        src.stem == "qt" for src in sources
    ):
        raise ValueError("Duplicate translation unit")
    generated = []
    for header in sorted(p for folder in FOLDERS for p in folder.glob("*.hpp")):
        if b"Q_OBJECT" not in header.read_bytes():
            continue
        cpp = out / ("moc_" + header.stem + ".cpp")
        if changed(cpp, header, stamp):
            subprocess.run(
                [
                    TOOLS / "moc",
                    *(f for f in FLAGS if f.startswith("-I")),
                    header,
                    "-o",
                    cpp,
                ],
                check=True,
            )
        generated.append(cpp)
    rc = Path("engine/data/icons/icons.qrc")
    qrc = out / "icons.cpp"
    if changed(qrc, rc, *rc.parent.glob("*.png")):
        subprocess.run([TOOLS / "rcc", "-name", "icons", rc, "-o", qrc], check=True)
    combined = out / "qt.cpp"
    update(
        combined,
        "".join('#include "' + p.name + '"\n' for p in [*generated, qrc]).encode(),
    )
    sources.append(combined)

    def obj(src):
        dst = out / (src.stem + ".o")
        dep = dst.with_suffix(".d")
        if dep.exists():
            files = [Path(p) for p in dep.read_text().replace("\\\n", " ").split()[1:]]
            if (
                files
                and all(p.is_file() for p in files)
                and not changed(dst, src, stamp, pch, *files)
            ):
                return dst
        subprocess.run(
            ["g++", *FLAGS, "-include", pch, "-MMD", "-MF", dep, "-c", src, "-o", dst],
            check=True,
        )
        return dst

    with ThreadPoolExecutor(2) as pool:
        objects = list(pool.map(obj, sources))
    exe = Path("dustrac-game")
    pin = Path("engine.sha256")
    relink = (
        changed(exe, *objects)
        or not pin.is_file()
        or pin.read_bytes() != digest(exe.read_bytes()).encode()
        or not os.access(exe, os.X_OK)
    )
    if relink:
        # Never publish a partial executable, or bless a modified local binary.
        with tempfile.TemporaryDirectory(dir=out) as folder:
            fresh = Path(folder) / exe.name
            subprocess.run(
                ["g++", *objects, *("-l:lib" + lib for lib in LIBS), "-o", fresh],
                check=True,
            )
            if not os.access(fresh, os.X_OK) or not fresh.stat().st_size:
                raise RuntimeError("The linker did not create an executable")
            checksum = Path(folder) / pin.name
            checksum.write_text(digest(fresh.read_bytes()))
            fresh.replace(exe)
            checksum.replace(pin)
    print(pin.read_text(), exe.resolve(), flush=True)


SDK_SHA = "ede8d1b513947c6979a013519949b9afb7fc3b0b98c38d0f6ef9aa612a72b803"
INSTRUMENTED = {"game.cpp", "trackloader.cpp", "renderer.cpp", "scene.cpp"}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def download(name, expected):
    raw = subprocess.check_output(
        [
            "curl",
            "-q",
            "--proto",
            "=https",
            "-fsS",
            "--max-time",
            "180",
            "https://deb.debian.org/debian/" + name,
        ]
    )
    if digest(raw) != expected:
        raise ValueError(f"Bad SHA-256 for {name}")
    return raw


def install(path, data):
    if (
        any(p.is_symlink() for p in (path, *path.parents))
        or ".." in path.parts
        or path.is_absolute()
    ):
        raise ValueError("Unsafe local build path")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Refusing to overwrite {path}")
    else:
        with path.open("xb") as file:
            file.write(data)


def sdk(fetch):
    """Only compiler headers and two host tools. Never run package installers."""
    root = Path("sdk")
    if fetch:
        for name, expected in PACKAGES:
            raw = download(name, expected)
            tar = subprocess.run(
                ["dpkg-deb", "--fsys-tarfile", "-"],
                input=raw,
                stdout=subprocess.PIPE,
                check=True,
            )
            with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as tf:
                for m in tf:
                    relative = m.name.removeprefix("./")
                    if not m.isfile():
                        continue
                    dst = root / relative
                    tool = dst in (TOOLS / "moc", TOOLS / "rcc")
                    if tool or relative.startswith("usr/include/"):
                        install(dst, tf.extractfile(m).read())
                        if tool:
                            dst.chmod(0o700)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    listing = "".join(
        f"{digest(p.read_bytes())}  {p.relative_to(root)}\n" for p in files
    )
    if digest(listing.encode()) != SDK_SHA:
        raise ValueError("Missing or modified SDK. Use --fetch in a fresh directory.")


def upstream(fetch):
    """Only the game, shared code and data. Skip raw sound-authoring files."""
    path = Path("src.tar.gz")
    if fetch and not path.exists():
        install(path, download(SOURCE, SOURCE_SHA))
    if path.is_symlink() or digest(path.read_bytes()) != SOURCE_SHA:
        raise ValueError("Expected the pinned Dust Racing 2D 2.1.1 source")
    with tarfile.open(path) as tf:
        for m in tf:
            if not m.isfile() or not m.name.startswith("DustRacing2D-2.1.1/"):
                continue
            rel = m.name.split("/", 1)[1]
            if rel.startswith("src/game/sounds/") or not rel.startswith(
                (
                    "src/game/",
                    "src/common/",
                    "src/contrib/",
                    "data/",
                    "COPYING",
                    "AUTHORS",
                )
            ):
                continue
            dest = Path("engine") / rel
            # apply() reconstructs these files from the pinned archive on each build.
            if dest.parent == GAME and dest.name in INSTRUMENTED and dest.exists():
                continue
            if not fetch and not dest.exists():
                raise ValueError(f"Missing file {dest}. Prepare with --fetch")
            install(dest, tf.extractfile(m).read())


def build(work, fetch=False):
    """Use a trusted private workspace. Local C++ and the compiler are trusted."""
    if (
        os.environ.get("BOTMMO_DEV") != "1"
        or platform.system() != "Linux"
        or platform.machine() != "x86_64"
    ):
        raise RuntimeError("Private Debian x86-64 build. Set BOTMMO_DEV=1.")
    work = Path(work).absolute()
    if work.resolve() != work:
        raise ValueError("Choose a local build directory without links")
    work.mkdir(parents=True, exist_ok=True)
    import fcntl

    previous = Path.cwd()
    lock = os.open(work, os.O_RDONLY | os.O_DIRECTORY)
    try:
        # Serialize cache writers. A shared executable may still be in use.
        fcntl.flock(lock, fcntl.LOCK_EX)
        os.chdir(work)
        for directory in ("engine", "build", "sdk", "dustrac-game", "engine.sha256"):
            root = Path(directory)
            if root.is_symlink() or any(p.is_symlink() for p in root.rglob("*")):
                raise ValueError(f"Linked build path {root}")
        upstream(fetch)
        sdk(fetch)
        from .instrument import apply

        apply(work)
        compile_game()
        return work / "dustrac-game"
    finally:
        os.close(lock)
        os.chdir(previous)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--work", type=Path, default=DEFAULT)
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Fetch verified Debian sources and headers into the private workspace",
    )
    args = parser.parse_args()
    build(args.work, args.fetch)
