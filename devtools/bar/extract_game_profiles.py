"""Copy the GAME package's BARb profiles (easy, medium, hard, hard_aggressive) out of BAR's rapid pool and install one
into the engine's BARb folder as the base for our profiles (docs/bar-task.md: default BARb = the game's "hard").

    python devtools/bar/extract_game_profiles.py --profile hard --as game-hard
"""

from __future__ import annotations

import argparse
import gzip
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bar_match  # noqa: E402

PREFIX = "luarules/configs/barb/stable/"


def package_id(data: Path, game: str) -> str:
    for v in data.glob("rapid/**/versions.gz"):
        for line in gzip.open(v, "rt", encoding="utf-8", errors="replace"):
            parts = line.strip().split(",")
            if len(parts) >= 4 and parts[3] == game:
                return parts[1]
    raise SystemExit(f"{game!r} not in the rapid versions lists")


def sdp_entries(raw: bytes):
    """Rapid .sdp: per file [len][name][16-byte md5][4 crc][4 size]."""
    i = 0
    while i < len(raw):
        n = raw[i]
        name = raw[i + 1 : i + 1 + n].decode("utf-8", "replace")
        i += 1 + n
        yield name, raw[i : i + 16].hex()
        i += 24


def extract(data: Path, game: str, out: Path) -> int:
    raw = gzip.open(data / "packages" / f"{package_id(data, game)}.sdp").read()
    count = 0
    for name, md5 in sdp_entries(raw):
        if name.lower().startswith(PREFIX):
            dst = out / name.lower()[len(PREFIX) :]
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(gzip.open(data / "pool" / md5[:2] / f"{md5[2:]}.gz").read())
            count += 1
    return count


SHARED = re.compile(r'#include "((?:\.\./)+)(common|define|task|unit)\.as"')


def rewire_includes(profile_dir: Path) -> int:
    """'#include "../common.as"' -> '#include "../game-common/common.as"' in every script of one profile."""
    count = 0
    for f in profile_dir.rglob("*.as"):
        text = f.read_text(encoding="utf-8")
        new, n = SHARED.subn(
            lambda m: f'#include "{m.group(1)}game-common/{m.group(2)}.as"', text
        )
        if n:
            f.write_text(new, encoding="utf-8", newline="\n")
            count += n
    return count


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", default=str(bar_match.DATA))
    ap.add_argument("--profile", default="hard")
    ap.add_argument("--as", dest="name", default="game-hard")
    ap.add_argument("--work", default="E:/botmmo-results/bar/game-barb")
    a = ap.parse_args(argv)
    data, work = Path(a.data), Path(a.work)
    n = extract(data, bar_match.game_name(data), work)
    stable = bar_match.engine_dir(data) / "AI" / "Skirmish" / "BARb" / "stable"
    for kind in ("config", "script"):
        dst = stable / kind / a.name
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(work / kind / a.profile, dst)
    # The engine folder's shared scripts (common.as, unit.as, ...) are older than the game's (no Side::LEGION), and a
    # profile that is not inside the game package is compiled from the engine folder: install the game's shared
    # scripts as script/game-common and point the profile's includes at them.
    common = stable / "script" / "game-common"
    common.mkdir(parents=True, exist_ok=True)
    for f in (work / "script").glob("*.as"):
        shutil.copy2(f, common / f.name)
    rewired = rewire_includes(stable / "script" / a.name)
    print(
        f"extracted {n} files; installed the game's {a.profile!r} as {a.name!r} in {stable} ({rewired} includes rewired)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
