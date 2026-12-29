"""Our own offline Veloren server + headless quest players (questbot), driven from Python (development only).

The server is the unmodified official `veloren-server-cli` bound to 127.0.0.1 (nobody outside this PC can join), and the
players are ordinary clients of the official protocol. Nothing here can connect to a public server: questbot refuses
every address that is not loopback.
"""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "windows_pc"))

GAME = Path(os.environ.get("BOTMMO_VELOREN", "E:/Veloren/weekly-2026-12-18"))
QUESTBOT = Path(
    os.environ.get(
        "BOTMMO_QUESTBOT", "H:/botmmo/veloren-target/no_overflow/questbot.exe"
    )
)


def loopback_settings(text: str, seed: int, port: int, home: Path | None = None) -> str:
    """Server settings for one offline world: loopback only, no login server, no player-versus-player.

    With `home` the map itself is generated from the seed (saved in home/world.map, then loaded again). Without a
    map_file the server loads its built-in default map and the seed only changes details: the "new world" would be the
    same land every time (found 2026-12-25)."""
    i, j = text.index("gameserver_protocols"), text.index("auth_server_address")
    text = (
        text[:i]
        + f'gameserver_protocols: [\n        Tcp(\n            address: "127.0.0.1:{port}",\n        ),\n    ],\n    '
        + text[j:]
    )
    text = re.sub(r"auth_server_address: .*", "auth_server_address: None,", text)
    text = re.sub(r"query_address: .*", "query_address: None,", text)
    text = re.sub(r"world_seed: \d+", f"world_seed: {int(seed)}", text)
    text = re.sub(r"battle_mode: Global\(\w+\)", "battle_mode: Global(PvE)", text)
    # it stays late morning: with a 60-minute day, half of all quest searches fell into the night, when villagers sleep
    text = re.sub(r"day_length: [\d.]+", "day_length: 100000.0", text)
    if home is not None:
        m = (Path(home) / "world.map").resolve().as_posix()
        opts = "(x_lg: 9, y_lg: 9, scale: 2.0, map_kind: Square, erosion_quality: 1.0)"
        want = (
            f'Some(Load("{m}"))' if Path(m).exists() else f'Some(Save("{m}", {opts}))'
        )
        text = re.sub(r"map_file: .*", lambda _: f"map_file: {want},", text)
    return re.sub(r"start_time: [\d.]+", "start_time: 39600.0", text)


def player_id(name: str) -> str:
    """The id a server without accounts gives a player name (login_provider.rs, derive_uuid)."""
    import uuid

    state = 144066263297769815596495629667062367629
    for byte in name.encode():
        state = ((state ^ byte) * 309485009821345068724781371) % (1 << 128)
    return str(uuid.UUID(int=state))


def helper_text(name: str) -> str:
    """Lets one player of our own offline world use the server's commands (to be put at the start of a walk)."""
    return (f'V1({{\n    "{player_id(name)}": (\n        username_when_admined: Some("{name}"),\n'
            '        date: "2026-12-26T00:00:00Z",\n        role: Admin,\n    ),\n}})\n').replace("}})", "})")  # fmt: skip


class Server:
    """One world. Generating a new world takes a minute or two; it is ready when the constructor returns."""

    def __init__(self, seed: int, port: int, home: Path, helper: str | None = None):
        from veloren_watch import start_server

        self.seed, self.port, self.home = seed, port, Path(home)
        s = self.home / "server" / "server_config" / "settings.ron"
        # fresh villagers on every start: the saved ones bring back their old time of day (night: everybody sleeps) and
        # have spent their coins on earlier quests, so later runs were offered fewer and fewer jobs (found 2026-12-25)
        for old in (self.home / "server" / "rtsim").glob("data*.dat"):
            old.unlink()
        s.parent.mkdir(parents=True, exist_ok=True)
        template = (HERE / "server_settings.ron").read_text(encoding="utf-8")
        own_map = (
            self.home if seed else None
        )  # seed 0 = the game's built-in default world (starts in seconds)
        s.write_text(loopback_settings(template, seed, port, own_map), encoding="utf-8")
        if helper:
            (s.parent / "admins.ron").write_text(helper_text(helper), encoding="utf-8")
        # every server also opens a web port (14005 by default): a second world on this PC would crash without its own
        cli = self.home / "server-cli" / "settings.ron"
        cli.parent.mkdir(parents=True, exist_ok=True)
        cli.write_text(
            '(\n    update_shutdown_grace_period_secs: 120,\n    update_shutdown_message: "",\n'
            f'    web_address: "127.0.0.1:{port + 1000}",\n    web_chat_secret: None,\n    ui_api_secret: None,\n'
            "    shutdown_signals: [],\n)\n",
            encoding="utf-8",
        )
        t0 = time.time()
        exe = "veloren-server-cli.exe" if os.name == "nt" else "veloren-server-cli"
        self.proc, _, self.lines = start_server(str(GAME / exe), self.home)
        self.start_s = round(time.time() - t0, 1)

    def close(self) -> None:
        from veloren_watch import stop_server

        stop_server(self.proc)


class Bot:
    """One headless player. `obs` is always the newest observation; dialogue and errors arrive in `events`."""

    def __init__(
        self,
        port: int,
        name: str,
        every: int = 6,
        log: Path | None = None,
        town: int | None = None,
    ):
        env = dict(os.environ, VELOREN_ASSETS=str(GAME / "assets"), RUST_LOG="error")
        self.name, self.obs, self.events, self.dead = name, None, queue.Queue(), None
        self._new = threading.Event()
        self.proc = subprocess.Popen(
            [str(QUESTBOT), f"127.0.0.1:{port}", name, str(every), *([str(town)] if town is not None else [])], env=env, text=True, encoding="utf-8",
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=open(log, "w", encoding="utf-8") if log else subprocess.DEVNULL, errors="replace")  # fmt: skip
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.proc.stdout:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if m.get("t") == "obs":
                self.obs = m
                self._new.set()
            else:
                if m.get("t") == "fatal":
                    self.dead = m.get("why")
                self.events.put(m)
        self.dead = self.dead or "closed"
        self._new.set()

    def send(self, **cmd) -> None:
        try:
            self.proc.stdin.write(json.dumps(cmd) + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            self.dead = self.dead or "pipe closed"

    def wait_obs(self, timeout: float = 5.0) -> dict | None:
        """The next observation (None when the player is gone or nothing came in time)."""
        self._new.clear()
        return self.obs if self._new.wait(timeout) and not self.dead else None

    def take(self) -> list:
        out = []
        while True:
            try:
                out.append(self.events.get_nowait())
            except queue.Empty:
                return out

    def close(self) -> None:
        self.send(quit=True)
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
