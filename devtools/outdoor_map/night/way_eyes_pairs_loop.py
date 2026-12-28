"""Play the 6 way-eyes pairs (WAY_EYES_PAIRS.md): go to the place, heal, let way_eyes_pairs.py run, report one line per pair."""

import sys, os, time, json, subprocess, cv2, numpy as np

os.chdir("C:/workspace/wt-outdoor")
sys.path[:0] = ["devtools/outdoor_map", "devtools/pc_control", "devtools/enemy_eyes"]
import host, teleport as t, explore_live as e, calibrate, healthbar
import winreg

os.environ["HF_TOKEN"] = winreg.QueryValueEx(
    winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"), "HF_TOKEN"
)[0]
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
PY = "C:/workspace/BOT-MMORPG-AI/.venv/Scripts/python.exe"
OCR = os.path.abspath(".dev-data/venv-ocr/Scripts/python.exe")
W = "C:/workspace/wt-pc-tools/devtools/windows_pc/hf_ipv4.py"
cal = calibrate.Calibration.load(".dev-data/game_sessions/calibration.json")
ic = t.load_icons(".dev-data/game_sessions/map_icons")
ST = cv2.imread(".dev-data/game_sessions/map_icons/statue.png")
PLACE = {
    "A": ("statue", "Windrise", None),
    "B": ("waypoint", "Springvale", "upper"),
    "C": ("waypoint", "Springvale", "lower"),
}
OPTS = [
    "--calibration",
    ".dev-data/game_sessions/calibration.json",
    "--healer",
    "4",
    "--room",
    "1",
    "--meetings",
]


def post(s):
    subprocess.run(
        [
            PY,
            W,
            "devtools/video_handoff/messages.py",
            "post",
            "PC -> bot: " + s,
            "--from",
            "pc",
            "--to",
            "bot",
        ],
        capture_output=True,
        cwd="C:/workspace/BOT-MMORPG-AI",
    )


def shot():
    host.send("screenshot", out=".dev-data/genshin_map/p.png", width=1920)
    return cv2.imread(".dev-data/genshin_map/p.png")


def name(im):
    ok, png = cv2.imencode(".png", im)
    code = 'import sys,cv2,numpy as np;sys.path.insert(0,"devtools/genshin_finder");import places as p;im=cv2.imdecode(np.frombuffer(sys.stdin.buffer.read(),np.uint8),1);k=im.shape[1]/1280;x0,y0,x1,y1=(round(v*k) for v in p.PANEL);L=p.rapid()(cv2.resize(im[y0:y1,x0:x1],None,fx=1.5,fy=1.5));print(next((l for l in L if "," in l),""),"|",p.safe_lines(L))'
    return (
        subprocess.run(
            [OCR, "-c", code], input=png.tobytes(), capture_output=True, timeout=90
        )
        .stdout.decode()
        .strip()
    )


def statues(m):
    r = cv2.matchTemplate(m, ST, cv2.TM_CCOEFF_NORMED)
    ys, xs = np.where(r > 0.8)
    pts = []
    for x, y in sorted(zip(xs, ys), key=lambda q: -r[q[1], q[0]]):
        x, y = int(x) + 14, int(y) + 16
        if x < 940 and all(abs(x - a) > 12 or abs(y - b) > 12 for a, b in pts):
            pts.append((x, y))
    return pts


def close_map():
    for _ in range(3):
        if not t.map_open(shot(), ic):
            return
        host.send("key", name="escape", why="pairs: close the map")
        time.sleep(1.5)


def go(p, hop=True):
    kind, want, which = PLACE[p]
    host.send("drive", keys=[], seconds=0.1)
    host.send("key", name="m", why=f"pairs: open the map to go to place {p}")
    time.sleep(2.5)
    im = shot()
    if not t.map_open(im, ic):
        return False
    m = cv2.resize(im, (1280, 720))
    pts = (
        statues(m)
        if kind == "statue"
        else [(round(x), round(y)) for x, y in t.find_waypoints(im, ic) if x < 940]
    )
    good = []
    for x, y in pts:
        host.send(
            "click",
            x=x,
            y=y - 2,
            image_width=1280,
            why=f"pairs: read a place name for {p}",
        )
        time.sleep(1.6)
        im = shot()
        n = name(im)
        if want in n and n.endswith("True"):
            good.append((x, y))
        if not t.map_open(im, ic):
            host.send("key", name="escape", why="pairs: close the panel")
            time.sleep(1.2)
    if not good:
        close_map()
        print("place", p, "not on the map", flush=True)
        if (
            hop and p != "B" and go("B", hop=False)
        ):  # a stepping stone: from Springvale, Starfell Lake is in view
            time.sleep(3)
            return go(p, hop=False)
        return False
    good.sort(key=lambda q: q[1])
    x, y = good[0] if which in (None, "upper") else good[-1]
    if which == "lower" and len(good) < 2:
        close_map()
        print("only one Springvale pin seen", flush=True)
        return False
    host.send("click", x=x, y=y - 2, image_width=1280, why=f"pairs: choose place {p}")
    time.sleep(1.6)
    if not name(shot()).endswith("True"):
        close_map()
        return False
    host.send("key", name="f", why=f"pairs: teleport to place {p}")
    time.sleep(16)
    if kind == "statue":
        host.send("hold", keys=["s"], seconds=1.2, why="step to the statue")
        time.sleep(6)
    return True


def heal():
    for _ in range(4):
        im = shot()
        hp = e.health(im, cal)
        if hp is not None and hp >= 0.85:
            return hp
        for k, w in (("4", 1.4), ("e", 1.4), ("q", 1.4), ("1", 15)):
            host.send("key", name=k, why="pairs: heal before the run")
            time.sleep(w)
        time.sleep(15)
    return e.health(shot(), cal)


while True:
    nx = json.loads(
        subprocess.run(
            [PY, "devtools/outdoor_map/checks/way_eyes_pairs.py", "next"],
            capture_output=True,
            text=True,
        )
        .stdout.strip()
        .splitlines()[-1]
    )["next"]
    if nx is None:
        break
    ok = go(nx["place"])
    print("run", nx, "at place", ok, flush=True)
    if not ok:
        post(f"pairs stopped: could not reach place {nx['place']} by name")
        break
    hp = heal()
    print(" health", hp, flush=True)
    if hp is None or hp < 0.6:
        post(f"pairs stopped: health {hp} before a run")
        break
    r = subprocess.run(
        [PY, "devtools/outdoor_map/checks/way_eyes_pairs.py", "run", "--", *OPTS],
        capture_output=True,
        text=True,
    )
    print(" result", r.stdout.strip()[-600:], r.stderr.strip()[-300:], flush=True)
    if r.returncode != 0:
        post("pairs stopped: " + (r.stderr.strip() or r.stdout.strip())[-300:])
        break
    row = json.loads(r.stdout.strip().splitlines()[0])
    if row.get("second"):
        post(
            f"pair {row['pair']} (place {row['place']}) done; second run eyes={row['eyes']}: {row['minutes']} min, {row['climbs']} climbs, {row['new']} new, stopped '{row['stopped'][:80]}'"
        )
res = subprocess.run(
    [PY, "devtools/outdoor_map/checks/way_eyes_pairs.py", "result"],
    capture_output=True,
    text=True,
).stdout.strip()
print("RESULT", res)
post("way eyes pairs result: " + res[-900:])
