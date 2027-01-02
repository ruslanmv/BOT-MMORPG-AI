"""Put the BOT-MMORPG-AI driver into Speed Dreams 2.3.0 (Linux). Nothing else on the PC is changed.

    python3 install.py                     # looks for the game in the usual places
    python3 install.py /path/to/the/game   # the folder that holds games/, lib64/ and share/
    python3 install.py --remove [/path]    # takes the driver out again
"""

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent / "driver"
NAME = "games/speed-dreams-2"
CAR = "drivers/simplix_sc/sc-boxer-96/default.xml"  # the setup our driver uses


def find(given):
    """(data folder, folder with the game's own drivers), or None."""
    for top in [Path(given)] if given else [Path(p).expanduser() for p in ("/usr", "/usr/local", "/opt/speed-dreams-2", "~/speed-dreams-2", "~/.local")]:
        share = top / "share" / NAME
        for lib in ("lib64", "lib", "lib/x86_64-linux-gnu"):
            if (share / "drivers").is_dir() and (top / lib / NAME / "drivers").is_dir():
                return share, top / lib / NAME, top / "include/speed-dreams-2"
    return None


def main():
    args = [a for a in sys.argv[1:] if a != "--remove"]
    place = find(args[0] if args else None)
    if not place:
        sys.exit("I can't find Speed Dreams 2.3.0. Get it from https://www.speed-dreams.net and tell me its folder:\n  python3 install.py /path/to/the/game\nThe AppImage and Flatpak versions are locked: no driver can be added to them.")
    share, lib, headers = place
    ours = [share / "drivers/botmmo", lib / "drivers/botmmo"]
    try:
        if "--remove" in sys.argv:
            for d in ours:
                shutil.rmtree(d, ignore_errors=True)
            print("The AI driver is gone. The game is as before.")
            return
        if not (share / CAR).is_file():
            sys.exit("This version of the game does not have the car our AI drives (sc-boxer-96). It needs Speed Dreams 2.3.0.")
        for d in ours:
            d.mkdir(exist_ok=True)
        for f in ("botmmo.xml", "driver-weights.txt"):
            shutil.copy(HERE / f, ours[0] / f)
        out = ours[1] / "botmmo.so"
        if headers.is_dir() and shutil.which("g++"):  # build it for exactly this PC
            subprocess.run(["g++", "-O2", "-fPIC", "-shared", "-w", "-o", str(out), str(HERE / "botmmo.cpp"), f"-I{headers}", f"-I{headers}/tmath"], check=True)
        else:
            shutil.copy(HERE / "linux-x86_64/botmmo.so", out)
    except PermissionError:
        sys.exit(f"I may not write into {share}. Start me again with: sudo python3 install.py {' '.join(args)}")
    print("Done! Start Speed Dreams, choose Race > Quick Race > Configure,\npick the driver BOT-MMORPG-AI and press Start.")


if __name__ == "__main__":
    main()
