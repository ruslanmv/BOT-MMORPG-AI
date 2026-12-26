"""Flare for the quest work (docs/flare-quest-v2.md): flare_run.Flare with optional settings changed in the run's
own profile copy BEFORE the game starts (e.g. dev_mode=1). The repository profile is never changed."""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim_games"))
import flare_run  # noqa: E402


class QuestFlare(flare_run.Flare):
    def __init__(self, display: str, home: Path, settings: dict = None):
        super().__init__(display=display, home=home)
        self.settings = settings or {}

    def start(self) -> None:
        if self.home.exists():
            shutil.rmtree(self.home)
        self.home.mkdir(parents=True)
        prof = Path(flare_run.__file__).resolve().parent / "flare_profile"
        shutil.copytree(prof / "config", self.home / "config" / "flare")
        shutil.copytree(prof / "saves", self.home / "data" / "flare" / "saves")
        st = self.home / "config" / "flare" / "settings.txt"
        lines = st.read_text().splitlines()
        for k, v in self.settings.items():
            lines = [f"{k}={v}" if ln.split("=", 1)[0] == k else ln for ln in lines]
        st.write_text("\n".join(lines) + "\n")
        # a previous run's screen on the same display must be fully gone (its lock file too), else the game cannot
        # open a window ("Flare window did not appear" on every other run, 2026-12-25)
        n = self.display.lstrip(":")
        subprocess.run(["pkill", "-f", f"Xvfb {self.display}"], check=False)
        for _ in range(20):
            if not Path(f"/tmp/.X{n}-lock").exists():
                break
            time.sleep(0.25)
        Path(f"/tmp/.X{n}-lock").unlink(missing_ok=True)
        Path(f"/tmp/.X11-unix/X{n}").unlink(missing_ok=True)
        self.xvfb = subprocess.Popen(["Xvfb", self.display, "-screen", "0", "1280x720x24"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        time.sleep(1.5)
        self.game = subprocess.Popen(
            [flare_run.FLARE],
            env=self.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(60):
            time.sleep(0.5)
            self.wid = self._x("search", "--name", "Flare").split("\n")[0]
            if self.wid:
                break
        if not self.wid:
            raise RuntimeError("Flare window did not appear")
        time.sleep(4)
        self._x("windowfocus", "--sync", self.wid)
        pos = (
            self._x("getwindowgeometry", self.wid)
            .split("Position:")[1]
            .split()[0]
            .split(",")
        )
        self.origin = (int(pos[0]), int(pos[1]))

    def campaign(self) -> list:
        """The quest flags from the save file (written on map change and quit): the score, never shown to a model."""
        av = self.home / "data" / "flare" / "saves" / "empyrean" / "1" / "avatar.txt"
        for ln in av.read_text().splitlines():
            if ln.startswith("campaign="):
                return [x for x in ln.split("=", 1)[1].split(",") if x]
        return []


SAVE_EXIT_XY = (470, 94)  # "Save & Exit" in the pause menu (640x480 window)


def save_and_exit(fl, wait: float = 3.0) -> None:
    """The test harness saves the game the normal way (pause menu → Save & Exit); then the save file is read."""
    fl._x("windowfocus", fl.wid)
    fl.key("Escape")
    time.sleep(1.2)
    fl._x(
        "mousemove",
        str(fl.origin[0] + SAVE_EXIT_XY[0]),
        str(fl.origin[1] + SAVE_EXIT_XY[1]),
        "click",
        "1",
    )
    time.sleep(wait)
