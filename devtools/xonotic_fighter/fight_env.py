"""Xonotic as a practice match for our fighter, offline on this PC (dev only; docs/xonotic-team-fighter-task.md).

    with Match("stormkeep", work) as m:
        pic = m.picture()                         # (180, 320, 3): all that the tested player gets
        m.act(forward=True, fire=False, yaw=90)   # held until changed; yaw and pitch are turning speeds, degrees a second
        me, others = m.labels()                   # for training pictures and the score only

The match runs inside the normal game window, with the game's own bots, bound to this PC only. Keys and turning speed go
to this one game over its local console, so the PC's keyboard and mouse are never touched. Pictures are the game window's
own pixels, also when another window covers it.
"""

from __future__ import annotations

import math
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import build_labels as bl

W, H = 320, 180
FOV = 90.0  # the game's number; on a wide screen the picture shows more to the sides
TAN_Y = math.tan(math.radians(FOV / 2)) * 0.75
TAN_X = TAN_Y * 16 / 9
KEYS = {"forward": "forward", "back": "back", "left": "moveleft", "right": "moveright", "jump": "jump", "fire": "fire"}  # fmt: skip
HEAD = b"\xff\xff\xff\xff"


@dataclass
class Me:
    time: float
    playing: bool
    dead: bool
    team: int
    health: float
    eye: tuple
    pitch: float
    yaw: float
    hurt_enemies: float
    hurt_allies: float
    kills: int
    team_kills: int


@dataclass
class Other:
    ally: bool
    dead: bool
    box: (
        tuple | None
    )  # (left, top, right, bottom) in the picture, 0..1; None: not in view
    distance: float
    seen: bool
    who: int = 0
    team: int = 0


def numbers(line: str) -> list:
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:e[-+]?\d+)?", line[2:])]


def project(eye, pitch: float, yaw: float, p) -> tuple | None:
    """Where a point is in the picture (0..1 across, 0..1 down); None behind the camera. Pitch grows downwards."""
    a, b = math.radians(yaw), math.radians(pitch)
    d = [p[i] - eye[i] for i in range(3)]
    fwd = (math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), -math.sin(b))
    right = (math.sin(a), -math.cos(a), 0.0)
    up = (math.cos(a) * math.sin(b), math.sin(a) * math.sin(b), math.cos(b))
    z = sum(x * y for x, y in zip(d, fwd))
    if z < 8:
        return None
    x = sum(m * n for m, n in zip(d, right)) / z / TAN_X
    y = sum(m * n for m, n in zip(d, up)) / z / TAN_Y
    return 0.5 + x / 2, 0.5 - y / 2


def parse(text: str) -> tuple:
    """(me, others) from the answer of `sv_cmd botmmo`."""
    me, others = None, []
    for line in text.splitlines():
        if line.startswith("BM"):
            n = numbers(line)
            me = Me(n[0], bool(n[1]), bool(n[2]), int(n[3]), n[4], tuple(n[5:8]), n[8], n[9], n[14], n[15], int(n[16]), int(n[17]))  # fmt: skip
        elif line.startswith("BO") and me is not None:
            n = numbers(line)
            o, lo, hi = n[3:6], n[6:9], n[9:12]
            pts = [project(me.eye, me.pitch, me.yaw, (o[0] + x, o[1] + y, o[2] + z))
                   for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]  # fmt: skip
            box = None
            if None not in pts:
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                if max(xs) > 0 and min(xs) < 1 and max(ys) > 0 and min(ys) < 1:
                    box = (max(0, min(xs)), max(0, min(ys)), min(1, max(xs)), min(1, max(ys)))  # fmt: skip
            others.append(Other(int(n[1]) == me.team, bool(n[2]), box, math.dist(me.eye, o), bool(n[12]), int(n[0]), int(n[1])))  # fmt: skip
    return me, others


TEAMS = {"red": 5, "blue": 14}  # the numbers in the game's labels


# time.perf_counter everywhere: on Windows time.monotonic only moves every 16 ms
# The window is filmed fast and only the newest picture is used. Filmed at the 10 a second that we play with, every step
# on the way held one picture back: they were 0.25 s old (measured 2026-12-26), and aim and labels were beside the fighter.
FAST_FPS = 60
HOLD = 0.4  # seconds without an answer until every key is let go


class Match:
    def __init__(self, arena: str, work: Path, *, team: str = "red", side: int = 3, skill: int = 4, minutes: float = 10,
                 slow: float = 1.0, fps: int = 10, size=(1280, 720), port: int = 26100, fresh: bool = False):  # fmt: skip
        self.work, self.port, self.secret = Path(work), port, secrets.token_hex(8)
        data = self.work / "user" / "data"
        data.mkdir(parents=True, exist_ok=True)
        shutil.copy(bl.WORK / "out" / "progs.dat", data / "progs.dat")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.5)
        self.held, self.team, self.factor, self.slow, self.side = (
            {},
            team,
            1.0,
            slow,
            side,
        )
        conf = {
            "net_address": "127.0.0.1", "port": port, "sv_public": -1, "rcon_secure": 0, "rcon_password": self.secret,
            "maxplayers": 8, "vid_fullscreen": 0, "vid_width": size[0], "vid_height": size[1], "vid_vsync": 0, "cl_maxfps": 60,
            "cl_maxidlefps": 60, "fov": FOV, "cl_zoomfactor": 1, "g_tdm": 1, "g_dm": 0, "g_tdm_teams": 2, "teamplay_mode": 2,
            "g_friendlyfire": 1, "g_mirrordamage": 0, "g_warmup": 0, "g_balance_teams": 1, "bot_number": 0,
            "minplayers": 0, "bot_join_empty": 1, "bot_vs_human": 0, "skill": skill, "timelimit": minutes, "fraglimit": 0, "slowmo": 1,
            "sv_eventlog": 0, "cl_welcome": 0, "_cl_name": "BOTMMO", "cl_autoswitch": 1, "cl_yawspeed": 0, "cl_pitchspeed": 0,
            "cl_forceplayermodels": 0, "cl_forceplayercolors": 0, "mastervolume": 0, "bgmvolume": 0, "sv_vote_call": 0,
            "g_maplist_votable": 0, "cl_curl_enabled": 0, "sv_curl_enabled": 0, "crypto_aeslevel": 0,
            "g_playerstats_gamereport_uri": "", "g_playerstats_playerbasic_uri": "", "g_playerstats_playerdetail_uri": "",
        }  # fmt: skip
        (data / "autoexec.cfg").write_text(
            "".join(f'{k} "{v}"\n' for k, v in conf.items())
        )
        self.log = open(self.work / "game.log", "wb")
        self.game = subprocess.Popen(
            [str(bl.GAME / "xonotic.exe"), "-nosound", "-userdir", str(self.work / "user"), "-condebug", "+map", arena],
            cwd=bl.GAME, stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT)  # fmt: skip
        self.film, self.newest, self.n, self.stamp = None, (None, 0, 0.0), 0, 0.0
        self.fps, self.minutes, self.due = fps, minutes, 0.0
        self.fresh = fresh  # answer to the next picture that arrives, not to one that already waited up to 16 ms
        self.acting, self.moving, self.acted = threading.Lock(), False, 0.0
        self.closed, self.expired = False, 0
        try:
            self._join()
        except BaseException:
            self.close()
            raise

    def console(self, *commands: str, answer: bool = False) -> str:
        """Commands for this one game; the answer is what it prints."""
        self.sock.setblocking(False)
        try:
            while True:
                self.sock.recv(65536)
        except OSError:
            pass
        self.sock.settimeout(0.5)
        for c in commands:
            self.sock.sendto(HEAD + f"rcon {self.secret} {c}".encode(), ("127.0.0.1", self.port))  # fmt: skip
        text = b""
        while answer:
            try:
                d = self.sock.recv(65536)
            except OSError:
                break
            text += d[5:]
            self.sock.settimeout(0.01)
        return text.decode("utf-8", "replace")

    def _join(self) -> None:
        end = time.time() + 90
        while time.time() < end:
            if self.game.poll() is not None:
                raise RuntimeError(f"the game stopped, see {self.work / 'game.log'}")
            me = self.labels()[0]
            if me and me.playing:
                time.sleep(0.4)
                now = self.labels()[0]
                if (
                    now and now.time > me.time
                ):  # an open menu or console stops a game on this PC
                    break
                self.console("togglemenu 0")
                continue
            # one command at a time: the game drops commands that come too fast after each other
            chosen = me is not None and me.team == TEAMS[self.team]
            self.console("togglemenu 0", "cmd join" if chosen else f"cmd selectteam {self.team}")  # fmt: skip
            time.sleep(1.5)
        else:
            raise RuntimeError("our player did not get into the match in 90 s")
        # the others come after us and fill up the teams: when they come first, our team can be full already
        self.console(f"bot_number {2 * self.side - 1}")
        end = time.time() + 40
        while time.time() < end:
            others = self.labels()[1]
            if [sum(o.ally for o in others), len(others)] == [self.side - 1, 2 * self.side - 1]:  # fmt: skip
                break
            time.sleep(0.5)
        else:
            raise RuntimeError(f"the teams are not {self.side} against {self.side}")
        vf = f"gfxcapture=window_exe=(?i)xonotic\\.exe:capture_cursor=0:max_framerate={FAST_FPS},hwdownload,format=bgra,scale={W}:{H}:flags=area,format=rgb24"  # fmt: skip
        self.film = subprocess.Popen(["ffmpeg", "-v", "error", "-filter_complex", vf, "-fps_mode", "passthrough", "-flush_packets", "1", "-f", "rawvideo", "-"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=self.log)  # fmt: skip
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._let_go, daemon=True).start()
        end = time.time() + 15
        while self.pic is None:
            if time.time() > end:
                raise RuntimeError("no picture from the game window")
            time.sleep(0.05)

        # the game's own start file sets some of these again, so say them once more; back into play without a key
        self.console(
            f"timelimit {self.minutes}",
            "fraglimit 0",
            "g_forced_respawn 1",
            "con_notify 0",
            "con_chat 0",
            f"slowmo {self.slow}",  # only now: joining in slow motion runs into the limit on commands
        )
        self.set_turning()

    def _read(self) -> None:
        import numpy as np

        while len(raw := self.film.stdout.read(W * H * 3)) == W * H * 3:
            # picture, number and time belong together: they are always replaced in one go
            self.newest = (np.frombuffer(raw, np.uint8).reshape(H, W, 3), self.newest[1] + 1, time.perf_counter())  # fmt: skip

    @property
    def pic(self):
        return self.newest[0]

    def picture(self, timeout: float = 3.0):
        """The newest picture, `fps` times a second; its number is then in `n`, its arrival in `stamp` (perf_counter)."""
        now = time.perf_counter()
        self.due = max(
            self.due + 1 / self.fps, now - 0.5 / self.fps
        )  # after a delay: go on, do not catch up
        if self.due > now:
            time.sleep(self.due - now)
        if self.fresh:
            self.n = self.newest[1]
        end = time.time() + timeout
        while self.newest[1] == self.n:
            if time.time() > end:
                raise RuntimeError("the game stopped sending pictures")
            time.sleep(0.001)
        got, self.n, self.stamp = self.newest
        return got

    def _let_go(self) -> None:
        """A player that stops answering must not keep on running and shooting: after HOLD seconds every key is let go."""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as own:
            while not self.closed:
                time.sleep(0.05)
                with self.acting:
                    if self.moving and time.perf_counter() - self.acted > HOLD:
                        for c in (*(f"-{n}" for n in KEYS.values()), "cl_yawspeed 0", "cl_pitchspeed 0"):  # fmt: skip
                            own.sendto(HEAD + f"rcon {self.secret} {c}".encode(), ("127.0.0.1", self.port))  # fmt: skip
                        turning = self.held.get("turning")
                        self.held, self.moving = {"turning": turning}, False
                        self.expired += 1

    def turn_factor(self, seconds: float = 0.5) -> float | None:
        """Real turning speed for an asked one of 1 degree a second (the game multiplies it); None: could not measure.
        The order is given again all the time: after HOLD seconds without one, the safety timer lets go of everything."""

        def keep(ask: float, long: float) -> None:
            end = time.time() + long
            while time.time() < end:
                self.act(yaw=ask)
                time.sleep(HOLD / 8)

        rates = []
        for ask in (60, -60):
            keep(ask, 0.3)
            a, t = self.labels()[0], time.time()
            keep(ask, seconds)
            b, dt = self.labels()[0], time.time() - t
            self.act()
            if a and b and not (a.dead or b.dead):
                rates.append(((a.yaw - b.yaw + 180) % 360 - 180) / dt / ask)
        return sum(rates) / len(rates) if len(rates) == 2 else None

    def set_turning(self) -> None:
        """Measure how fast the game turns, then check that it now turns as asked. Turning 5 times too fast spoiled
        20 recordings (2026-12-26) and nothing had noticed."""
        checks = []
        for _ in range(6):
            f = self.turn_factor()
            if f is None or f < 0.05:
                time.sleep(1.0)
                continue
            checks.append(round(f, 2))
            if len(checks) > 1 and 0.85 < f < 1.15:
                return
            self.factor *= f
        raise RuntimeError(f"the view does not turn as asked: {checks}")

    def labels(self) -> tuple:
        return parse(self.console("sv_cmd botmmo", answer=True))

    def act(self, yaw: float = 0.0, pitch: float = 0.0, **keys: bool) -> None:
        """Hold these keys (all others are let go) and turn at this speed; right and down are positive."""
        with self.acting:
            out = []
            for k, name in KEYS.items():
                want = bool(keys.get(k))
                if self.held.get(k, False) != want:
                    self.held[k] = want
                    out.append(("+" if want else "-") + name)
            out += [
                f"cl_yawspeed {-yaw / self.factor:.1f}",
                f"cl_pitchspeed {pitch / self.factor:.1f}",
            ]
            if not self.held.get("turning"):
                self.held["turning"] = True
                out += ["+left", "+lookdown"]
            self.console(*out)
            self.acted, self.moving = (
                time.perf_counter(),
                bool(yaw or pitch or any(keys.values())),
            )

    def close(self) -> None:
        self.closed = True
        if self.film:
            self.film.kill()
        if self.game.poll() is None:
            self.console("quit")
            try:
                self.game.wait(8)
            except subprocess.TimeoutExpired:
                self.game.kill()
        self.sock.close()
        self.log.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
