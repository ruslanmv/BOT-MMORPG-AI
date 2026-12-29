"""Endless Sky duels: our Sparrow against one rival ship, one JSON line per duel (docs/endless-sky-duel-task.md).

    python3 devtools/endless_sky/duel.py --player pilot --rival Wasp --systems 3 --out .dev-data/es/p.jsonl
Players: ``pilot`` (ours, hand-written, reads the state line), ``assist`` (the game's auto steer + fire), ``idle``.
Needs our build (devtools/endless_sky/build.sh). Development only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = Path(
    os.environ.get("ES_SRC", REPO / ".dev-data/games/endless-sky/endless-sky-0.10.4")
)
GAME = SRC / "build" / "endless-sky"
DATA = SRC / "data"
sys.path.insert(0, str(REPO / "devtools" / "sim_games"))
LIMIT_STEPS = 120 * 60  # 120 game seconds at 60 steps per second
PRACTICE_RIVALS = ("Sparrow", "Scrapper", "Wasp", "Fury")
FINAL_RIVALS = ("Dagger", "Finch", "Lance", "Barb")
FINAL_SYSTEMS = ("Aldhibain", "Algorel", "Alheka", "Alnitak", "Castor")
GOV = 'government "BotMMO Rival"\n\t"player reputation" -1000\n\tcolor .9 .3 .3\n'


def is_final_system(system: str) -> bool:
    return (
        int(hashlib.sha256(("es-duel-final:" + system).encode()).hexdigest(), 16) % 5
        == 0
    )


def systems() -> list[tuple[str, str]]:
    """(system, planet with a spaceport) in human space, one per system, from the game data."""
    import es_run

    es_run.DATA = DATA
    seen, out = set(), []
    for s, p in sorted(es_run.planets("train") + es_run.planets("test")):
        if s not in seen:
            seen.add(s)
            out.append((s, p))
    return out


def ship_block(model: str) -> str:
    for f in sorted(DATA.glob("*/*.txt")):
        m = re.search(
            rf'^ship "?{re.escape(model)}"?\s*\n((?:\t.*\n|\s*\n)+)',
            f.read_text(encoding="utf-8"),
            re.M,
        )
        if m:
            return m.group(1).rstrip("\n") + "\n"
    raise KeyError(model)


def stat(block: str, key: str) -> str:
    m = re.search(rf'^\t\t"{key}" ([0-9.]+)', block, re.M)
    return m.group(1) if m else "0"


def write_config(cfg: Path, system: str, planet: str, rival: str) -> None:
    (cfg / "saves").mkdir(parents=True, exist_ok=True)
    (cfg / "plugins" / "botmmo" / "data").mkdir(parents=True, exist_ok=True)
    (cfg / "plugins" / "botmmo" / "data" / "gov.txt").write_text(GOV)
    me, rv = ship_block("Sparrow"), ship_block(rival)

    def live(b, indent):
        return "".join(indent + line + "\n" for line in b.splitlines())

    save = (f'pilot Test Pilot\ndate 16 11 3013\nsystem "{system}"\nplanet "{planet}"\n"flagship index" 0\n'
            'account\n\tcredits 100000\n'
            f'ship "Sparrow"\n\tname "Test Bird"\n{live(me, "")}\tcrew 1\n\tfuel 300\n\tshields {stat(me, "shields")}\n'
            f'\thull {stat(me, "hull")}\n\tsystem "{system}"\n\tplanet "{planet}"\n'
            '"available mission" "BotMMO Fight"\n\tlanding\n\tinvisible\n'
            f'\tsource "{planet}"\n\tdestination "{planet}"\n\tnpc kill\n\t\tgovernment "BotMMO Rival"\n'
            f'\t\tpersonality heroic nemesis staying\n\t\tsystem "{system}"\n\t\tship "{rival}"\n\t\t\tname "Rival"\n'
            f'{live(rv, chr(9) * 2)}\t\t\tcrew 1\n\t\t\tfuel 300\n\t\t\tshields {stat(rv, "shields")}\n'
            f'\t\t\thull {stat(rv, "hull")}\n\t\t\tsystem "{system}"\n')  # fmt: skip
    (cfg / "saves" / "Test Pilot.txt").write_text(save)
    (cfg / "recent.txt").write_text(str(cfg / "saves" / "Test Pilot.txt") + "\n")


def parse(line: str) -> dict | None:
    if not line.startswith("BOTSTATE"):
        return None
    parts = line.rstrip("\n").split("|")
    step = int(parts[0].split()[1])
    f = parts[1].split()
    me = dict(x=float(f[1]), y=float(f[2]), vx=float(f[3]), vy=float(f[4]), a=float(f[5]), sh=float(f[6]),
              hu=float(f[7]), st=int(f[8]))  # fmt: skip
    ships = []
    for p in parts[2:]:
        t = p.split()
        n = len(t)  # model names may contain spaces: count from the end
        ships.append(dict(model=" ".join(t[1 : n - 9]), hostile=int(t[n - 9]), x=float(t[n - 8]), y=float(t[n - 7]),
                          vx=float(t[n - 6]), vy=float(t[n - 5]), a=float(t[n - 4]), sh=float(t[n - 3]),
                          hu=float(t[n - 2]), st=int(t[n - 1])))  # fmt: skip
    return {"step": step, "me": me, "ships": ships}


class Game:
    def __init__(self, display: str):
        self.tmp = Path(tempfile.mkdtemp(prefix="es-duel-"))
        self.env = dict(os.environ, DISPLAY=display, SDL_AUDIODRIVER="dummy", LIBGL_ALWAYS_SOFTWARE="1",
                        HOME=str(self.tmp / "home"), BOTMMO_STATE="1")  # fmt: skip
        self.xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "1600x900x24"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
        time.sleep(1.5)
        self.proc, self.state, self.win, self.held = None, None, None, set()

    def key(self, *keys: str, how: str = "key") -> None:
        if self.win:
            subprocess.run(
                ["xdotool", how, "--window", self.win, *keys],
                env=self.env,
                check=False,
                timeout=10,
            )

    def hold(self, want: set[str]) -> None:
        for k in self.held - want:
            self.key(k, how="keyup")
        for k in want - self.held:
            self.key(k, how="keydown")
        self.held = set(want)

    def start(self, system: str, planet: str, rival: str) -> None:
        cfg = self.tmp / "cfg"
        write_config(cfg, system, planet, rival)
        self.proc = subprocess.Popen([str(GAME), "-c", str(cfg) + "/", "-r", str(SRC) + "/"], env=self.env,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)  # fmt: skip
        threading.Thread(target=self._read, daemon=True).start()
        for _ in range(40):
            time.sleep(1)
            w = subprocess.run(["xdotool", "search", "--class", "endless"], env=self.env,
                               capture_output=True, text=True).stdout.split()  # fmt: skip
            if w:
                self.win = w[-1]
                break
        time.sleep(5)
        self.key(
            "e"
        )  # main menu: enter ship (landed; the waiting mission is accepted here)
        time.sleep(3)
        self.key("d")  # depart
        t0 = time.time()
        while self.state is None and time.time() - t0 < 30:
            time.sleep(0.2)
        if self.state is None:
            raise RuntimeError("no state line after takeoff")
        # help windows pause the game: press Return until the game clock really runs for 2 s
        t0 = time.time()
        while time.time() - t0 < 30:
            self.key("Return")
            a = self.state["step"]
            time.sleep(2)
            if self.state["step"] - a > 90:
                return
        raise RuntimeError("the game clock does not run after takeoff")

    def _read(self) -> None:
        for line in self.proc.stdout:
            s = parse(line)
            if s:
                self.state = s

    def close(self) -> None:
        if self.proc:
            self.proc.kill()
        self.xvfb.terminate()
        shutil.rmtree(self.tmp, ignore_errors=True)


def rival_of(s: dict) -> dict | None:
    hs = [x for x in s["ships"] if x["hostile"]]
    return (
        min(hs, key=lambda x: math.hypot(x["x"] - s["me"]["x"], x["y"] - s["me"]["y"]))
        if hs
        else None
    )


def bearing(me: dict, tx: float, ty: float) -> float:
    """Turn needed (degrees, + = clockwise) to face the point; ES angle 0 = up, y grows downwards."""
    want = math.degrees(math.atan2(tx - me["x"], -(ty - me["y"])))
    return (want - me["a"] + 540) % 360 - 180


class Idle:
    def act(self, g, s):
        g.hold(set())


class Assist:
    """Baseline from the rule: nearest hostile selected, the game's auto steer held, fire held, thrust when far."""

    def __init__(self):
        self.last_r = 0.0

    def act(self, g, s):
        r = rival_of(s)
        if time.time() - self.last_r > 2:
            g.key("r")
            self.last_r = time.time()
        far = (
            r is not None
            and math.hypot(r["x"] - s["me"]["x"], r["y"] - s["me"]["y"]) > 250
        )
        g.hold({"e", "Tab"} | ({"Up"} if far else set()))


class Pilot:
    """Hand-written: turn to where the rival will be, fire only when the beam can hit, keep a short distance."""

    P = {
        "lead_s": 0.15,
        "range": 290.0,
        "near": 140.0,
        "far": 210.0,
        "turn_tol": 3.0,
        "thrust_cone": 40.0,
    }

    def act(self, g, s):
        me, r, P = s["me"], rival_of(s), self.P
        if r is None:
            g.hold(set())
            return
        lead = P["lead_s"] * 60
        tx, ty = (
            r["x"] + (r["vx"] - me["vx"]) * lead,
            r["y"] + (r["vy"] - me["vy"]) * lead,
        )
        d = math.hypot(r["x"] - me["x"], r["y"] - me["y"])
        turn = bearing(me, tx, ty)
        keys = set()
        if turn > P["turn_tol"]:
            keys.add("Right")
        elif turn < -P["turn_tol"]:
            keys.add("Left")
        if d < P["range"] and abs(turn) < max(
            4.0, math.degrees(math.atan2(18, max(d, 1)))
        ):
            keys.add("Tab")
        closing = (
            (r["x"] - me["x"]) * (me["vx"] - r["vx"])
            + (r["y"] - me["y"]) * (me["vy"] - r["vy"])
        ) / max(d, 1)
        if abs(turn) < P["thrust_cone"] and (
            d > P["far"] or (d > P["near"] and closing < 1.0)
        ):
            keys.add("Up")
        g.hold(keys)


class Pilot2:
    """v2, hand-written on top of the game's auto steer (aiming): fires only inside beam range so energy is not
    wasted, and keeps a middle distance instead of flying through the rival."""

    P = {"range": 300.0, "far": 200.0, "select_s": 2.0, "aim_tol": 0.0}

    def __init__(self):
        self.last_r = 0.0
        self.P = {**Pilot2.P, **SETTINGS}

    def act(self, g, s):
        me, r, P = s["me"], rival_of(s), self.P
        if time.time() - self.last_r > P["select_s"]:
            g.key("r")
            self.last_r = time.time()
        if r is None:
            g.hold(set())
            return
        d = math.hypot(r["x"] - me["x"], r["y"] - me["y"])
        keys = {"e"}
        aligned = P["aim_tol"] <= 0 or abs(bearing(me, r["x"], r["y"])) < P["aim_tol"]
        if d < P["range"] and aligned:
            keys.add("Tab")
        if d > P["far"]:
            keys.add("Up")
        g.hold(keys)


SETTINGS: dict = {}
PLAYERS = {"pilot2": Pilot2, "pilot": Pilot, "assist": Assist, "idle": Idle}


def duel(player: str, system: str, planet: str, rival: str, display: str) -> dict:
    row = {
        "player": player,
        "system": system,
        "planet": planet,
        "rival": rival,
        "result": None,
        "error": None,
    }
    g = Game(display)
    try:
        g.start(system, planet, rival)
        p = PLAYERS[player]()
        start, seen_rival, last, last_t = g.state["step"], False, None, time.time()
        while True:
            s = g.state
            if (
                s is last and time.time() - last_t > 5
            ):  # paused (a message window): close it
                g.key("Return")
                if time.time() - last_t > 60:
                    raise RuntimeError("the game clock stopped")
            if s is not last:
                last, last_t = s, time.time()
                r = rival_of(s)
                seen_rival |= r is not None
                if s["me"]["st"] > 0:
                    row["result"] = "lost"
                elif seen_rival and (r is None or r["st"] > 0):
                    row["result"] = "won"
                elif s["step"] - start >= LIMIT_STEPS:
                    row["result"] = "draw"
                if row["result"]:
                    break
                if not seen_rival and s["step"] - start > 600:
                    raise RuntimeError("the rival never appeared")
                p.act(g, s)
            if g.proc.poll() is not None:
                raise RuntimeError("the game stopped")
            time.sleep(0.005)
        row.update(seconds=round((s["step"] - start) / 60, 1), me_shields=s["me"]["sh"], me_hull=s["me"]["hu"],
                   rival_shields=(r or {}).get("sh"), rival_hull=(r or {}).get("hu"))  # fmt: skip
    except Exception as e:
        row["error"] = f"{type(e).__name__}: {e}"
    finally:
        g.close()
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--player", choices=list(PLAYERS), required=True)
    ap.add_argument("--rival", default="Sparrow")
    ap.add_argument(
        "--systems",
        default="3",
        help="a number (first N practice systems from --skip) or a comma list",
    )
    ap.add_argument("--skip", type=int, default=0)
    ap.add_argument("--display", default=":93")
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--set", nargs="*", default=[], help="pilot2 numbers for practice, e.g. far=120"
    )
    ap.add_argument(
        "--final",
        action="store_true",
        help="the one final: frozen pilot, final rivals and systems",
    )
    a = ap.parse_args()
    if a.set and a.final:
        raise SystemExit("the final runs the frozen numbers only")
    SETTINGS.update({k: float(v) for k, v in (x.split("=") for x in a.set)})
    allsys = dict(systems())
    if a.final:
        jobs = [(s, allsys[s], r) for r in FINAL_RIVALS for s in FINAL_SYSTEMS]
    else:
        if a.rival in FINAL_RIVALS:
            raise SystemExit("that rival is kept for the final")
        prac = [s for s in allsys if not is_final_system(s)]
        names = (
            prac[a.skip : a.skip + int(a.systems)]
            if a.systems.isdigit()
            else a.systems.split(",")
        )
        if any(is_final_system(n) for n in names):
            raise SystemExit("those systems are kept for the final")
        jobs = [(n, allsys[n], a.rival) for n in names]
    for system, planet, rival in jobs:
        r = duel(a.player, system, planet, rival, a.display)
        print(json.dumps(r), flush=True)
        with open(a.out, "a") as f:
            f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
