"""Build the Windows driver here on Linux, and race it in the real Windows game through Wine (dev only).

    python devtools/speed_dreams/windows.py race circuit/jarama ...

Needs: apt install g++-mingw-w64-i686-posix wine32:i386 libplib-dev, and .dev-data/speed-dreams/win242: the folders bin, include, lib and share
unpacked with 7z from the official speed-dreams-2.4.2.exe (the game is 32-bit). Run Wine with an almost empty environment: with ours it crashed.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sd  # noqa: E402

GAME = sd.ROOT / "win242"


def build(code: Path, out: Path) -> None:
    inc = GAME / "include/speed-dreams-2"
    if not inc.is_dir():
        raise SystemExit(f"no Windows game in {GAME}: see the top of windows.py")
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "plib").symlink_to("/usr/include/plib")  # the game's headers need it, the game's package leaves it out
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["i686-w64-mingw32-g++-posix", "-O2", "-msse2", "-mfpmath=sse", "-mstackrealign", "-shared", "-w", "-s", "-o", str(out), str(code),
                        f"-I{inc}", f"-I{inc}/tmath", f"-I{t}", str(GAME / "bin/librobottools.dll.a"), str(GAME / "bin/libtgf.dll.a"),
                        "-static", "-Wl,--no-insert-timestamp"], check=True)  # fmt: skip


def wine(*cmd, cwd=None, timeout=100, **env):
    e = {"PATH": "/usr/bin:/bin", "HOME": str(sd.ROOT), "WINEPREFIX": str(sd.ROOT / "wine"), "WINEDEBUG": "-all", "WINEDLLOVERRIDES": "mscoree,mshtml=", **env}
    return subprocess.run(["wine", *map(str, cmd)], cwd=cwd, env=e, capture_output=True, text=True, errors="replace", timeout=timeout)


def install(pack: Path, name="INSTALL-windows.bat") -> str:
    return wine("cmd", "/c", name, "Z:" + str(GAME).replace("/", "\\"), cwd=pack, BOTMMO_NO_PAUSE="1").stdout.strip()


def race(track: str, laps=3, driver=("botmmo", "BOT-MMORPG-AI")) -> dict:
    """The game started the normal way, except that the race file is ready and there is no picture."""
    cat, name = track.split("/")
    share, home = GAME / "share/games/speed-dreams-2", sd.ROOT / "winhome"
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    f = share / "config/raceman/quickrace.xml"
    keep = f.read_text()
    bench = sd.Bench.__new__(sd.Bench)
    bench.user, old, sd.SHARE = home, sd.SHARE, share
    try:
        bench._race(name, cat, [(driver[0], 0)], laps)
        text = (home / "config/raceman/quickrace.xml").read_text()
        (home / "config/raceman/quickrace.xml").unlink()
        f.write_text(text.replace(f'<attstr name="module" val="{driver[0]}"/>', f'<attstr name="module" val="{driver[0]}"/><attstr name="driver name" val="{driver[1]}"/>'))
        wine(GAME / "bin/speed-dreams-2.exe", "--localdir", "Z:" + str(home).replace("/", "\\"), "-s", "quickrace", "-x", cwd=GAME / "bin")
    finally:
        sd.SHARE = old
        f.write_text(keep)
    res = sorted((home / "results").rglob("*.xml"))
    if not res:
        return {"track": track, "why": "no result"}
    t = res[-1].read_text(encoding="latin1")
    t = t[t.index('name="Rank"') :]
    got = {k: re.search(rf'name="{k}"[^>]*val="([^"]*)"', t)[1] for k in ("name", "laps", "time", "damages", "car name")}
    return {"track": track, **got}


if __name__ == "__main__":
    for x in sys.argv[2:]:
        print(race(x))
