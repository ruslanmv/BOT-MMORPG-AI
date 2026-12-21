"""Report what the owner's Windows PC has for our game and training work (read-only, stdlib only).

Run on the PC (in the shared folder) by the cloud session through Remote Control, or by hand:
    python devtools\\windows_pc\\pc_check.py            -> JSON report
It never changes anything, never reads game memory and never prints secrets.
Untested until first run on the PC (2026-12-20).
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> str:
    try:
        return subprocess.run(
            cmd, capture_output=True, text=True, timeout=30
        ).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def gpus() -> list[str]:
    out = run(
        [
            "nvidia-smi",
            "--query-gpu=name,memory.total,driver_version",
            "--format=csv,noheader",
        ]
    )
    if out:
        return out.splitlines()
    out = run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "(Get-CimInstance Win32_VideoController).Name",
        ]
    )
    return [line for line in out.splitlines() if line.strip()]


REGISTRY = Path(__file__).with_name("pc_games.json")


def detect(patterns: list[str]) -> str | None:
    """First install path that exists (Windows env vars expanded, simple * globs allowed)."""
    import glob

    for p in patterns:
        hits = glob.glob(os.path.expandvars(p))
        if hits:
            return hits[0]
    return None


def games() -> dict:
    reg = json.loads(REGISTRY.read_text())
    return {g["id"]: {"installed": detect(g["detect"]), "route": g["route"], "allowed": g["allowed"],
                      "publish": g["publish"]} for g in reg["games"]}  # fmt: skip


def main() -> None:
    du = shutil.disk_usage(Path.cwd().anchor or "C:\\")
    report = {
        "schema": "pc-check.v1",
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "cpu_count": os.cpu_count(),
        "gpus": gpus(),
        "disk_free_gb": round(du.free / 2**30, 1),
        "tools": {
            t: bool(shutil.which(t))
            for t in ("git", "ffmpeg", "nvidia-smi", "claude", "uv")
        },
        "games": games(),
        "app_sidecar": bool(os.environ.get("BOTMMO_SIDECAR_URL")),
        "torch_cuda": run(
            [sys.executable, "-c", "import torch;print(torch.cuda.is_available())"]
        )
        or "torch not installed",
    }
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
