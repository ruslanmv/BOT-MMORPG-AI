"""Luanti (Minetest) on a private virtual screen, played with REAL key presses and mouse movement (dev only).

Everything the player (the AI) uses goes through two doors: ``shot()`` (the game picture) and the key/mouse methods.
``cmd()`` talks to the development mod in ``arena/`` (teleport, labels, scoring) and is for recording and tests only.

Needs Luanti/Minetest 5.x from the system (Ubuntu: ``apt install minetest minetest-data``), Xvfb, and python-xlib + mss
+ numpy (all in the project's ``.venv``). The game is never bundled or changed.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
# Luanti 5.8 or newer and the game "Block Assault" (setup.sh puts both in one folder; neither is bundled)
HOME = Path(
    os.environ.get("SHOOTER_HOME", HERE.parents[1] / ".dev-data" / "luanti-shooter")
)
MINETEST = str(HOME / "luanti" / "root" / "usr" / "bin" / "luanti")
MAPS = [
    "littletown",
    "village",
    "town",
    "medieval_town",
    "invaded_village",
    "csgo_map1",
]


class Game:
    def __init__(self, folder, seed: int, *, map_name="littletown", display=":97", port=30100, size=(640, 360), view_range=90, fps_max=60,
                 quality="plain", speed=1.0, extra=None):  # fmt: skip
        """``speed`` < 1 runs the whole world in slow motion (walking, jumping, falling, digging), so that a computer
        without a graphics card can film every picture; the film is then played back at normal speed."""
        self.folder, self.display, self.size, self.seed = (
            Path(folder),
            display,
            size,
            seed,
        )
        self.world = self.folder / f"world-{seed}"
        if self.world.exists():
            shutil.rmtree(
                self.world
            )  # always a fresh world: same seed, same land, nothing dug before
        mod = self.world / "worldmods" / "arena"
        shutil.copytree(HERE / "arena", mod)
        (self.world / "world.mt").write_text(
            "gameid = block_assault\nbackend = sqlite3\nplayer_backend = sqlite3\nauth_backend = sqlite3\n"
            "mod_storage_backend = sqlite3\ncreative_mode = false\nenable_damage = true\nload_mod_arena = true\n"
        )
        conf = {
            "screen_w": size[0], "screen_h": size[1], "fullscreen": "false", "enable_sound": "false",
            "viewing_range": view_range, "fps_max": fps_max, "fps_max_unfocused": fps_max, "vsync": "false",
            "fov": 72, "view_bobbing_amount": 0, "fall_bobbing_amount": 0, "pause_on_lost_focus": "false",
            "hud_scaling": round(size[0] / 1280, 3), "gui_scaling": round(size[0] / 1280, 3), "mouse_sensitivity": 0.2,
            "show_debug": "false", "enable_minimap": "false", "enable_fog": "true", "enable_clouds": "true",
            "smooth_lighting": "true", "mg_name": "singlenode", "arena_map": map_name, "arena_team": "blue", "arena_seed": seed, "fixed_map_seed": seed, "bind_address": "127.0.0.1",
            "port": port, "dedicated_server_step": 0.05, "arena_speed": speed, "time_speed": 0, "world_start_time": 9000,
            "enable_client_modding": "false", "secure.enable_security": "true", "server_announce": "false",
            "keep_inventory": "true", "autojump": "true", "enable_build_where_you_stand": "false",
            "movement_speed_walk": 4.0 * speed, "movement_speed_jump": 6.5 * speed, "movement_speed_crouch": 1.35 * speed,
            "movement_speed_climb": 3.0 * speed, "movement_speed_fast": 20.0 * speed,
            "movement_gravity": 9.81 * speed**2, "movement_acceleration_default": 3.0 * speed**2,
            "movement_acceleration_air": 2.0 * speed**2, "movement_liquid_fluidity": 1.0 * speed,
            "movement_liquid_sink": 10.0 * speed, 
            "continuous_forward": "false", "emergequeue_limit_generate": 256, "num_emerge_threads": 2,
            "max_simultaneous_block_sends_per_client": 200, "max_packets_per_iteration": 4096,
            "block_send_optimize_distance": 9, "server_map_save_interval": 600, "crosshair_alpha": 255, "node_highlighting": "box", "screenshot_path": str(self.folder),
        }  # fmt: skip
        if quality == "film":
            conf |= {"enable_shaders": "true", "enable_waving_leaves": "true", "enable_waving_plants": "true",
                     "enable_waving_water": "true", "leaves_style": "fancy", "mip_map": "true",
                     "anisotropic_filter": "true"}  # fmt: skip
        else:
            conf |= {"leaves_style": "fancy", "enable_shaders": "true"}
        conf |= extra or {}
        self.conf = self.folder / f"world-{seed}.conf"
        self.conf.write_text("".join(f"{k} = {v}\n" for k, v in conf.items()))
        self.log = self.folder / f"world-{seed}.log"
        self.port, self.n, self.game, self.xvfb = port, 0, None, None

    # -- start / stop ------------------------------------------------------------------------------------------
    def start(self):
        env = {
            **os.environ,
            "DISPLAY": self.display,
            "LIBGL_ALWAYS_SOFTWARE": "1",
            "HOME": str(self.folder),
            "LUANTI_GAME_PATH": str(HOME / "games"),
            "MINETEST_SUBGAME_PATH": str(HOME / "games"),
        }
        w, h = self.size
        self.xvfb = subprocess.Popen(["Xvfb", self.display, "-screen", "0", f"{w}x{h}x24", "-nolisten", "tcp"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        time.sleep(1.0)
        self.game = subprocess.Popen(
            [MINETEST, "--go", "--world", str(self.world), "--name", "player", "--config", str(self.conf),
             "--port", str(self.port), "--logfile", ""],
            env=env, stdout=open(self.log, "w"), stderr=subprocess.STDOUT, start_new_session=True,
        )  # fmt: skip
        t = time.time()
        while time.time() - t < 90:
            if self.game.poll() is not None:
                raise RuntimeError(f"Luanti stopped, see {self.log}")
            try:
                if self.cmd("ping", timeout=3).get("player"):
                    break
            except TimeoutError:
                pass
        else:
            raise RuntimeError("Luanti did not get a player in 90 s")
        import mss
        from Xlib import XK, X
        from Xlib import display as xd

        self.X, self.XK, self.d = X, XK, xd.Display(self.display)
        self.dm = xd.Display(
            self.display
        )  # the mouse has its own line: python-xlib connections are not thread-safe
        self.win = self._find_window()
        self.release_all()
        self.focus()
        self.sct = mss.mss(display=self.display)
        self.box = {"left": 0, "top": 0, "width": w, "height": h}
        return self

    def _find_window(self):
        """The game's window: the biggest one on this private screen."""
        best = None
        for c in self.d.screen().root.query_tree().children:
            g = c.get_geometry()
            if g.width >= 200 and (best is None or g.width * g.height > best[0]):
                best = (g.width * g.height, c)
        if best is None:
            raise RuntimeError("Luanti window not found")
        return best[1]

    def release_all(self):
        """No key or button may still be down from an earlier game on this screen."""
        from Xlib.ext import xtest

        for i, byte in enumerate(self.d.query_keymap()):
            for bit in range(8):
                if byte >> bit & 1:
                    xtest.fake_input(self.d, self.X.KeyRelease, i * 8 + bit)
        for b in (1, 2, 3):
            xtest.fake_input(self.d, self.X.ButtonRelease, b)
        self.d.sync()

    def focus(self):
        self.win.set_input_focus(self.X.RevertToParent, self.X.CurrentTime)
        self.d.sync()

    def close(self):
        for p, group in ((self.game, True), (self.xvfb, False)):
            if p is None or p.poll() is not None:
                continue
            try:
                os.killpg(p.pid, signal.SIGTERM) if group else p.terminate()
                p.wait(10)
            except (ProcessLookupError, subprocess.TimeoutExpired, OSError):
                p.kill()

    def __enter__(self):
        try:
            return self.start()
        except BaseException:
            self.close()
            raise

    def __exit__(self, *_):
        self.close()

    # -- the player's eyes and hands (all the AI ever gets) -------------------------------------------------------
    def shot(self) -> np.ndarray:
        """The game picture, RGB uint8."""
        im = self.sct.grab(self.box)
        return np.frombuffer(im.rgb, np.uint8).reshape(im.height, im.width, 3)

    def _key(self, name, press):
        from Xlib.ext import xtest

        code = self.d.keysym_to_keycode(self.XK.string_to_keysym(name))
        xtest.fake_input(self.d, self.X.KeyPress if press else self.X.KeyRelease, code)
        self.d.sync()

    def key_down(self, name):
        self._key(name, True)

    def key_up(self, name):
        self._key(name, False)

    def tap(self, name, seconds=0.08):
        self.key_down(name)
        time.sleep(seconds)
        self.key_up(name)

    def button(self, n, press):
        from Xlib.ext import xtest

        xtest.fake_input(
            self.d, self.X.ButtonPress if press else self.X.ButtonRelease, n
        )
        self.d.sync()

    def mouse(self, dx: int, dy: int):
        """Move the mouse by (dx, dy) pixels, like a hand would (only the hand's own thread may call this)."""
        from Xlib.ext import xtest

        xtest.fake_input(self.dm, self.X.MotionNotify, 1, x=int(dx), y=int(dy))
        self.dm.sync()

    # -- development door: teleport, labels, scoring -------------------------------------------------------------
    def cmd(self, op, timeout=30.0, **kw) -> dict:
        self.n += 1
        ans = self.world / f"ans-{self.n}.json"
        tmp = self.world / "cmd.tmp"
        tmp.write_text(json.dumps({"id": self.n, "op": op, **kw}))
        tmp.replace(self.world / "cmd.json")
        t = time.time()
        while time.time() - t < timeout:
            if ans.exists():
                try:
                    r = json.loads(ans.read_text())
                except ValueError:
                    time.sleep(0.01)
                    continue
                ans.unlink()
                if "error" in r:
                    raise RuntimeError(f"arena {op}: {r['error']}")
                return r
            time.sleep(0.01)
        raise TimeoutError(f"arena {op}")
