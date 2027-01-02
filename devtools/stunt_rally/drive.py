"""Drive practice tracks: python3 drive.py OUT TRACK... [--jobs 2] (dev only). Final tracks are refused without --final."""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tracks import load

ROOT = Path(os.environ.get("SR_ROOT", "/dev/shm/sr"))
GAME = ROOT / "src"
LOW = {
    "graph_detail": {"ter_tripl": 0, "horizons": 0, "anisotropy": 0, "tex_filter": 1, "ter_lod": 4},
    "graph_shadow": {"type": 0, "count": 1, "size": 0},
    "graph_water": {"reflect": "off", "refract": "off"},
    "graph_reflect": {"map_size": 0, "skip_frames": 1000, "faces_once": 1},
    "graph_veget": {"grass": 0, "bushes_dist": 0.3, "trees_dist": 0.3},
    "graph_par": {"particles": "off", "trails": "off"},
}


def setting(text, key, value, section=None):
    start = 0
    if section:
        start = text.index(f"[ {section} ]")
    head, tail = text[:start], text[start:]
    tail, n = re.subn(rf"(?m)^{re.escape(key)} = .*$", f"{key} = {value}", tail, count=1)
    assert n == 1, (section, key)
    return head + tail


def drive(job):
    i, track, out, human, args = job
    home = out / f"home{i}"
    cfg = home / ".config/stuntrally3"
    shutil.copytree(ROOT / "home/.config/stuntrally3", cfg, dirs_exist_ok=True, ignore=shutil.ignore_patterns("replays", "ghosts", "*.log"))
    g = (cfg / "game.cfg").read_text()
    g = setting(g, "car", "ES", "car1")
    for k, v in {"track": track, "thread_sleep": 2, "rewind_type": 0, "boost_type": 0, "num_laps": 1, "sim_mode": "normal", "trk_reverse": "off"}.items():
        g = setting(g, k, v)
    if not args.pretty:  # only what the eye sees; trees stay as they are, a car can hit them
        for section, d in LOW.items():
            for k, v in d.items():
                g = setting(g, k, v, section)
    (cfg / "game.cfg").write_text(g)
    o = (cfg / "ogre.cfg").read_text()
    (cfg / "ogre.cfg").write_text(re.sub(r"(?m)^Video Mode=.*$", f"Video Mode={args.size}", o))
    log = out / f"{track}.jsonl"
    log.unlink(missing_ok=True)
    env = dict(os.environ, HOME=str(home), SR_AI="1", SR_OUT=str(log), SR_LIMIT=str(2 * human + 5), SDL_AUDIODRIVER="dummy", ALSOFT_DRIVERS="null",
               LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS=str(args.threads))
    env.pop("XDG_CONFIG_HOME", None)
    if args.fixdt:
        env["SR_FIXDT"] = str(args.fixdt)
    t0 = time.time()
    p = subprocess.Popen(["xvfb-run", "-a", "-s", "-screen 0 1280x720x24 +extension GLX", str(args.game)],
                         cwd=GAME / "bin/Release", env=env, stdout=open(out / f"{track}.out", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    end = {"done": 0, "why": "no start"}
    while time.time() - t0 < args.wall and p.poll() is None:
        time.sleep(2)
        if log.exists():
            lines = log.read_text().splitlines()
            e = [x for x in lines if '"ev":"end"' in x]
            if e:
                end = json.loads(e[-1])
                break
            if lines:
                end = {"done": 0, "why": "wall clock", "last": lines[-1][:150]}
    if p.poll() is not None and "t" not in end:
        end["why"] = f"game ended {p.returncode}"
    try:
        os.killpg(p.pid, signal.SIGTERM)
        time.sleep(2)
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    p.wait()
    if not args.pretty:
        shutil.rmtree(home, ignore_errors=True)
    end.update(track=track, human=human, wall=round(time.time() - t0), ok=bool(end.get("done")) and end["t"] <= 2 * human and end["resets"] <= 3)
    print(json.dumps(end), flush=True)
    with open(out / "results.jsonl", "a") as f:
        f.write(json.dumps(end) + "\n")
    return end


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("out", type=Path)
    a.add_argument("track", nargs="+")
    a.add_argument("--jobs", type=int, default=1)
    a.add_argument("--threads", type=int, default=1)
    a.add_argument("--wall", type=int, default=900)
    a.add_argument("--size", default="320 x 180")
    a.add_argument("--fixdt", type=float, default=0)
    a.add_argument("--pretty", action="store_true")
    a.add_argument("--final", action="store_true")
    args = a.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    # each batch keeps its own copy, so a new build does not change a running batch
    args.game = GAME / "bin/Release" / f"sr-{args.out.name}"
    shutil.copy2(GAME / "bin/Release/stuntrally3", args.game)
    info = load(GAME / "config/tracks.ini")
    for t in args.track:
        assert args.final == info[t]["final"], f"{t}: final track {info[t]['final']}"
    jobs = [(i, t, args.out, info[t]["human"], args) for i, t in enumerate(args.track)]
    with ThreadPoolExecutor(args.jobs) as ex:
        r = list(ex.map(drive, jobs))
    args.game.unlink()
    print(sum(x["ok"] for x in r), "of", len(r), "done")
