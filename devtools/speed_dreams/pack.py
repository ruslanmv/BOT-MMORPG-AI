"""Pack the Speed Dreams driver for the store after its final passed (dev only).

    python devtools/speed_dreams/pack.py --video film.mp4 [--out .dev-data/play/bots]
    python devtools/speed_dreams/pack.py --try          # install it in a clean copy of the game and drive a race

Without a PASS, or when a frozen file changed, nothing is made. Nothing is uploaded.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[0] / "play")]
import final as F  # noqa: E402
import sd  # noqa: E402
import windows  # noqa: E402
from package import build_package  # noqa: E402

REPO = "autoteach-speed-dreams-driver"
HOW = ("A small neural network chooses how fast to go, how hard to brake and how far to leave the racing line. It learned that in thousands of "
       "practice races. Fixed code works out the racing line and turns the wheel and the pedals.")  # fmt: skip
RULE = ("alone on the track, 3 laps, 26 tracks it never practised on (6 of the game, 20 new ones): finish all 26; be faster than at least 2 of the "
        "game's 3 own drivers on at least 4 of the 6 game tracks and 14 of the 20 new ones; be faster than before practice on average")  # fmt: skip


HELLO = """extern "C" int moduleWelcome(const tModWelcomeIn *, tModWelcomeOut *out) { out->maxNbItf = 1; return 0; }
extern "C" int moduleTerminate() { return 0; }
// Speed Dreams 2.4.2 makes up extra drivers when a car class has fewer than five. It gives them any driver program, also ours, and then
// our driver has a made-up name and maybe another car. So at every start we put our own description back.
static void keepOurName() {
  std::string ours = std::string(GetDataDir()) + "drivers/botmmo/botmmo.xml", theirs = std::string(GetLocalDir()) + "drivers/botmmo/botmmo.xml";
  std::ifstream changed(theirs.c_str(), std::ios::binary);
  if (!changed) return;
  changed.close();
  std::ifstream from(ours.c_str(), std::ios::binary);
  std::string text((std::istreambuf_iterator<char>(from)), std::istreambuf_iterator<char>());
  if (text.empty()) return;
  std::ofstream(theirs.c_str(), std::ios::binary | std::ios::trunc) << text;
}
"""


def player_code() -> str:
    """The frozen driver for a normal player: it finds its numbers in its own folder and fills up for the race that was chosen."""
    text = sd.DRIVER.read_text()

    def change(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise SystemExit(f"the driver changed: {old}")
        text = text.replace(old, new)

    change('"drivers/bt/2/default.xml"', '"drivers/botmmo/car-setup.xml"')
    change('FILE *fp = f ? fopen(f, "r") : NULL;\n', 'std::string own = std::string(GetDataDir()) + "drivers/botmmo/driver-weights.txt";\n  FILE *fp = fopen(f ? f : own.c_str(), "r");\n')
    change("static void initTrack(int, tTrack *track, void *, void **parm, tSituation *) {", "static void initTrack(int, tTrack *track, void *, void **parm, tSituation *sit) {")
    change("  if (l) laps = atoi(l);\n", "  if (l) laps = atoi(l);\n  else if (sit && sit->_totLaps > 0) laps = sit->_totLaps;\n")
    # both games know this newer way to say hello; the old one only works in 2.3.0
    change('extern "C" int botmmo(tModInfo *m) {\n  memset(m, 0, 10 * sizeof(tModInfo));', HELLO + 'extern "C" int moduleInitialize(tModInfo *m) {\n  keepOurName();')
    change('m[0].name = strdup("botmmo");', 'm[0].name = strdup("BOT-MMORPG-AI");')  # 2.4.2 shows this name to the player
    text = re.sub(r"\bfar\b", "farthest", text)  # on Windows "far" is an old reserved word
    return "// SPDX-License-Identifier: GPL-2.0-or-later\n#define TRACE_LEVEL 3\n#include <fstream>\n#include <iterator>\n#include <string>\n" + text


def files(folder: Path, windows_too=True) -> None:
    d = folder / "driver"
    d.mkdir(parents=True)
    (d / "botmmo.cpp").write_text(player_code())
    (d / "botmmo.xml").write_text(sd.XML.format(car=sd.CAR))
    shutil.copy(F.WEIGHTS, d / "driver-weights.txt")
    shutil.copy(sd.SHARE / sd.SETUP, d / "car-setup.xml")  # by the game's simplix driver: other game versions do not bring it
    shutil.copy(HERE / "install.py", folder / "install.py")
    if windows_too:
        windows.build(d / "botmmo.cpp", d / "windows/botmmo.dll")
        bat = (HERE / "install-windows.bat").read_text().replace("\n", "\r\n")
        for name in ("INSTALL-windows.bat", "REMOVE-windows.bat"):  # the same file, its name says what to do
            (folder / name).write_text(bat, newline="")
    (folder / "READ-ME-FIRST.txt").write_text(STEPS.replace("\n", "\r\n"), newline="")


STEPS = """BOT-MMORPG-AI drives Speed Dreams

WINDOWS
1. Get the free game Speed Dreams 2.4.2: https://www.speed-dreams.net ("Windows installer").
   In the game, download the car Boxer 96 and some tracks. Then close the game.
2. Unpack this whole zip into a folder.
3. Right-click INSTALL-windows.bat and choose "Run as administrator".
   Windows may warn you because the file is from the internet. You can read the file first: it only copies four files into the game's folder.
4. Start the game: Race > Quick Race > Configure. Pick the driver BOT-MMORPG-AI and press Start.
To take it out again: right-click REMOVE-windows.bat, "Run as administrator".

LINUX (Ubuntu, Debian)
1. Get Speed Dreams 2.4.2 as the two .deb files, not AppImage or Flatpak. In the game, download the car Boxer 96 and some tracks.
2. Unpack this folder, open a terminal in it and type:   sudo python3 install.py
3. Start the game: Race > Quick Race > Configure. Pick the driver BOT-MMORPG-AI and press Start.
To take it out again:   sudo python3 install.py --remove

Take a driver of the game too, and see who is faster.

It drives alone on the track. It did not learn to overtake, so it can bump into other cars. Best on asphalt circuits, in dry weather.
Free software, GPL-2.0 or later. The source is in driver/botmmo.cpp. The game is not included.
"""


def attempt(track="circuit/espie") -> dict:
    """What a player would do: clean game, our installer, a normal race. Compared with the driver from the final."""
    cat, name = track.split("/")
    with tempfile.TemporaryDirectory(prefix="sd-try-") as t:
        t = Path(t)
        files(t / "pack", windows_too=False)
        game = t / "game"
        for sub in ("share", "lib64"):  # a copy with links to the big folders, without our practice driver
            (game / sub / "games").mkdir(parents=True)
        shutil.copytree(sd.LIB, game / "lib64/games/speed-dreams-2", symlinks=True, ignore=shutil.ignore_patterns("botmmo"))
        share = game / "share/games/speed-dreams-2"
        share.mkdir()
        for p in sd.SHARE.iterdir():
            if p.name == "drivers":
                (share / "drivers").mkdir()
                for q in p.iterdir():
                    if q.name != "botmmo":
                        (share / "drivers" / q.name).symlink_to(q)
            else:
                (share / p.name).symlink_to(p)
        (game / "include").symlink_to(sd.GAME / "include")
        said = subprocess.run([sys.executable, str(t / "pack/install.py"), str(game)], capture_output=True, text=True, check=True).stdout
        bench = sd.Bench(t / "home")
        shutil.copytree(sd.ROOT / "home/.speed-dreams-2", bench.user)
        about = bench.user / "version.xml"
        about.write_text(about.read_text().replace(str(sd.ROOT / "home"), str(bench.home)))
        bench._race(name, cat, [("botmmo", 0)], 3)
        cmd = [str(sd.GAME / "games/speed-dreams-2"), "--datadir", str(share), "--libdir", str(game / "lib64/games/speed-dreams-2"), "-s", "quickrace", "-x"]
        log = subprocess.run(cmd, env=bench.env, capture_output=True, text=True, errors="replace", timeout=100)
        res = sorted((bench.user / "results").rglob("*.xml"))
        text = res[-1].read_text(encoding="latin1") if res else ""
        got = [float(x) for x in re.findall(r'name="time" val="([\d.]+)"', text)]
        ref = sd.Bench(t / "home2").ours(name, cat, F.WEIGHTS, 3)
        return {"installer": said.strip().splitlines()[0], "module": "botmmo" in text, "as_a_player": got[:1], "as_in_the_final": ref.get("time"), "log": "" if got else (log.stdout + log.stderr)[-1500:]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--video")
    ap.add_argument("--try", dest="attempt", action="store_true")
    ap.add_argument("--out", default=str(F.ROOT / ".dev-data/play/bots"))
    a = ap.parse_args()
    d = json.loads(F.RESULT.read_text())
    v = F.verdict(d["races"])
    if not v["passed"] or v != d["verdict"]:
        sys.exit("the final did not pass: nothing to publish")
    if json.loads(F.FROZEN.read_text()) != F.hashes():
        sys.exit("a file changed after the freeze: not packaged")
    if a.attempt:
        print(json.dumps(attempt(), indent=1))
        return 0
    if not a.video:
        sys.exit("a film of the real driving is needed: --video")
    out = Path(a.out) / REPO
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as t:
        files(Path(t))
        names = sorted(p for p in Path(t).rglob("*") if p.is_file())
        with zipfile.ZipFile(out / "bot.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for p in names:
                z.writestr(zipfile.ZipInfo(str(p.relative_to(t)), (2027, 1, 2, 0, 0, 0)), p.read_bytes())
        names = [str(p.relative_to(t)) for p in names]
    (out / "final-test").mkdir()
    shutil.copy(F.RESULT, out / "final-test/final.json")
    shutil.copy(a.video, out / "evidence.mp4")
    rows = d["races"]
    times = {"our AI": {r["track"]: r["ours"] for r in rows}, "before practice": {r["track"]: r["before"] for r in rows if r["before"]}}
    for g in ("simplix_sc", "dandroid_sc", "shadow_sc"):
        times[f"game driver {g[:-3]}"] = {r["track"]: r["game"][g] for r in rows if r["game"].get(g)}
    sha = hashlib.sha256((out / "bot.zip").read_bytes()).hexdigest()
    best = sum(all(t is None or r["ours"] < t for t in r["game"].values()) for r in rows)
    man = build_package(
        out, bundle=None, game_id="speed-dreams", game="Speed Dreams 2.3.0 (free 3D racing game, GPL-2.0 or later; its official interface for robot drivers)",
        controller_kind="hybrid", controller_note=HOW, metric="seconds for 3 laps alone on the track (lower is better)", pass_rule=RULE + " (written before training)",
        verdict="PASS", results=times, seeds=[r["track"] for r in rows], logs_dir=None,
        observation={"state": "its own car and the shape of the road, from the game's robot interface (no pictures)"},
        action_space=[{"name": "steer", "range": [-1, 1]}, {"name": "gas", "range": [0, 1]}, {"name": "brake", "range": [0, 1]}, {"name": "gear", "values": ["automatic"]}],
        safety={"local_only": True, "online": "a single-player game on your own computer"}, rerun="python3 install.py",
        requirements={"game": "Speed Dreams 2.4.2 on Windows, or 2.3.0 / 2.4.2 on Linux with g++ (free, speed-dreams.net)"}, doc="docs/speed-dreams-task.md",
        extra_evidence={"finished": f"{v['finished']}/26", "game_tracks_won": f"{v['game_tracks_won']}/6", "new_tracks_won": f"{v['new_roads_won']}/20",
                        "faster_than_all_three": f"{best}/26", "later_drives_lombaro": "13 of 16 finished", "final_logs": "final-test/final.json"},
    )  # fmt: skip
    man.update(package="bot", rights="distribution_eligible", game_site="https://www.speed-dreams.net/",
               bot={"file": "bot.zip", "sha256": sha, "files": names, "language": "c++", "entry": "install.py"})  # fmt: skip
    (out / "play_manifest.json").write_text(json.dumps(man, indent=1))
    table = "\n".join(f"| {r['track'].split('/')[1]}{' (new)' if '/gen-' in r['track'] else ''} | **{r['ours']:.1f}** | {format(r['before'], '.1f') if r['before'] else 'did not finish'} | "
                      + " | ".join(f"{r['game'][g]:.1f}" if r["game"].get(g) else "did not finish" for g in ("simplix_sc", "dandroid_sc", "shadow_sc")) + " |" for r in rows)  # fmt: skip
    (out / "README.md").write_text(f"""---
title: "Speed Dreams race driver"
game_name: "Speed Dreams"
game_genre: racing
summary: "Drives a whole race by itself, and is often faster than the game's own drivers."
score: "finished 26 of 26 new tracks, faster than all 3 game drivers on {best}"
license: gpl-2.0
tags:
  - game-ai
  - bot-mmorpg-ai
  - autoteach
  - bot
  - racing
  - linux
  - windows
---
# 🏎️ AutoTeach · Speed Dreams race driver (runnable)

> 🪟 **Windows** and 🐧 **Linux** (Ubuntu or Debian).

> 🎮 **Runnable:** this AI really drives the whole race by itself.
> 🧠 Half learned, half code: {HOW}
> 📡 It gets its own car and the shape of the road from the game. It does not look at the screen.

Game: **[Speed Dreams](https://www.speed-dreams.net/)**, a free 3D racing game. The game is not included here.

## Try it on Windows

1. Get the free game **Speed Dreams 2.4.2** ("Windows installer").
2. In the game, download the car **Boxer 96** and some tracks. Close the game.
3. Unpack the whole `bot.zip` into a folder. Right-click `INSTALL-windows.bat` → **Run as administrator**. It copies four files into the game's folder, nothing else.
4. In the game: **Race → Quick Race → Configure**, pick the driver **BOT-MMORPG-AI**, press Start.

`REMOVE-windows.bat` takes it out again.

## Try it on Linux

1. Get the free game **Speed Dreams 2.4.2** for Ubuntu or Debian (the two `.deb` files: nothing can be added to the AppImage or Flatpak).
2. In the game, download the car **Boxer 96** and some tracks.
3. Unpack `bot.zip`, open a terminal there and type `sudo python3 install.py`.
4. In the game: **Race → Quick Race → Configure**, pick the driver **BOT-MMORPG-AI**, press Start.

`sudo python3 install.py --remove` takes it out again. 

**What we have not tried:** we started the races by command, not through the game's menus. The Windows version was raced in the real Windows game on a Linux
computer (with Wine), not yet on a Windows PC.

## Score: the final test (run once)

| | Needed | Result |
|---|---|---|
| Tracks finished | 26 of 26 | **{v["finished"]}** |
| Game tracks where it beat at least 2 of the 3 game drivers | 4 of 6 | **{v["game_tracks_won"]}** |
| New tracks where it did | 14 of 20 | **{v["new_roads_won"]}** |
| Time compared with itself before practice | below 1 | **{v["time_to_before"]:.3f}** |

**Passed.** The rule was written before training: {RULE}.

**Honest limits:** it drives alone, so it did not learn to overtake. One car (`{sd.CAR}`), asphalt, dry weather. The test was driven in version 2.3.0; in 2.4.2 we only checked that it drives well on two tracks. The track Lombaro is its weak
spot: in later drives at other temperatures it finished there only 13 of 16 times, so "26 of 26" had some luck in it.

Seconds for 3 laps:

| Track | Our AI | Before practice | simplix | dandroid | shadow |
|---|---|---|---|---|---|
{table}

## Files

- `bot.zip`: driver source, the ready-made Windows driver (`botmmo.dll`, built from that source), its learned numbers, its car setup (from the game's simplix driver, by Wolf-Dieter Beelitz, GPL) and the installer (sha256 `{sha}`).
- `play_manifest.json`, `final-test/final.json`: every result of the final test.
- `evidence.mp4`: our AI driving the final-test track Inuksuk. One test drive, driven again for the film with the same result; three parts of it.

Film credits: Speed Dreams 2.3.0 by the Speed Dreams team. Under the [Free Art License](https://artlibre.org/licence/lal/en/), shown unchanged:
car SC Boxer 96 by Eric Espie, Jean-Christophe Durieu, Olaf Sassnick, Bernhard Wymann, Jean-Philippe Meuret, W.E.C and Eckhard M. Jaeger;
track Inuksuk by Danny Schellhammer, Andrew Sumner and Eckhard M. Jaeger.

Made with [BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI) by Ruslan Magana Vsevolodovna (ruslanmv.com). Licence: GPL-2.0 or later, like the game.
""", encoding="utf-8")  # fmt: skip
    print(json.dumps({"out": str(out), "bot_sha256": sha, "files": names}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
