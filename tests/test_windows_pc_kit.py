"""The Windows PC kit stays usable: the read-only PC check runs anywhere and the guide lists its files."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_pc_check_runs_and_reports_the_basics():
    out = subprocess.run(
        [sys.executable, str(ROOT / "devtools" / "windows_pc" / "pc_check.py")],
        capture_output=True, text=True, timeout=120, check=True,
    ).stdout  # fmt: skip
    rep = json.loads(out)
    assert rep["schema"] == "pc-check.v1"
    for key in ("os", "gpus", "disk_free_gb", "tools", "games", "torch_cuda"):
        assert key in rep
    assert set(rep["games"]) >= {
        "starcraft2",
        "rocket_league",
        "dota2",
        "beyond_all_reason",
    }


def test_guide_points_at_every_pc_file_and_keeps_the_rules():
    guide = (ROOT / "docs" / "windows-pc-sessions.md").read_text()
    for f in ("devtools/windows_pc/record_sc2_replays.py", "devtools/windows_pc/setup_pc.ps1",
              "devtools/windows_pc/pc_check.py", "devtools/windows_pc/pc_games.json",
              "devtools/rlbot/botmmo_striker.py", "devtools/dota2/bots/mode_team_roam_generic.lua"):  # fmt: skip
        assert (ROOT / f).exists(), f
    assert "pc_games.json" in guide
    for rule in (
        "never ranked or online matchmaking",
        "Never read game memory",
        "not published",
    ):
        assert rule in guide


def test_game_registry_is_consistent_and_never_publishes_commercial_models():
    reg = json.loads((ROOT / "devtools" / "windows_pc" / "pc_games.json").read_text())
    ids = [g["id"] for g in reg["games"]]
    assert len(ids) == len(set(ids))
    for g in reg["games"]:
        assert g["route"] in reg["routes"], g["id"]
        assert g["allowed"] in reg["allowed_values"], g["id"]
        assert g["detect"], g["id"]
        if g["licence"] != "free_open":
            assert "model" not in g["publish"].lower(), g[
                "id"
            ]  # commercial: results/videos at most
        if g["licence"] == "commercial":
            assert g["publish"] == "never" and g["allowed"] == "observe_only", g["id"]


def test_job_queue_only_accepts_fixed_kinds_and_worker_guide_keeps_rules():
    import importlib.util

    import pytest

    spec = importlib.util.spec_from_file_location(
        "jobs", ROOT / "devtools" / "windows_pc" / "jobs.py"
    )
    jobs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(jobs)
    assert {"pc_check", "record_sc2_replays", "autoteach_train"} <= set(jobs.KINDS)
    with pytest.raises(SystemExit):
        jobs.post(
            "run_shell", {"cmd": "anything"}
        )  # free-form commands are refused before any upload
    worker = (ROOT / "docs" / "windows-pc-worker.md").read_text()
    for rule in (
        "never ranked or online matchmaking",
        "never read game memory",
        "never send input",
        "$0",
    ):
        assert rule in worker


def test_hundred_game_plan_is_complete_and_stays_out_of_the_public_site():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "plan", ROOT / "devtools" / "next_games" / "plan_100.py"
    )
    plan = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plan)
    rows = plan.build()
    assert len(rows) == 100 and len({r["title"] for r in rows}) == 100
    assert {r["where"] for r in rows} <= {"sandbox", "windows"}
    assert {r["status"] for r in rows} <= set(plan.STATUS_ORDER)
    todo = [r for r in rows if r["priority"]]
    first = min(todo, key=lambda r: r["priority"])
    assert first["where"] == "sandbox"  # owner rule: sandbox games first
    assert not (
        ROOT / "docs" / "plan.html"
    ).exists()  # dev page, never on the public site


def test_worker_takes_checks_first_and_pushes_last(monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "jobs", ROOT / "devtools" / "windows_pc" / "jobs.py"
    )
    jobs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(jobs)
    q = [
        {
            "id": "2026-12-23-1a",
            "kind": "sc2_smoke",
            "state": "open",
            "created": "2026-12-23T13:26Z",
        },
        {
            "id": "2026-12-23-2b",
            "kind": "push_results",
            "state": "open",
            "created": "2026-12-23T13:26Z",
        },
        {
            "id": "2026-12-23-3c",
            "kind": "pc_check",
            "state": "open",
            "created": "2026-12-23T13:26Z",
        },
        {
            "id": "2026-12-23-4d",
            "kind": "rm_rf",
            "state": "open",
            "created": "2026-12-23T13:00Z",
        },
    ]
    monkeypatch.setattr(jobs, "_load_all", lambda: q)
    monkeypatch.setattr(jobs, "_save", lambda j, msg: None)
    order = [jobs.next_job("pc")["kind"] for _ in range(3)]
    assert order == ["pc_check", "sc2_smoke", "push_results"]
    assert jobs.next_job("pc") is None  # unknown kinds are never run


def test_sc2_live_refuses_a_changed_bot_and_plans_a_clean_recording(capsys, tmp_path):
    import importlib.util
    import json

    import pytest

    spec = importlib.util.spec_from_file_location(
        "sc2_live", ROOT / "devtools" / "windows_pc" / "sc2_live.py"
    )
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    with pytest.raises(SystemExit, match="refusing to play"):
        live.main(
            [
                "--map",
                "AcropolisLE",
                "--seed",
                "9101",
                "--frozen",
                "0000",
                "--out",
                str(tmp_path),
                "--dry-run",
            ]
        )
    sha = live.bot_sha()
    assert sha.startswith(
        "fac31bd1"
    )  # the bot frozen before its StarCraft II final test
    live.main(
        [
            "--map",
            "AcropolisLE",
            "--seed",
            "9101",
            "--frozen",
            "fac31bd1",
            "--out",
            str(tmp_path),
            "--dry-run",
        ]
    )
    plan = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert plan["name"] == "skyfleet-live-AcropolisLE-terran-hard-s9101"
    cmd = " ".join(plan["ffmpeg"])
    assert (
        "gdigrab" in cmd
        and "-framerate 30" in cmd
        and "title=StarCraft II" in cmd
        and "drawtext" not in cmd
    )


def test_pc_capture_check_accepts_a_clean_capture_and_refuses_bad_ones(tmp_path):
    import importlib.util
    import json
    import shutil
    import subprocess

    import pytest

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    spec = importlib.util.spec_from_file_location(
        "pc_capture", ROOT / "devtools" / "windows_pc" / "pc_capture.py"
    )
    pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc)

    def clip(name, size, fps):
        p = tmp_path / name
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate={fps}",
                        "-t", "1", "-pix_fmt", "yuv420p", str(p)], check=True)  # fmt: skip
        return p

    prov = tmp_path / "game.json"
    prov.write_text(
        json.dumps(
            {
                "bot_sha256": "fac31bd16ee1e56e" + "0" * 48,
                "label": "demonstration",
                "result": "Victory",
            }
        )
    )
    good = pc.manifest("starcraft2", "g1", [clip("g1.mp4", "1280x720", 30), prov])
    assert pc.check_local(good, tmp_path)["ok"]
    small = pc.manifest("starcraft2", "g2", [clip("g2.mp4", "640x360", 30), prov])
    assert "1280x720" in pc.check_local(small, tmp_path)["problems"][0]
    (tmp_path / "g1.mp4").write_bytes(b"changed")  # file differs from its fingerprint
    assert any("sha256" in x for x in pc.check_local(good, tmp_path)["problems"])
    prov.write_text(json.dumps({"bot_sha256": "deadbeef" + "0" * 56}))
    changed_bot = pc.manifest(
        "starcraft2", "g3", [clip("g3.mp4", "1280x720", 30), prov]
    )
    assert any("frozen" in x for x in pc.check_local(changed_bot, tmp_path)["problems"])


def test_worker_reports_from_a_bom_json_file_and_finds_the_windows_kit(
    monkeypatch, tmp_path
):
    """PowerShell writes a BOM and breaks quoted JSON arguments (first PC run, 2026-12-23)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "jobs", ROOT / "devtools" / "windows_pc" / "jobs.py"
    )
    jobs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(jobs)
    result = tmp_path / "result.json"
    result.write_bytes(
        '{"games": 12, "note": "E:\\\\StarCraft II"}'.encode("utf-8-sig")
    )
    assert jobs.read_payload(str(result)) == {"games": 12, "note": "E:\\StarCraft II"}
    q = [{"id": "j1", "kind": "pc_check", "state": "claimed", "created": "x"}]
    saved = []
    monkeypatch.setattr(jobs, "_load_all", lambda: q)
    monkeypatch.setattr(jobs, "_save", lambda j, msg: saved.append((j["state"], msg)))
    monkeypatch.setattr(jobs.sys, "argv", ["jobs.py", "fail-file", "j1", str(result)])
    jobs.main()
    assert saved == [("failed", "job j1 failed")]
    assert q[0]["result"]["reason"] == "see result" and q[0]["result"]["games"] == 12
    for f in ("pc_env.ps1", "install_flightgear.ps1", "sc2_live.py"):
        assert (ROOT / "devtools" / "windows_pc" / f).exists(), f
    worker = (ROOT / "docs" / "windows-pc-worker.md").read_text(encoding="utf-8")
    assert "pc_env.ps1" in worker and "generate_ids" in worker
    setup = (ROOT / "devtools" / "windows_pc" / "setup_pc.ps1").read_text(
        encoding="utf-8"
    )
    assert (
        '"numpy<2"' in setup
    )  # the CUDA torch reinstall must keep the app's numpy pin


def test_python_sources_stay_lf_so_frozen_hashes_match_on_windows():
    """Git for Windows (core.autocrlf=true) checked bots.py out as CRLF: its sha256 no longer matched."""
    rules = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "*.py text eol=lf" in rules
    assert b"\r\n" not in (ROOT / "devtools" / "sc2" / "bots.py").read_bytes()


def test_sc2_live_recorder_waits_for_the_window_and_stops_ffmpeg_cleanly(monkeypatch):
    """First PC run: ffmpeg started before the game window and quit; terminate() left a broken mp4."""
    import importlib.util
    import time

    spec = importlib.util.spec_from_file_location(
        "sc2_live", ROOT / "devtools" / "windows_pc" / "sc2_live.py"
    )
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    started, sent = [], []

    class FakeProc:
        def __init__(self, cmd, stdin=None):
            started.append(cmd)

        def poll(self):
            return None

        def communicate(self, data, timeout=None):
            sent.append(data)

    monkeypatch.setattr(live.subprocess, "Popen", FakeProc)
    seen = iter([False, False, True])
    rec = live.WindowRecorder(
        ["ffmpeg"], "StarCraft II", wait_s=5, finder=lambda t: next(seen, True)
    )
    rec.start()
    for _ in range(40):
        if started:
            break
        time.sleep(0.1)
    rec.stop()
    assert started == [["ffmpeg"]] and sent == [b"q"]  # started late, stopped with 'q'
    never = live.WindowRecorder(["ffmpeg"], "x", wait_s=0.3, finder=lambda t: False)
    never.start()
    time.sleep(0.5)
    never.stop()
    assert started == [["ffmpeg"]]  # no window, no recording


def test_hf_ipv4_wrapper_sets_an_ipv4_client_and_runs_the_script(monkeypatch, tmp_path):
    """Owner's PC: IPv6 to huggingface.co is reset (1/8 ok), IPv4 works; the wrapper forces IPv4."""
    import importlib.util

    pytest = __import__("pytest")
    pytest.importorskip("huggingface_hub")
    pytest.importorskip("httpx")
    spec = importlib.util.spec_from_file_location(
        "hf_ipv4", ROOT / "devtools" / "windows_pc" / "hf_ipv4.py"
    )
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    import huggingface_hub

    seen = []
    monkeypatch.setattr(huggingface_hub, "set_client_factory", seen.append)
    script = tmp_path / "s.py"
    out = tmp_path / "out.txt"
    script.write_text(
        f"import sys; open({str(out)!r}, 'w').write(' '.join(sys.argv[1:]))"
    )
    w.main([str(script), "next", "windows-pc"])
    assert seen == [w.ipv4_client] and out.read_text() == "next windows-pc"
    client = w.ipv4_client()
    try:
        assert client._transport._pool._local_address == "0.0.0.0"
    finally:
        client.close()


def test_training_provenance_measures_memory_without_unix_only_modules(monkeypatch):
    """train_from_sim imported `resource` (Unix only): gpu_train on the Windows PC would crash."""
    import builtins
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "train_from_sim", ROOT / "devtools" / "sim_games" / "train_from_sim.py"
    )
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    real_import = builtins.__import__

    def no_resource(name, *a, **k):
        if name == "resource":
            raise ImportError("Windows has no resource module")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_resource)
    peak = t._peak_rss_mib()
    assert peak is None or peak > 0


def test_sc2_camera_looks_at_fights_then_army_then_base():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "sc2_live", ROOT / "devtools" / "windows_pc" / "sc2_live.py"
    )
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    base = (20.0, 20.0)
    army = [(100.0, 100.0), (102.0, 100.0), (101.0, 103.0)]
    point, why = live.camera_choice(army, [(105.0, 101.0), (300.0, 300.0)], base)
    assert (
        why == "fight" and 100 < point[0] < 106
    )  # the far enemy is not part of the fight
    assert live.camera_choice(army, [(300.0, 300.0)], base)[1] == "army"
    assert live.camera_choice([(22.0, 21.0)], [], base) == (
        base,
        "base",
    )  # army at home: show the base
    assert live.camera_choice([], [], base) == (base, "base")


def test_sc2_live_opens_the_game_window_at_the_recording_size():
    """The game window opened at 1024x768 (4:3): every 16:9 video was upscaled and stretched (first PC run)."""
    import importlib.util

    import pytest

    proc = pytest.importorskip("sc2.sc2process")
    spec = importlib.util.spec_from_file_location(
        "sc2_live", ROOT / "devtools" / "windows_pc" / "sc2_live.py"
    )
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    original = proc.SC2Process.__init__
    try:
        assert live.set_window_size("1920x1080") == (1920, 1080)
        args = proc.SC2Process()._arguments
        assert (args["-windowwidth"], args["-windowheight"]) == ("1920", "1080")
        assert (
            proc.SC2Process(resolution=(800, 600))._arguments["-windowwidth"] == "800"
        )
    finally:
        proc.SC2Process.__init__ = original


def test_sc2_live_fits_the_window_to_the_screen_without_stretching():
    """125 % display scaling (1536x960 logical): a 1920x1080 window was only partly drawn (white beside the game)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "sc2_live", ROOT / "devtools" / "windows_pc" / "sc2_live.py"
    )
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    for size, screen in (
        ("1920x1080", (1536, 960)),
        ("1280x720", (1366, 768)),
        ("1920x1080", (2560, 1440)),
    ):
        w, h = (int(x) for x in live.fit_window(size, screen).split("x"))
        assert w <= screen[0] - 32 and h <= screen[1] - 96
        assert (
            abs(w / h - 16 / 9) < 0.01
        )  # same shape as the video: scaled, never stretched
    assert live.fit_window("1920x1080", (2560, 1440)) == "1920x1080"


def test_zad_windows_runs_the_frozen_harness_with_the_windows_game():
    """0 A.D. on the PC: the frozen zad_fight.py starts /usr/games/pyrogenesis; the wrapper swaps only that path."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "zad_windows", ROOT / "devtools" / "windows_pc" / "zad_windows.py"
    )
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    assert w.harness_sha().startswith(w.FROZEN)  # zad_fight.py itself is never edited
    linux = ["/usr/games/pyrogenesis", "-mod=public", "--rl-interface=127.0.0.1:6020"]
    exe = r"E:\0AD-A26\binaries\system\pyrogenesis.exe"
    assert w.game_cmd(linux, exe, None) == [exe, *linux[1:]]
    assert w.game_cmd(linux, exe, "1280x720")[-4:] == [
        "-conf=windowed:true",
        "-conf=locale:en_US",
        "-xres=1280",
        "-yres=720",
    ]
    cmd = w.desktop_cmd((160, 150, 1600, 900), Path("v.mp4"), 30, "1280x720")
    i = cmd.index("-offset_x")
    assert cmd[i : i + 8] == [
        "-offset_x",
        "160",
        "-offset_y",
        "150",
        "-video_size",
        "1600x900",
        "-i",
        "desktop",
    ]
    assert w.game_cmd(["ffmpeg", "-y"], exe, None) == [
        "ffmpeg",
        "-y",
    ]  # other programs untouched


def test_sc2_camera_does_not_flip_flop():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "sc2_live", ROOT / "devtools" / "windows_pc" / "sc2_live.py"
    )
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    base = (20.0, 20.0)
    army_edge = [
        (36.0, 30.0),
        (37.0, 31.0),
        (35.0, 29.0),
    ]  # ~16-18 tiles from home: between the two thresholds
    assert (
        live.camera_choice(army_edge, [], base)[1] == "base"
    )  # not far enough to start following
    assert (
        live.camera_choice(army_edge, [], base, current="army", held_s=3)[1] == "army"
    )  # keeps following
    near = [(25.0, 22.0), (26.0, 21.0), (24.0, 23.0)]
    assert (
        live.camera_choice(near, [], base, current="army", held_s=3)[1] == "army"
    )  # held at least HOLD_S
    assert live.camera_choice(near, [], base, current="army", held_s=9)[1] == "base"
    assert (
        live.camera_choice(near, [(26.0, 22.0)], base, current="base", held_s=1)[1]
        == "fight"
    )  # fights win


def test_zad_replay_makes_the_logged_fight_replayable_without_changing_its_commands():
    """0 A.D. A26 on the PC: RL never renders, so the fight is filmed from its own replay (handoff 11.1)."""
    import importlib.util
    import json
    import sys

    sys.path.insert(0, str(ROOT / "devtools" / "windows_pc"))
    spec = importlib.util.spec_from_file_location(
        "zad_replay", ROOT / "devtools" / "windows_pc" / "zad_replay.py"
    )
    z = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(z)
    start = {
        "settings": {"Name": "Arcadia", "TriggerScripts": ["scripts/TriggerHelper.js"]},
        "mods": [],
    }
    body = 'turn 0 200\r\nend\r\nturn 1 200\r\ncmd 1 {"type":"walk","entities":[4756,4776],"x":1,"z":2}\r\nend\r\n'
    raw = ("start " + json.dumps(start) + "\r\n" + body).encode()
    patched = z.patch_start_line(raw)
    head, rest = patched.split(b"\r\n", 1)
    s = json.loads(head[len(b"start ") :])
    assert s["settings"]["mapName"] == "Arcadia"  # the loading screen needs it
    assert s["settings"]["TriggerScripts"][-1] == "scripts/" + z.TRIGGER
    assert rest == body.encode()  # every command byte kept
    closed = z.with_closing_turn(patched, 2)
    assert (
        closed.endswith(b"turn 2 200\r\nend\r\nturn 3 200\r\nend\r\n")
        and b"cmd" not in closed[len(patched) :]
    )
    spawns = [
        {"template": "units/a", "owner": 1, "x": 1.04, "z": 2.0},
        {"template": "units/b", "owner": 2, "x": 3.0, "z": 4.0},
    ]
    js = z.trigger_script(spawns)
    assert (
        js.count("{\n  let id") == 2
        and "JumpTo(1.0, 2.0)" in js
        and "BotmmoCount" in js
    )
    assert "BotmmoCount" not in z.trigger_script(
        spawns, count=False
    )  # no on-screen log lines while filming
    assert z.entity_ids(body) == [4756, 4776]


def test_prepare_game_kits_work_before_any_install(tmp_path):
    """Handoff 11.3: Rocket League / Dota 2 / BAR are prepared up to the owner's install + login."""
    import importlib.util
    import math
    import sys

    sys.path.insert(0, str(ROOT / "devtools" / "rlbot" / "v5"))
    import striker_logic as s

    # blue car behind the ball, facing it: full throttle, boost when far, no handbrake
    d = s.decide((0, -3000), math.pi / 2, (0, 0), team=0, boost=50)
    assert (
        d["throttle"] == 1.0
        and d["boost"]
        and not d["handbrake"]
        and abs(d["steer"]) < 0.1
    )
    # ball behind us near our own goal: go back to defend
    assert s.decide((0, 2000), math.pi / 2, (0, -3500), team=0, boost=0)["target"] == (
        0.0,
        -4800.0,
    )
    for f in (
        "bot.py",
        "bot.toml",
        "psyonix_pro.toml",
        "match_1v1_vs_pro.toml",
        "run_match.py",
    ):
        assert (ROOT / "devtools" / "rlbot" / "v5" / f).exists(), f
    match = (ROOT / "devtools" / "rlbot" / "v5" / "match_1v1_vs_pro.toml").read_text(
        encoding="utf-8"
    )
    assert (
        'type = "Psyonix"' in match and "auto_save_replay = true" in match
    )  # RLBot v5 spelling
    spec = importlib.util.spec_from_file_location(
        "prepare_game", ROOT / "devtools" / "windows_pc" / "prepare_game.py"
    )
    pg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pg)
    for game, fn in pg.STATUS.items():
        r = fn()
        assert (
            r["game"] == game and r["owner_steps"]
        )  # always tells the owner what to do next
    out = pg.bar_script(
        tmp_path / "ai.txt", "SomeMap", "rapid://byar:test", "BARb", "SimpleAI"
    )
    text = (tmp_path / "ai.txt").read_text(encoding="utf-8")
    assert (
        out["ais"] == ["BARb", "SimpleAI"]
        and "OnlyLocal=1;" in text
        and "Spectator=1;" in text
    )
    assert text.count("{") == text.count("}")


def test_veloren_watch_truth_comes_from_the_servers_own_clock():
    """Handoff 11.2: no input from us; the server's fast day sets the time, the model only watches."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "veloren_watch", ROOT / "devtools" / "windows_pc" / "veloren_watch.py"
    )
    v = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v)
    assert v.truth_at(0, v.hhmm("05:00"), 4.0) == 300.0
    assert (
        v.truth_at(10, v.hhmm("05:00"), 4.0) == 360.0
    )  # 4-minute day: 6 game minutes per real second
    assert v.truth_at(240, v.hhmm("05:00"), 4.0) == 300.0  # one full day later
    assert (
        v.truth_label(6 * 60 + 20, 30) == "dawn" and v.truth_label(9 * 60, 30) is None
    )
    assert (
        v.truth_label(23 * 60 + 50, 45) == "night"
    )  # 00:30 is reached across midnight
    ron = "    world_seed: 130626853,\n    day_length: 30.0,\n        start_time: 32400.0,\n"
    out = v.edit_settings(ron, 9091, 4.0, 18000)
    assert (
        "world_seed: 9091" in out
        and "day_length: 4.0" in out
        and "start_time: 18000.0" in out
    )


def test_0ad_capture_is_checked_against_the_frozen_fight_harness():
    import pc_capture

    assert pc_capture.FROZEN["0ad"] == "71ba5090"


def test_sc2_live_refuses_to_film_another_window_called_starcraft_ii():
    """A leftover BlizzardError.exe dialog titled 'StarCraft II' was filmed for a whole game (owner's PC)."""
    src = (ROOT / "devtools" / "windows_pc" / "sc2_live.py").read_text(encoding="utf-8")
    assert (
        "def title_owners" in src
        and "sc2_x64.exe" in src
        and "another window is titled" in src
    )


def test_fg_windows_runs_the_play_package_with_the_windows_flightgear():
    """fg_capture: flightgear_play.py stays unchanged; only the Linux launch is swapped."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "fg_windows", ROOT / "devtools" / "windows_pc" / "fg_windows.py"
    )
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    linux = [
        "dbus-run-session",
        "--",
        "/usr/games/fgfs",
        "--launcher=false",
        "--geometry=800x450",
        "--airport=KSFO",
    ]
    cmd = w.fg_cmd(linux, r"E:\FG\bin\fgfs.exe", r"E:\FG\data", "1280x720", r"E:\TS")
    assert cmd[0] == r"E:\FG\bin\fgfs.exe" and "dbus-run-session" not in cmd
    assert "--geometry=1280x720" in cmd and "--airport=KSFO" in cmd
    assert cmd[-2:] == [r"--fg-root=E:\FG\data", r"--terrasync-dir=E:\TS"]


def test_zad_replay_camera_follows_our_soldiers_and_hides_the_cursor():
    """Studio feedback on the first 0 A.D. film: camera on empty ground while the armies marched, cursor visible."""
    import importlib.util
    import sys

    sys.path.insert(0, str(ROOT / "devtools" / "windows_pc"))
    spec = importlib.util.spec_from_file_location(
        "zad_replay", ROOT / "devtools" / "windows_pc" / "zad_replay.py"
    )
    z = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(z)
    body = 'cmd 1 {"type":"walk","entities":[1,2],"x":1}\ncmd 2 {"type":"attack","entities":[7],"target":1}\n'
    assert z.entity_ids(body, player=1) == [1, 2] and z.entity_ids(body) == [1, 2, 7]
    assert "g_BotmmoLastMove" in z.camera_script([1, 2])  # re-centred once a second
    import zad_windows as zw

    assert "-draw_mouse" in zw.desktop_cmd(
        (0, 0, 1600, 900), Path("v.mp4"), 30, "1280x720"
    )


def test_new_games_are_installed_on_the_games_drive():
    """Owner, 2026-12-23: new games go on E: (more space); the owner's steps say so and a C: install is flagged."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "prepare_game", ROOT / "devtools" / "windows_pc" / "prepare_game.py"
    )
    pg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pg)
    for game, fn in pg.STATUS.items():
        steps = " ".join(fn()["owner_steps"])
        if not fn()["ready"].get(f"{game}_installed") and game != "beyond_all_reason":
            assert "E:" in steps, game
    assert (
        "E:" in " ".join(pg.status_beyond_all_reason()["owner_steps"])
        or pg.bar_folder()
    )
    assert "note" in pg.with_drive_note(
        {}, "C:/Games/X"
    ) and "note" not in pg.with_drive_note({}, "E:/Games/X")


def test_bar_match_writes_offline_scripts_and_reads_the_winner(tmp_path):
    """Beyond All Reason on the PC: offline AI-vs-AI scripts, winner from our widget's log line."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "bar_match", ROOT / "devtools" / "bar" / "bar_match.py"
    )
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    s = b.write_script(tmp_path / "s.txt", map_name="M", game="G", seed=7, ai0="BARb", ai1="BARb", speed=20,
                       profile0="botmmo").read_text(encoding="utf-8")  # fmt: skip
    assert (
        "OnlyLocal=1;" in s
        and "Spectator=1;" in s
        and "FixedRNGSeed=7;" in s
        and "botmmo=1;" in s
    )
    assert (
        "profile=botmmo;" in s
        and s.count("profile=") == 1
        and s.count("{") == s.count("}")
    )
    log = "x\n[t=1][f=31676] BOTMMO gameover frame=31676 winners=0\n"
    assert b.parse_result(log) == {
        "over": True,
        "frame": 31676,
        "game_minutes": 17.6,
        "winners": [0],
    }
    assert b.parse_result("no end")["over"] is False and b.parse_seeds("1-3,7") == [
        1,
        2,
        3,
        7,
    ]
    lua = (ROOT / "devtools" / "bar" / "widgets" / "botmmo_fast_match.lua").read_text(
        encoding="utf-8"
    )
    assert (
        'mo.botmmo or ""' in lua and "RemoveWidget" in lua
    )  # inactive in normal games


def test_bar_match_judges_mirror_matches_by_team():
    """BARb vs BARb: the winner's name cannot tell the sides apart, the team number can (bug found in the baseline)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "bar_match", ROOT / "devtools" / "bar" / "bar_match.py"
    )
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    names = ["BARb", "BARb"]
    assert b.side_result([1], False, names)["a_won"] is False  # A was team 0
    assert b.side_result([1], True, names)["a_won"] is True  # swapped: A was team 1
    assert b.side_result([], False, names)["a_won"] is None


def test_botmmo_profile_reads_barb_configs_and_changes_existing_settings_only():
    """Our BAR bot = BARb's dev profile + our overrides; the repo keeps only our changes."""
    import importlib.util
    import json

    import pytest

    spec = importlib.util.spec_from_file_location(
        "botmmo_profile", ROOT / "devtools" / "bar" / "botmmo_profile.py"
    )
    p = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(p)
    text = '{\n // comment\n "a": {"b": [1, 2,], "url": "http://x"}, /* block */ "c": 3,\n}'
    doc = json.loads(p.strip_comments(text))
    assert doc == {
        "a": {"b": [1, 2], "url": "http://x"},
        "c": 3,
    }  # "//" inside a string is kept
    p.set_path(doc, "a.b", [5])
    assert doc["a"]["b"] == [5]
    with pytest.raises(KeyError):
        p.set_path(doc, "a.new_key", 1)  # overrides never invent settings
    assert (
        json.loads(
            (ROOT / "devtools" / "bar" / "profiles" / "botmmo.json").read_text(
                encoding="utf-8"
            )
        )
        == {}
    )


def test_system_health_reports_load_and_a_verdict():
    """Owner, 2026-12-24: check a machine's load before starting more heavy work (MCP tool system_health)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "health", ROOT / "devtools" / "windows_pc" / "health.py"
    )
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    snap = h.snapshot()
    for key in (
        "cpu_threads",
        "disks",
        "gpus",
        "games_running",
        "top_memory",
        "verdict",
    ):
        assert key in snap, key
    assert (
        snap["verdict"]["level"] in ("ok", "busy", "full") and snap["verdict"]["advice"]
    )
    full = h.verdict(
        {"cpu_pct": 99, "ram_free_gb": 28}, [], [], {"StarCraft II": 8}, []
    )
    assert full["level"] == "full" and any(
        "6 StarCraft II" in x for x in full["advice"]
    )
    assert (
        h.verdict({"cpu_pct": 75, "ram_free_gb": 30}, [], [], {}, [])["level"] == "busy"
    )
    assert (
        h.verdict({"cpu_pct": 10, "ram_free_gb": 4}, [], [], {}, [])["level"] == "full"
    )  # low memory
    server = (ROOT / "devtools" / "claude_connector" / "server.py").read_text(
        encoding="utf-8"
    )
    assert '"system_health"' in server


def test_game_record_films_only_the_game_window_by_default():
    """Owner, 2026-12-24: tutorial videos hold only the game, never the desktop (Windows Graphics Capture)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "game_record", ROOT / "devtools" / "windows_pc" / "game_record.py"
    )
    gr = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "devtools" / "windows_pc"))
    spec.loader.exec_module(gr)
    cmd = " ".join(
        gr.window_cmd("(?i)dota2\\.exe", True, ROOT / "x.mp4", 30, "1280x720", 60)
    )
    assert (
        "gfxcapture=window_exe=" in cmd
        and "capture_cursor=0" in cmd
        and "gdigrab" not in cmd
    )
    src = (ROOT / "devtools" / "windows_pc" / "game_record.py").read_text(
        encoding="utf-8"
    )
    assert 'default="window"' in src


def test_bar_match_treats_an_ai_compile_error_as_a_broken_setup_not_a_loss():
    """A BARb profile copied outside the game package compiled against older shared scripts (no Side::LEGION), did
    nothing and 'lost' in seconds (PC, 2026-12-24). Such a match is an error, never a result."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "bar_match", ROOT / "devtools" / "bar" / "bar_match.py"
    )
    bm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bm)
    log = (
        "Skirmish AI <BARbarIAn-stable>: E:/x/script/game-hard/init.as (20, 3) : ERR  : No matching symbol 'Side::LEGION'\n"
        "Skirmish AI <BARbarIAn-stable>: Script: Fix compilation errors!\n"
        "BOTMMO gameover frame=145 winners=1\n"
    )
    res = bm.parse_result(log)
    assert (
        res["over"] is False
        and res["error"] == "AI script failed to compile"
        and res["ai_errors"]
    )
    assert bm.parse_result("BOTMMO gameover frame=9000 winners=0")["winners"] == [0]
    spec2 = importlib.util.spec_from_file_location(
        "egp", ROOT / "devtools" / "bar" / "extract_game_profiles.py"
    )
    egp = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(egp)
    assert egp.SHARED.sub(
        lambda m: f'#include "{m.group(1)}game-common/{m.group(2)}.as"',
        '#include "../../unit.as"',
    ) == ('#include "../../game-common/unit.as"')


def test_rocket_league_is_found_on_every_games_drive():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "prepare_game", ROOT / "devtools" / "windows_pc" / "prepare_game.py"
    )
    pg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pg)
    folders = [str(p).replace("\\", "/").lower() for p in pg.rocket_league_folders()]
    assert any(f.startswith("h:/epic games/rocketleague") for f in folders)
    assert any(f.startswith("e:/epic games/rocketleague") for f in folders)


def test_files_frozen_by_hash_stay_lf_on_windows():
    """A Windows checkout (core.autocrlf=true) must not change bytes of anything frozen by sha256."""
    import subprocess

    for path in ("devtools/sc2/bots.py", "devtools/bar/profiles/botmmo.json", "devtools/dota2/bots/mode_retreat_generic.lua",
                 "devtools/pc_control/keymaps/veloren.json"):  # fmt: skip
        out = subprocess.run(
            ["git", "check-attr", "eol", path], capture_output=True, text=True, cwd=ROOT
        ).stdout
        assert out.strip().endswith("eol: lf"), out


def test_bar_slots_give_each_match_its_own_write_folder_but_read_bar_data():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "bar_match", ROOT / "devtools" / "bar" / "bar_match.py"
    )
    bm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bm)
    import os

    env = bm.slot_env(Path("E:/Beyond-All-Reason/data"), Path("E:/slots/1"))
    # first entry is BAR's data folder (on Linux "E:/..." itself contains the ":" separator, so no split)
    sep, data = (
        (";" if os.name == "nt" else ":"),
        str(Path("E:/Beyond-All-Reason/data")),
    )
    assert env["SPRING_DATADIR"] == data or env["SPRING_DATADIR"].startswith(data + sep)
    spec2 = importlib.util.spec_from_file_location(
        "tune_parallel", ROOT / "devtools" / "bar" / "tune_parallel.py"
    )
    tp = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(tp)

    class A:
        map, seeds, speed, timeout, out = (
            "Comet Catcher Redux",
            "1-5",
            20,
            2400,
            "E:/r3",
        )

    cmd = tp.match_cmd("botmmo-x", A)
    assert (
        cmd[cmd.index("--slot") + 1].replace("\\", "/").endswith("r3/slots/botmmo-x")
        and "--swap" in cmd
    )
    assert tp.hs_seeds("1-5") == [1, 2, 3, 4, 5]


def test_rocket_league_series_swaps_sides_and_reads_the_score_from_the_packet():
    import importlib.util

    try:
        import tomllib  # Python 3.11+
    except ImportError:  # CI also runs 3.9 / 3.10
        tomllib = pytest.importorskip("tomli")
    from types import SimpleNamespace as NS

    spec = importlib.util.spec_from_file_location(
        "rl_series", ROOT / "devtools" / "rlbot" / "v5" / "series.py"
    )
    s = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(s)
    blue = tomllib.loads(s.match_toml("bot.toml", "psyonix_pro.toml", "Stadium_P", 0))
    orange = tomllib.loads(s.match_toml("bot.toml", "psyonix_pro.toml", "Stadium_P", 1))
    assert blue["cars"][0]["config_file"].endswith("bot.toml")
    assert blue["cars"][0]["type"] == "RLBot"  # RLBot v5 spells the types capitalised
    assert (
        orange["cars"][0]["type"] == "Psyonix" and orange["cars"][0]["skill"] == "Pro"
    )
    assert orange["cars"][1]["config_file"].endswith("bot.toml")
    assert (
        blue["match"]["auto_save_replay"]
        and blue["mutators"]["match_length"] == "FiveMinutes"
    )
    packet = NS(teams=[NS(team_index=0, score=1), NS(team_index=1, score=3)],
                match_info=NS(is_overtime=False, seconds_elapsed=301.2))  # fmt: skip
    row = s.result_row(packet, 1, {"match": 2})
    assert (row["goals_for"], row["goals_against"], row["won"], row["winner"]) == (
        3,
        1,
        True,
        "A",
    )


def test_config_json_that_must_be_committed_is_not_hidden_by_gitignore():
    """.gitignore ignores *.json; profiles, policy and key maps were silently left out of commits until excepted."""
    import subprocess

    for path in ("devtools/bar/profiles/botmmo.json", "devtools/bar/profiles/candidates/c1-attack-early.json",
                 "devtools/pc_control/policy.json", "devtools/pc_control/recipes.json",
                 "devtools/pc_control/keymaps/veloren.json"):  # fmt: skip
        ignored = (
            subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode
            == 0
        )
        assert not ignored, f"{path} is hidden by .gitignore"


@pytest.mark.parametrize(
    "code,data,ok", [(0, b"video", True), (1, b"video", False), (0, b"", False)]
)
def test_game_record_reports_a_broken_recording(tmp_path, monkeypatch, code, data, ok):
    """A file is there even when ffmpeg failed: that is no recording."""
    import importlib.util
    import types

    spec = importlib.util.spec_from_file_location(
        "game_record_f", ROOT / "devtools" / "windows_pc" / "game_record.py"
    )
    gr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gr)
    out = tmp_path / "a.mp4"

    def popen(*_a, **_k):
        out.write_bytes(data)
        return types.SimpleNamespace(
            wait=lambda timeout: code, poll=lambda: code, returncode=code
        )

    monkeypatch.setattr(gr.subprocess, "Popen", popen)
    args = ["--title", "x", "--exe", "x.exe", "--seconds", "1", "--out", str(out)]
    assert (gr.main(args) == 0) == ok
    assert json.loads(out.with_suffix(".json").read_text())["usable"] is ok


def test_game_record_high_quality_uses_the_graphics_card():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "game_record_q", ROOT / "devtools" / "windows_pc" / "game_record.py"
    )
    gr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gr)
    cmd = gr.window_cmd(
        "(?i)GenshinImpact\\.exe", True, ROOT / "x.mp4", 60, "1920x1080", 10, "high"
    )
    assert "h264_nvenc" in cmd and "-cq" in cmd and cmd[cmd.index("-r") + 1] == "60"
    assert "libx264" in gr.window_cmd("t", False, ROOT / "x.mp4", 30, "1280x720", 10)
