"""One Mindustry survival game with a policy (idle / random / miner), headless; prints one JSON result line.

docs/mindustry-task.md. Each run has its own folder (own config, own port), so several can run at once.
  python devtools/mindustry/run_game.py --map Fortress --policy miner --seed 1 --minutes 10 --wave-spacing 30 --port 6601
Score = the wave reached when the core fell, or the wave at the time limit (then "survived": true).
"""

from __future__ import annotations

import argparse
import json
import queue
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
JAR_DIR = HERE.parents[1] / ".dev-data" / "games" / "mindustry"
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def run(map_name, policy, seed, minutes, spacing, port, workdir: Path):
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    if policy != "idle":
        src = (
            (HERE / "bots" / f"{policy}.js")
            .read_text()
            .replace("Number(BOT_SEED)", str(int(seed)))
        )
        (workdir / "bot.js").write_text(src)
    p = subprocess.Popen(["java", "-Xmx700m", "-jar", str(JAR_DIR / "server-release.jar")], cwd=workdir,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)  # fmt: skip
    lines: "queue.Queue[str]" = queue.Queue()
    threading.Thread(
        target=lambda: [lines.put(ANSI.sub("", ln).rstrip()) for ln in p.stdout],
        daemon=True,
    ).start()

    def send(cmd):
        p.stdin.write(cmd + "\n")
        p.stdin.flush()

    def wait_for(pat, timeout):
        end = time.time() + timeout
        while time.time() < end:
            try:
                ln = lines.get(timeout=1)
            except queue.Empty:
                continue
            m = re.search(pat, ln)
            if m:
                return m
        return None

    res = {
        "map": map_name,
        "policy": policy,
        "seed": seed,
        "minutes": minutes,
        "wave_spacing_s": spacing,
    }
    try:
        if not wait_for(r"Server loaded", 60):
            raise RuntimeError("server did not start")
        send(f"config port {port}")
        send(f"host {map_name} survival")
        if not wait_for(r"Opened a server", 60):
            raise RuntimeError("map did not load")
        send(f"js Vars.state.rules.waveSpacing = {spacing} * 60; Vars.state.wavetime = {spacing} * 60; Vars.state.rules.waveTimer = true; "
             "Events.on(GameOverEvent, function(e){ Log.info('RESULT over wave=' + Vars.state.wave); }); 'rules set'")  # fmt: skip
        if policy != "idle":
            for _try in range(
                2
            ):  # the bot must say it loaded; a game without the bot is invalid, not a loss
                send('js eval(Core.files.local("bot.js").readString())')
                if wait_for(r"bot v?\d* ?loaded", 20):
                    res["bot_loaded"] = True
                    break
            else:
                raise RuntimeError("bot did not load (invalid game)")
        t0 = time.time()
        over = None
        while time.time() - t0 < minutes * 60:
            send(
                "js var _c = Vars.state.teams.cores(Team.sharded); var _d = 0, _a = 0; Vars.state.teams.get(Team.sharded).buildings.each(function(b){ if (b.block == Blocks.duo) { _d++; if (b.totalAmmo > 0) _a++; } }); "
                "'STAT wave=' + Vars.state.wave + ' cores=' + _c.size + ' blocks=' + Vars.state.teams.get(Team.sharded).buildings.size + ' hp=' + (_c.size ? Math.round(_c.first().health) : 0) + ' duos=' + _d + ' armed=' + _a + ' copper=' + (_c.size ? _c.first().items.get(Items.copper) : 0) + ' enemies=' + Vars.state.enemies + (typeof BOT == 'undefined' || !BOT.unit ? '' : ' unit=' + (BOT.unit.dead ? 'dead' : Math.round(BOT.unit.x / 8) + ',' + Math.round(BOT.unit.y / 8)) + ' plans=' + BOT.unit.plans.size + ' n=' + BOT.n + ' fed=' + (BOT.fed || 0) + ' cmd=' + BOT.unit.controller().command + ' busy=' + BOT.busy + ' stack=' + BOT.unit.stack.item + ':' + BOT.unit.stack.amount + ' mining=' + (BOT.unit.mineTile != null) + ' drills=' + BOT.drills + '/' + BOT.noDrill + (BOT.unit.plans.size ? ' first=' + BOT.unit.plans.first().block + '@' + BOT.unit.plans.first().x + ',' + BOT.unit.plans.first().y + ' building=' + BOT.unit.updateBuilding + '/' + BOT.unit.activelyBuilding() : ''))"
            )
            m = wait_for(
                r"RESULT over wave=(\d+)|STAT wave=(\d+) cores=(\d+) blocks=(\d+)|(BOT error.*|.*bot v\d+ loaded|.*bot loaded|\[E\].*)",
                15,
            )
            while m and m.group(
                5
            ):  # the bot's own messages (load line, errors) are kept, never hidden
                msgs = res.setdefault("bot_messages", [])
                if len(msgs) < 20 and m.group(5) not in msgs:
                    msgs.append(m.group(5)[-300:])
                m = wait_for(
                    r"RESULT over wave=(\d+)|STAT wave=(\d+) cores=(\d+) blocks=(\d+)|(BOT error.*|.*bot v\d+ loaded|.*bot loaded|\[E\].*)",
                    15,
                )
            if m and m.group(1):
                over = int(m.group(1))
                break
            if m and m.group(3) == "0":
                over = int(m.group(2))
                break
            if m:
                res["last"] = {"wave": int(m.group(2)), "blocks": int(m.group(4))}
                res.setdefault("trace", []).append(m.string.split("STAT ", 1)[-1])
            time.sleep(10)
        res["survived"] = over is None
        res["wave"] = over if over is not None else res.get("last", {}).get("wave")
        res["seconds"] = round(time.time() - t0)
    except Exception as e:  # noqa: BLE001
        res["error"] = f"{type(e).__name__}: {e}"
    finally:
        try:
            send("exit")
            p.wait(timeout=15)
        except Exception:  # noqa: BLE001
            p.kill()
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", required=True)
    ap.add_argument("--policy", default="idle", choices=["idle", "random", "miner"])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--wave-spacing", type=int, default=30)
    ap.add_argument("--port", type=int, default=6601)
    ap.add_argument("--out", default=None, help="append the JSON line here")
    a = ap.parse_args()
    wd = JAR_DIR / "runs" / f"{a.map}-{a.policy}-{a.seed}-{a.port}"
    r = run(a.map, a.policy, a.seed, a.minutes, a.wave_spacing, a.port, wd)
    line = json.dumps(r)
    print(line)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        with open(a.out, "a") as f:
            f.write(line + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
