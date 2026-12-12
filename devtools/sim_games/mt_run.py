"""Luanti / Minetest (free, open source: LGPL code, CC-BY-SA textures) as a test world (development only).

A Minecraft-like block world. The script makes a fresh world (``minetest_game`` plus the
Ethereal biomes mod), adds a tiny server-side Lua mod that, a few times a second,
writes what block is under the crosshair (a raycast from the player's eye, the game's
own answer) and turns the camera to a random direction now and then. The player walks
and jumps (xdotool) through the world, and we screenshot the game window.

Labels (``scene``): sky, ground, tree, leaves, stone, water, sand, snow. A picture
is kept only when the answer did not change around it (the view was still), so a
picture and its label always match.

    python devtools/sim_games/mt_run.py frames --seed 101 --samples 300 --out .dev-data/sims/runs/mt1

Needs Luanti/Minetest 5.x from your system (Ubuntu: ``apt install minetest minetest-data
minetest-mod-ethereal``), Xvfb, xdotool and ImageMagick ``import``. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import time
from pathlib import Path

MINETEST = shutil.which("minetest") or "/usr/games/minetest"
CLASSES = ["sky", "ground", "tree", "leaves", "stone", "water", "sand", "snow"]

TRUTH_MOD = r"""
-- botmmo_truth: writes what is under the crosshair (development only; no game changes)
local path = minetest.get_worldpath() .. "/truth.jsonl"
local timer, turn, hop = 0, 0, 0
local rnd = PcgRandom(tonumber(minetest.settings:get("botmmo_seed") or "1"))
minetest.register_globalstep(function(dtime)
  timer = timer + dtime
  turn = turn + dtime
  hop = hop + dtime
  if timer < 0.15 then return end
  timer = 0
  for _, p in ipairs(minetest.get_connected_players()) do
    if turn > 1.6 then  -- look somewhere new: mostly ahead and a bit down, sometimes up
      turn = 0
      p:set_look_horizontal(rnd:next(0, 6283) / 1000)
      p:set_look_vertical(rnd:next(-350, 450) / 1000)
    end
    if hop > 6 then  -- go somewhere else nearby (falls from a little above; damage is off)
      hop = 0
      local q = p:get_pos()
      p:set_pos({x = q.x + rnd:next(-90, 90), y = q.y + 25, z = q.z + rnd:next(-90, 90)})
    end
    local pos = p:get_pos()
    local eye = vector.add(pos, {x = 0, y = p:get_properties().eye_height or 1.47, z = 0})
    local dir = p:get_look_dir()
    local name, dist = "air", -1
    for hit in minetest.raycast(eye, vector.add(eye, vector.multiply(dir, 80)), false, true) do
      if hit.type == "node" then
        name = minetest.get_node(hit.under).name
        dist = vector.distance(eye, hit.under)
        break
      end
    end
    local f = io.open(path, "a")
    if f then
      f:write(minetest.write_json({us = minetest.get_us_time(), node = name, dist = dist,
        pitch = p:get_look_vertical(), yaw = p:get_look_horizontal(), y = pos.y,
        tod = minetest.get_timeofday()}) .. "\n")
      f:close()
    end
  end
end)
"""


def scene_of(node: str, pitch: float | None = 0.0) -> str | None:
    """Map a block name to the label; None for blocks we don't teach. "sky" only when
    looking up (Luanti: negative pitch) and nothing is hit within 80 blocks."""
    n = node.lower()
    if n == "air":
        return "sky" if (pitch is not None and pitch < -0.1) else None
    if "water" in n:
        return "water"
    if "leaves" in n or "needles" in n:
        return "leaves"
    if (
        n.endswith(":tree")
        or "trunk" in n
        or n.endswith("_tree")
        or "_wood" in n
        and "planks" not in n
    ):
        return "tree"
    if "snow" in n or "ice" in n:
        return "snow"
    if "sand" in n and "stone" not in n:
        return "sand"
    if "grass" in n or "dirt" in n:  # Ethereal colours its grass by biome: all "ground"
        return "ground"
    if "stone" in n or "cobble" in n or "gravel" in n:
        return "stone"
    return None


class Luanti:
    def __init__(
        self, world: Path, seed: int, display: str, tod: float, port: int = 30000
    ):
        self.display, self.world = display, world
        world.mkdir(parents=True, exist_ok=True)
        mod = world / "worldmods" / "botmmo_truth"
        mod.mkdir(parents=True, exist_ok=True)
        (mod / "init.lua").write_text(TRUTH_MOD)
        (mod / "mod.conf").write_text(
            "name = botmmo_truth\ndescription = Dev-only truth writer\n"
        )
        (world / "world.mt").write_text(
            "gameid = minetest_game\nbackend = sqlite3\nplayer_backend = sqlite3\n"
            "auth_backend = sqlite3\ncreative_mode = true\nenable_damage = false\n"
            "load_mod_ethereal = true\nload_mod_botmmo_truth = true\n"
        )
        (world / "map_meta.txt").write_text(f"seed = {seed}\n[end_of_params]\n")
        conf = world.parent / f"{world.name}.conf"
        conf.write_text(
            "screen_w = 800\nscreen_h = 450\nenable_sound = false\nviewing_range = 120\n"
            f"fixed_map_seed = {seed}\nbotmmo_seed = {seed}\nshow_debug = false\n"
            f"world_start_time = {int(tod * 24000)}\nenable_clouds = true\nsmooth_lighting = true\n"
            "pause_on_lost_focus = false\nmenu_last_game = minetest_game\nbind_address = 127.0.0.1\n"
            f"port = {port}\n"
        )
        self.env = {**os.environ, "DISPLAY": display}
        self.xvfb = subprocess.Popen(
            ["Xvfb", display, "-screen", "0", "800x450x24"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        time.sleep(1.5)
        self.game = subprocess.Popen(
            [MINETEST, "--go", "--world", str(world), "--name", "botmmo", "--config", str(conf), "--port", str(port)],
            env=self.env, stdout=open(world.parent / f"{world.name}.log", "w"), stderr=subprocess.STDOUT,
            start_new_session=True,
        )  # fmt: skip
        self.truth = world / "truth.jsonl"
        deadline = time.time() + 120
        while time.time() < deadline and not (
            self.truth.exists() and self.truth.stat().st_size
        ):
            if self.game.poll() is not None:
                raise RuntimeError("Luanti stopped; see its log")
            time.sleep(1)
        time.sleep(4)  # terrain around the player finishes loading

    def key(self, *args: str) -> None:
        subprocess.run(["xdotool", *args], env=self.env, check=False, timeout=10)

    def last_truth(self, n: int = 3) -> list[dict]:
        lines = self.truth.read_text().splitlines()[-n:]
        out = []
        for line in lines:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out

    def screenshot(self, path: Path) -> None:
        subprocess.run(
            ["import", "-window", "root", "-quality", "90", str(path)],
            env=self.env, check=True, timeout=20,
        )  # fmt: skip

    def close(self) -> None:
        import signal

        for proc in (self.game, self.xvfb):
            try:
                os.killpg(
                    proc.pid, signal.SIGTERM
                ) if proc is self.game else proc.terminate()
                proc.wait(10)
            except (ProcessLookupError, subprocess.TimeoutExpired, OSError):
                proc.kill()


def run_frames(args) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(args.seed)
    t0, n, counts = time.monotonic(), 0, {}
    worlds = [args.seed + i for i in range(args.worlds)]
    with open(out / "truth.jsonl", "w") as tf:
        for wi, wseed in enumerate(worlds, start=1):
            tod = rnd.choice([0.3, 0.45, 0.55, 0.7])  # morning to late afternoon
            g = Luanti(out / f"world-{wseed}", wseed, args.display, tod, args.port)
            try:
                g.key("keydown", "w")
                kept = tries = 0
                while kept < args.samples and tries < args.samples * 4:
                    tries += 1
                    if rnd.random() < 0.3:
                        g.key("key", "space")  # hop over blocks
                    time.sleep(args.interval)
                    before = g.last_truth(2)
                    name = f"frame_{n:05d}.jpg"
                    g.screenshot(out / name)
                    after = g.last_truth(2)
                    seen = {r.get("node") for r in before + after}
                    if len(seen) != 1:  # the answer changed while we took the picture
                        (out / name).unlink(missing_ok=True)
                        continue
                    r = after[-1]
                    row = {
                        "frame": name, "episode": wi, "world_seed": wseed, "time_of_day": tod,
                        "node": r.get("node"), "scene": scene_of(str(r.get("node")), r.get("pitch")),
                        "dist": r.get("dist"), "pitch": r.get("pitch"), "y": r.get("y"),
                    }  # fmt: skip
                    tf.write(json.dumps(row) + "\n")
                    tf.flush()
                    counts[row["scene"] or "left_out"] = (
                        counts.get(row["scene"] or "left_out", 0) + 1
                    )
                    n += 1
                    kept += 1
            finally:
                g.key("keyup", "w")
                g.close()
    summary = {
        "simulator": "luanti",
        "frames": n,
        "world_seeds": worlds,
        "scenes": counts,
        "seconds": round(time.monotonic() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--seed", type=int, default=101, help="first world seed")
    p.add_argument("--worlds", type=int, default=1)
    p.add_argument("--samples", type=int, default=300, help="pictures per world")
    p.add_argument("--interval", type=float, default=0.5)
    p.add_argument("--display", default=":93")
    p.add_argument("--port", type=int, default=30000, help="local game server port")
    p.add_argument("--out", default=".dev-data/sims/runs/luanti")
    args = p.parse_args(argv)
    print(json.dumps(run_frames(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
