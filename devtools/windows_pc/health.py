"""How loaded is this machine? Check before starting more heavy work (owner, 2026-12-24).

Stdlib only (runs from the MCP connector even when the project's packages are broken), Windows and Linux:
CPU load, memory, GPU (nvidia-smi), free space per drive, which game processes run, the biggest processes,
and a verdict: ok (start more), busy (one more light job at most) or full (wait). Measured on the owner's PC with
8 StarCraft II games: CPU 99 %, RAM 28 GB free, GPU idle -> full: a real-time Dota 2 lobby would lag.

    python devtools/windows_pc/health.py            # JSON
Also the MCP tool system_health (devtools/claude_connector/server.py).
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys

GAMES = {
    "sc2_x64": "StarCraft II",
    "spring": "Beyond All Reason",
    "spring-headless": "Beyond All Reason (headless)",
    "dota2": "Dota 2",
    "pyrogenesis": "0 A.D.",
    "fgfs": "FlightGear",
    "veloren-voxygen": "Veloren",
    "veloren-server-cli": "Veloren server",
    "rocketleague": "Rocket League",
    "ffmpeg": "ffmpeg (recording)",
}
WARN_PROCESSES = {
    "blizzarderror": "Blizzard crash dialogs are open: StarCraft II games crashed (seen 2026-12-24: DirectX device on the Intel GPU); "
    "close them, and consider Windows Graphics settings -> SC2_x64.exe -> High performance (NVIDIA)"
}
LOW_DISK_GB = 15.0
LOW_RAM_GB = 8.0
HOT_GPU_C = 85


def _run(cmd: list, timeout: float = 30) -> str:
    try:
        return subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def gpus() -> list:
    out = _run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits"])  # fmt: skip
    rows = []
    for line in out.splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) == 5:
            try:
                # values can be decimals ("53.61") or "[N/A]" on some drivers
                rows.append({"name": p[0], "util_pct": round(float(p[1])), "mem_used_mb": round(float(p[2])),
                             "mem_total_mb": round(float(p[3])), "temp_c": round(float(p[4]))})  # fmt: skip
            except ValueError:
                pass
    return rows


def disks() -> list:
    if os.name == "nt":
        roots = [
            f"{c}:\\" for c in "CDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{c}:\\")
        ]
    else:
        roots = sorted({"/", os.path.expanduser("~")})
    out = []
    for r in roots:
        try:
            u = shutil.disk_usage(r)
        except OSError:
            continue
        out.append(
            {
                "drive": r,
                "free_gb": round(u.free / 2**30, 1),
                "total_gb": round(u.total / 2**30, 1),
            }
        )
    return out


WIN_PS = (
    "$c=(Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average;"
    "$o=Get-CimInstance Win32_OperatingSystem;"
    "$p=Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 40 ProcessName,WorkingSet64;"
    "@{cpu=$c; ram_total_kb=$o.TotalVisibleMemorySize; ram_free_kb=$o.FreePhysicalMemory;"
    "procs=@($p | ForEach-Object { @{n=$_.ProcessName; m=$_.WorkingSet64} })} | ConvertTo-Json -Depth 3 -Compress"
)


def windows_snapshot() -> dict:
    raw = _run(["powershell", "-NoProfile", "-Command", WIN_PS], 60)
    try:
        d = json.loads(raw)
    except ValueError:
        return {}
    procs = [(x.get("n", ""), int(x.get("m") or 0)) for x in d.get("procs") or []]
    return {"cpu_pct": d.get("cpu"), "ram_total_gb": round((d.get("ram_total_kb") or 0) / 2**20, 1),
            "ram_free_gb": round((d.get("ram_free_kb") or 0) / 2**20, 1), "procs": procs}  # fmt: skip


def linux_snapshot() -> dict:
    out: dict = {}
    try:
        load1 = float(open("/proc/loadavg").read().split()[0])
        out["cpu_pct"] = round(min(100.0, 100.0 * load1 / (os.cpu_count() or 1)))
        mem = {
            ln.split(":")[0]: int(ln.split()[1])
            for ln in open("/proc/meminfo")
            if ":" in ln
        }
        out["ram_total_gb"] = round(mem.get("MemTotal", 0) / 2**20, 1)
        out["ram_free_gb"] = round(mem.get("MemAvailable", 0) / 2**20, 1)
    except (OSError, ValueError, IndexError):
        pass
    ps = _run(["ps", "-eo", "comm,rss", "--sort=-rss"])
    out["procs"] = [
        (ln.split()[0], int(ln.split()[1]) * 1024)
        for ln in ps.splitlines()[1:41]
        if len(ln.split()) == 2
    ]
    return out


def verdict(snap: dict, gpu: list, disk: list, games: dict, warnings: list) -> dict:
    cpu = snap.get("cpu_pct")
    advice = list(warnings)
    level = "ok"
    if cpu is not None and cpu >= 90:
        level = "full"
        advice.append(
            f"CPU {cpu} %: wait for the running jobs before starting more heavy work (real-time games would lag)"
        )
    elif cpu is not None and cpu >= 70:
        level = "busy"
        advice.append(
            f"CPU {cpu} %: at most one more light job; no real-time game or recording"
        )
    if snap.get("ram_free_gb") is not None and snap["ram_free_gb"] < LOW_RAM_GB:
        level = "full"
        advice.append(f"only {snap['ram_free_gb']} GB RAM free")
    for g in gpu:
        if g["temp_c"] >= HOT_GPU_C:
            advice.append(
                f"GPU at {g['temp_c']} C: let it cool (laptop: hard flat surface, good airflow)"
            )
    for d in disk:
        if d["free_gb"] < LOW_DISK_GB:
            advice.append(
                f"{d['drive']} has only {d['free_gb']} GB free (games and recordings need room)"
            )
    if games.get("StarCraft II", 0) > 6:
        advice.append(
            "more than 6 StarCraft II games at once leaves no room for anything else (prefer --parallel 6)"
        )
    if level == "ok" and not advice:
        advice.append("room for more work")
    return {"level": level, "advice": advice}


def snapshot() -> dict:
    snap = windows_snapshot() if os.name == "nt" else linux_snapshot()
    procs = snap.pop("procs", [])
    games: dict = {}
    warnings = []
    for name, _mem in procs:
        key = name.lower().removesuffix(".exe")
        if key in GAMES:
            games[GAMES[key]] = games.get(GAMES[key], 0) + 1
        if key in WARN_PROCESSES:
            games[key] = games.get(key, 0) + 1
    for key, text in WARN_PROCESSES.items():
        if games.pop(key, 0):
            warnings.append(text)
    gpu = gpus()
    disk = disks()
    top = [{"name": n, "mem_gb": round(m / 2**30, 2)} for n, m in procs[:8]]
    return {"host": platform.node(), "os": platform.platform(), "cpu_threads": os.cpu_count(), **snap, "gpus": gpu,
            "disks": disk, "games_running": games, "top_memory": top,
            "verdict": verdict(snap, gpu, disk, games, warnings)}  # fmt: skip


def main() -> int:
    print(json.dumps(snapshot(), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
