"""The owner's policy of 2026-12-29 for the whole engine: fight above 40 %, heal and shield down to 10 %, get away below, recover, go on."""

import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [str(ROOT / d) for d in ("combat", "survival", "outdoor_map")]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera  # noqa: E402
import drive_explore as de  # noqa: E402
import engine as en  # noqa: E402
import practice as pr  # noqa: E402
import supervisor as sup  # noqa: E402
import team as tm  # noqa: E402
import test_outdoor_drive as T  # noqa: E402
from supervisor import Obs, Supervisor  # noqa: E402

BAR = [(0.48, 0.3, 0.53, 0.306)]


def _screen(active=1, skill=False, burst=False, **health):
    s = tm.Screen(active, skill=skill, burst=burst, can_switch=True)
    for k in range(1, 5):
        h = health.get(f"h{k}", 1.0)
        s.members[k] = tm.Member() if k == active else tm.Member(h or None, h > 0, bool(health.get(f"b{k}")))  # fmt: skip
    return s


def _look(t, health, **k):
    k = {"screen": _screen(), "boxes": BAR, "heading": 0.0, "pos": (0.0, 0.0), "ways": list(range(-135, 181, 45)), **k}  # fmt: skip
    return Obs(t, health=health, **k)


def _acts(health, looks=6, **k):
    s, out = Supervisor(), []
    for i in range(looks):
        out.append(s.step(_look(0.2 * i, health, **k)))
    return s, out


# --- the policy at its borders ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "health,state",
    [(0.41, "ENGAGE"), (0.40, "SHIELD"), (0.39, "SHIELD"), (0.11, "HEAL"), (0.10, "HEAL"), (0.09, "RETREAT")],
)  # fmt: skip
def test_the_borders_of_the_policy(health, state):
    s, acts = _acts(health)
    seen = [x["to"] for x in s.log]
    assert state in seen
    assert ("RETREAT" in seen) is (health < 0.10)
    assert any(a.do == "hit" for a in acts) is (health > 0.40)


def test_one_bad_reading_starts_no_flight():
    s = Supervisor()
    for i, h in enumerate([0.8, 0.8, 0.05, 0.8, 0.8]):
        s.step(_look(0.2 * i, h))
    assert s.count["retreats"] == 0


def test_being_hit_is_no_reason_to_run():
    s = Supervisor()
    for i, h in enumerate([0.9, 0.9, 0.7, 0.7, 0.55, 0.55, 0.45, 0.45]):
        act = s.step(_look(0.2 * i, h))
    assert s.count["retreats"] == 0 and s.state in ("ENGAGE", "FACE_ENEMY") and act.do != "explore"  # fmt: skip


def test_nothing_ready_means_fighting_on_at_thirty_percent():
    s, acts = _acts(0.3, screen=_screen(h2=0.0, h3=0.0, h4=0.0))
    assert any(a.do == "hit" for a in acts) and s.state != "HUMAN_TAKEOVER"


def test_a_fallen_or_weak_healer_is_never_sent_out():
    for h4 in (0.0, 0.2):
        s, acts = _acts(0.3, looks=20, screen=_screen(h4=h4, h3=0.0, b2=True))
        assert [a.value for a in acts if a.do == "switch"][:1] == [
            2
        ]  # Jean, whose burst is ready
        assert 4 not in [a.value for a in acts if a.do == "switch"]


def test_one_grey_picture_is_no_fall():
    """PC, 2026-12-29: "fell 1" minutes before the first enemy, and nobody could say what it was."""
    t = tm.Team()
    t.see(0.0, _screen(1), 0.9)
    t.see(0.2, _screen(1, h3=0.0), 0.9)
    assert t.count["fell"] == 0 and not t.usable(3, 5.0)  # but not sent out meanwhile
    t.see(0.4, _screen(1), 0.9)
    assert t.count["fell"] == 0 and t.usable(3, 5.0)
    for i in range(5):
        t.see(1.0 + 0.2 * i, _screen(1, h3=0.0), 0.9)
    assert t.count["fell"] == 1 and t.up[3] is False
    t.see(3.0, _screen(1), 0.9)
    assert [x["team"] for x in t.log] == ["fell", "up again"]
    assert t.log[0]["who"] == 3 and t.log[0]["health"][3] == 0.0


def test_a_skill_counts_only_when_the_sign_shows_it():
    t = tm.Team()
    t.see(0.0, _screen(4, skill=True), 0.5)
    t.use("e", 0.0)
    t.see(0.2, _screen(4, skill=True), 0.5)
    assert t.count["used"] == 0
    t.see(0.4, _screen(4, skill=False), 0.5)
    assert (
        t.count["used"] == 1 and t.count["healed"] == 0
    )  # used, but nobody has more health yet
    t.see(0.9, _screen(4, skill=False), 0.7)
    assert t.count["healed"] == 1


def test_a_switch_that_does_not_happen_is_noticed_and_another_way_is_taken():
    t = tm.Team()
    for i in range(2):
        t.see(i * 1.0, _screen(1), 0.4)
        t.switch(4, i * 1.0)
        t.see(i * 1.0 + 0.9, _screen(1), 0.4)
    assert t.count["switch_failed"] == 2 and not t.usable(4, 2.5) and t.usable(4, 12.0)


# --- safety stops -------------------------------------------------------------------------------------------------------------------------
def test_an_unknown_screen_gets_no_key_and_then_a_person():
    s = Supervisor()
    acts = [s.step(Obs(0.3 * i, on_foot=False)) for i in range(30)]
    assert {a.do for a in acts} == {"wait", "takeover"} and s.state == "HUMAN_TAKEOVER"


def test_a_refused_key_hands_over_at_once_and_stays_so():
    s = Supervisor()
    s.step(_look(0.0, 0.9))
    assert s.step(_look(0.2, 0.9, refused="another window")).do == "takeover"
    assert s.step(_look(0.4, 0.9)).do == "takeover"


def test_a_vanished_bar_alone_is_no_victory():
    s = Supervisor()
    for i in range(10):
        s.step(_look(0.2 * i, 0.9))
    for i in range(10, 80):
        s.step(_look(0.2 * i, 0.9, boxes=[]))
    assert (
        s.count["won"] == 0
        and s.count["gone_unconfirmed"] == 1
        and s.state == "EXPLORE"
    )


# --- every situation of the owner's list, in the practice world --------------------------------------------------------------------------------
TAKEOVER = {"health not readable any more", "the picture hangs for good", "a menu opens and stays", "another window comes to the front"}  # fmt: skip


@pytest.mark.parametrize("name", list(pr.SCENES))
def test_the_situations(name):
    for seed in (1, 2):
        r = pr.scene(name, seed)
        assert r["fell"] == 0 and not r["false_win"] and not r["quiet_end"], (name, seed, r)  # fmt: skip
        if name in TAKEOVER:
            assert r["end"].startswith("please take over")
        elif "map does" not in name and "fallen" not in name:
            assert r["end"] == "safe" and r["explored"] >= 0, (name, seed, r["end"])
        if name not in TAKEOVER and "hangs" not in name:
            assert r["idle"] <= 1.0, (name, seed, r["idle"])


def test_the_mission_goes_on_after_the_fight():
    r = pr.scene("1 small enemy", 1)
    assert r["states"][-3:] == ["RECOVER", "RESUME", "EXPLORE"] and r["explored"] > 20


def test_several_things_going_wrong_at_once():
    r = [pr.play(pr.rough(s)) for s in range(2001, 2013)]
    assert sum(x["fell"] > 0 for x in r) <= 1 and not any(x["false_win"] or x["quiet_end"] for x in r)  # fmt: skip


# --- the eyes on drawn pictures ------------------------------------------------------------------------------------------------------------------
def _eyes(w):
    last = [np.zeros((1080, 1920, 3), np.uint8)]

    def latest():
        im = pr.draw(w)
        last[0] = last[0] if im is None else im
        return last[0]

    return en.Eyes(latest, lambda f: None if w.on("blind") else round(w.health, 2), lambda f: 1.0, lambda f: w.face % 360, lambda f: tuple(w.pos),
                   lambda f: [(w.face + a) % 360 for a in range(0, 360, 45)])  # fmt: skip


def test_the_reader_reads_the_drawn_team():
    w = pr.World(1, "1 small", charge={4: 1.0, 1: 1.0}, down={3})
    w.everyone[2] = 0.6
    s = tm.Reader().read(pr.draw(w))
    assert s.active == 1 and s.can_switch and s.skill and s.burst
    assert abs(s.members[2].health - 0.6) < 0.05 and s.members[2].up
    assert s.members[3].up is False and s.members[4].burst and not s.members[2].burst
    assert tm.Reader().read(np.zeros((1080, 1920, 3), np.uint8)).active is None


@pytest.mark.parametrize("face,group", [(0, "1 small"), (180, "2 small")])
def test_eyes_mind_and_hands_together_on_pictures(face, group):
    w = pr.World(3, group)
    w.face = face
    e = en.Engine(_eyes(w), en.Hands(w.send, w.pass_time), lambda: w.t)
    while w.t < 30 and (w.foes or e.busy):
        if e.tick().do == "explore":
            w.pass_time(0.2)
    assert not w.foes and not w.fell and e.finish() == "safe"


def test_busy_eyes_keep_full_and_partial_bars_separate():
    im = np.full((1080, 1920, 3), 60, np.uint8)
    im[500:506, 800:880] = (60, 60, 230)
    im[500:506, 1200:1220] = (60, 60, 230)
    eyes = en.Eyes(
        lambda: im,
        lambda f: 1.0,
        lambda f: 1.0,
        heading=lambda f: 40,
        seen=lambda f: 37,
    )
    first = eyes(0)
    assert first.seen_heading == 37 and first.short == []
    second = eyes(0.2, busy=True)
    assert len(second.boxes) == len(second.short) == 1
    assert second.boxes[0][0] == pytest.approx(800 / 1920)
    assert second.short[0][0] == pytest.approx(1200 / 1920)


def test_an_enemy_beside_the_team_list_is_seen():
    im = np.full((1080, 1920, 3), 60, np.uint8)
    im[700:706, 1580:1660] = (
        60,
        60,
        230,
    )  # x 0.82: the whole right fifth was left out before
    im[300:306, 1700:1780] = (60, 60, 230)  # inside the team list
    assert [round(b[0], 2) for b in en.healthbar.find(im, en.BAR)] == [0.82]
    assert en.healthbar.find(im) == []


def test_sunset_rock_fire_and_bars_are_no_arrows():
    im = np.full((1080, 1920, 3), (60, 120, 60), np.uint8)
    im[960:984, 948:972] = (99, 87, 255)  # an arrow: behind her
    im[600:900, 1380:1420] = (90, 130, 215)  # a rock in the evening sun
    im[610:634, 1390:1410] = (85, 95, 215)  # its redder spot
    im[520:528, 480:560] = (80, 80, 250)  # the bar of an enemy
    im[700:724, 560:584] = (20, 60, 255)  # fire: more colour than an arrow
    assert [round(abs(a)) for a in en.red_arrows.arrows(im)] == [180]


# --- the camera -------------------------------------------------------------------------------------------------------------------------------------
def test_one_calibration_everywhere():
    assert camera.counts(10) == 115 and de.COUNTS_PER_DEGREE == de.leave.COUNTS == camera.COUNTS_PER_DEGREE  # fmt: skip
    for f in ROOT.rglob("*.py"):
        s = f.read_text(encoding="utf-8")
        assert "/ VIEW * 1280" not in s and "- 640) * 0.9" not in s, f


def test_a_turn_that_did_not_happen_is_noticed_and_the_real_gain_is_learned():
    t = camera.Turner()
    t.ask(90, 0.0)
    assert t.check(2.0) == 90 and t.fails == 1
    real, at = 13.0, 0.0
    for _ in range(25):
        n = t.ask(60, at)
        at = (at + n / real) % 360
        t.check(at)
    assert abs(t.per_degree - real) < 0.4 and t.fails == 0


# --- inside the live explorer ------------------------------------------------------------------------------------------------------------------------
def _explore(tmp_path, monkeypatch, seed, seconds=40, hits=8, **kw):
    w = T.World(seed)
    foe = T.Fight(w, hits=hits, **kw)
    team, drawn = pr.World(seed), []

    def latest(fresh=True, timeout=3.0):
        w.go(0.1)
        foe.tick()
        team.everyone, team.foes = {1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0}, []
        team.t = w.t
        full = pr.draw(team)
        if w.swim:
            full[930:1070, 1660:1900] = 0
        drawn.append(1)
        return full

    def bar(_f):
        b = T.GONE.copy()
        b[:, : round(200 * foe.hp)] = T.FULL[0, 0]
        return {"health": b}

    monkeypatch.setattr(de.live.healthbar, "find", lambda full, *_: foe.bars())
    a = types.SimpleNamespace(memory=None, out=tmp_path, seconds=seconds, stand=True)
    cal = types.SimpleNamespace(crop=w.crop, boxes=bar, layout=None)
    s = de.run(a, cal, w.send, types.SimpleNamespace(latest=latest), clock=lambda: w.t, sleep=w.go)  # fmt: skip
    return w, foe, s


@pytest.mark.parametrize("seed", [1, 2])
def test_the_explorer_fights_and_then_explores_on(tmp_path, monkeypatch, seed):
    w, foe, s = _explore(tmp_path, monkeypatch, seed)
    assert foe.at is None and w.held == () and w.t >= 40
    assert s["engine"]["threats"] >= 1 and s["engine"]["state"] == "EXPLORE" and not s["needs_person"]  # fmt: skip
    rows = [json.loads(x) for x in (tmp_path / "steps.jsonl").read_text().splitlines()]
    assert rows[-1]["t"] > 25  # it walked on afterwards


def test_the_runs_end_waits_for_the_end_of_the_fight(tmp_path, monkeypatch):
    w, foe, s = _explore(tmp_path, monkeypatch, 1, seconds=12, hits=40)
    assert s["engine"]["state"] in ("EXPLORE", "HUMAN_TAKEOVER")
    assert foe.at is None or s["needs_person"]


def test_the_explorer_takes_what_the_tool_passes_on(tmp_path, monkeypatch):
    """--stand --level 20 was refused by the explorer itself (PC, 2026-12-29)."""
    import drive_explore as de

    class Began(Exception):
        pass

    def load(_path):
        raise Began

    monkeypatch.setattr(de.calibrate.Calibration, "load", load)
    base = ["--calibration", "c.json", "--out", str(tmp_path)]
    for good in (["--stand", "--level", "20"], ["--stand"], ["--defend", "1", "--level", "20"], []):  # fmt: skip
        with pytest.raises(Began):
            de.main(base + good)
    for bad in (["--level", "20"], ["--defend", "1"], ["--stand", "--level", "0"]):
        with pytest.raises(SystemExit):
            de.main(base + bad)


def test_the_tool_passes_it_on():
    sys.path.append(str(ROOT / "claude_connector"))
    import server as srv

    got = srv._explore_extras
    assert got({"survival_engine": True}) == ["--stand"]
    assert got({"stand_slot": 1, "fighter_level": 20}) == [
        "--stand",
        "--level",
        "20",
    ]  # refused before (PC, 2026-12-29)
    assert got({"survival_engine": True, "defend_slot": 1, "fighter_level": 20}) == [
        "--stand",
        "--level",
        "20",
    ]
    for bad in ({"stand_slot": 3}, {"survival_engine": True, "fighter_level": 0}):
        with pytest.raises(srv.ToolError):
            got(bad)
    assert "survival_engine" in srv.TOOLS["game_explore"]["spec"]["inputSchema"]["properties"]  # fmt: skip


def test_the_limits_stand_in_one_place():
    assert (sup.HEAL_AT, sup.FLEE_BELOW) == (0.40, 0.10)
