"""The explorer plays Luanti in a normal game window for ▶ Play (Luanti, LGPL-2.1; free, on this PC only).

A new maze is built in a new world in a temporary folder, with the player's own Luanti and the free "Minetest Game".
The AI gets the picture of that window and presses real keys. It never gets a position: only the referee here asks the
maze mod where the walker stands, to know when it has arrived, exactly like in the final test.

Leaving the game window (Alt+Tab, a click elsewhere), closing it, or ■ Stop ends the run at once and lets go of all keys.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..gameplay.adapter import ActionSpec, GameAdapter, Observation

GET_URL = "https://www.luanti.org/downloads/"
GAME_URL = "https://content.luanti.org/packages/Minetest/minetest_game/"
SIZE = (640, 360)
EXPLORE_S, RUN_S = (
    120.0,
    300.0,
)  # as in the final: the destination picture comes after 2 minutes, 5 in all
MAX_STEPS = 400
YAW = (-math.pi / 2, math.pi / 2, 0.0, math.pi)  # looking east, west, north, south
# the maze mod as tested, plus a clean screen and a player who cannot be hurt (in the tests a second mod did that)
EXTRA_LUA = """
minetest.get_server_status = function() return "" end
minetest.send_join_message = function() end
minetest.register_on_joinplayer(function(p) p:set_armor_groups({immortal = 1}) end)
"""
WHY = {
    "new way": "This way is new",
    "going back to an untried way": "Going back to a way I skipped",
    "to the destination": "I know the way now",
    "checking the best match again": "Checking a place that looked right",
}


class LeftTheGame(RuntimeError):
    """The player went to another window, closed the game or pressed Stop."""


# ------------------------------------------------------------------------------ is the game here?
def find_luanti() -> Optional[str]:
    """The Luanti program on this PC, or None. ``BOTMMO_LUANTI`` can point to it."""
    own = os.environ.get("BOTMMO_LUANTI")
    if own:
        return own if Path(own).is_file() else None
    found = shutil.which("luanti") or shutil.which("minetest")
    if found:
        return found
    cands = [Path("/usr/games/luanti"), Path("/usr/games/minetest")]
    if sys.platform == "win32":
        home = Path.home()
        roots = [home / "Downloads", home / "Desktop", home, Path(os.environ.get("LOCALAPPDATA", home)) / "Programs",
                 Path(os.environ.get("ProgramFiles", r"C:\Program Files")), Path("C:/")]  # fmt: skip
        for root in roots:
            for pat in ("luanti*", "minetest*"):
                for exe in ("luanti.exe", "minetest.exe"):
                    cands += [*root.glob(f"{pat}/bin/{exe}"), *root.glob(f"{pat}/{pat}/bin/{exe}")]  # fmt: skip
    return next((str(c) for c in cands if c.is_file()), None)


def find_minetest_game(program: Optional[str]) -> Optional[Path]:
    """The folder with "Minetest Game" (the blocks the maze is built from), or None."""
    home = Path.home()
    roots = [home / ".minetest/games", home / ".luanti/games", home / "snap/luanti/common/.minetest/games",
             *(Path(p) for p in ("/usr/share/games/minetest/games", "/usr/share/minetest/games", "/usr/share/luanti/games",
                                 "/usr/share/games/luanti/games", "/usr/local/share/luanti/games", "/usr/local/share/minetest/games"))]  # fmt: skip
    if program:
        roots.insert(0, Path(program).resolve().parent.parent / "games")
    if os.environ.get("APPDATA"):
        roots += [Path(os.environ["APPDATA"]) / n / "games" for n in ("Minetest", "Luanti")]  # fmt: skip
    for r in roots:
        for name in ("minetest_game", "minetest"):
            if (r / name / "game.conf").is_file() and (r / name / "mods/default").is_dir():  # fmt: skip
                return r / name
    return None


def ready() -> Tuple[bool, str]:
    """Can the explorer play here? Otherwise why not, in the player's words."""
    if sys.platform == "win32" and os.environ.get("BOTMMO_EXPLORER_WINDOWS") != "1":
        return (
            False,
            "⏳ Tested on Linux only so far. Windows comes after its own test.",
        )
    if sys.platform == "darwin":
        return False, "⏳ Not on Mac yet"
    if sys.platform.startswith("linux"):
        if not os.environ.get("DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland":  # fmt: skip
            return (
                False,
                "Log in with an X11 (Xorg) desktop: the AI cannot see game windows on Wayland",
            )
    program = find_luanti()
    if not program or not find_minetest_game(program):
        return False, "🎮 Get the game first"
    return True, ""


# ------------------------------------------------------------------------------ its window: picture, keys, mouse
class _X11Window:
    def __init__(self, title_words):
        from Xlib import XK, X
        from Xlib import display as xd

        self.X, self.XK, self.d = X, XK, xd.Display()
        self.dm = (
            xd.Display()
        )  # the mouse moves from its own thread and needs its own line
        self.words, self.win = title_words, None

    def find(self) -> bool:
        def walk(win):
            try:
                name = str(win.get_wm_name() or "")
                if any(w in name for w in self.words) and win.get_attributes().map_state == self.X.IsViewable:  # fmt: skip
                    return win
                for c in win.query_tree().children:
                    got = walk(c)
                    if got is not None:
                        return got
            except Exception:  # noqa: BLE001 - windows come and go while we look
                pass
            return None

        self.win = walk(self.d.screen().root)
        if self.win is not None:
            self.win.set_input_focus(self.X.RevertToParent, self.X.CurrentTime)
            self.d.sync()
        return self.win is not None

    def box(self) -> Tuple[int, int, int, int]:
        g = self.win.get_geometry()
        p = self.win.translate_coords(self.d.screen().root, 0, 0)
        return -p.x, -p.y, g.width, g.height

    def in_front(self) -> bool:
        f = self.d.get_input_focus().focus
        for _ in range(6):  # the focus may sit on a child of the game's window
            if not hasattr(f, "id"):
                return False
            if f.id == self.win.id:
                return True
            f = f.query_tree().parent
        return False

    def key(self, name: str, down: bool):
        from Xlib.ext import xtest

        code = self.d.keysym_to_keycode(self.XK.string_to_keysym(name))
        xtest.fake_input(self.d, self.X.KeyPress if down else self.X.KeyRelease, code)
        self.d.sync()

    def move(self, dx: int, dy: int):
        from Xlib.ext import xtest

        xtest.fake_input(self.dm, self.X.MotionNotify, 1, x=int(dx), y=int(dy))
        self.dm.sync()

    def pointer(self) -> Tuple[int, int]:
        q = self.dm.screen().root.query_pointer()
        return q.root_x, q.root_y


class _WinWindow:
    """Windows: written like the Linux one, switched off until its own test has passed (see ``ready``)."""

    def __init__(self, title_words):
        from ..gameplay import game_window as gw
        from ..gameplay.inputs import WinSender

        self.gw, self.send, self.words, self.hwnd = gw, WinSender(), title_words, None
        self.u = gw._user32()

    def find(self) -> bool:
        info = self.gw._win_info(self.u, self.u.GetForegroundWindow())
        if info and any(w in info.title for w in self.words):
            self.hwnd = info.handle
        return self.hwnd is not None

    def box(self) -> Tuple[int, int, int, int]:
        info = self.gw._win_info(self.u, self.hwnd)
        if info is None:
            raise LeftTheGame("the game window is gone")
        left, top, right, bottom = info.rect
        return left, top, right - left, bottom - top

    def in_front(self) -> bool:
        return int(self.u.GetForegroundWindow() or 0) == self.hwnd

    def key(self, name: str, down: bool):
        self.send.key(name.upper(), down)

    def move(self, dx: int, dy: int):
        self.send.move(dx, dy)

    def pointer(self) -> Tuple[int, int]:
        import ctypes
        from ctypes import wintypes as wt

        p = wt.POINT()
        self.u.GetCursorPos(ctypes.byref(p))
        return p.x, p.y


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class MazeGame:
    """One Luanti with our maze in it. ``shot``, ``key_down``, ``key_up``, ``mouse`` and ``mouse_taken`` are all the AI
    gets; ``ask`` belongs to the referee."""

    def __init__(self, maze):
        self.maze, self.n, self.proc, self.held = maze, 0, None, set()
        self.live, self.window, self.sct = True, None, None
        self.folder = Path(tempfile.mkdtemp(prefix="botmmo-explorer-"))
        try:
            self._start()
        except BaseException:
            self.close()
            raise

    # -- start and stop
    def _start(self):
        from .maze_mod import INIT_LUA

        program = find_luanti()
        game = find_minetest_game(program)
        if not program or not game:
            raise RuntimeError(
                "Luanti or its free game 'Minetest Game' is not installed"
            )
        self.world = self.folder / "world"
        mod = self.world / "worldmods" / "aimaze"
        mod.mkdir(parents=True)
        (mod / "init.lua").write_text(INIT_LUA + EXTRA_LUA, encoding="utf-8")
        (mod / "mod.conf").write_text("name = aimaze\ndepends = default, wool\n", encoding="utf-8")  # fmt: skip
        (self.world / "world.mt").write_text(
            f"gameid = {game.name}\nbackend = sqlite3\nplayer_backend = sqlite3\nauth_backend = sqlite3\n"
            "mod_storage_backend = sqlite3\ncreative_mode = false\nenable_damage = false\nload_mod_aimaze = true\n",
            encoding="utf-8",
        )
        conf = self.folder / "luanti.conf"
        conf.write_text("".join(f"{k} = {v}\n" for k, v in self._settings().items()), encoding="utf-8")  # fmt: skip
        env = {**os.environ, "MINETEST_SUBGAME_PATH": str(game.parent), "MINETEST_GAME_PATH": str(game.parent),
               "LUANTI_GAME_PATH": str(game.parent)}  # fmt: skip
        if os.name != "nt":
            env["HOME"] = str(
                self.folder
            )  # never touches the player's own worlds and settings
            if "XAUTHORITY" not in env and (Path.home() / ".Xauthority").is_file():
                env["XAUTHORITY"] = str(Path.home() / ".Xauthority")
        self.log = open(self.folder / "luanti.log", "w", encoding="utf-8")
        kw: Dict[str, Any] = {"start_new_session": True} if os.name != "nt" else {}
        self.proc = subprocess.Popen(
            [program, "--go", "--world", str(self.world), "--name", "player", "--config", str(conf),
             "--port", str(_free_port()), "--logfile", ""],
            env=env, stdout=self.log, stderr=subprocess.STDOUT, **kw,
        )  # fmt: skip
        self.window = (_WinWindow if os.name == "nt" else _X11Window)(("Luanti", "Minetest", "minetest"))  # fmt: skip
        t = time.time()
        while True:
            if self.proc.poll() is not None:
                raise RuntimeError("Luanti stopped while starting")
            if time.time() - t > 90:
                raise RuntimeError("Luanti did not start in time")
            try:
                self.ask("where", timeout=2.0)
                break
            except (TimeoutError, RuntimeError):
                if not self.live:
                    raise LeftTheGame("stopped") from None
        w, h = self.maze.size()
        self.ask("build", timeout=60, w=w, h=h, walls=[[x, z, f"default:{b}"] for x, z, b in self.maze.blocks()],
                 marks=[list(m) for m in self.maze.marks()])  # fmt: skip
        t = time.time()
        while not self.window.find():
            if time.time() - t > 20:
                raise RuntimeError("the Luanti window was not found")
            time.sleep(0.3)

    def _settings(self) -> Dict[str, Any]:
        """The same as in the final test (devtools/luanti_wood/game.py and maze_world.py)."""
        return {
            "screen_w": SIZE[0], "screen_h": SIZE[1], "window_maximized": "false", "autosave_screensize": "false",
            "fullscreen": "false", "enable_sound": "false", "viewing_range": 60,
            "fps_max": 60, "fps_max_unfocused": 60, "vsync": "false", "fov": 72, "view_bobbing_amount": 0, "fall_bobbing_amount": 0,
            "pause_on_lost_focus": "false", "hud_scaling": 0.5, "gui_scaling": 0.5, "mouse_sensitivity": 0.2, "show_debug": "false",
            "enable_minimap": "false", "enable_fog": "true", "enable_clouds": "true", "smooth_lighting": "true", "mg_name": "flat",
            "fixed_map_seed": self.maze.seed, "bind_address": "127.0.0.1", "dedicated_server_step": 0.05, "time_speed": 0,
            "world_start_time": 9000, "enable_client_modding": "false", "secure.enable_security": "true", "server_announce": "false",
            "autojump": "true", "movement_speed_walk": 4.0, "continuous_forward": "false", "emergequeue_limit_generate": 256,
            "num_emerge_threads": 2, "max_simultaneous_block_sends_per_client": 200, "max_packets_per_iteration": 4096,
            "block_send_optimize_distance": 9, "server_map_save_interval": 600, "leaves_style": "fancy", "enable_shaders": "true",
            "mg_flags": "nocaves,nodungeons,nodecorations,light,biomes", "mgflat_spflags": "nolakes,nohills,nocaverns",
        }  # fmt: skip

    def close(self):
        self.release_all()
        self.live = False
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM) if os.name != "nt" else p.terminate()
                p.wait(8)
            except (OSError, subprocess.TimeoutExpired):
                p.kill()
        if getattr(self, "log", None):
            self.log.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    # -- the AI's eyes and hands
    def _mine(self):
        """Keys and mouse go to our own game only: the moment another window is in front, everything ends."""
        if not self.live:
            raise LeftTheGame("stopped")
        if self.proc.poll() is not None or not self.window.in_front():
            self.live = False
            raise LeftTheGame("you left the game window, so the AI let go of the keys")

    def shot(self):
        import mss
        import numpy as np

        self._mine()
        if self.sct is None:
            self.sct = mss.mss()
        left, top, w, h = self.window.box()
        im = self.sct.grab({"left": left, "top": top, "width": w, "height": h})
        self.middle = (left + w // 2, top + h // 2)
        return np.frombuffer(im.rgb, np.uint8).reshape(im.height, im.width, 3)

    def key_down(self, name: str):
        self._mine()
        self.held.add(name)
        self.window.key(name, True)

    def key_up(self, name: str):
        self.held.discard(name)
        self.window.key(name, False)

    def mouse(self, dx: int, dy: int):
        if (
            self.live
        ):  # its own thread: the main one notices a lost window and ends the run
            self.window.move(dx, dy)

    def mouse_taken(self) -> bool:
        """The game puts the pointer back to the middle of its window once it has read a move."""
        if not self.live:
            return True
        x, y = self.window.pointer()
        mx, my = getattr(self, "middle", (x, y))
        return abs(x - mx) <= 1 and abs(y - my) <= 1

    def release_all(self):
        for k in list(self.held):
            try:
                self.key_up(k)
            except Exception:  # noqa: BLE001 - the window may be gone already
                pass

    # -- the referee's line to the maze mod
    def ask(self, op: str, timeout: float = 15.0, **kw) -> dict:
        self.n += 1
        ans, tmp = self.world / f"maze-ans-{self.n}.json", self.world / "maze-cmd.tmp"
        tmp.write_text(json.dumps({"id": self.n, "op": op, **kw}), encoding="utf-8")
        for _ in range(50):
            try:
                tmp.replace(self.world / "maze-cmd.json")
                break
            except PermissionError:  # Windows: the game is reading it right now
                time.sleep(0.01)
        t = time.time()
        while time.time() - t < timeout:
            if ans.exists():
                try:
                    r = json.loads(ans.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    time.sleep(0.01)
                    continue
                if "error" in r:
                    raise RuntimeError(f"maze {op}: {r['error']}")
                return r
            if self.proc is not None and self.proc.poll() is not None:
                raise LeftTheGame("the game was closed")
            time.sleep(0.01)
        raise TimeoutError(f"maze {op}")

    def put(self, cell, way: int):
        x, z = self.maze.centre(cell)
        self.ask("put", x=x, z=z, yaw=YAW[way])

    def cell(self):
        p = self.ask("where")
        c = tuple(int(math.floor((v + 0.5 - self.maze.wall) / self.maze.pitch)) for v in (p["x"], p["z"]))  # fmt: skip
        return c if c in set(self.maze.cells()) else None


# ------------------------------------------------------------------------------ ▶ Play
class LuantiMazeAdapter(GameAdapter):
    """One step = one decision of the explorer: look, remember, choose, walk one corridor (1 to 5 seconds)."""

    game_id = "luanti-maze"

    def __init__(self):
        super().__init__()
        ok, why = ready()
        if not ok:
            raise RuntimeError(why)
        self.game, self.player, self.nets, self.map = None, None, None, None
        self.frame, self.done, self.found, self.why = 0, False, None, ""
        self.threads = None

    def reset(self, seed: int, challenge: str) -> Observation:
        import numpy as np
        from PIL import Image

        from .engine import STEP, Explorer, settled
        from .maze import Maze

        # a new maze every time, never one of those used for training or for the tests (30000-37999)
        self.maze = maze = Maze(100_000 + int(seed) % 100_000)
        g = self.game = MazeGame(maze)
        rnd = np.random.default_rng(maze.seed)
        ways = [d for d, (dx, dy) in enumerate(STEP) if (maze.goal[0] + dx, maze.goal[1] + dy) in maze.open(maze.goal)]  # fmt: skip
        g.put(maze.goal, int(rnd.choice(ways)))
        time.sleep(0.6)
        self.goal = np.asarray(Image.fromarray(settled(g)).resize((160, 90), Image.BILINEAR))  # fmt: skip
        g.put(maze.start, int(rnd.integers(4)))
        settled(g, at_most=5.0, must=False)
        self.t0, self.told = time.monotonic(), False
        self.player = Explorer(g, self.nets.eyes, True, maze.seed, None, self.nets.legs, self._film)  # fmt: skip
        return self.observe()

    def _film(self, event, way=None, why=None, **_):
        if event == "map":
            self.why = WHY.get(why, "Looking again for a way")
            self.map = self.player.mem.snapshot(time.monotonic() - self.t0, way, why)

    def observe(self) -> Observation:
        self.frame += 1
        return Observation(self.frame, time.monotonic())

    def allowed_actions(self) -> List[ActionSpec]:
        return [ActionSpec("explore", 0.0, 1.0, boolean=True)]

    def step(self, action: Dict[str, float]) -> None:
        if not action.get("explore") or self.done or self.player is None:
            if self.game is not None:
                self.game.release_all()
            return
        t = time.monotonic() - self.t0
        try:
            if self.game.cell() == self.maze.goal and self.told:
                self.found, self.done = round(t), True
                return
            if t >= RUN_S:
                self.done = True
                return
            if not self.told and t >= EXPLORE_S:
                self.told = True
                self.player.goal(self.goal)
            self.player.step()
        except (LeftTheGame, TimeoutError) as e:
            self.done, self.left = True, str(e) or "the game was paused"

    def live(self) -> Dict[str, Any]:
        """For the app's live map: only what the AI itself knows."""
        if self.player is None:
            return {"text": "Building a new maze…"}
        text = self.why or "Looking around"
        return {"text": text, "phase": "searching" if self.told else "exploring", "seconds": round(time.monotonic() - self.t0),
                "explore_seconds": EXPLORE_S, "map": self.map}  # fmt: skip

    def status(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"done": self.done, "places": len(self.map["places"]) if self.map else 0}  # fmt: skip
        if self.done:
            left = getattr(self, "left", "")
            out["success"] = self.found is not None
            out["outcome"] = (
                f"it found the place after {self.found} seconds" if self.found is not None
                else f"stopped early ({left})" if left
                else "the time ran out before it found the place"
            )  # fmt: skip
        return out

    def stop(self) -> None:
        if self.player is not None:
            self.player.hand.live = False
        if self.game is not None:
            self.game.close()
        if self.threads:
            import torch

            torch.set_num_threads(self.threads)
            self.threads = None


def make_policy(
    folder: Path, manifest: Dict[str, Any]
) -> Callable[[GameAdapter], Callable[[Observation], Dict[str, float]]]:
    """Load the package's networks (hash-checked, weights only) and hand them to the explorer."""

    def factory(adapter: GameAdapter) -> Callable[[Observation], Dict[str, float]]:
        import torch

        from ..ai_training import export as ex

        adapter.threads = torch.get_num_threads()  # given back when the game ends
        torch.set_num_threads(1)  # as tested: ten decisions a second
        adapter.nets, _man = ex.load_bundle(folder)
        return lambda obs: {"explore": 1.0}

    return factory
