"""Level-up loop (the owner's wish, 2026-12-28: "level up by farming mobs"). Dev only, the owner's PC and account.

    python devtools/outdoor_map/night/levelup_loop.py [--minutes 30] [--fighter-level 40] [--character Keqing]

Each round: a 1.5-minute explorer run (a hop to new ground) in mode levelup (modes.py: fights one enemy at a time from 5 levels below the fighter, does not
walk around enemies, picks up items, follows chest markers), then 4 minutes of hunt_levelup.py (hunting comes first: it follows the red marks, the explorer does not) LOOKING for enemies (turns the camera to
an enemy bar whose level is read and at most fighter-5, walks there and uses the fighter's combo from combos.json). Healing with
the healer in slot 4, a Statue of the Seven in a quiet place, teleport away when hurt. Private 1080p60 video of each explorer run
on F: while it has room.
Stops for the night on: a character falling, health unreadable twice, the helper gone, a 'stop' message from the command center."""

# ruff: noqa: E402, E741  (a loop script: imports follow its path setup)
import importlib.util
import json
import time
import subprocess
import sys
import shutil
import cv2
import os
import winreg

os.environ["HF_TOKEN"] = winreg.QueryValueEx(
    winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "HF_TOKEN"
)[0]
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
os.chdir("C:/workspace/wt-outdoor")
sys.path[:0] = ["devtools/outdoor_map", "devtools/enemy_eyes", "devtools/pc_control"]
import calibrate
import explore_live as e
import healthbar
import host

sys.path.insert(0, "devtools/genshin_finder")
import places
import teleport as tpm

ICONS = tpm.load_icons(".dev-data/game_sessions/map_icons")
import numpy as np

QUIET_OK = places.outside(
    os.path.abspath(".dev-data/venv-ocr/Scripts/python.exe")
)  # a relative path is not found by Windows: every answer was no
STATUE = cv2.imread(".dev-data/game_sessions/map_icons/statue.png")
spec = importlib.util.spec_from_file_location(
    "srv", "devtools/claude_connector/server.py"
)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
cal = calibrate.Calibration.load(".dev-data/game_sessions/calibration.json")
PY = "C:/workspace/BOT-MMORPG-AI/.venv/Scripts/python.exe"
W = "C:/workspace/wt-pc-tools/devtools/windows_pc/hf_ipv4.py"
VID = "F:/botmmo-recordings/genshin-videos"
os.makedirs(VID, exist_ok=True)


def msgs():
    r = subprocess.run(
        [PY, W, "devtools/video_handoff/messages.py", "read", "--last", "3"],
        capture_output=True,
        text=True,
        cwd="C:/workspace/BOT-MMORPG-AI",
    )
    return [l for l in r.stdout.splitlines() if "bot -> pc" in l]


def post(t):
    subprocess.run(
        [
            PY,
            W,
            "devtools/video_handoff/messages.py",
            "post",
            t,
            "--from",
            "pc",
            "--to",
            "bot",
        ],
        capture_output=True,
        cwd="C:/workspace/BOT-MMORPG-AI",
    )


LAST = {}
TOLD = [time.time()]


def tell(always=False):
    """One short line every 15 minutes instead of three long ones a run (devtools/run_watch); danger is told at once."""
    old = max(1.0, (time.time() - TOLD[0]) / 60)
    if not always and old < 15:
        r = subprocess.run([PY, "devtools/run_watch/watch.py", "alarm", "--minutes", "3"], capture_output=True, text=True)  # fmt: skip
        if r.returncode == 1 and r.stdout.strip():
            post("PC -> bot: " + r.stdout.strip()[:300])
        return
    r = subprocess.run([PY, "devtools/run_watch/watch.py", "round", "--save", "--minutes", str(round(old, 1))], capture_output=True, text=True)  # fmt: skip
    post("PC -> bot: " + (r.stdout.strip() or "watch.py: " + r.stderr[-200:])[:700])
    TOLD[0] = time.time()


def look():
    host.send("screenshot", out=".dev-data/genshin_map/night.png", width=1920)
    im = cv2.imread(".dev-data/genshin_map/night.png")
    LAST["im"] = im
    return e.health(im, cal), len(healthbar.find(cv2.resize(im, (1280, 720))))


def statue(far=False):
    # A Statue of the Seven in a quiet place revives and heals the whole team (free). Map -> statue icons -> panel must
    # name a quiet place (places.py with RapidOCR) -> F. Anything else: Escape, next statue; none: close the map.
    host.send("drive", keys=[], seconds=0.1)
    host.send("key", name="m", why="night: open the map for a Statue of the Seven")
    time.sleep(2.5)
    look()
    if not tpm.map_open(LAST["im"], ICONS):
        print("the map did not open", flush=True)
        return False
    m = cv2.resize(LAST["im"], (1280, 720))
    r = cv2.matchTemplate(m, STATUE, cv2.TM_CCOEFF_NORMED)
    ys, xs = np.where(r > 0.8)
    pts = []
    for x, y in sorted(zip(xs, ys), key=lambda q: -r[q[1], q[0]]):
        x, y = int(x) + 14, int(y) + 16
        if x < 940 and all(abs(x - a) > 12 or abs(y - b) > 12 for a, b in pts):
            pts.append((x, y))
    pts.sort(
        key=lambda q: (q[0] - 640) ** 2 + (q[1] - 360) ** 2, reverse=far
    )  # far: a new place, not the nearest
    for x, y in pts[:4]:
        host.send(
            "click",
            x=x,
            y=y - 2,
            image_width=1280,
            why="night: look at a Statue of the Seven",
        )
        time.sleep(1.6)
        look()
        if QUIET_OK(LAST["im"]):
            host.send(
                "key",
                name="f",
                why="night: teleport to the Statue of the Seven (quiet place)",
            )
            time.sleep(15)
            host.send("hold", keys=["s"], seconds=1.2, why="night: step to the statue")
            time.sleep(8)
            ar = tpm.Areas(".dev-data/game_sessions/memory/area.json")
            w = ar.world
            ar.moved(
                [w[0] + x - 640, w[1] + y - 360]
            )  # a jump starts a new area: its own map
            print("statue reached at", (x, y), "area", ar.area, flush=True)
            return True
        os.makedirs(".dev-data/genshin_map/statue_no", exist_ok=True)
        cv2.imwrite(
            f".dev-data/genshin_map/statue_no/{int(time.time())}_{x}_{y}.png",
            LAST["im"],
        )  # private, to tell the command center what was read
        if not tpm.map_open(
            LAST["im"], ICONS
        ):  # a panel covers the map's close button: close the panel only
            host.send(
                "key", name="escape", why="night: not a quiet statue, close its panel"
            )
            time.sleep(1.0)
            look()
            if not tpm.map_open(LAST["im"], ICONS):
                print("map gone after closing a panel", flush=True)
                return False
    for _ in range(
        2
    ):  # Escape only while the map is really there: without it Escape opens the game menu (shop, co-op)
        look()
        if not tpm.map_open(LAST["im"], ICONS):
            break
        host.send("key", name="escape", why="night: close the map")
        time.sleep(1.0)
    print("no quiet statue on screen", pts, flush=True)
    return False


def barbara_alive():
    # slot 4's small green bar under her name; a fallen (grey) character has none, and pressing 4 then opens the revival dialog
    hsv = cv2.cvtColor(LAST["im"], cv2.COLOR_BGR2HSV)
    lime = (
        (hsv[..., 0] > 28)
        & (hsv[..., 0] < 45)
        & (hsv[..., 1] > 150)
        & (hsv[..., 2] > 150)
    )
    return int(lime[553:577, 1680:1775].sum()) > 40


seen = set(msgs())
bad = 0
need_statue = 0
bad_end = (
    False  # a statue only when health is low (the loop starts where the owner left her)
)
total_new = 0
total_min = 0.0
import argparse

ap = argparse.ArgumentParser()
ap.add_argument("--minutes", type=float, default=30)
ap.add_argument("--fighter-level", type=int, default=40)
ap.add_argument("--character", default="Keqing")
ap.add_argument(
    "--new-place",
    action="store_true",
    help="teleport to a waypoint she has not used first (a cleared area)",
)
A = ap.parse_args()
if A.new_place:  # the area is cleared (Windrise): a waypoint she has not used, quiet places only (places.py), no Stormterror's Lair
    host.send("screenshot", out=".dev-data/genshin_map/night.png", width=1920)
    _first = cv2.imread(".dev-data/genshin_map/night.png")
    _hud = e.Hud(e.Hud.corner(_first))

    def _shot():
        host.send("screenshot", out=".dev-data/genshin_map/night.png", width=1920)
        return cv2.imread(".dev-data/genshin_map/night.png")

    _args = (host.send, _shot, ICONS, tpm.Areas(".dev-data/game_sessions/memory/area.json"), lambda im: _hud.score(im) >= 0.55, time.sleep)  # fmt: skip
    _r = tpm.go(*_args, safe=QUIET_OK)
    if not _r.get("ok") and _r.get("walking"):
        # 2026-12-28: no NEW area near Windrise is on the quiet list (Thousand Winds Temple, Dadaupa Gorge, the Lair are not).
        # A quiet place she knows, far enough away (Springvale, Dawn Winery, Starfell Lake, Whispering Woods...), is the next best.
        _r = tpm.go(*_args, safe=QUIET_OK, known=True)
    if not _r.get("ok") and _r.get("walking"):
        # third try (worked all day): the quiet Statue of the Seven furthest away on the open map
        _r = {
            "ok": statue(far=True),
            "why": "the furthest quiet Statue of the Seven",
            "walking": True,
        }
    print("new place:", {k: _r.get(k) for k in ("ok", "why", "walking")}, flush=True)
    post(
        "PC -> bot: levelup round from a new waypoint: "
        + str({k: _r.get(k) for k in ("ok", "why", "walking")})
    )
    if not _r.get("walking", True):
        print("not back on the walking screen after the teleport: stop", flush=True)
        raise SystemExit(1)
end_at = time.time() + A.minutes * 60
for k in range(1, 200):
    if time.time() > end_at:
        print("8 hours done")
        break
    if not os.path.exists(".dev-data/pc_control/host/ready.json"):
        print("helper gone: stop")
        post("PC -> bot: night loop stopped: the helper is gone.")
        break
    new = [x for x in msgs() if x not in seen]
    if new:
        seen.update(new)
        print("MESSAGE", new[-1][:400], flush=True)
        if "STOP" in new[-1].upper().split("PC:")[-1][:200]:
            post("PC -> bot: night loop stopped on your message.")
            break
    hp, bars = look()
    if hp is None:
        time.sleep(5)
        hp, bars = look()
    if hp is None:
        bad += 1
    if (
        bad >= 2
    ):  # health unreadable twice: a menu or a fall; away and a statue before giving up
        host.send(
            "hold",
            keys=["w", "shift"],
            seconds=2,
            why="levelup: away (health unreadable)",
        )
        if bad < 4 and statue():
            continue
        post("PC -> bot: levelup stopped: health unreadable 4 times, no statue.")
        print("unreadable")
        break
    if (hp is not None and hp < 0.7) or bad_end:
        if statue():
            hp, bars = look()
            print("after statue health", hp, flush=True)
        bad_end = False
    if hp is not None and hp < 0.85:
        if bars:  # rule 1 (command center 23:52): away from the enemy first
            for _ in range(2):
                host.send(
                    "hold",
                    keys=["w", "shift"],
                    seconds=3,
                    why="night: get away from the enemy before healing",
                )
                time.sleep(0.3)
            hp, bars = look()
        if not barbara_alive():
            # Her slot bar is missing: either she has fallen, or she is the one in front (the active slot looks different;
            # 2026-12-28 the loop stopped here and left Barbara at 47 health among enemies). Never stop in danger: heal with
            # whoever is in front (if it is Barbara, E and Q heal), run, then a Statue of the Seven heals the whole team.
            for key, wait in (("q", 1.4), ("e", 1.2)):
                host.send(
                    "key",
                    name=key,
                    why="levelup: heal with the one in front (maybe Barbara)",
                )
                time.sleep(wait)
            host.send(
                "hold",
                keys=["w", "shift"],
                seconds=3,
                why="levelup: run away before healing",
            )
            hp, bars = look()
            if hp is None or hp < 0.6:
                if statue():
                    hp, bars = look()
                    print("statue after a missing healer bar: health", hp, flush=True)
                    continue
                post(
                    "PC -> bot: levelup: health "
                    + str(hp)
                    + ", healer bar missing and no quiet statue found: running away and waiting 30 s."
                )
                host.send(
                    "hold",
                    keys=["w", "shift"],
                    seconds=4,
                    why="levelup: run away, no statue",
                )
                time.sleep(30)
                continue
        for key, wait in (("4", 1.4), ("e", 1.4), ("q", 1.4), ("1", 15)):
            host.send("key", name=key, why="night: heal between runs with Barbara")
            time.sleep(wait)
        for _ in range(
            6
        ):  # wait until the healing is over: health still rising at the start looks like a character switch
            time.sleep(4)
            h1 = look()[0]
            time.sleep(3)
            hp, bars = look()
            if h1 is not None and hp is not None and abs(hp - h1) < 0.01:
                break
        print("healed: health", hp, flush=True)
        if hp is None or hp < 0.6:
            time.sleep(30)
            continue
    if hp is None:
        print("waiting: health unreadable", flush=True)
        time.sleep(60)
        continue
    bad = 0
    # hunting first (the owner: follow the red marks, go to the enemies); the explorer only hops on when a hunt found nothing
    host.send("key", name="1", why="levelup: the fighter in front")
    time.sleep(1.0)
    first = subprocess.run([PY, "devtools/outdoor_map/night/hunt_levelup.py", "--minutes", "4", "--max-level", str(A.fighter_level - 5), "--character", A.character, "--combos", ".dev-data/combos.json"], capture_output=True, text=True, timeout=600)  # fmt: skip
    said = (first.stdout.strip().splitlines() or ["{}"])[-1]
    print("hunt first:", said[:300], flush=True)
    try:
        got = json.loads(said)
    except ValueError:
        got = {}
    if got.get("fights") or got.get("marks_followed") or got.get("chests"):
        continue  # enemies or chests here: keep hunting this place
    j = m.t_game_explore(
        {
            "seconds": 90,
            "mode": "walk",
            "play_mode": "levelup",
            "meetings": True,
            "healer_slot": 4,
            "teleport": True,
            "quiet_places": True,
            "fight": True,
            "items": True,
            "defend_slot": 1,
            "fighter_level": A.fighter_level,
            "watch_foes": True,  # the explorer writes down red marks and bars it sees (foes.jsonl); nothing acts on it yet
        }
    )
    rec = None
    if shutil.disk_usage("F:/").free > 15e9:
        rec = subprocess.Popen(
            [
                PY,
                "devtools/windows_pc/game_record.py",
                "--title",
                "x",
                "--exe",
                "GenshinImpact.exe",
                "--seconds",
                "95",
                "--out",
                f"{VID}/{j['job']}.mp4",
                "--size",
                "1920x1080",
                "--fps",
                "60",
                "--quality",
                "high",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    while True:
        time.sleep(15)
        r = m.t_game_job({"job": j["job"]})
        if not r["running"]:
            break
    if rec:
        try:
            rec.wait(timeout=20)
        except Exception:
            rec.kill()
    en = r["end"] or {}
    total_new += en.get("new_squares_this_run") or 0
    total_min += en.get("minutes") or 0
    st = en.get("stopped") or "no summary"
    line = f"levelup run {k} {j['job']}: {st} | new {en.get('new_squares_this_run')} = {en.get('new_squares_per_minute')}/min | recoveries {en.get('recoveries')}/{en.get('recoveries_located_again')} | health start {hp} | camera {en.get('camera')} | survival {en.get('survival')} | walked_away {en.get('walked_away')} | enemies {en.get('enemies')} | kept {en.get('meetings_kept')} | video {'yes' if rec else 'no (space)'}"
    print(line, flush=True)
    tell()
    if "switched character" in st or "fallen" in st:
        # a character fell or was switched: a Statue of the Seven revives and heals the team; stopping would leave her
        # standing among enemies (the owner: "you will die")
        post("PC -> bot: levelup: " + st[:160] + " -> Statue of the Seven, then on.")
        host.send("hold", keys=["w", "shift"], seconds=3, why="levelup: away first")
        if not statue():
            post(
                "PC -> bot: levelup stopped: "
                + st[:120]
                + " and no quiet statue found."
            )
            print("stopping:", st)
            break
        bad_end = False
        continue
    if "error" in st:
        post("PC -> bot: levelup stopped: " + st[:200])
        print("stopping:", st)
        break
    bad_end = not st.startswith(("time is up", "teleported"))
    if "a statue is needed" in st:
        need_statue = need_statue + 1
        if need_statue >= 2:
            post(
                'PC -> bot: twice in a row "a statue is needed": waiting 2 minutes before the next statue jump and run.'
            )
            time.sleep(120)
    else:
        need_statue = 0
    if (en.get("new_squares_this_run") or 0) < 10 and any(
        "far enough" in str(x) for x in (en.get("teleport_tries") or [])
    ):
        bad_end = True  # rule (command center 05:00): a used-up place with no waypoint far enough: statue jump at once
    host.send(
        "key", name="1", why="levelup: the fighter in front again"
    )  # the explorer may leave the healer out
    time.sleep(1.0)
    hp, bars = look()
    if hp is not None and hp >= 0.7:  # look for more enemies with the combo, 2 minutes
        h = subprocess.run(
            [
                PY,
                "devtools/outdoor_map/night/hunt_levelup.py",
                "--minutes",
                "4",
                "--max-level",
                str(A.fighter_level - 5),
                "--character",
                A.character,
                "--combos",
                ".dev-data/combos.json",
            ],
            capture_output=True,
            text=True,
            timeout=400,
        )
        tail = (h.stdout.strip().splitlines() or [""])[-1][:300]
        print("hunt:", tail, flush=True)
    time.sleep(10)
tell(always=True)
print(
    "TOTAL new",
    total_new,
    "minutes",
    round(total_min, 1),
    "per minute",
    round(total_new / max(total_min, 1e-6), 1),
)
