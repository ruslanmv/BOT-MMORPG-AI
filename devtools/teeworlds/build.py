"""Get Teeworlds 0.7.5 (free, zlib licence) into the private folder and build the arena from it.

    python -m devtools.teeworlds.build
"""

import io
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / ".dev-data" / "teeworlds"
LIB = ROOT / "arena.so"
MAPS = ROOT / "maps"
URL = "https://github.com/teeworlds/teeworlds/archive/refs/tags/0.7.5.tar.gz"
MAP_URL = "https://github.com/teeworlds/teeworlds-maps/archive/refs/heads/master.tar.gz"

# the game keeps one fighter per number for the whole program; many arenas in one program need their own
POOL = """#define MACRO_ALLOC_POOL_ID() \\
public: \\
    void *operator new(size_t Size, int) { void *p = malloc(Size); mem_zero(p, Size); return p; } \\
    void operator delete(void *p, int) { free(p); } \\
    void operator delete(void *p) { free(p); } \\
private:
#define MACRO_ALLOC_POOL_ID_IMPL(T, N)
#endif
"""


def unpack(url: str, to: Path) -> None:
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(ROOT / "new", filter="data")
    shutil.move(str(next((ROOT / "new").iterdir())), str(to))


def main() -> None:
    src, out = ROOT / "src", ROOT / "build"
    ROOT.mkdir(parents=True, exist_ok=True)
    if not src.exists():
        unpack(URL, src)
    alloc = src / "src/game/server/alloc.h"
    text = alloc.read_text()
    if "void operator delete(void *p) { free(p); }" not in text:
        alloc.write_text(text[: text.index("#define MACRO_ALLOC_POOL_ID()")] + POOL)
    run = lambda *a: subprocess.run([str(x) for x in a], check=True, stdout=subprocess.DEVNULL)  # noqa: E731
    run("cmake", "-S", src, "-B", out, "-DCLIENT=OFF", "-DPREFER_BUNDLED_LIBS=ON", "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_C_FLAGS=-fPIC", "-DCMAKE_CXX_FLAGS=-O3 -fPIC")  # fmt: skip
    run("cmake", "--build", out, "-j3", "--target", "teeworlds_srv")
    objects = [o for o in (out / "CMakeFiles").rglob("*.o") if "/engine/server/" not in str(o)]
    run("g++", "-std=c++17", "-O3", "-shared", "-fPIC", "-w", "-include", "stdexcept", f"-I{src}/src", f"-I{out}/src",
        HERE / "arena.cpp", *objects, "-o", LIB, "-lpthread", "-lz")  # fmt: skip
    print(LIB)


if __name__ == "__main__":
    main()
