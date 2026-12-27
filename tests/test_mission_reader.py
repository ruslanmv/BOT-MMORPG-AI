"""Reading missions off the screen: only what is really there, and one misreading never changes the goal."""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "windows_pc"))
from bot_mmorpg.plugins.mission.reader import (  # noqa: E402
    MissionLog,
    Reading,
    parse,
    reader,
)


def test_answers_in_the_wrong_shape_are_not_used():
    assert parse(None) is None and parse({"hello": 1}) is None and parse(["x"]) is None
    r = parse({"objective": " Go to  the bank ", "says": ["Hi", 3, "null"], "scene": "flying"})  # fmt: skip
    assert (r.objective, r.says, r.scene) == ("Go to the bank", ["Hi"], "unknown")


def test_a_new_goal_needs_to_be_read_twice():
    log = MissionLog()
    assert log.add(Reading("Go to the bank")) == []
    assert log.add(Reading("Go to the bank")) == ["New goal: Go to the bank"]
    assert log.add(Reading("Go to the bonk")) == []  # one letter read wrongly
    assert log.add(Reading("Lose the police")) == []  # seen once: not yet
    log.add(Reading("Go to the bank"))
    assert log.objective == "Go to the bank" and log.done == []
    log.add(Reading("Lose the police"))
    assert log.add(Reading("Lose the police")) == ["New goal: Lose the police"]
    assert log.done == ["Go to the bank"]


def test_what_people_say_is_told_once():
    log = MissionLog()
    assert log.add(Reading(says=["Get in the car!"])) == ["They say: Get in the car!"]
    assert log.add(Reading(says=["Get in the car!"])) == []


def test_it_reads_with_a_model_on_this_pc_only():
    from bot_mmorpg.plugins.ai_training.gateway import GatewayConfig, OllaBridgeClient

    sent = []

    def answer(method, url, headers, body, timeout):
        sent.append((url, json.loads(body)))
        text = 'Sure: {"objective": "Go to the bank", "says": [], "scene": "driving"}'
        return 200, json.dumps({"model": "eyes", "choices": [{"message": {"content": text}}]}).encode()  # fmt: skip

    c = OllaBridgeClient(GatewayConfig("local", "http://127.0.0.1:11434/v1", "eyes"), answer)  # fmt: skip
    r = reader(c)(np.zeros((40, 60, 3), np.uint8))
    assert r.objective == "Go to the bank" and r.scene == "driving"
    assert sent[0][0].startswith("http://127.0.0.1") and "never guess" in json.dumps(sent[0][1])  # fmt: skip


def test_watching_reads_changed_pictures_and_keeps_a_log(tmp_path):
    from mission_watch import watch

    pics = [np.full((90, 160, 3), v, np.uint8) for v in (10, 10, 200)]
    now = {"t": 0.0}

    class Card:
        def read(self):
            return pics[min(2, int(now["t"]))]

    def clock():
        now["t"] += 0.05
        return now["t"]

    out = watch(Card(), lambda im: Reading("Go to the bank"), tmp_path, 4, 0.5, clock, lambda s: None)  # fmt: skip
    rows = [json.loads(x) for x in (tmp_path / "readings.jsonl").read_text().splitlines()]  # fmt: skip
    assert out["pictures"] == len(rows) == 2 and out["goals"] == ["Go to the bank"]


def test_the_watcher_cannot_press_anything():
    for f in ("devtools/windows_pc/mission_watch.py", "src/bot_mmorpg/plugins/mission/reader.py"):  # fmt: skip
        s = (ROOT / f).read_text(encoding="utf-8")
        assert not any(w in s for w in ("SendInput", "key_down", "system_sender", "directkeys"))  # fmt: skip
