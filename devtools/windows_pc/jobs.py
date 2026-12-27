"""Job queue between the command center (cloud sandbox session) and worker sessions on the owner's PC.

The queue lives in the private HF dataset ruslanmv/bot-mmorpg-ai-handoff under jobs/<id>.json.
Command center:  jobs.py post <kind> '<json params>'     jobs.py list
Worker (PC):     jobs.py next   -> claims the oldest open job it can run, prints it
                 jobs.py done <id> '<json result>'   |   jobs.py fail <id> "reason"
                 jobs.py done-file <id> result.json  |   jobs.py fail-file <id> result.json
                 (use the -file forms in PowerShell: it breaks quoted JSON arguments)
Workers run ONLY the kinds in KINDS (fixed scripts in this repo), never free-form commands from
the queue, and always under CLAUDE.md's rules. Needs HF_TOKEN (on Windows also read from the user
environment). Used on the owner's PC since 2026-12-23 (docs/windows-pc-worker.md).
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import tempfile
import uuid

DATASET = "ruslanmv/bot-mmorpg-ai-handoff"
# kind -> what the worker runs (from the repo root on the PC, inside .venv)
KINDS = {
    "pc_check": "python devtools/windows_pc/pc_check.py",
    "git_pull": "git pull --ff-only origin ultimate",
    "record_sc2_replays": "python devtools/windows_pc/record_sc2_replays.py <params.replays> --out <params.out>",
    "rlbot_matches": "run RLBot matches per docs/pc-game-runbooks.md with devtools/rlbot (params: opponent, arena, count, phase)",
    "dota_lobby": "copy devtools/dota2/bots into the Dota 2 vscripts/bots folder; the owner starts the local lobby",
    "app_capture_session": "BOT-MMORPG app: window capture + recording for params.game (pc_games.json rules apply)",
    "autoteach_train": "BOT-MMORPG app: AutoTeach plan for params.dataset; start only after the owner approves the plan",
    "sc2_smoke": "python devtools/sc2/duel.py --maps <params.map> --races <params.race> --difficulty Easy --out <params.out> (real game window; one game)",
    "sc2_matches": "python devtools/sc2/duel.py --maps <params.maps> --races <params.races> --difficulty <params.difficulty> --out <params.out>; refuse unless sha256(devtools/sc2/bots.py) starts with params.frozen",
    "sc2_live_record": "(hide the mouse cursor: park it off-screen or record with -draw_mouse 0) set SC2PATH; .dev-data/sims/venv-sc2 python devtools/windows_pc/sc2_live.py --map <params.map> --race <params.race> --difficulty <params.difficulty> --seed <params.seed> --frozen <params.frozen> --out <params.out> (realtime game + live 30 fps window recording; needs ffmpeg)",
    "gpu_train": "python devtools/sim_games/train_from_sim.py (or stk_pilot.py train) on params.recording from the handoff dataset, with CUDA; return the bundle + log",
    # installs the owner approved in chat (2026-12-23: "yes install ffmpeg and flightgear"); free software only
    "install_ffmpeg": "winget install --id Gyan.FFmpeg -e (then check: ffmpeg -version)",
    "install_flightgear": "FlightGear's official Windows installer from https://www.flightgear.org/download/ (2020.3 LTS if offered, else the latest release; install on E:), then report the version and install path",
    "sc2_commander_data": "set SC2PATH; .dev-data/sims/venv-sc2 python devtools/sc2/commander/gen_data.py --out <params.out> --seed <params.seed> --difficulties <params.difficulties> --parallel <params.parallel> (imitation data on training maps only; then upload the out folder to the handoff dataset under sc2-commander/<params.name>/)",
    # owner approved in chat (2026-12-23: "yes install 0 A.D. and Veloren"); free, open-source games, installed on E:
    "install_0ad": "0 A.D.'s official Windows installer from https://play0ad.com/download/ (Release 26 if offered, as the sandbox's tests; else the latest), on E:; report version + path",
    "install_veloren": "Veloren via its official launcher Airshipper from https://veloren.net/download/ (latest weekly or nightly), on E:; report version + path",
    "zad_capture": "0 A.D. with graphics: re-run ONE logged final-test fight twice (params.seed, policy focus_retreat, devtools/sim_games/zad_fight.py settings); only if both runs match the log, film it (game window, 1280x720, 30 fps, no overlay) with a provenance json; else report the mismatch",
    "veloren_capture": "Veloren: a NEW world (params.seed, never used in training or the fresh test), free camera, time set to dawn / noon / dusk / night ~15 s each, chat hidden, 1280x720 30 fps, presentation-capture.v1 json + per-frame events from autoteach-veloren-time",
    # owner, 2026-12-23: "use the GPU PC: 0 A.D. and Veloren filming, prepare Rocket League, Dota 2, Beyond All Reason"
    "zad_replay_capture": "0 A.D.: re-run the logged fight (params.seed) headless with zad_fight.py, record every command it sends + the "
    "spawns, write a 0 A.D. replay (commands.txt + a user-mod trigger script for the spawns), check the replay ends like the "
    "log, then play it with pyrogenesis -replay-visual and film it (docs/windows-pc-starcraft-handoff.md section 11)",
    "veloren_watch_capture": "Veloren: start veloren-server-cli on a NEW world (params.seed), server sets the time of day; the OWNER "
    "joins and moves by hand (we send no input); we record the window and label each frame with autoteach-veloren-time "
    "(section 11)",
    "fg_capture": "FlightGear HD: play the published pilot (ruslanmv/autoteach-flightgear-play, frozen bundle) on the Windows "
    "FlightGear (swap fgfs for the installed fgfs.exe, like zad_windows.py does for 0 A.D.; telnet/props as fg_run.py), a NEW "
    "airport/seed (params), window 1920x1080 or 1280x720, 30 fps, with per-frame events (bank, stick, AI label) + "
    "presentation-capture.v1 json; the flight must reproduce the package's behaviour (report its own numbers)",
    "prepare_game": "params.game in rocket_league / dota2 / beyond_all_reason: get everything ready up to the owner's install "
    "and login (venvs, bot files, scripts, folders, a dry run without the game); install nothing, log in nowhere; report "
    "the exact steps left for the owner (section 11)",
    "sc2_commander_check": "set SC2PATH; PY=.dev-data/sims/venv-sc2/Scripts/python bash devtools/sc2/commander/check_vs_teacher.sh <params.model> <params.difficulty> <params.out> (Commander vs the Skyfleet teacher on the same 6 seeds, TRAINING maps only; design check, not a final; at most 6 SC2 games at once)",
    "sc2_commander_final": "set SC2PATH; .dev-data/sims/venv-sc2 python devtools/sc2/commander/final.py --model <params.model> --frozen <params.frozen> --out <params.out> --parallel <params.parallel> (Commander L2 FINAL, run ONCE: final maps x 3 races x Harder/VeryHard x 2 + the teacher on the same games; rule in docs/starcraft2-task.md; SC2 pinned to the NVIDIA GPU; commit final.jsonl + verdict.json to docs/starcraft2-results/commander-l2/ via push_results)",
    "sc2_improve": "set SC2PATH; .dev-data/sims/venv-sc2 python devtools/sc2/commander/improve.py --start <params.start> --data "
    "<params.data> --out <params.out> --rounds <params.rounds> --games <params.games> --difficulties <params.difficulties> "
    "--parallel <params.parallel> (StarCraft II Commander P5, expert iteration on training maps; resumable per round; report "
    "improve.jsonl, upload the champion folder to the handoff dataset sc2-commander/models/<params.name>/, then backup_models)",
    "elgato_check": "python devtools/windows_pc/mission_watch.py check, then the same with shot (the card is found by name, never the webcam; "
    "first ask the owner to close Elgato's own app. Report size, fps, black or frozen picture, and look at the screenshot "
    "yourself: say in words what it shows and if the colours look right. The picture stays on the PC)",
    "card_picture": "python devtools/windows_pc/mission_watch.py shot, look at the picture yourself, then python "
    "devtools/windows_pc/hf_ipv4.py devtools/windows_pc/card_picture.py send <its file> (shows the command center the console's "
    "screen; private dataset only. Do not send it if a chat, a password, a code or a payment page is on the screen)",
    "mission_watch": "python devtools/windows_pc/mission_watch.py read --model <params.model> --minutes "
    "<params.minutes> (the OWNER plays on the PS5; a vision model already on this PC reads the missions; watch only; pictures "
    "stay on the PC; report the numbers and 5 examples in words, upload no pictures)",
    "backup_models": "python devtools/windows_pc/hf_ipv4.py devtools/backup_models.py backup --host windows-pc (every trained model on the PC to the PRIVATE dataset ruslanmv/bot-mmorpg-ai-backups; run after every training job)",
    "upload_capture": "python devtools/windows_pc/pc_capture.py upload --game <params.game> --name <params.name> --job <job id> <the capture's .mp4 + .json (+ .events.jsonl)>; big files go to the private handoff dataset, never public",
    "push_results": "commit result files to a branch pc/<job-id> from ultimate and push (never master/main)",
}


def _user_env(name: str) -> str | None:
    """A Windows *user* environment variable set after this shell started (HKCU\\Environment), else None."""
    try:
        import winreg
    except ImportError:  # not Windows
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return winreg.QueryValueEx(k, name)[0] or None
    except OSError:
        return None


def _api():
    import os

    # On the owner's PC the token is set once as a user variable; a session started before that
    # does not see it in os.environ (first run, 2026-12-23). Never print it.
    if not os.environ.get("HF_TOKEN") and _user_env("HF_TOKEN"):
        os.environ["HF_TOKEN"] = _user_env("HF_TOKEN")
    from huggingface_hub import HfApi

    return HfApi()


def read_payload(path: str) -> dict:
    """A job result from a JSON file (PowerShell writes a BOM and mangles quotes in JSON arguments)."""
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def _load_all() -> list[dict]:
    from huggingface_hub import hf_hub_download

    api = _api()
    files = [
        f
        for f in api.list_repo_files(DATASET, repo_type="dataset")
        if f.startswith("jobs/")
    ]
    jobs = []
    for f in sorted(files):
        p = hf_hub_download(DATASET, f, repo_type="dataset", force_download=True)
        jobs.append(json.load(open(p)))
    return sorted(jobs, key=lambda j: j["created"])


def _save(job: dict, msg: str) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(job, f, indent=1)
    _api().upload_file(path_or_fileobj=f.name, path_in_repo=f"jobs/{job['id']}.json", repo_id=DATASET,
                       repo_type="dataset", commit_message=msg)  # fmt: skip


def post(kind: str, params: dict) -> dict:
    if kind not in KINDS:
        raise SystemExit(f"unknown kind {kind}; allowed: {', '.join(KINDS)}")
    job = {"id": f"{_now()[:10]}-{uuid.uuid4().hex[:6]}", "kind": kind, "params": params, "state": "open",
           "created": _now(), "from": "command-center", "runs": KINDS[kind]}  # fmt: skip
    _save(job, f"job {job['id']} posted: {kind}")
    return job


# checks first, pushing results last; otherwise oldest first
FIRST = {
    "install_0ad": 8,
    "install_veloren": 8,
    "pc_check": 0,
    "git_pull": 1,
    "install_ffmpeg": 2,
    "install_flightgear": 3,
    "push_results": 9,
}


def next_job(worker: str) -> dict | None:
    jobs = sorted(
        _load_all(),
        key=lambda j: (FIRST.get(j["kind"], 5), j.get("created", ""), j["id"]),
    )
    for j in jobs:
        if j["state"] == "open" and j["kind"] in KINDS:
            j.update(state="claimed", worker=worker, claimed=_now())
            _save(j, f"job {j['id']} claimed by {worker}")
            return j
    return None


def finish(job_id: str, state: str, payload) -> dict:
    j = next(x for x in _load_all() if x["id"] == job_id)
    j.update(state=state, finished=_now(), result=payload)
    _save(j, f"job {job_id} {state}")
    return j


def main() -> None:
    a = sys.argv[1:]
    if not a:
        raise SystemExit(__doc__)
    if a[0] == "post":
        print(json.dumps(post(a[1], json.loads(a[2]) if len(a) > 2 else {})))
    elif a[0] == "list":
        for j in _load_all():
            print(f"{j['id']}  {j['state']:8}  {j['kind']:20}  {j.get('worker', '')}")
    elif a[0] == "next":
        print(json.dumps(next_job(a[1] if len(a) > 1 else "windows-pc")))
    elif a[0] in ("done", "fail"):
        payload = json.loads(a[2]) if a[0] == "done" else {"reason": a[2]}
        print(json.dumps(finish(a[1], "done" if a[0] == "done" else "failed", payload)))
    elif a[0] in (
        "done-file",
        "fail-file",
    ):  # jobs.py done-file <id> result.json  (best on Windows)
        payload = read_payload(a[2])
        if a[0] == "fail-file":
            payload.setdefault("reason", "see result")
        state = "done" if a[0] == "done-file" else "failed"
        print(json.dumps(finish(a[1], state, payload))[:600])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
