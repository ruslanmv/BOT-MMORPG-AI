"""Teach it to play (CarRacing): recording, play-test rule, own-model ▶ Play, routes and UI (docs/teach-to-play.md).

A tiny fake CarRacing (a straight track, simple car physics) stands in for gymnasium so this runs in CI."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay import teach_play as tp
from bot_mmorpg.plugins.gameplay.adapter import Observation

ROOT = Path(__file__).resolve().parents[1]


class _Hull:
    def __init__(self):
        self.position = [0.0, 0.0]
        self.linearVelocity = (0.0, 0.0)

    def GetWorldVector(self, v):  # facing +y
        return (0.0, 1.0)


class FakeCarRacing:
    """Enough of the adapter + env.unwrapped for the teacher and the ControlLoop."""

    game_id = "carracing"

    def __init__(self):
        track = [(0.0, 0.0, 3.0 * np.sin(k / 6.0), float(k)) for k in range(200)]
        self.env = SimpleNamespace(
            unwrapped=SimpleNamespace(track=track, car=SimpleNamespace(hull=_Hull()))
        )
        self.steps, self.done, self.stopped = 0, False, False
        self.rng = np.random.default_rng(0)

    def reset(self, seed, challenge):
        self.steps, self.done = 0, False
        self.rng = np.random.default_rng(seed)
        self.env.unwrapped.car.hull.position = [0.0, 0.0]
        return self.observe()

    def observe(self):
        img = self.rng.integers(
            0, 255, (96, 96, 3), dtype=np.uint8
        )  # every picture different
        return Observation(self.steps, time.monotonic(), img[:84], {"speed": 20.0})

    def allowed_actions(self):
        from bot_mmorpg.plugins.gameplay.adapter import ActionSpec

        return [
            ActionSpec("steer", -1, 1),
            ActionSpec("gas", 0, 1),
            ActionSpec("brake", 0, 1),
        ]

    def step(self, action):
        h = self.env.unwrapped.car.hull
        h.position = [h.position[0] + 0.3 * action["steer"], h.position[1] + 1.0]
        self.steps += 1
        self.done = self.steps >= 60

    def status(self):
        return {
            "done": self.done,
            "progress": round(self.steps / 100, 4),
            "steps": self.steps,
            "grass_share": 0.0,
        }

    def evaluator_truth(self):
        return {}

    def stop(self):
        self.stopped = True


def _wait(t):
    for _ in range(200):
        if not t.busy():
            return t.status()
        time.sleep(0.05)
    raise AssertionError("still busy")


def test_teach_records_a_dataset_the_runner_can_read(tmp_path):
    from bot_mmorpg.plugins.ai_training import dataset as ds

    t = tp.TeachPlay(tmp_path, adapter_factory=FakeCarRacing, steps=60)
    st = t.start_record("quick")
    assert st["phase"] == "recording" and st["total"] == tp.EFFORT_TRACKS["quick"]
    st = _wait(t)
    assert st["phase"] == "recorded", st
    rep = ds.inspect_dataset(tmp_path / "premium" / "datasets", st["dataset_id"])
    assert rep["ok"] and rep["frames"] == st["frames"] > 0
    assert set(rep["provenance"]) == {
        "teacher_simulator"
    }  # labels come from the simulator's teacher
    assert list(rep["class_counts"]) == tp.CLASSES and rep["frame_shape"] == [84, 96, 3]
    sel = st["selection"]  # sent unchanged to the existing /premium/plan
    assert sel["dataset_id"] == st["dataset_id"] and sel["teacher_route"] == "none"
    assert sel["effort"] == "quick" and sel["task_id"] == "scene_recognition"


def test_plan_for_the_recording_uses_the_normal_hash_checked_plan(tmp_path):
    from bot_mmorpg.plugins.ai_training.advisor import propose_plan

    t = tp.TeachPlay(tmp_path, adapter_factory=FakeCarRacing, steps=40)
    t.start_record("quick")
    st = _wait(t)
    p = propose_plan(st["selection"]).validate()
    assert p.dataset_id == st["dataset_id"] and len(p.plan_hash) == 64


def test_play_test_rule_is_the_pre_declared_g05_rule():
    straight = {"progress": 0.08, "grass": 0.7}
    assert tp.verdict({"progress": 0.58, "grass": 0.0}, straight) == "PASS"
    assert (
        tp.verdict({"progress": 0.30, "grass": 0.0}, straight) == "FAIL"
    )  # under 0.40
    assert (
        tp.verdict({"progress": 0.58, "grass": 0.30}, straight) == "FAIL"
    )  # too much grass
    assert (
        tp.verdict({"progress": 0.45, "grass": 0.0}, {"progress": 0.30, "grass": 0.0})
        == "FAIL"
    )  # not +0.25
    assert [tp.steer_bin(s) for s in (-0.9, -0.3, 0.0, 0.3, 0.9)] == tp.CLASSES


def _own_model(root: Path, job: str, verdict: str) -> Path:
    b = root / "premium" / "runs" / job / "bundle"
    b.mkdir(parents=True)
    man = tp.play_manifest(
        job,
        {
            "student": {"progress": 0.6, "grass": 0.0},
            "straight": {"progress": 0.1, "grass": 0.7},
        },
        verdict,
    )
    (b / "play_manifest.json").write_text(json.dumps(man))
    return b


def test_only_own_models_that_passed_join_play(tmp_path, monkeypatch):
    from bot_mmorpg.plugins.gameplay import packages
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    _own_model(tmp_path, "job_pass", "PASS")
    _own_model(tmp_path, "job_fail", "FAIL")
    monkeypatch.setitem(
        packages.PLAYERS,
        "carracing",
        (lambda: (True, ""), packages.PLAYERS["carracing"][1]),
    )
    mgr = PlayManager(tmp_path)
    rows = {r["job_id"]: r for r in packages.register_mine(mgr, tmp_path)}
    assert rows["job_pass"]["playable"] and not rows["job_fail"]["playable"]
    assert rows["job_fail"]["reason"] == "its play test did not pass"
    ids = {p["policy_id"] for p in mgr.policies()}
    assert ids == {"mine:job_pass"}
    man = json.loads(
        (tmp_path / "premium/runs/job_pass/bundle/play_manifest.json").read_text()
    )
    assert (
        man["origin"] == "mine"
        and man["kind"] == "runnable"
        and man["schema"] == "play-package.v1"
    )
    # downloaded packages still need the approved list: an own manifest in the store folder is ignored there
    assert packages.scan(tmp_path) == []


def test_own_models_need_the_game_installed(tmp_path, monkeypatch):
    from bot_mmorpg.plugins.gameplay import packages
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    _own_model(tmp_path, "job_pass", "PASS")
    monkeypatch.setitem(
        packages.PLAYERS,
        "carracing",
        (lambda: (False, packages.GET_FIRST), packages.PLAYERS["carracing"][1]),
    )
    mgr = PlayManager(tmp_path)
    (row,) = packages.register_mine(mgr, tmp_path)
    assert (
        not row["playable"]
        and row["reason"] == packages.GET_FIRST
        and mgr.policies() == []
    )


def test_play_test_needs_a_trained_model(tmp_path):
    t = tp.TeachPlay(tmp_path, adapter_factory=FakeCarRacing, steps=40)
    with pytest.raises(FileNotFoundError):
        t.start_test("job_missing")


def test_teach_routes_need_a_token_to_control_and_are_allowlisted(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    t = tp.TeachPlay(tmp_path, adapter_factory=FakeCarRacing, steps=40)
    app = FastAPI()
    app.include_router(
        make_play_router(
            expected_token="tok",
            manager=PlayManager(tmp_path),
            teach=t,
            mine=lambda: [],
        ),
        prefix="/premium",
    )
    c = TestClient(app)
    assert (
        c.post("/premium/play/teach/record", json={"effort": "quick"}).status_code
        == 401
    )
    assert c.post("/premium/play/teach/test", json={"job_id": "x"}).status_code == 401
    assert (
        c.post(
            "/premium/play/teach/record",
            json={"effort": "quick"},
            headers={"x-auth-token": "tok"},
        ).status_code
        == 200
    )
    _wait(t)
    s = c.get("/premium/play/teach/status", headers={"x-auth-token": "tok"}).json()
    assert s["phase"] == "recorded" and s["busy"] is False and s["mine"] == []
    assert (
        c.post(
            "/premium/play/teach/test",
            json={"job_id": "nope"},
            headers={"x-auth-token": "tok"},
        ).status_code
        == 404
    )
    rust = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    for route in (
        '("GET", ["play", "teach", "status"])',
        '("POST", ["play", "teach", "record"])',
        '("POST", ["play", "teach", "test"])',
        '("POST", ["play", "teach", "stop"])',
    ):
        assert route in rust
    assert (
        '!premium_route_allowed("POST", "/premium/play/teach/install")' in rust
    )  # no install route


def test_ui_sub_tab_is_additive_and_safe():
    html = (ROOT / "tauri-ui" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "tauri-ui" / "js" / "teachplay.js").read_text(encoding="utf-8")
    assert 'src="./js/teachplay.js"' in html
    assert (
        'data-sub="mine"' in html and 'data-sub="store"' in html
    )  # ModelHub keeps its two sub-tabs (models only)
    assert (
        'data-sub="play"' not in html
    )  # teaching lives in one place: the Premium AutoTeach tab
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js
    assert set(re.findall(r'invoke\("([a-z_]+)"', js)) == {"premium_api"}
    # training goes only through the existing, hash-approved plan + job routes
    assert (
        '"/premium/plan"' in js
        and '"/premium/jobs"' in js
        and "approved_hash: st.plan.plan_hash" in js
    )
    for route in (
        "/premium/play/teach/status",
        "/premium/play/teach/record",
        "/premium/play/teach/test",
        "/premium/play/start",
        "/premium/play/stop",
    ):
        assert route in js


def test_ui_treats_review_ready_as_trained_like_the_premium_screen():
    """Regression (found by the real end-to-end run): a passed job ends in review_ready, not 'accepted'."""
    from bot_mmorpg.plugins.ai_training.schemas import JOB_STATES, TERMINAL_STATES

    js = (ROOT / "tauri-ui" / "js" / "teachplay.js").read_text(encoding="utf-8")
    assert "review_ready" in TERMINAL_STATES and "accepted" not in JOB_STATES
    assert (
        '"accepted"' not in js
        and 'job.state === "review_ready"' in js
        and "job.terminal === true" in js
    )


def test_premium_tab_asks_one_question_first():
    """One place, one question (owner, 2026-12-24): Premium AutoTeach starts with "What should your AI learn?";
    "To see the game" is the unchanged AutoTeach flow, "To play the game" mounts Teach it to play."""
    js = (ROOT / "tauri-ui" / "js" / "premium.js").read_text(encoding="utf-8")
    assert "What should your AI learn?" in js
    assert (
        '"data-goal": "see", onclick: () => pick("game")' in js
    )  # the existing flow, unchanged after it
    assert (
        '"data-goal": "play", onclick: () => pick("play")' in js
        and "window.teachPlay.mount(mount)" in js
    )
    assert 'state.view = welcomed ? "goal" : "welcome"' in js
    tp = (ROOT / "tauri-ui" / "js" / "teachplay.js").read_text(encoding="utf-8")
    assert "window.teachPlay = { mount:" in tp


# ---------------------------------------------------------------- "I'm the teacher" (any PC game)
class _Screen:
    def __init__(self):
        self.rng, self.closed = np.random.default_rng(1), False

    def read(self):
        return SimpleNamespace(
            image=self.rng.integers(0, 255, (270, 480, 3), dtype=np.uint8)
        )

    def close(self):
        self.closed = True


def _keys():
    seq = [["W"], ["W", "A"], ["W", "D"], [], ["S"], [" "], ["A"], ["D"]]
    state = {"i": 0}

    def check():
        state["i"] += 1
        return seq[state["i"] % len(seq)]

    return check


def test_keys_to_move_covers_the_wasd_layout():
    from bot_mmorpg.plugins.gameplay import teach_me as tm

    assert tm.keys_to_move([]) == "none" and tm.keys_to_move(["w"]) == "forward"
    assert (
        tm.keys_to_move(["W", "A"]) == "forward_left"
        and tm.keys_to_move(["W", "D"]) == "forward_right"
    )
    assert tm.keys_to_move(["A", "D"]) == "none"  # both turns cancel out
    assert tm.keys_to_move(["W", " "]) == "jump" and tm.keys_to_move(["S"]) == "back"
    assert tm.safe_game_name("My Racing Game! 2") == "my-racing-game-2"


def test_im_the_teacher_records_your_play_as_a_normal_dataset(tmp_path):
    from bot_mmorpg.plugins.ai_training import dataset as ds
    from bot_mmorpg.plugins.gameplay import teach_me as tm

    scr = _Screen()
    now = {"t": 0.0}

    def clock():  # fake time: each reading moves 0.05 s, so 30 "seconds" record instantly
        now["t"] += 0.05
        return now["t"]

    t = tp.TeachPlay(
        tmp_path,
        key_check=_keys(),
        me_source_factory=lambda: scr,
        countdown_s=0.0,
        me_clock=clock,
        me_sleep=lambda s: None,
    )
    st = t.start_record_me("My Racing Game", seconds=30)
    assert (
        st["phase"] in ("countdown", "recording") and st["teacher"] == "me"
    )  # countdown 0 here
    st = _wait_long(t)
    assert st["phase"] == "recorded", st
    rep = ds.inspect_dataset(tmp_path / "premium" / "datasets", st["dataset_id"])
    assert (
        st["dataset_id"].startswith("me-my-racing-game-")
        and rep["frames"] == st["frames"] >= 40
    )
    assert set(rep["provenance"]) == {"human_recorded"}  # the player's own key presses
    assert list(rep["class_counts"]) == tm.ME_CLASSES and rep["frame_shape"] == [
        90,
        160,
        3,
    ]
    assert (
        st["selection"]["dataset_id"] == st["dataset_id"]
    )  # trains through the same /premium/plan + /premium/jobs
    assert scr.closed  # the capture is released


def _wait_long(t):
    for _ in range(400):
        if not t.busy():
            return t.status()
        time.sleep(0.05)
    raise AssertionError("still busy")


def test_im_the_teacher_refuses_a_console_capture_card(tmp_path):
    """HDMI carries picture and sound only: the controller's buttons can't be seen, so there is nothing to learn."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay import teach_me as tm
    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.play import PlayManager
    from bot_mmorpg.plugins.platform_bridge import capture_devices as cd

    (cd._file(tmp_path)).parent.mkdir(parents=True, exist_ok=True)
    cd._file(tmp_path).write_text(
        json.dumps({"kind": "uvc", "device_index": 0, "name": "Elgato"})
    )
    t = tp.TeachPlay(tmp_path, key_check=_keys(), countdown_s=0.0)
    with pytest.raises(PermissionError, match="controller"):
        t.start_record_me("GTA", seconds=10)
    app = FastAPI()
    app.include_router(
        make_play_router(expected_token="tok", manager=PlayManager(tmp_path), teach=t),
        prefix="/premium",
    )
    r = TestClient(app).post(
        "/premium/play/teach/record",
        json={"teacher": "me", "game": "x"},
        headers={"x-auth-token": "tok"},
    )
    assert r.status_code == 409 and "controller" in r.json()["detail"]
    assert tm.CONSOLE_REFUSAL in r.json()["detail"]


def test_im_the_teacher_screen_never_sends_input_and_is_honest():
    js = (ROOT / "tauri-ui" / "js" / "teachplay.js").read_text(encoding="utf-8")
    assert 'teacher: "me"' in js and "I'm the teacher" in js
    assert "It never presses keys for you" in js and "picture check only" in js
    assert (
        "own responsibility" in js and '"/premium/play/teach/run"' in js
    )  # ▶ Play my game (owner, 2026-12-24)
    src = (ROOT / "src/bot_mmorpg/plugins/gameplay/teach_me.py").read_text(
        encoding="utf-8"
    )
    for bad in (
        "SendInput",
        "keybd_event",
        "pyautogui",
        "pynput.keyboard.Controller",
        "ReadProcessMemory",
    ):
        assert (
            bad not in src
        )  # record only: the player's own key state, never input or game memory


def test_screen_region_is_inclusive_like_grab_screen(monkeypatch):
    """Regression: a fixed (0, 0, 1920, 1080) asked grab_screen for 1921x1081 pixels (it adds 1), so screen capture
    failed on a 1920x1080 screen. The region now comes from the real screen, right/bottom inclusive."""
    import sys
    import types

    from bot_mmorpg.plugins.platform_bridge.frame_source import primary_screen_region

    class _M:
        monitors = [
            {"left": 0, "top": 0, "width": 2560, "height": 1440},
            {"left": 0, "top": 0, "width": 1280, "height": 800},
        ]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setitem(sys.modules, "mss", types.SimpleNamespace(mss=_M))
    assert primary_screen_region() == (0, 0, 1279, 799)
    api_src = (ROOT / "src/bot_mmorpg/plugins/ai_training/api.py").read_text(
        encoding="utf-8"
    )
    assert (
        "WindowCaptureSource((0, 0, 1920, 1080))" not in api_src
    )  # AutoTeach picture collection fixed too


# ---------------------------------------------------------------- ▶ Play my game (owner, 2026-12-24)
def _me_job(
    root: Path,
    job: str = "job_me1",
    state: str = "review_ready",
    dataset: str = "me-my-game-1",
) -> str:
    (root / "premium" / "jobs").mkdir(parents=True, exist_ok=True)
    (root / "premium" / "jobs" / f"{job}.json").write_text(
        json.dumps({"job_id": job, "state": state, "plan": {"dataset_id": dataset}})
    )
    b = root / "premium" / "runs" / job / "bundle"
    b.mkdir(parents=True, exist_ok=True)
    (b / "student_manifest.json").write_text("{}")
    return job


class _Keys:
    def __init__(self):
        self.log = []

    def press(self, k):
        self.log.append(("down", k))

    def release(self, k):
        self.log.append(("up", k))


def _runner(tmp_path, titles, moves):
    from bot_mmorpg.plugins.gameplay import run_mine as rm

    kl = _Keys()
    keys = rm.KeySender(kl.press, kl.release)
    t_iter, m_iter = iter(titles), iter(moves)
    now = {"t": 0.0}

    def clock():
        now["t"] += 0.02
        return now["t"]

    r = rm.RunMine(
        tmp_path,
        keys=keys,
        source_factory=_Screen,
        foreground=lambda: next(t_iter, "My Game"),
        model_factory=lambda bundle: lambda img: next(m_iter, "none"),
        sleep=lambda s: None,
        clock=clock,
    )
    return r, kl, keys


def test_play_my_game_presses_keys_only_while_the_game_is_in_front(tmp_path):
    job = _me_job(tmp_path)
    titles = ["My Game - window", "My Game - window", "Discord", "My Game - window"] + [
        "My Game - window"
    ] * 100
    moves = ["forward", "forward_left", "jump"] + ["none"] * 200
    r, kl, keys = _runner(tmp_path, titles, moves)
    r.start(job, "my game", 0.5, accept_responsibility=True)
    r._thread.join(timeout=10)
    log = kl.log
    assert (
        log[0] == ("down", "W") and ("down", "A") in log
    )  # forward, then forward-left
    i = log.index(("up", "A"))  # Discord in front: every key let go
    assert ("up", "W") in log[i - 1 : i + 2]
    assert ("down", " ") in log  # back in the game: jump
    assert (
        keys.held == set() and r.status()["state"] == "stopped"
    )  # time limit: all released


def test_play_my_game_never_presses_when_the_front_window_is_unknown(tmp_path):
    job = _me_job(tmp_path)
    r, kl, keys = _runner(tmp_path, [None] * 500, ["forward"] * 500)
    r.start(job, "my game", 0.5, accept_responsibility=True)
    r._thread.join(timeout=10)
    assert not any(e[0] == "down" for e in kl.log) and keys.held == set()


def test_play_my_game_needs_your_ok_and_your_own_taught_ai_and_has_no_game_list(
    tmp_path,
):
    from bot_mmorpg.plugins.gameplay import run_mine as rm

    job = _me_job(tmp_path)
    r, _, _ = _runner(tmp_path, [], [])
    with pytest.raises(PermissionError, match="own responsibility"):
        r.start(job, "my game", 5, accept_responsibility=False)
    _me_job(
        tmp_path, "job_cr", dataset="carracing-play-1"
    )  # taught by the game's teacher, not by you
    with pytest.raises(ValueError, match="taught yourself"):
        r.start("job_cr", "my game", 5, accept_responsibility=True)
    _me_job(tmp_path, "job_bad", state="rejected")
    with pytest.raises(ValueError, match="training check"):
        r.start("job_bad", "my game", 5, accept_responsibility=True)
    with pytest.raises(ValueError, match="window"):
        r.start(job, " ", 5, accept_responsibility=True)
    # owner, 2026-12-24: the app runs any game, local or online, on the player's own PC: no game list at all
    src = (ROOT / "src/bot_mmorpg/plugins/gameplay/run_mine.py").read_text(
        encoding="utf-8"
    )
    assert (
        "RESTRICTED" not in src
        and "Genshin" not in src
        and "blocklist" not in src.lower().replace("none of it is a game blocklist", "")
    )
    r2, _, _ = _runner(tmp_path, ["Genshin Impact"] * 50, ["forward"] * 50)
    r2.start(
        job, "Genshin Impact", 0.5, accept_responsibility=True
    )  # any game name is accepted
    r2._thread.join(timeout=10)
    assert r2.status()["state"] == "stopped" and rm.MAX_MINUTES == 30


def test_play_my_game_releases_keys_on_errors(tmp_path):
    from bot_mmorpg.plugins.gameplay import run_mine as rm

    job = _me_job(tmp_path)
    kl = _Keys()
    keys = rm.KeySender(kl.press, kl.release)
    calls = {"n": 0}

    def mover(img):
        calls["n"] += 1
        if calls["n"] > 2:
            raise RuntimeError("model crashed")
        return "forward"

    r = rm.RunMine(
        tmp_path,
        keys=keys,
        source_factory=_Screen,
        foreground=lambda: "My Game",
        model_factory=lambda b: mover,
        sleep=lambda s: None,
    )
    r.start(job, "my game", 5, accept_responsibility=True)
    r._thread.join(timeout=10)
    assert (
        r.status()["state"] == "error"
        and keys.held == set()
        and kl.log[-1] == ("up", "W")
    )


def test_play_my_game_route(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay import run_mine as rm
    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    job = _me_job(tmp_path)
    run = rm.RunMine(
        tmp_path,
        keys=rm.KeySender(lambda k: None, lambda k: None),
        source_factory=_Screen,
        foreground=lambda: None,
        model_factory=lambda b: lambda i: "none",
    )
    app = FastAPI()
    app.include_router(
        make_play_router(
            expected_token="tok",
            manager=PlayManager(tmp_path),
            teach=tp.TeachPlay(tmp_path),
            run=run,
        ),
        prefix="/premium",
    )
    c, H = TestClient(app), {"x-auth-token": "tok"}
    body = {"job_id": job, "window": "my game", "minutes": 1}
    assert c.post("/premium/play/teach/run", json=body).status_code == 401
    assert (
        c.post("/premium/play/teach/run", json=body, headers=H).status_code == 403
    )  # responsibility not ticked
    assert (
        c.post(
            "/premium/play/teach/run",
            json={**body, "accept_responsibility": True},
            headers=H,
        ).status_code
        == 200
    )
    assert c.get("/premium/play/teach/status", headers=H).json()["run"]["job_id"] == job
    assert (
        c.post("/premium/play/teach/stop", headers=H).status_code == 200
        and not run.busy()
    )


# ---------------------------------------------------------------- MMORPG key layout (owner priority 2026-12-24)
def test_mmorpg_layout_keys_to_move():
    from bot_mmorpg.plugins.gameplay import teach_me as tm

    assert (
        tm.classes_for("mmorpg")[: len(tm.ME_CLASSES)] == tm.ME_CLASSES
    )  # the basic moves stay first
    assert tm.classes_for("mmorpg")[len(tm.ME_CLASSES) :] == tm.MMO_EXTRA
    assert (
        tm.keys_to_move(["W", "2"], "mmorpg") == "skill_2"
    )  # a skill wins over walking
    assert (
        tm.keys_to_move(["TAB", "W"], "mmorpg") == "target_nearest"
        and tm.keys_to_move(["E"], "mmorpg") == "interact"
    )
    assert tm.keys_to_move(["W", "A"], "mmorpg") == "forward_left"
    assert (
        tm.keys_to_move(["2"], "wasd") == "none"
    )  # the basic layout ignores skill keys
    assert tm.classes_for("unknown") == tm.ME_CLASSES


def test_mmorpg_recording_saves_15_moves(tmp_path):
    from bot_mmorpg.plugins.ai_training import dataset as ds
    from bot_mmorpg.plugins.gameplay import teach_me as tm

    seq = [["W"], ["1"], ["TAB"], ["E"], ["W", "D"], [" "], ["3"]]
    state = {"i": 0}

    def keys():
        state["i"] += 1
        return seq[state["i"] % len(seq)]

    now = {"t": 0.0}

    def clock():
        now["t"] += 0.05
        return now["t"]

    t = tp.TeachPlay(
        tmp_path,
        key_check=keys,
        me_source_factory=_Screen,
        countdown_s=0.0,
        me_clock=clock,
        me_sleep=lambda s: None,
    )
    st = t.start_record_me("My MMO", seconds=30, layout="mmorpg")
    st = _wait_long(t)
    assert st["phase"] == "recorded" and st["layout"] == "mmorpg"
    rep = ds.inspect_dataset(tmp_path / "premium" / "datasets", st["dataset_id"])
    assert (
        list(rep["class_counts"]) == tm.classes_for("mmorpg")
        and rep["class_counts"]["skill_1"] > 0
    )
    assert (
        rep["class_counts"]["target_nearest"] > 0
        and rep["class_counts"]["interact"] > 0
    )


def test_play_my_game_taps_skill_keys(tmp_path):
    job = _me_job(tmp_path)
    r, kl, keys = _runner(
        tmp_path,
        ["My MMO"] * 100,
        ["forward", "skill_3", "target_nearest", "forward"] + ["none"] * 100,
    )
    r.start(job, "my mmo", 0.5, accept_responsibility=True)
    r._thread.join(timeout=10)
    log = kl.log
    i = log.index(("down", "3"))
    assert log[i - 1] == ("up", "W") and log[i + 1] == (
        "up",
        "3",
    )  # walking released, skill tapped
    j = log.index(("down", "TAB"))
    assert log[j + 1] == ("up", "TAB") and keys.held == set()


def test_ui_offers_all_keys_and_the_mouse_by_default_for_every_game():
    js = (ROOT / "tauri-ui" / "js" / "teachplay.js").read_text(encoding="utf-8")
    assert 'layout: st.layout || "mmorpg"' in js  # any game, any keys
    assert '["mmorpg", "All my keys + mouse"]' in js
    assert '["wasd", "Only W A S D + Space"]' in js  # the simple way is still there


def test_mmorpg_layout_matches_the_apps_extended_action_space():
    """Names and default keys come from config/action_mapping.py, so this and the PC's recording_to_dataset agree."""
    from bot_mmorpg.config.action_mapping import get_action_space
    from bot_mmorpg.plugins.gameplay import run_mine as rm
    from bot_mmorpg.plugins.gameplay import teach_me as tm

    sp = get_action_space("extended")
    binding = {a.name: a.key_binding for a in getattr(sp, "actions", sp)}
    for name in tm.MMO_EXTRA:
        assert name in binding, name
        assert rm.TAPS[name].upper() == binding[name].upper(), name


# ---------------------------------------------------------------- MMORPG trainer in the app (2026-12-24)
def _mmo_recording(tmp_path, seconds=30):
    seq = [["W"], ["W", "1"], ["TAB"], ["E"], ["W", "D"], [" "], ["3"], ["S"]]
    state = {"i": 0}

    def keys():
        state["i"] += 1
        return seq[state["i"] % len(seq)]

    now = {"t": 0.0}

    def clock():
        now["t"] += 0.05
        return now["t"]

    mouse = {"i": 0}

    def snap():  # raw MouseState order: x, y, dx, dy, vx, vy, lmb, rmb, mmb, scroll
        mouse["i"] += 1
        return [
            0.5,
            0.5,
            0.1 if mouse["i"] % 2 else -0.1,
            0.0,
            0.0,
            0.0,
            float(mouse["i"] % 3 == 0),
            0.0,
            0.0,
            0.0,
        ]

    t = tp.TeachPlay(
        tmp_path,
        key_check=keys,
        me_source_factory=_Screen,
        countdown_s=0.0,
        me_clock=clock,
        me_sleep=lambda s: None,
        mouse_snapshot=snap,
    )
    t.start_record_me("My MMO", seconds=seconds, layout="mmorpg")
    return _wait_long(t)


def test_mmorpg_recording_is_readable_by_the_mmorpg_trainer(tmp_path):
    from bot_mmorpg.plugins.ai_training import dataset as ds
    from bot_mmorpg.plugins.ai_training import mmorpg_trainer as mt

    st = _mmo_recording(tmp_path)
    assert st["phase"] == "recorded"
    root = tmp_path / "premium" / "datasets"
    schema = mt.mmorpg_schema(root, st["dataset_id"])
    assert schema["space"] == "keys" and "1" in schema["actions"]
    eps = [
        e["episode_id"] for e in ds.load_manifest(root, st["dataset_id"])["episodes"]
    ]
    arr = mt.load_split(root, st["dataset_id"], eps)
    assert arr.actions.shape == (
        len(arr.frames),
        len(schema["actions"]),
    ) and arr.mouse.shape == (len(arr.frames), 10)
    w, one = schema["actions"].index("W"), schema["actions"].index("1")
    both = arr.actions[:, w] & arr.actions[:, one]
    assert both.sum() > 0  # W and 1 at the same time: several keys at once


def test_mmorpg_plan_hash_must_match(tmp_path):
    from bot_mmorpg.plugins.gameplay import teach_mmo as tmo

    st = _mmo_recording(tmp_path)
    plan = tmo.make_plan(tmp_path, st["dataset_id"], "My MMO", "quick")
    assert plan["plan_hash"] == tmo.plan_hash(plan) and plan["datasets"] == [
        st["dataset_id"]
    ]
    assert (
        plan["architecture"] == "mobilenet_v3_aim"
    )  # all keys + mouse: it also learns where to point
    rounds = plan["epochs"]
    assert (
        rounds == tmo.EFFORT["quick"][2]
    )  # a very short recording needs the most rounds
    calls = []
    fake_res = {
        "gate": {"accepted": True, "reasons": []},
        "test": {"actions": {"micro_f1": 0.7, "macro_f1": 0.5}},
        "baseline_test": {"actions": {"micro_f1": 0.4, "macro_f1": 0.1}},
    }
    m = tmo.MmoTrainer(
        tmp_path,
        train_fn=lambda *a, **k: calls.append(k) or fake_res,
        export_fn=lambda *a: {"model_id": "autoteach-my_mmo-mmorpg-x"},
    )
    changed = dict(plan, epochs=99)
    with pytest.raises(tmo.PlanError):
        m.start(changed, plan["plan_hash"])  # the plan changed after approval
    with pytest.raises(tmo.PlanError):
        m.start(plan, "0" * 64)
    m.start(plan, plan["plan_hash"])
    m._thread.join(timeout=10)
    s = m.status()
    assert (
        s["phase"] == "trained"
        and s["accepted"]
        and s["model_id"].startswith("autoteach-")
        and calls[0]["epochs"] == rounds
    )
    with pytest.raises(ValueError):
        tmo.make_plan(
            tmp_path, _wasd_dataset(tmp_path), "x"
        )  # a W A S D recording has no MMORPG labels


def _wasd_dataset(tmp_path):
    now = {"t": 0.0}

    def clock():
        now["t"] += 0.05
        return now["t"]

    t = tp.TeachPlay(
        tmp_path,
        key_check=_keys(),
        me_source_factory=_Screen,
        countdown_s=0.0,
        me_clock=clock,
        me_sleep=lambda s: None,
    )
    t.start_record_me("Racer", seconds=30, layout="wasd")
    return _wait_long(t)["dataset_id"]


def test_mmorpg_routes(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay import teach_mmo as tmo
    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    st = _mmo_recording(tmp_path)
    m = tmo.MmoTrainer(
        tmp_path,
        train_fn=lambda *a, **k: {
            "gate": {"accepted": False, "reasons": ["x"]},
            "test": {"actions": {}},
            "baseline_test": {"actions": {}},
        },
    )
    app = FastAPI()
    app.include_router(
        make_play_router(
            expected_token="tok",
            manager=PlayManager(tmp_path),
            teach=tp.TeachPlay(tmp_path),
            mmo=m,
        ),
        prefix="/premium",
    )
    c, H = TestClient(app), {"x-auth-token": "tok"}
    assert (
        c.post(
            "/premium/play/teach/mmo_plan", json={"dataset_id": st["dataset_id"]}
        ).status_code
        == 401
    )
    p = c.post(
        "/premium/play/teach/mmo_plan",
        json={"dataset_id": st["dataset_id"], "game": "My MMO"},
        headers=H,
    ).json()
    assert (
        c.post(
            "/premium/play/teach/mmo_train",
            json={"plan": p["plan"], "approved_hash": "bad"},
            headers=H,
        ).status_code
        == 422
    )
    assert (
        c.post(
            "/premium/play/teach/mmo_train",
            json={"plan": p["plan"], "approved_hash": p["plan_hash"]},
            headers=H,
        ).status_code
        == 200
    )
    m._thread.join(timeout=10)
    s = c.get("/premium/play/teach/status", headers=H).json()["mmo"]
    assert (
        s["phase"] == "trained" and s["accepted"] is False and "model_id" not in s
    )  # not exported when it fails
    rust = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert (
        '("POST", ["play", "teach", "mmo_plan"]) | ("POST", ["play", "teach", "mmo_train"])'
        in rust
    )


def test_mmorpg_real_short_training_end_to_end(tmp_path):
    """The real chain on a small recording: in-app MMORPG recording -> plan -> mmorpg_trainer (1 epoch, CPU)."""
    from bot_mmorpg.plugins.gameplay import teach_mmo as tmo

    st = _mmo_recording(tmp_path, seconds=40)
    plan = tmo.make_plan(tmp_path, st["dataset_id"], "My MMO", "quick")
    plan["epochs"] = 1
    plan["plan_hash"] = tmo.plan_hash(plan)
    m = tmo.MmoTrainer(tmp_path)
    m.start(plan, plan["plan_hash"])
    m._thread.join(timeout=300)
    s = m.status()
    assert s["phase"] == "trained", (
        s
    )  # finished honestly (accepted or not: random pictures here)
    assert (
        set(s["test"]) == {"micro_f1", "macro_f1", "exact_match"}
        and s["frames"]["test"] > 0
    )


def test_ui_uses_the_mmorpg_trainer_for_mmorpg_recordings():
    js = (ROOT / "tauri-ui" / "js" / "teachplay.js").read_text(encoding="utf-8")
    assert (
        '"/premium/play/teach/mmo_plan"' in js
        and '"/premium/play/teach/mmo_train"' in js
    )
    assert (
        "approved_hash: st.mmoPlan.plan_hash" in js and 'rec.layout === "mmorpg"' in js
    )
    for route in (
        "library",
        "cancel",
        "delete",
    ):  # come back later, stop a training, delete your own recording
        assert f'"/premium/play/teach/{route}"' in js
    assert "Practice (presses nothing)" in js and "practice: !!practice" in js


# ---------------------------------------------------------------- playing with many keys + the mouse (2026-12-24)
class _Mouse:
    def __init__(self):
        self.log = []

    def sender(self):
        from bot_mmorpg.plugins.gameplay import run_mine as rm

        return rm.MouseSender(
            move=lambda dx, dy: self.log.append(("move", dx, dy)),
            press=lambda b: self.log.append(("down", b)),
            release=lambda b: self.log.append(("up", b)),
            scroll=lambda n: self.log.append(("scroll", n)),
            size=(1000, 500),
        )


def test_multi_player_holds_moves_taps_skills_and_moves_the_mouse():
    from bot_mmorpg.config.key_maps import KeyMap
    from bot_mmorpg.plugins.gameplay import run_mine as rm

    kl, ml = _Keys(), _Mouse()
    p = rm.MultiPlayer(
        rm.KeySender(kl.press, kl.release),
        ml.sender(),
        KeyMap.for_space("extended").bindings,
    )
    zero = [0.5, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    p.step(
        {
            "actions": {"move_forward", "skill_1"},
            "mouse": [0.5, 0.5, 0.06, -0.5, 0, 0, 0.0, 1.0, 0.0, 0.0],
        }
    )
    assert (
        ("down", "W") in kl.log
        and ("down", "1") in kl.log
        and kl.log.index(("up", "1")) == kl.log.index(("down", "1")) + 1
    )
    assert (
        "move",
        40,
        -40,
    ) in ml.log  # dx 0.06 * 1000 = 60 and dy: each clamped to one step of 40
    assert ("down", "right") in ml.log  # right button held
    n1 = kl.log.count(("down", "1"))
    p.step({"actions": {"move_forward", "skill_1", "attack_basic"}, "mouse": zero})
    assert kl.log.count(("down", "1")) == n1  # still on: not tapped again
    assert ("down", "left") in ml.log and (
        "up",
        "right",
    ) in ml.log  # attack_basic = a left click; right let go
    p.step({"actions": set(), "mouse": zero})
    assert ("up", "W") in kl.log and p.keys.held == set()
    p.step(
        {"actions": {"autorun"}, "mouse": zero}
    )  # bound to NumLock: a key we cannot press is skipped, no crash
    p.release_all()
    assert p.keys.held == set() and p.mouse.held == set()


def _mmo_bundle(root: Path, name="me-mmo-1-run", dataset="me-my-mmo-1") -> str:
    b = root / "premium" / "mmorpg_runs" / name
    b.mkdir(parents=True, exist_ok=True)
    (b / "student_manifest.json").write_text(
        json.dumps(
            {
                "task_id": "mmorpg_imitation",
                "label_schema": {"type": "multi_head"},
                "dataset_id": dataset,
            }
        )
    )
    return "mmo:" + name


def test_play_my_game_with_an_mmorpg_model(tmp_path):
    from bot_mmorpg.plugins.gameplay import run_mine as rm

    ref = _mmo_bundle(tmp_path)
    kl, ml = _Keys(), _Mouse()
    outs = iter(
        [
            {
                "actions": {"move_forward", "skill_2"},
                "mouse": [0.5, 0.5, 0.0, 0.0, 0, 0, 1.0, 0, 0, 0],
            }
        ]
        * 3
    )

    def factory(bundle):
        f = lambda img: next(outs, {"actions": set(), "mouse": [0.5] * 2 + [0.0] * 8})  # noqa: E731
        from bot_mmorpg.config.key_maps import KeyMap

        f.bindings = KeyMap.for_space("extended").bindings
        return f

    now = {"t": 0.0}

    def clock():
        now["t"] += 0.02
        return now["t"]

    r = rm.RunMine(tmp_path, keys=rm.KeySender(kl.press, kl.release), mouse=ml.sender(), source_factory=_Screen,
                   foreground=lambda: "My MMO", model_factory=factory, sleep=lambda s: None, clock=clock)  # fmt: skip
    r.start(ref, "my mmo", 0.5, accept_responsibility=True)
    r._thread.join(timeout=10)
    assert (
        ("down", "W") in kl.log
        and ("down", "2") in kl.log
        and ("down", "left") in ml.log
    )
    assert r.status()["state"] == "stopped" and ml.log[-1][0] in (
        "up",
        "move",
        "scroll",
    )
    with pytest.raises(ValueError, match="taught yourself"):
        r.start(
            _mmo_bundle(tmp_path, "other", dataset="downloaded-1"),
            "my mmo",
            1,
            accept_responsibility=True,
        )


def test_real_mmorpg_bundle_loads_and_answers(tmp_path):
    """A real (1-epoch) MMORPG model exported from an in-app recording: the player loads it and gets actions + mouse."""
    from bot_mmorpg.plugins.ai_training import mmorpg_trainer as mt
    from bot_mmorpg.plugins.gameplay import run_mine as rm

    st = _mmo_recording(tmp_path, seconds=40)
    root = tmp_path / "premium" / "datasets"
    res = mt.train(root, st["dataset_id"], epochs=1, architecture="mobilenet_v3_aim")
    res["gate"] = {
        "accepted": True,
        "reasons": [],
    }  # export the test model whatever it scored (format check only)
    out = tmp_path / "premium" / "mmorpg_runs" / "real-run"
    mt.export_candidate(res, root, st["dataset_id"], "my_mmo", out)
    info = rm.is_mmo_model(tmp_path, "mmo:real-run")
    move = rm._load_mover(info["bundle"])
    o = move.decide(np.zeros((90, 160, 3), np.uint8))
    assert set(o) == {"hold", "tap", "move", "at"} and set(move.keys) <= set(
        res["actions"]
    )
    assert all(0 <= v <= 1 for v in o["at"]) and len(o["move"]) == 2
    man = json.loads((out / "student_manifest.json").read_text(encoding="utf-8"))
    assert man["architecture"] == "mobilenet_v3_aim" and man["heads"]["aim"][1] == len(
        man["label_schema"]["classes"]
    )


def test_front_window_falls_back_to_keyboard_focus_without_a_window_manager(
    monkeypatch,
):
    """Real Flare check (2026-12-24): with no window manager `xdotool getactivewindow` fails; the focused window is used."""
    import subprocess as sp

    from bot_mmorpg.plugins.gameplay import run_mine as rm

    monkeypatch.setattr(rm.platform, "system", lambda: "Linux")
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd[1])
        ok = cmd[1] == "getwindowfocus"
        return sp.CompletedProcess(
            cmd, 0 if ok else 1, stdout="Flare\n" if ok else "", stderr=""
        )

    monkeypatch.setattr(sp, "run", fake_run)
    assert rm.foreground_title() == "Flare" and calls == [
        "getactivewindow",
        "getwindowfocus",
    ]
    monkeypatch.setattr(
        sp, "run", lambda cmd, **kw: sp.CompletedProcess(cmd, 1, stdout="", stderr="")
    )
    assert rm.foreground_title() is None  # unknown -> never press keys


def test_mouse_dead_zone_ignores_model_noise():
    """Real Flare chain check (2026-12-24): 'mouse still' predicted as 0.5 +- noise must not drift the cursor."""
    ml = _Mouse()
    m = ml.sender()
    for v in (0.02, -0.03, 0.039):
        m.apply([0.5, 0.5, v, -v, 0, 0, 0.0, 0.0, 0.0, 0.1])
    assert ml.log == []
    m.apply([0.5, 0.5, 0.05, 0.0, 0, 0, 0.0, 0.0, 0.0, 0.0])
    assert ml.log == [("move", 40, 0)]


def test_linux_key_reading_sees_space_and_tab(monkeypatch):
    """Real Flare chain check (2026-12-24): pynput's Space has no .char and Tab is outside getkeys' list."""
    import sys
    import types

    src = (ROOT / "src" / "bot_mmorpg" / "scripts" / "getkeys.py").read_text(
        encoding="utf-8"
    )
    assert "keyboard.Key.space: " in src and 'keyboard.Key.tab: "TAB"' in src
    fake = types.ModuleType("bot_mmorpg.scripts.getkeys")
    fake._pressed_keys = {"W", "TAB"}
    fake.key_check = lambda: ["W", " "]
    monkeypatch.setitem(sys.modules, "bot_mmorpg.scripts.getkeys", fake)
    import bot_mmorpg.scripts as scripts_pkg

    monkeypatch.setattr(scripts_pkg, "getkeys", fake, raising=False)
    monkeypatch.setitem(sys.modules, "win32api", None)  # not Windows
    from bot_mmorpg.plugins.gameplay import teach_me as tm

    keys = tm.default_key_check()()
    assert (
        keys == ["W", " ", "TAB"]
        and tm.keys_to_move(keys, "mmorpg") == "target_nearest"
    )


def _through_the_screen(value):
    """What JavaScript sends back: JSON.stringify(JSON.parse(text)) writes 1.0 as 1."""
    if isinstance(value, dict):
        return {k: _through_the_screen(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_through_the_screen(v) for v in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


def test_an_approved_plan_survives_the_trip_through_the_screen():
    """2026-12-29: "Approve and train" always answered "the plan changed", because mouse_weight 1.0 came back as 1."""
    from bot_mmorpg.plugins.gameplay import teach_mmo as tmo

    plan = {
        "kind": tmo.PLAN_KIND,
        "epochs": 12,
        "learning_rate": 1e-3,
        "mouse_weight": 1.0,
        "datasets": ["a"],
    }
    back = _through_the_screen(json.loads(json.dumps(plan)))
    assert json.dumps(back) != json.dumps(plan)
    assert tmo.plan_hash(back) == tmo.plan_hash(plan)
    # a real change is still noticed
    assert tmo.plan_hash({**back, "mouse_weight": 1.5}) != tmo.plan_hash(plan)
    assert tmo.plan_hash({**back, "epochs": 13}) != tmo.plan_hash(plan)
