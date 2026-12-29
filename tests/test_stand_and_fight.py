"""The owner's rule of 2026-12-29: fight back when hit, heal at 40 % in the middle of it, get away only below 10 %, then explore on."""

import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [str(ROOT / d) for d in ("combat", "survival", "outdoor_map")]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import drive_explore as de  # noqa: E402
import leave  # noqa: E402
import stand_test as st  # noqa: E402
import test_outdoor_drive as T  # noqa: E402


def _bare(healths, rule, healer=0, boxes=((0.48, 0.3, 0.52, 0.31),), arrows=()):
    """fight_back with the health of every look written down; the last one stays."""
    t, sent, seen = [0.0], [], list(healths)

    def look():
        h = seen.pop(0) if len(seen) > 1 else seen[0]
        return {"health": h, "walking": True, "bars": [0.0] * len(boxes), "boxes": list(boxes), "arrows": list(arrows), "short": []}  # fmt: skip

    def send(what, **k):
        sent.append((what, k.get("name", k.get("dx"))))
        return {"ok": True}

    def sleep(s):
        t[0] += s

    f = leave.fight_back(look, send, lambda: t[0], sleep, 1, lambda: 0.0, rule=rule, healer=healer)  # fmt: skip
    return f, sent


def test_she_stays_at_twelve_percent_and_leaves_below_ten():
    f, _ = _bare([1.0, 0.5, 0.12, 0.12, 0.12, 0.08], leave.STAND)
    assert f["end"] == "too weak" and f["health"] == 0.08 and f["clicks"] >= 4
    f, _ = _bare([1.0, 0.5, 0.12], leave.CAREFUL)  # the older rule is as it was
    assert f["end"] == "too weak" and f["clicks"] <= 1


def test_the_healer_comes_in_at_forty_percent_and_the_fighter_comes_back():
    f, sent = _bare([1.0, 0.6, 0.38, 0.9, 0.9, 0.7], leave.STAND, healer=4)
    keys = [v for k, v in sent if k == "key"]
    assert keys[:2] == ["1", "e"] and keys[2:7] == ["4", "e", "q", "1", "1"]
    assert f["heals"] == 1 and "click" in [k for k, _ in sent[sent.index(("key", "4")) :]]  # fmt: skip


def test_a_weak_healer_goes_straight_back_and_a_fallen_one_gets_no_key():
    _, sent = _bare([1.0, 0.38, 0.2, 0.2, 0.5], leave.STAND, healer=4)
    keys = [v for k, v in sent if k == "key"]
    assert keys[2:5] == ["4", "1", "1"] and "4" not in keys[5:]
    f, sent = _bare([1.0, 0.38, None, None, None], leave.STAND, healer=4)
    assert f["end"] == "the healer has fallen" and sent[-1] == ("key", "4")


def test_she_looks_where_the_red_arrow_points():
    _, sent = _bare([1.0], leave.STAND, boxes=(), arrows=(170.0, -120.0))
    turned = [v for k, v in sent if k == "mouse"]
    assert turned and turned[0] == round(-120 * leave.COUNTS)


def test_after_the_opening_skill_she_does_not_turn_round_beside_a_weakened_enemy():
    """World 2: before the fix she turned for two minutes next to an enemy that hit her, without one click."""
    r = st.play(2, "1 small", False, leave.STAND, st.HEALER)
    assert r["won"] and r["seconds"] < 40


@pytest.mark.parametrize("seed", [1, 2])
def test_the_run_goes_on_after_a_won_fight(tmp_path, monkeypatch, seed):
    w, foe = T.World(seed), None
    foe = T.Fight(w)

    def latest(fresh=True, timeout=3.0):
        w.go(0.1)
        foe.tick()
        full = np.zeros((1080, 1920, 3), np.uint8)
        full[930:1070, 1660:1900] = 0 if w.swim else T.PLAIN
        return full

    def bar(_f):
        b = T.GONE.copy()
        if foe.hp > 0.33:
            b[:, : round(200 * foe.hp)] = T.FULL[0, 0]
        return {"health": b}

    monkeypatch.setattr(de.live.healthbar, "find", lambda full, *_: foe.bars())
    a = types.SimpleNamespace(memory=None, out=tmp_path, seconds=40, defend=2, stand=True, level=20, focus=False,
                              reader=types.SimpleNamespace(look=lambda *_: None, level=lambda now: None), book=tmp_path / "f.jsonl")  # fmt: skip
    cal = types.SimpleNamespace(crop=w.crop, boxes=bar, layout=None)
    s = de.run(a, cal, w.send, types.SimpleNamespace(latest=latest), clock=lambda: w.t, sleep=w.go)  # fmt: skip
    r = s["walked_away"][0]
    assert r["plan"].startswith("fight: the owner's rule") and r["away"]
    assert foe.at is None and "health went down" not in s["stopped"] and w.t >= 40
    assert s["stood"] == 1 and w.held == ()
    rows = [json.loads(x) for x in (tmp_path / "steps.jsonl").read_text().splitlines()]
    assert rows[-1]["t"] > 25  # it walked on afterwards


def test_the_tool_passes_the_rule_on():
    src = (ROOT / "claude_connector" / "server.py").read_text(encoding="utf-8")
    assert '"--stand", "--focus", "--defend"' in src
    assert "stand_slot needs fighter_level" in src
