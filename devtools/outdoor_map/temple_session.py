"""One command for the private A-to-B inputs. Defaults to an offline preview."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / ".dev-data" / "trail-navigator"


def command(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=("preview", "stage", "walk", "replay"),
        nargs="?",
        default="preview",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Attended solo game only, requires the owner-enabled helper",
    )
    parser.add_argument("--trial", type=Path)
    parser.add_argument("--meetings", type=Path)
    args = parser.parse_args(argv)
    if args.live != (args.mode in ("stage", "walk")):
        parser.error("only stage and walk require --live")
    if args.mode == "replay":
        if not args.trial:
            parser.error("replay needs --trial pointing to a numeric trial directory")
        extra = ["--trial", args.trial.resolve()]
        if args.meetings:
            extra.extend(["--meetings", args.meetings.resolve()])
        return [sys.executable, "-B", HERE / "temple_check.py", *extra]
    if args.trial or args.meetings:
        parser.error("--trial and --meetings are for replay only")
    run = [
        sys.executable,
        "-B",
        HERE / "road_trial.py",
        "--world",
        DATA / "temple-map.png",
        "--mini",
        DATA / "temple-mini.png",
        "--temple",
        DATA / "temple-drawing.png",
        "--to",
        "B",
    ]
    if args.mode == "stage":
        run.append("--stage")
    if args.live:
        run.append("--live")
    return run


def main():
    run = command()
    if "--live" in run:
        # Keep the command separate from any other local driver.
        check = """$ErrorActionPreference='Stop'
        $drivers = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
            Where-Object { $_.CommandLine -match '(road_trial|drive_explore|explore_live|restore_team|guarded_run|route_walk)[.]py(?:\\s|"|$)' }
        if ($drivers) { throw 'A controller is already running.' }"""
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", check],
            check=True,
        )
    # Live exit status only reports process errors. Inspect the result's
    # finish, stop and passed fields, or use replay for a verified exit code.
    return subprocess.call(run, cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
