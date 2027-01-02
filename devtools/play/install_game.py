"""Install an approved free game for development and testing (AI developer agent only, never the app).

The app never installs games (owner, 2026-12-21): players get them from the official website. This CLI is for the
AI developer agent in a development checkout. It installs only games on the approved list below, with pinned
versions, each into its OWN isolated Python environment under ``.dev-data/games/<game>/venv``. It never touches the
app's Python. Every attempt (also refused ones) is written to ``.dev-data/games/install-audit.jsonl``.

Authorized only when ALL of these hold:
* run from a git checkout of this repo (a ``.git`` folder next to ``devtools/``), not from an installed app;
* ``BOTMMO_DEV=1`` is set in the environment;
* the game is on :data:`APPROVED`: games this tool knows how to install (free packages). Any other game is not
  banned: it is simply installed by hand from its official store or website, and the app works with it as usual.

    BOTMMO_DEV=1 python devtools/play/install_game.py list
    BOTMMO_DEV=1 python devtools/play/install_game.py install miniworld [--with-player] [--dry-run]

``--with-player`` also installs torch (CPU) and pillow for players that need them:
``PYTHONPATH=src .dev-data/games/miniworld/venv/bin/python ...``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO = Path(__file__).resolve().parents[2]
GAMES_DIR = REPO / ".dev-data" / "games"
AUDIT = GAMES_DIR / "install-audit.jsonl"

# Free, open-source, offline games only; exact versions (the ones our tests and recordings used).
APPROVED: Dict[str, Dict[str, Any]] = {
    "carracing": {"licence": "MIT", "site": "https://gymnasium.farama.org/environments/box2d/car_racing/",
                  "pip": ["gymnasium==1.2.0", "box2d==2.3.10", "pygame==2.6.1", "numpy==2.4.6"]},
    "crafter": {"licence": "MIT", "site": "https://github.com/danijar/crafter",
                "pip": ["crafter==1.8.3", "numpy==1.26.4", "pygame==2.6.1", "pillow==13.0.0",
                        "opensimplex==0.4.5.1", "imageio==2.39.0", "ruamel.yaml==0.17.40"],
                "needs_torch": False},
    "miniworld": {"licence": "Apache-2.0", "site": "https://miniworld.farama.org/",
                  "pip": ["miniworld==2.1.0", "gymnasium==1.2.0", "pyglet==1.5.31", "numpy==2.4.6"]},
    "supertuxkart": {"licence": "GPL-3.0", "site": "https://github.com/bpiwowar/pystk2-gymnasium",
                     "pip": ["pystk2-gymnasium==0.10.1"]},
    "flightgear": {"licence": "GPL-2.0", "site": "https://www.flightgear.org/download/",
                   "system": "sudo apt-get install -y flightgear   (Linux; Windows/macOS: the official installer)"},
}  # fmt: skip
PLAYER = ["torch", "pillow==13.0.0"]  # torch comes from the CPU index
TORCH_INDEX = "https://download.pytorch.org/whl/cpu"


class Refused(RuntimeError):
    pass


def audit(entry: Dict[str, Any], path: Path = AUDIT) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "time": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        **entry,
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def authorize(
    game: str, repo: Path = REPO, env: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    env = os.environ if env is None else env
    if getattr(sys, "frozen", False):
        raise Refused("not available in the installed app")
    if not (repo / ".git").exists():
        raise Refused("only in a development checkout of the repository")
    if env.get("BOTMMO_DEV") != "1":
        raise Refused("set BOTMMO_DEV=1 (development environments only)")
    if game not in APPROVED:
        raise Refused(
            f"no automatic installer for {game!r} (this tool knows {sorted(APPROVED)}); "
            "get it from its official store or website. This is not a ban: the app works with every game."
        )
    return APPROVED[game]


def plan(game: str, with_player: bool, games_dir: Path = GAMES_DIR) -> List[List[str]]:
    g = APPROVED[game]
    venv = games_dir / game / "venv"
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if "pip" not in g:
        return []  # a system program: the CLI prints how to get it, it does not run a system installer
    uv = shutil.which("uv")
    if uv:
        steps = [[uv, "venv", "-q", "-p", f"{sys.version_info.major}.{sys.version_info.minor}", str(venv)],
                 [uv, "pip", "install", "-q", "--python", str(py), *g["pip"]]]  # fmt: skip
        if with_player and g.get("needs_torch", True):
            steps.append(
                [
                    uv,
                    "pip",
                    "install",
                    "-q",
                    "--python",
                    str(py),
                    "--index-url",
                    TORCH_INDEX,
                    "torch",
                ]
            )
            steps.append([uv, "pip", "install", "-q", "--python", str(py), *PLAYER[1:]])
    else:
        steps = [[sys.executable, "-m", "venv", str(venv)],
                 [str(py), "-m", "pip", "install", "-q", *g["pip"]]]  # fmt: skip
        if with_player and g.get("needs_torch", True):
            steps.append(
                [
                    str(py),
                    "-m",
                    "pip",
                    "install",
                    "-q",
                    "--index-url",
                    TORCH_INDEX,
                    "torch",
                ]
            )
            steps.append([str(py), "-m", "pip", "install", "-q", *PLAYER[1:]])
    return steps


def install(game: str, with_player: bool = False, dry_run: bool = False, runner=subprocess.run,
            repo: Path = REPO, games_dir: Path = GAMES_DIR, env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:  # fmt: skip
    log = games_dir / "install-audit.jsonl"
    try:
        g = authorize(game, repo, env)
    except Refused as e:
        audit({"game": game, "result": "refused", "reason": str(e)}, log)
        raise
    if (
        game == "crafter"
        and not dry_run
        and not (3, 11) <= sys.version_info[:2] <= (3, 12)
    ):
        reason = "Use Python 3.11 or 3.12 for the separate Crafter environment"
        audit({"game": game, "result": "refused", "reason": reason}, log)
        raise Refused(reason)
    steps = plan(game, with_player, games_dir)
    out: Dict[str, Any] = {"game": game, "licence": g["licence"], "site": g["site"],
                           "venv": str(games_dir / game / "venv") if steps else None,
                           "packages": g.get("pip", []) + (PLAYER if with_player and steps and g.get("needs_torch", True) else []),
                           "steps": [" ".join(s) for s in steps]}  # fmt: skip
    if not steps:
        out.update(result="manual", how=g["system"])
    elif dry_run:
        out.update(result="dry_run")
    else:
        for s in steps:
            r = runner(s, capture_output=True, text=True)
            if r.returncode != 0:
                out.update(result="error", error=(r.stderr or r.stdout or "")[-400:])
                break
        else:
            out.update(result="installed")
    audit({k: out[k] for k in ("game", "result", "venv", "packages") if k in out}
          | ({"error": out["error"]} if "error" in out else {}), log)  # fmt: skip
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser(
        "list", help="approved games and whether their isolated folder exists"
    )
    i = sub.add_parser(
        "install", help="install one approved game into its own isolated folder"
    )
    i.add_argument("game")
    i.add_argument(
        "--with-player",
        action="store_true",
        help="also torch (CPU) + pillow for the player code",
    )
    i.add_argument(
        "--dry-run",
        action="store_true",
        help="show the steps, install nothing (still audited)",
    )
    a = p.parse_args(argv)
    if a.cmd == "list":
        for name, g in APPROVED.items():
            have = (GAMES_DIR / name / "venv").exists()
            print(json.dumps({"game": name, "licence": g["licence"], "installed": have,
                              "how": "pip (isolated)" if "pip" in g else g["system"], "site": g["site"]}))  # fmt: skip
        return 0
    try:
        print(json.dumps(install(a.game, a.with_player, a.dry_run), indent=1))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
