"""Frame-stepped capture of the Python test worlds for the showcase worker (dev only).

Runs inside the test-world venv (``.dev-data/sims/venv-metadrive``). For every output
frame at exactly 30 fps it advances the game to that moment of game time, then saves two
pictures: a large one for people (``--out``) and the view the model was trained on
(``--model-out``), plus the truth from the game. Turn-based or slower games show each
step for several frames; that is recorded in the summary, never hidden.

    .dev-data/sims/venv-metadrive/bin/python devtools/showcase/gym_capture.py carracing \\
        --seconds 15 --seed 4242 --out v.mkv --model-out m.mkv --truth t.json
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim_games"))

FPS = 30


class Game:
    """One test world. ``step()`` advances one game step; ``dt`` is its game time."""

    dt = 1.0 / FPS
    note = ""

    def video(self):  # big picture for people
        raise NotImplementedError

    def model_view(self):  # the picture the model was trained on
        return self.video()

    def truth(self):
        return None


class CarRacing(Game):
    dt, note = 1 / 50, "game runs at 50 steps/s; frames taken at 30 fps of game time"

    def __init__(self, seed):
        import gymnasium as gym

        import carracing_run as cr

        self.cr, self.rnd = cr, random.Random(seed)
        self.env = gym.make("CarRacing-v3", render_mode="rgb_array")
        self.seed, self.ep = seed, 0
        self.reset()

    def reset(self):
        self.ep += 1
        self.obs, _ = self.env.reset(seed=self.seed * 1000 + self.ep)
        self.i = 0
        for _ in range(60):  # skip the zoom-in at the start
            self.step()

    def step(self):
        import numpy as np

        u = self.env.unwrapped
        h = u.car.hull
        self.i = self.cr._nearest(u.track, h.position[0], h.position[1], self.i)
        self.obs, _r, term, trunc, _ = self.env.step(
            np.array(self.cr.drive(u, self.i, self.rnd))
        )
        if term or trunc:
            self.reset()

    def video(self):
        return self.env.render()

    def model_view(self):
        return self.obs[:84]

    def truth(self):
        return self.cr.scene_for(self.cr.bend(self.env.unwrapped.track, self.i))


class Lunar(Game):
    dt, note = 1 / 50, "game runs at 50 steps/s; frames taken at 30 fps of game time"

    def __init__(self, seed):
        import gymnasium as gym
        from gymnasium.envs.box2d.lunar_lander import heuristic

        import lunar_run as lr

        self.lr, self.heuristic = lr, heuristic
        self.rnd, self.seed, self.ep = random.Random(seed), seed, 0
        self.env = gym.make("LunarLander-v3", render_mode="rgb_array")
        self.reset()

    def reset(self):
        self.ep += 1
        self.obs, _ = self.env.reset(seed=self.seed * 1000 + self.ep)
        self.lr.start_somewhere(self.env, self.rnd)
        self.drift = self.rnd.choice([1, 3])

    def step(self):
        r = self.rnd.random()
        if r < 0.2:
            a = self.drift
        else:
            a = int(self.heuristic(self.env.unwrapped, self.obs))
        self.obs, _r, term, trunc, _ = self.env.step(a)
        if term or trunc:
            self.reset()

    def video(self):
        return self.env.render()

    def truth(self):
        u = self.env.unwrapped
        if u.lander is None:
            return None
        x, y = float(u.lander.position[0]), float(u.lander.position[1])
        return self.lr.pad_scene(x, u.helipad_x1, u.helipad_x2, y)


class Crafter(Game):
    dt, note = 1 / 6, "turn-based: each move is shown for 5 frames (6 moves/s)"

    def __init__(self, seed):
        import crafter

        import crafter_run as c

        self.c, self.rnd, self.move = c, random.Random(seed), 3
        self.env = crafter.Env(size=(c.SIZE, c.SIZE), seed=seed)
        self.obs = self.env.reset()

    def step(self):
        if self.rnd.random() < 0.3:
            self.move = self.rnd.choice([1, 2, 3, 4])
        self.obs, _r, done, _ = self.env.step(
            self.move if self.rnd.random() < 0.9 else 0
        )
        if done:
            self.obs = self.env.reset()

    def video(self):
        return self.env.render(size=(720, 720))

    def model_view(self):
        return self.obs

    def truth(self):
        return self.c.facing_scene(self.env._world, self.env._player)


class KAZ(Game):
    dt, note = 1 / 15, "the game runs at 15 steps/s: each step is shown for 2 frames"

    def __init__(self, seed):
        from pettingzoo.butterfly import knights_archers_zombies_v11 as kaz

        import kaz_run as k

        self.k, self.rnd, self.seed, self.ep = k, random.Random(seed), seed, 0
        self.env = kaz.parallel_env(
            render_mode="rgb_array", num_archers=2, num_knights=2, max_zombies=10,
            max_cycles=900,
        )  # fmt: skip
        self.env.reset(seed=seed)

    def step(self):
        if not self.env.agents:
            self.ep += 1
            self.env.reset(seed=self.seed * 1000 + self.ep)
        self.env.step(
            {a: self.rnd.randrange(self.env.action_space(a).n) for a in self.env.agents}
        )

    def video(self):
        return self.env.render()

    def model_view(self):
        from PIL import Image
        import numpy as np

        return np.asarray(Image.fromarray(self.env.render()).resize(self.k.OUT_SIZE))

    def truth(self):
        if not self.env.agents:
            return None
        return self.k.danger_scene(
            [float(z.rect.bottom) for z in self.env.unwrapped.zombie_list]
        )


class ViZDoom(Game):
    dt = 1 / 35
    note = "1 game tic (1/35 s) per frame: plays at 0.86x; rendered 320x240, scaled 3x"

    def __init__(self, seed):
        import vizdoom_run as v

        self.v, self.rnd, self.turn = v, random.Random(seed), 0
        self.games = [v.make_game(s, seed + i) for i, s in enumerate(v.SCENARIOS)]
        self.ep = 0
        self.game = None
        self.next_game()
        self.last = None
        while self.last is None:
            self.step()

    def next_game(self):
        self.ep += 1
        self.game = self.games[self.ep % len(self.games)]
        self.game.new_episode()

    def step(self):
        if self.game.is_episode_finished():
            self.next_game()
        if self.rnd.random() < 0.08:
            self.turn = self.rnd.choice([0, 1, 2])
        b = [int(self.turn == 0), int(self.turn == 1), int(self.rnd.random() < 0.05)]
        self.game.make_action(b, 1)
        st = None if self.game.is_episode_finished() else self.game.get_state()
        if st is not None:
            self.last = st

    def video(self):
        import numpy as np

        return np.repeat(np.repeat(self.last.screen_buffer, 3, 0), 3, 1)

    def model_view(self):
        return self.last.screen_buffer

    def truth(self):
        return self.v.monster_scene(self.last.labels)


class NetHack(Game):
    dt, note = 1 / 3, "turn-based: each turn is shown for 10 frames (3 turns/s)"

    def __init__(self, seed):
        import gymnasium as gym
        import nle  # noqa: F401
        from PIL import ImageFont

        import nethack_run as nh

        try:
            self.font = ImageFont.truetype("DejaVuSansMono.ttf", 12)
        except OSError:
            self.font = ImageFont.load_default()
        self.nh, self.rnd, self.seed, self.ep, self.move = (
            nh,
            random.Random(seed),
            seed,
            0,
            1,
        )
        self.env = gym.make("NetHackScore-v0")
        self.obs, _ = self.env.reset(seed=seed)
        self.n = 0

    def step(self):
        if b"--More--" in bytes(self.obs["tty_chars"].tobytes()):
            a = 0
        else:
            if self.rnd.random() < 0.25:
                self.move = self.rnd.randrange(1, 9)
            a = self.move
        self.obs, _r, term, trunc, _ = self.env.step(a)
        self.n += 1
        if term or trunc or self.n % 120 == 0:
            self.ep += 1
            self.obs, _ = self.env.reset(seed=self.seed * 1000 + self.ep)

    def model_view(self):
        import numpy as np

        x, y = int(self.obs["blstats"][0]), int(self.obs["blstats"][1])
        img = self.nh.draw(
            self.obs["tty_chars"], self.obs["tty_colors"], x, y, self.font
        )
        return np.asarray(img)

    def video(self):
        import numpy as np

        v = self.model_view()
        return np.repeat(np.repeat(v, 3, 0), 3, 1)

    def truth(self):
        x, y = int(self.obs["blstats"][0]), int(self.obs["blstats"][1])
        return self.nh.neighbours_scene(self.obs["glyphs"], x, y)


class Miniworld(Game):
    dt = 1 / 10
    note = "step-based: each move is shown for 3 frames; drawn at 960x720, model sees 160x120"

    def __init__(self, seed):
        import gymnasium as gym
        import miniworld  # noqa: F401

        import miniworld_run as mw

        self.mw, self.rnd, self.seed, self.ep = mw, random.Random(seed), seed, 0
        self.envs = [gym.make(w, obs_width=960, obs_height=720) for w in mw.WORLDS]
        self.reset()

    def reset(self):
        self.ep += 1
        self.env = self.envs[self.ep % len(self.envs)]
        self.obs, _ = self.env.reset(seed=self.seed * 1000 + self.ep)
        self.left = 150

    def step(self):
        u, r = self.env.unwrapped, self.rnd.random()
        if r < 0.5:
            a = self.mw.box_angle(u.agent.cam_pos, u.agent.dir_vec, u.box.pos)
            action = 0 if a > 6 else (1 if a < -6 else 2)
        else:
            action = 2 if r < 0.7 else (0 if r < 0.85 else 1)
        self.obs, _r, term, trunc, _ = self.env.step(action)
        self.left -= 1
        if term or trunc or self.left <= 0:
            self.reset()

    def video(self):
        return self.obs

    def model_view(self):
        from PIL import Image
        import numpy as np

        return np.asarray(Image.fromarray(self.obs).resize((160, 120), Image.BILINEAR))

    def truth(self):
        u = self.env.unwrapped
        visible = any(e is u.box for e in u.get_visible_ents())
        angle = self.mw.box_angle(u.agent.cam_pos, u.agent.dir_vec, u.box.pos)
        red, red_angle = self.mw.red_box(self.model_view())
        return self.mw.box_scene(visible, angle, red, red_angle)


class Highway(Game):
    dt = 1 / 30
    note = "simulated at 30 Hz (an action every 0.5 s as in training); drawn 1280x320, model sees 600x150"

    def __init__(self, seed):
        import gymnasium as gym
        import highway_env  # noqa: F401

        import highway_run as hw

        self.hw, self.rnd, self.seed, self.ep, self.k = (
            hw,
            random.Random(seed),
            seed,
            0,
            0,
        )
        self.env = gym.make(
            "highway-v0", render_mode="rgb_array",
            config={"lanes_count": hw.LANES, "vehicles_count": 30, "duration": 60,
                    "screen_width": 1280, "screen_height": 320, "scaling": 5.5 * 1280 / 600,
                    "simulation_frequency": 30, "policy_frequency": 30},
        )  # fmt: skip
        self.env.reset(seed=seed)
        self.action = 1

    def step(self):
        if self.k % 15 == 0:
            self.action = self.rnd.choices([0, 1, 2, 3, 4], weights=[2, 6, 2, 1, 1])[0]
        a = self.action if self.k % 15 == 0 else 1  # act once per 0.5 s, then idle
        self.k += 1
        _o, _r, term, trunc, _ = self.env.step(a)
        if term or trunc:
            self.ep += 1
            self.env.reset(seed=self.seed + self.ep)

    def video(self):
        return self.env.render()

    def model_view(self):
        from PIL import Image
        import numpy as np

        return np.asarray(
            Image.fromarray(self.env.render()).resize((600, 150), Image.BILINEAR)
        )

    def truth(self):
        return self.hw.LANE_NAMES[int(self.env.unwrapped.vehicle.lane_index[2])]


class MetaDrive(Game):
    dt = 0.02
    note = ("physics 50 steps/s, frames taken at 30 fps of game time; camera drawn at "
            "1280x720, model sees it shrunk to 160x90")  # fmt: skip

    def __init__(self, seed):
        from types import SimpleNamespace

        import metadrive_run as md

        self.md, self.k = md, 0
        args = SimpleNamespace(size="1280x720", scenarios=20, seed=6000 + seed % 1000,
                               traffic=0.3, map=4, horizon=0)  # fmt: skip
        self.env = md._env(args, window=False)
        self.env.config["decision_repeat"] = 1
        self.obs, self.info = self.env.reset()

    def step(self):
        self.obs, _r, term, trunc, self.info = self.env.step([0.0, 0.0])
        self.k += 1
        if term or trunc:
            self.obs, self.info = self.env.reset()

    def video(self):
        import numpy as np

        img = self.obs["image"]
        img = img[..., -1] if img.ndim == 4 else img
        return np.ascontiguousarray(img[..., ::-1]).astype(np.uint8)  # BGR -> RGB

    def model_view(self):
        from PIL import Image
        import numpy as np

        return np.asarray(
            Image.fromarray(self.video()).resize((160, 90), Image.BILINEAR)
        )

    def truth(self):
        sc = self.md._truth(self.env, self.info, self.k)["scene"]
        return None if sc == "unsure" else sc


GAMES = {
    "carracing": CarRacing, "lunar": Lunar, "crafter": Crafter, "kaz": KAZ,
    "vizdoom": ViZDoom, "nethack": NetHack, "miniworld": Miniworld, "highway": Highway,
    "metadrive": MetaDrive,
}  # fmt: skip


def encoder(path: str, w: int, h: int):
    return subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv444p",
         path],
        stdin=subprocess.PIPE,
    )  # fmt: skip


def main(argv=None) -> int:
    import numpy as np

    p = argparse.ArgumentParser()
    p.add_argument("game", choices=sorted(GAMES))
    p.add_argument("--seconds", type=float, default=15)
    p.add_argument("--seed", type=int, default=4242)
    p.add_argument("--out", required=True)
    p.add_argument("--model-out", required=True)
    p.add_argument("--truth", required=True)
    a = p.parse_args(argv)
    g = GAMES[a.game](a.seed)
    v0, m0 = np.ascontiguousarray(g.video()), np.ascontiguousarray(g.model_view())
    ve = encoder(a.out, v0.shape[1], v0.shape[0])
    me = encoder(a.model_out, m0.shape[1], m0.shape[0])
    track, game_t, steps = [], 0.0, 0
    for k in range(int(a.seconds * FPS)):
        t = k / FPS
        while game_t < t:
            g.step()
            game_t += g.dt
            steps += 1
        track.append((round(t, 3), g.truth()))
        ve.stdin.write(
            np.ascontiguousarray(g.video(), dtype=np.uint8)[..., :3].tobytes()
        )
        me.stdin.write(
            np.ascontiguousarray(g.model_view(), dtype=np.uint8)[..., :3].tobytes()
        )
    for e in (ve, me):
        e.stdin.close()
        e.wait()
    Path(a.truth).write_text(json.dumps({
        "game": a.game, "seed": a.seed, "truth_track": track, "steps": steps,
        "video_size": [int(v0.shape[1]), int(v0.shape[0])],
        "model_size": [int(m0.shape[1]), int(m0.shape[0])], "note": g.note,
        "clock": "frame-stepped game time (30 frames per game second), not wall clock",
    }))  # fmt: skip
    return 0 if ve.returncode == 0 and me.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
