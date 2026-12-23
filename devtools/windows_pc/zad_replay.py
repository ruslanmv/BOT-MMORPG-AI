"""Film a logged 0 A.D. fight with full graphics through a 0 A.D. replay (owner's Windows PC, A26).

The RL interface never leaves the loading screen, so the fight is replayed instead (handoff section 11.1):

    record  run the frozen fight (devtools/sim_games/zad_fight.py, hash-checked, through zad_windows.py) with the game's
            own replay saving on (RL reset?saveReplay=1) and every spawn logged; copy that replay to --out and make it
            replayable: the spawns are not commands, so a trigger script in the user mod repeats them in the same order
            at game start (same entity ids), and settings.mapName is set for the loading screen. The command lines are
            kept byte for byte.
    check   play the replay headless (-replay); the trigger script logs both sides' soldiers and health every 2 s; the
            last count must equal the logged result (ours_left, enemies_left, health_left). Writes check.json.
    film    only after a passed check: play it with -replay-visual (windowed, English), a camera script follows the
            living soldiers (only in this replay), record the game's drawing area of the desktop (DPI-aware, window on
            top), 30 fps, scaled to --size; write the provenance json. The user-mod files are removed afterwards.

    .venv\\Scripts\\python devtools\\windows_pc\\zad_replay.py record --pyrogenesis E:\\0AD-A26\\binaries\\system\\pyrogenesis.exe \\
        --client <A26 rlclient/python> --out E:\\botmmo-data\\0ad-replays\\s103 -- --seeds 103 --policies focus_retreat \\
        --variety --enemy-policy stalled --steps 1500
    ... zad_replay.py check --pyrogenesis ... --replay E:\\botmmo-data\\0ad-replays\\s103
    ... zad_replay.py film  --pyrogenesis ... --replay E:\\botmmo-data\\0ad-replays\\s103 --video E:\\botmmo-footage\\0ad\\s103.mp4
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import zad_windows as zw  # noqa: E402

TRIGGER = "botmmo_spawns.js"
CAMERA = "zzz_botmmo_camera.js"  # session scripts load alphabetically: after session.js
TAG = "BOTMMO_COUNT"


def user_root() -> Path:
    return Path(os.path.expanduser("~")) / "Documents" / "My Games" / "0ad"


def replays_root() -> Path:
    return user_root() / "replays" / "0.0.26"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def trigger_script(spawns: list, count: bool = True) -> str:
    """Repeat the harness's spawns at game start, in order, and log the soldier count per side every turn (200 ms)."""
    lines = [
        f"// written by devtools/windows_pc/zad_replay.py: {len(spawns)} spawns of the logged fight",
    ]
    for s in spawns:  # one block per spawn (same code and rounding as zad_fight.spawn)
        lines += [
            "{",
            f'  let id = Engine.AddEntity("{s["template"]}");',
            f"  Engine.QueryInterface(id, IID_Ownership).SetOwner({int(s['owner'])});",
            f"  Engine.QueryInterface(id, IID_Position).JumpTo({s['x']:.1f}, {s['z']:.1f});",
            "}",
        ]
    if (
        not count
    ):  # filming: no log lines (warn() is shown on screen in a visual replay)
        return "\n".join(lines) + "\n"
    lines += [
        "Trigger.prototype.BotmmoCount = function() {",
        "  let tm = Engine.QueryInterface(SYSTEM_ENTITY, IID_TemplateManager);",
        "  let out = {};",
        "  for (let p of [1, 2]) {",
        "    let n = 0, hp = 0;",
        "    for (let e of TriggerHelper.GetEntitiesByPlayer(p)) {",
        "      let t = tm.GetCurrentTemplateName(e) || '';",
        "      if (!/infantry|cavalry|champion/.test(t)) continue;",
        "      let h = Engine.QueryInterface(e, IID_Health);",
        "      if (h && h.GetHitpoints() <= 0) continue;",
        "      n += 1; hp += h ? h.GetHitpoints() : 0;",
        "    }",
        "    out['p' + p] = n; out['hp' + p] = Math.round(hp * 10) / 10;",
        "  }",
        "  out.t = TriggerHelper.GetTime();",
        f"  warn('{TAG} ' + JSON.stringify(out));",
        "};",
        "{",
        "  let cmpTrigger = Engine.QueryInterface(SYSTEM_ENTITY, IID_Trigger);",
        "  cmpTrigger.DoAfterDelay(0, 'BotmmoCount', null);",
        "  cmpTrigger.DoRepeatedly(200, 'BotmmoCount', null);",
        "}",
    ]
    return "\n".join(lines) + "\n"


def camera_script(ids: list) -> str:
    """Session GUI script: in our replays only, keep the camera on the middle of the living soldiers."""
    return f"""// written by devtools/windows_pc/zad_replay.py: observer camera for our filmed replays only
var g_BotmmoIds = {json.dumps(ids)};
var g_BotmmoLastMove = 0;
registerSimulationUpdateHandler(function() {{
  let scripts = (g_InitAttributes && g_InitAttributes.settings && g_InitAttributes.settings.TriggerScripts) || [];
  if (scripts.indexOf("scripts/{TRIGGER}") == -1)
    return;
  let now = Date.now();  // re-centre once a second (steady picture, never left on an empty spot)
  if (now - g_BotmmoLastMove < 1000)
    return;
  g_BotmmoLastMove = now;
  let xs = 0, zs = 0, n = 0;
  for (let id of g_BotmmoIds) {{
    let s = GetEntityState(id);
    if (!s || !s.position || (s.hitpoints !== undefined && s.hitpoints <= 0))
      continue;
    xs += s.position.x; zs += s.position.z; n += 1;
  }}
  if (n)
    Engine.CameraMoveTo(xs / n, zs / n);
}});
"""


def install_mod_files(trigger: str | None = None, camera: str | None = None) -> list:
    out = []
    for rel, text in (
        ("maps/scripts/" + TRIGGER, trigger),
        ("gui/session/" + CAMERA, camera),
    ):
        if text is None:
            continue
        p = user_root() / "mods" / "user" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        out.append(p)
    return out


def remove_mod_files() -> None:
    for rel in ("maps/scripts/" + TRIGGER, "gui/session/" + CAMERA):
        p = user_root() / "mods" / "user" / rel
        if p.exists():
            p.unlink()


def patch_start_line(raw: bytes) -> bytes:
    """Add our trigger script and settings.mapName to the 'start' line; every other byte stays the same."""
    nl = raw.index(b"\n")
    first, rest = raw[:nl], raw[nl:]
    cr = first.endswith(b"\r")
    s = json.loads(first.rstrip(b"\r")[len(b"start ") :])
    st = s["settings"]
    st.setdefault("mapName", st.get("Name", "Arcadia"))
    scripts = st.setdefault("TriggerScripts", [])
    if "scripts/" + TRIGGER not in scripts:
        scripts.append("scripts/" + TRIGGER)
    line = b"start " + json.dumps(s, separators=(",", ":")).encode()
    return line + (b"\r" if cr else b"") + rest


def with_closing_turn(raw: bytes, turns: int, extra: int = 2) -> bytes:
    """Empty turns after the last one written, so the per-turn count also sees the state after the fight.

    The harness's RL steps are turn 0 (the empty step after the spawns) plus one turn per fight step, but A26 never
    writes the last turn (the game is closed right after it): seed 103 has 497 fight steps = turns 0..497 and the file
    holds 0..496. The first extra turn is that missing last turn (no command: our rule orders every 10th step and 496
    is not one), the second lets the count run once more after it. No command is added.
    """
    nl = b"\r\n" if b"\r\n" in raw else b"\n"
    body = raw if raw.endswith(nl) else raw + nl
    for t in range(turns, turns + extra):
        body += b"turn " + str(t).encode() + b" 200" + nl + b"end" + nl
    return body


def entity_ids(commands: str, player: int | None = None) -> list:
    """Entity ids the fight's commands use (all players, or one player's own soldiers)."""
    ids = set()
    for line in commands.splitlines():
        if not line.startswith("cmd ") or (
            player is not None and not line.startswith(f"cmd {player} ")
        ):
            continue
        for m in re.finditer(r'"entities":\[([0-9,]+)\]', line):
            ids.update(int(x) for x in m.group(1).split(","))
        if player is None:
            for m in re.finditer(r'"target":(\d+)', line):
                ids.add(int(m.group(1)))
    return sorted(ids)


def cmd_record(a, harness_args: list) -> int:
    spawns: list = []
    zad = zw.load_harness()
    real_spawn = zad.spawn

    def spawn(game, template, owner, x, z):
        spawns.append(
            {"template": template, "owner": int(owner), "x": float(x), "z": float(z)}
        )
        return real_spawn(game, template, owner, x, z)

    zad.spawn = spawn
    before = set(replays_root().glob("*")) if replays_root().exists() else set()
    run_out = Path(a.out) / "run"
    rc = zw.run(
        zad,
        ["--pyrogenesis", a.pyrogenesis, "--save-replay"],
        ["--client", a.client, *harness_args, "--out", str(run_out)],
    )
    made = sorted(
        set(replays_root().glob("*")) - before, key=lambda p: p.stat().st_mtime
    )
    if not made:
        raise SystemExit("no replay was saved")
    fight = made[
        -1
    ]  # the first reset only waits for the game; the last replay is the fight
    out = Path(a.out)
    raw = (fight / "commands.txt").read_bytes()
    (out / "commands.original.txt").write_bytes(raw)
    turns = raw.count(b"\nturn ")
    (out / "commands.txt").write_bytes(with_closing_turn(patch_start_line(raw), turns))
    summary = json.loads((run_out / "summary.json").read_text(encoding="utf-8"))
    row = summary["fights"][-1]
    record = {
        "schema": "zad-replay.v1",
        "harness_sha256": zw.harness_sha(),
        "fight": row,
        "spawns": spawns,
        "replay_from": "~/"
        + str(fight.relative_to(Path(os.path.expanduser("~")))).replace(
            "\\", "/"
        ),  # no user name
        "commands_sha256": sha256(out / "commands.original.txt"),
        "turns": raw.count(b"\nturn "),
        "commands": raw.count(b"\ncmd "),
    }
    (out / "fight.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    (out / TRIGGER).write_text(trigger_script(spawns), encoding="utf-8")
    print(
        json.dumps(
            {k: record[k] for k in ("fight", "turns", "commands")}
            | {"spawns": len(spawns)}
        )
    )
    return rc


def all_counts(log_text: str) -> list:
    return [
        json.loads(r)
        for r in re.findall(TAG + r" (\{[^<\n]*\})", log_text.replace("&quot;", '"'))
    ]


def last_counts(log_text: str) -> dict | None:
    rows = all_counts(log_text)
    return rows[-1] if rows else None


def newest_log() -> Path:
    logs = Path(os.environ.get("LOCALAPPDATA", "")) / "0ad" / "logs"
    return max(logs.glob("interestinglog*.html"), key=lambda p: p.stat().st_mtime)


def cmd_check(a) -> int:
    d = Path(a.replay)
    rec = json.loads((d / "fight.json").read_text(encoding="utf-8"))
    install_mod_files(trigger=(d / TRIGGER).read_text(encoding="utf-8"))
    # A26's headless -replay starts no logger and mounts only the replay's own mods (no user mod), so it showed
    # nothing on the PC. The visual replay logs and loads the user mod: play it unrecorded for the fight's length.
    t0 = time.time()
    game = subprocess.Popen([a.pyrogenesis, "-mod=public", f"-replay-visual={d / 'commands.txt'}",
                             "-conf=windowed:true", "-xres=960", "-yres=540"])  # fmt: skip
    try:
        deadline = t0 + a.load_s + rec["turns"] * 0.2 + 15
        while time.time() < deadline and game.poll() is None:
            time.sleep(2)
    finally:
        game.terminate()
        try:
            game.wait(timeout=30)
        except subprocess.TimeoutExpired:
            game.kill()
        remove_mod_files()
    log = newest_log()
    rows = (
        all_counts(log.read_text(encoding="utf-8", errors="ignore"))
        if log.stat().st_mtime >= t0
        else []
    )
    counts = rows[-1] if rows else None
    health = (
        round(counts["hp1"] / rows[0]["hp1"], 3) if rows and rows[0]["hp1"] else None
    )
    f = rec["fight"]
    want = {"ours_left": f["ours_left"], "enemies_left": f["enemies_left"]}
    got = (
        {"ours_left": counts.get("p1"), "enemies_left": counts.get("p2")}
        if counts
        else None
    )
    health_ok = health is not None and abs(health - f["health_left"]) <= 0.01
    ok = got == want and health_ok
    res = {
        "ok": ok,
        "logged": want | {"health_left": f["health_left"]},
        "replay_end": (got or {}) | {"health_left": health},
        "last_count": counts,
        "counts_logged": len(rows),
        "seconds": round(time.time() - t0, 1),
    }
    (d / "check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res))
    return 0 if ok else 1


def end_dialog_at(video: Path) -> float | None:
    """Seconds where A26's "The replay has finished" dialog first shows (its dark-red title bar), or None."""
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", "fps=4,crop=200:16:540:252",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout  # fmt: skip
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 16, 200, 3).astype(float)
    for i, f in enumerate(frames):
        m = f.reshape(-1, 3).mean(0)
        if abs(m[0] - 78) < 6 and abs(m[1] - 27) < 6 and abs(m[2] - 32) < 6:
            return i / 4
    return None


def cmd_film(a) -> int:
    d = Path(a.replay)
    check = json.loads((d / "check.json").read_text(encoding="utf-8"))
    if not check.get("ok"):
        raise SystemExit(
            "the replay did not end like the log: not filming a different fight"
        )
    rec = json.loads((d / "fight.json").read_text(encoding="utf-8"))
    # follow our own soldiers: while the armies march the middle of both is empty ground
    ids = entity_ids((d / "commands.txt").read_text(encoding="utf-8"), player=1)
    install_mod_files(
        trigger=trigger_script(rec["spawns"], count=False), camera=camera_script(ids)
    )
    video = Path(a.video)
    video.parent.mkdir(parents=True, exist_ok=True)
    raw = video.with_name(video.stem + ".raw.mp4")
    w, h = a.size.lower().split("x")
    game = subprocess.Popen(
        [
            a.pyrogenesis,
            "-mod=public",
            f"-replay-visual={d / 'commands.txt'}",
            "-conf=windowed:true",
            "-conf=locale:en_US",
            f"-xres={w}",
            f"-yres={h}",
            f"-conf=view.zoom.default:{a.zoom}",
            f"-conf=view.zoom.min:{min(a.zoom, 50)}",
        ]
    )  # fmt: skip (closer camera; A26 default 120)
    rec_proc, rect, t0 = None, None, time.time()
    try:
        while time.time() - t0 < 120 and rect is None:
            if zw.raise_window("0 A.D."):
                time.sleep(3)
                rect = zw.client_rect("0 A.D.")
            time.sleep(0.5)
        if rect is None:
            raise SystemExit("0 A.D. window not found")
        seconds = int(a.load_s + rec["turns"] * 0.2 + a.tail_s)
        rec_proc = subprocess.Popen(
            zw.desktop_cmd(rect, raw, a.fps, a.size, seconds), stdin=subprocess.PIPE
        )
        rec_proc.wait(timeout=seconds + 60)
    finally:
        if rec_proc and rec_proc.poll() is None:
            rec_proc.communicate(b"q", timeout=30)
        game.terminate()
        remove_mod_files()
    end_s = end_dialog_at(raw)
    cut = ["-t", f"{max(1.0, end_s - 0.25):.2f}"] if end_s else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), *cut, "-c:v", "libx264", "-crf", "20",
                    "-pix_fmt", "yuv420p", str(video)], check=True)  # fmt: skip
    raw.unlink()
    meta = {
        "schema": "presentation-capture.v1 (0 A.D. replay)",
        "game": "0 A.D. Alpha 26 (0.0.26), Windows, real graphics, -replay-visual of the logged fight",
        "label": "the logged final-test fight, replayed (not a new fight)",
        "harness": "devtools/sim_games/zad_fight.py",
        "harness_sha256": rec["harness_sha256"],
        "fight": rec["fight"],
        "replay_check": check,
        "replay_commands_sha256": rec["commands_sha256"],
        "camera": f"observer camera follows the middle of our living soldiers (player 1), re-centred every second, distance {a.zoom} (view only)",
        "video": video.name,
        "video_sha256": sha256(video) if video.exists() else None,
        "fps": a.fps,
        "size": a.size,
        "capture_area": rect,
        "cut_before_end_dialog_s": end_s,
        "rights": "0 A.D.: code GPL-2.0, art CC-BY-SA 3.0 (Wildfire Games)",
    }
    video.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("video", "video_sha256", "capture_area")}))
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    harness_args = []
    if "--" in argv:
        i = argv.index("--")
        argv, harness_args = argv[:i], argv[i + 1 :]
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--pyrogenesis", required=True)
    r.add_argument("--client", required=True)
    r.add_argument("--out", required=True)
    c = sub.add_parser("check")
    c.add_argument("--pyrogenesis", required=True)
    c.add_argument("--replay", required=True)
    c.add_argument(
        "--load-s", type=float, default=40.0, help="time allowed for loading"
    )
    f = sub.add_parser("film")
    f.add_argument("--pyrogenesis", required=True)
    f.add_argument("--replay", required=True)
    f.add_argument("--video", required=True)
    f.add_argument("--size", default="1280x720")
    f.add_argument("--fps", type=int, default=30)
    f.add_argument(
        "--load-s",
        type=float,
        default=20.0,
        help="loading time before the fight starts",
    )
    f.add_argument("--tail-s", type=float, default=2.0)
    f.add_argument(
        "--zoom",
        type=float,
        default=35.0,
        help="camera distance (A26 default 120; 35: units about 1/3 of the height)",
    )
    a = ap.parse_args(argv)
    if a.cmd == "record":
        Path(a.out).mkdir(parents=True, exist_ok=True)
        return cmd_record(a, harness_args)
    return cmd_check(a) if a.cmd == "check" else cmd_film(a)


if __name__ == "__main__":
    raise SystemExit(main())
