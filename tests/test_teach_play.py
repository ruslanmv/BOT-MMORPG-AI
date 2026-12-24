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


def test_ui_picks_the_mmorpg_layout_for_mmorpg_presets():
    js = (ROOT / "tauri-ui" / "js" / "teachplay.js").read_text(encoding="utf-8")
    assert (
        "layout: st.layout || defaultLayout()" in js
        and '["combat", "extended"].includes(p.action_space)' in js
    )
    main = (ROOT / "tauri-ui" / "main.js").read_text(encoding="utf-8")
    assert 'action_space: "combat"' in main  # the MMORPG presets the default relies on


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
