"""Is the bot_mmorpg that the installed app runs the one of this commit?

Run with the app's own Python (scripts/installed_app_smoke.ps1): installed_code_check.py <repo>/src/bot_mmorpg
The app's code lies inside its unpacked Python. Until 2027-01 an update did not replace that, so players who updated
kept running the older version's code while the window showed the new version.
"""

import sys
from pathlib import Path


def differences(installed: Path, source: Path) -> list:
    """Python files of the source that are missing or different in the installed app (line endings do not count)."""
    out = []
    for f in sorted(source.rglob("*.py")):
        name = f.relative_to(source)
        there = installed / name
        if not there.exists():
            out.append(f"missing: {name}")
        elif there.read_bytes().split() != f.read_bytes().split():
            out.append(f"different: {name}")
    return out


if __name__ == "__main__":
    import bot_mmorpg

    where = Path(bot_mmorpg.__file__).resolve().parent
    bad = differences(where, Path(sys.argv[1]).resolve())
    print(f"{where}: {len(bad)} files differ from this commit")
    for line in bad[:20]:
        print(" ", line)
    sys.exit(1 if bad else 0)
