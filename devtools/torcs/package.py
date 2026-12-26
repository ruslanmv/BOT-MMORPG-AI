"""Pack the TORCS driver for the Model Store after its final passed (dev only).

    python devtools/torcs/package.py --video film.mp4 [--out .dev-data/play/bots]

The verdict is worked out again from the saved results; without a PASS, or when a frozen file changed, nothing is made.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "play")]  # fmt: skip
import final_v2 as F  # noqa: E402
import torcs as T  # noqa: E402
from package import build_package  # noqa: E402

REPO = "autoteach-torcs-driver"
HOW = ("Fixed code reads the track map, works out a smooth racing line and handles steering, pedals and gears. It also remembers "
       "where it lost the road, to be slower there on the next lap. A small neural "
       "network, trained by evolution over many thousands of practice races, decides how fast to go, how hard to brake and "
       "how far to leave that line.")  # fmt: skip
RULE = ("on 27 tracks it never practised on (7 of the game's own, 20 newly generated), 3 laps alone on the track: finish all 27; "
        "be faster than itself before practice on all 27; be faster than at least 3 of the game's 4 built-in drivers on at least "
        "5 of the 7 game tracks and at least 14 of the 20 new ones")  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", default=str(F.ROOT / ".dev-data" / "play" / "bots"))
    a = ap.parse_args()
    d = json.loads(F.FINAL.read_text())
    v = F.verdict(d["ours"], d["untrained"], d["stock"], d["new_tracks"])
    if v["verdict"] != "PASS" or d["verdict"] != "PASS":
        sys.exit("the final did not pass: nothing to publish")
    if json.loads(F.FROZEN.read_text()) != F.hashes():
        sys.exit("a file changed after the freeze: not packaged")
    out = Path(a.out) / REPO
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    z = out / "bot.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        for p in F.FILES:
            f.writestr(zipfile.ZipInfo(str(p.relative_to(F.ROOT)), (2026, 12, 25, 0, 0, 0)), p.read_bytes())  # fmt: skip
    (out / "final-test").mkdir()
    shutil.copy(F.FINAL, out / "final-test" / "final.json")
    shutil.copy(a.video, out / "evidence.mp4")
    tracks = [*T.SPLIT["final"], *d["new_tracks"]]
    times = {
        "our driver": {t: d["ours"][t]["time"] for t in tracks},
        "before practice": {},
    }
    for t in tracks:
        if d["untrained"][t]["why"] == "finished":
            times["before practice"][t] = d["untrained"][t]["time"]
        for s, r in d["stock"][t].items():
            if r["why"] == "finished":
                times.setdefault(f"built-in {s}", {})[t] = r["time"]
    man = build_package(
        out, bundle=None, game_id="torcs", game="TORCS 1.3.7 (GPL-2.0, free 3D racing simulator; its official robot driver interface)",
        controller_kind="hybrid", controller_note=HOW, metric="seconds for 3 laps alone on the track (lower is better)",
        pass_rule=RULE + " (written before training)", verdict=v["verdict"], results=times, seeds=tracks, logs_dir=None,
        observation={"state": "the car's own state and the track map, from the robot interface (no pictures)"},
        action_space=[{"name": "steer", "range": [-1, 1]}, {"name": "gas", "range": [0, 1]}, {"name": "brake", "range": [0, 1]}, {"name": "gear", "values": ["automatic"]}],
        safety={"local_only": True, "online": "a single-player game on your own computer"},
        rerun="python3 devtools/torcs/final_v2.py run", requirements={"game": "TORCS 1.3.7 (free; apt install torcs, or torcs.sourceforge.net) and a C++ compiler, on Linux", "pip": ["numpy"]},
        doc="docs/torcs-task.md", extra_evidence={"tracks_finished": f"{v['finished']}/27", "faster_than_before_practice": f"{v['faster_than_untrained']}/27",
                                                  "beats_3_of_4_built_in": {"game tracks": f"{v['game_tracks_beating_3_of_4']}/7", "new tracks": f"{v['new_tracks_beating_3_of_4']}/20"},
                                                  "final_logs": "final-test/final.json"},
    )  # fmt: skip
    sha = hashlib.sha256(z.read_bytes()).hexdigest()
    man.update(package="bot", rights="distribution_eligible", game_site="https://torcs.sourceforge.net/",
               bot={"file": "bot.zip", "sha256": sha, "files": [p.name for p in F.FILES], "language": "c++", "entry": "botmmo.cpp"})  # fmt: skip
    (out / "play_manifest.json").write_text(json.dumps(man, indent=1))
    names = sorted(T.STOCK)
    rows = "\n".join(f"| {t}{' (new)' if t in d['new_tracks'] else ''} | **{d['ours'][t]['time']:.1f}** | "
                     + " | ".join(f"{r['time']:.1f}" if r["why"] == "finished" else "did not finish" for r in (d["untrained"][t], *(d["stock"][t][n] for n in names)))
                     + " |" for t in tracks)  # fmt: skip
    (out / "README.md").write_text(f"""---
title: "TORCS racing driver (runnable)"
game_name: "TORCS"
game_genre: racing
summary: "Drives the whole race by itself: racing line, speed, braking."
score: "finished 27/27 unseen tracks, beat 3 of 4 built-in drivers on {v["game_tracks_beating_3_of_4"]}/7 game tracks and {v["new_tracks_beating_3_of_4"]}/20 new ones"
license: gpl-2.0
tags:
  - game-ai
  - bot-mmorpg-ai
  - autoteach
  - research
  - bot
  - racing
  - dev-test-world
---
# 🏎️ AutoTeach · TORCS racing driver (runnable)

> 🎮 **Runnable:** this AI really drives the whole race by itself.
> 🧠 Half code, half learned: {HOW}
> 📡 It reads the car's data and the track map from the game's own robot interface. It does not look at the screen.

Game: **[TORCS](https://torcs.sourceforge.net/)**, a free 3D racing game. The game is not included here.

## Score: the final test (run once)

| | Needed | Result |
|---|---|---|
| Tracks finished | 27 | **{v["finished"]}** |
| Faster than itself before practice | 27 | **{v["faster_than_untrained"]}** |
| Game tracks where it beat at least 3 of the 4 built-in drivers | 5 of 7 | **{v["game_tracks_beating_3_of_4"]}** |
| New tracks where it did | 14 of 20 | **{v["new_tracks_beating_3_of_4"]}** |

**Verdict: PASS.** The rule was written before training: {RULE}.

Honest limits: it races alone against the clock, so it does not know how to overtake. All cars are the same model (car1-trb1).
An older version failed its final on the same 7 game tracks; for this version they were a second try, but it never
practised on them, and the 20 new tracks were made only for this test.

Seconds for 3 laps:

| Track | Our AI | Before practice | {" | ".join(names)} |
|---|---|---|{"---|" * len(names)}
{rows}

## Files

- `bot.zip`: driver code, network weights and test tools (sha256 `{sha}`).
- `play_manifest.json`, `final-test/final.json`: every result of the final test.
- `evidence.mp4`: our AI driving, filmed with the game's own movie mode.

How to use it (Linux): unpack `bot.zip` in a copy of the BOT-MMORPG-AI code, install TORCS and follow `docs/torcs-task.md`.

Made with [BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI) by Ruslan Magana Vsevolodovna (ruslanmv.com).
Licence: GPL-2.0, like the game.
""", encoding="utf-8")  # fmt: skip
    print(json.dumps({"out": str(out), "verdict": v["verdict"], "bot_sha256": sha}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
