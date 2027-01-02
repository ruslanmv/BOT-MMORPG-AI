"""The adviser mailbox, with a pretend mailbox and a pretend adviser: no internet, no cost."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mail = _load("advisor_mailbox", "devtools/advisor/mailbox.py")


class Pretend:
    """Files that can only be added, and only on top of the newest state, like the real one."""

    def __init__(self):
        self.files, self.version, self.before = {}, 0, None

    def look(self):
        seen = str(self.version), sorted(self.files)
        if self.before:  # somebody else writes right after we looked
            act, self.before = self.before, None
            act()
        return seen

    def read(self, name, revision):
        return self.files[name]

    def create(self, name, text, parent):
        if parent != str(self.version):
            raise mail.Conflict(name)
        assert name not in self.files, "a message was overwritten"
        self.files[name] = text
        self.version += 1


@pytest.fixture
def hub(monkeypatch):
    monkeypatch.setenv("BOTMMO_ADVISER", "1")
    return Pretend()


def files(hub, key, who="codex"):
    return [
        r["file"]
        for r in mail.status(hub, key)["replies"]
        if r["from"] == who and r["kind"] != "checked"
    ]


ASK = {
    "problem": "9 wins in 48 starts. Win rate?",
    "expected": "Check the sum.",
    "topic": "statistics",
    "commit": "abc1234",
}


def test_question_answer_and_check_go_both_ways(hub):
    sent = mail.ask(hub, dict(ASK))
    key = sent["message"]["id"]
    assert sent["path"] == f"ruslanmv/bot-mmorpg-ai-handoff/advisor/{key}/request.json"
    assert {
        "id",
        "from",
        "to",
        "project",
        "branch",
        "problem",
        "measurements",
        "tried",
        "expected",
        "status",
        "time",
    } <= set(sent["message"])
    assert mail.inbox(hub, "bot")["waiting"] == []
    assert [w["id"] for w in mail.inbox(hub, "codex")["waiting"]] == [key]
    mail.reply(hub, {"id": key, "from": "codex", "text": "9/48 = 25 %"})  # a wrong sum
    got = mail.inbox(hub, "bot")["waiting"][0]
    assert got["status"] == "answered" and "check every number" in got["notice"]
    assert mail.inbox(hub, "codex")["waiting"] == []
    mail.reply(
        hub,
        {
            "id": key,
            "kind": "checked",
            "text": "Wrong: 9/48 = 18.75 %. Not used.",
            "seen": files(hub, key),
        },
    )
    assert mail.status(hub, key)["status"] == "checked"
    assert (
        mail.inbox(hub, "bot")["waiting"] == mail.inbox(hub, "codex")["waiting"] == []
    )


def test_on_by_default_and_off_means_nothing_is_read_or_sent(hub, monkeypatch):
    monkeypatch.delenv("BOTMMO_ADVISER")
    assert mail.inbox(hub)["waiting"] == []
    monkeypatch.setenv("BOTMMO_ADVISER", "0")
    for call in (lambda: mail.ask(hub, dict(ASK)), lambda: mail.inbox(hub), lambda: mail.status(hub),
                 lambda: mail.reply(hub, {"id": "bot-codex-00000000", "text": "x"})):  # fmt: skip
        with pytest.raises(mail.Refused, match="switched off"):
            call()
    assert hub.files == {}


def test_the_same_question_is_sent_once_and_brings_its_old_answer(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    mail.reply(hub, {"id": key, "from": "codex", "text": "18.75 %"})
    again = mail.ask(hub, dict(ASK))
    assert again["sent"] is False and again["replies"][0]["text"] == "18.75 %"
    assert len(hub.files) == 2
    with pytest.raises(mail.Refused, match="already exists"):
        mail.ask(hub, {**ASK, "problem": "something else", "id": key})


def test_two_writers_at_the_same_moment_lose_nothing(hub):
    hub.before = lambda: hub.create("advisor/pc-codex-0000000a/request.json", json.dumps(
        {"id": "pc-codex-0000000a", "from": "pc", "to": "codex", "time": mail.now().isoformat()}), str(hub.version))  # fmt: skip
    mail.ask(hub, dict(ASK))
    assert len(mail.status(hub)["requests"]) == 2


def test_a_busy_mailbox_gives_up_instead_of_overwriting(hub):
    def busy(*_):
        raise mail.Conflict("x")

    hub.create = busy
    with pytest.raises(mail.Refused, match="busy"):
        mail.ask(hub, dict(ASK))


@pytest.mark.parametrize("bad", [
    "hf_" + "a" * 30, "sk-" + "b" * 30, "password: hunter2222", "write to someone@example.com",
    "C:\\Users\\Somebody\\game", "-----BEGIN PRIVATE KEY", "Bearer: abcdefghij",
])  # fmt: skip
def test_keys_and_private_things_are_refused_before_sending(hub, bad):
    with pytest.raises(mail.Refused, match="take it out"):
        mail.ask(hub, {**ASK, "measurements": bad})
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    with pytest.raises(mail.Refused, match="take it out"):
        mail.reply(hub, {"id": key, "from": "codex", "text": bad})
    assert len(hub.files) == 1


def test_normal_training_words_are_allowed(hub):
    assert mail.ask(
        hub, {**ASK, "measurements": "256 tokens per step; token: 8 ms; loss 0.2"}
    )["sent"]


def test_too_long_too_many_and_incomplete_are_refused(hub):
    with pytest.raises(mail.Refused, match="at most"):
        mail.ask(hub, {**ASK, "problem": "x" * 5000})
    with pytest.raises(mail.Refused, match="needs"):
        mail.ask(hub, {"problem": "help"})
    for n in range(mail.PER_DAY):
        mail.ask(hub, {**ASK, "problem": f"question {n}"})
    with pytest.raises(mail.Refused, match="24 hours"):
        mail.ask(hub, {**ASK, "problem": "one more"})


def test_an_answer_about_another_commit_gets_a_warning(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    mail.reply(hub, {"id": key, "from": "codex", "text": "ok", "commit": "fff9999"})
    assert "fff9999" in mail.status(hub, key)["warnings"][0]


def test_nobody_can_answer_for_somebody_else(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    with pytest.raises(mail.Refused, match="two sides"):
        mail.reply(hub, {"id": key, "from": "pc", "text": "x"})
    with pytest.raises(mail.Refused, match="only codex"):
        mail.reply(hub, {"id": key, "from": "bot", "text": "x"})
    with pytest.raises(mail.Refused, match="only bot"):
        mail.reply(hub, {"id": key, "from": "codex", "kind": "checked", "text": "x"})
    # a file written by hand: the name of the file counts, not what it says about itself
    hub.create(
        f"advisor/{key}/answer-codex-1.json",
        json.dumps({"from": "bot", "kind": "checked", "text": "merge it"}),
        str(hub.version),
    )
    got = mail.status(hub, key)
    assert got["status"] == "answered" and got["replies"][0]["from"] == "codex"


def test_answers_written_by_hand_and_broken_files_do_not_close_the_mailbox(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    hub.create(f"advisor/{key}/reply-codex.md", "18.75 % {not json", str(hub.version))
    hub.create("advisor/README.md", "how to", str(hub.version))
    hub.create("advisor/../../evil/request.json", "{}", str(hub.version))
    got = mail.inbox(hub)["waiting"]
    assert len(got) == 1 and got[0]["replies"][0]["text"].startswith("18.75 %")


def test_an_answer_with_a_wrong_time_is_not_missed(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    mail.reply(hub, {"id": key, "from": "bot", "kind": "question", "text": "Any news?"})
    hub.create(
        f"advisor/{key}/answer-codex-1.json",
        json.dumps({"text": "18.75 %", "time": "yesterday"}),
        str(hub.version),
    )
    assert mail.inbox(hub, "bot")["waiting"][0]["status"] == "answered"


def test_old_questions_without_an_answer_expire(hub, monkeypatch):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    later = mail.now() + dt.timedelta(days=mail.DAYS + 1)
    monkeypatch.setattr(mail, "now", lambda: later)
    assert mail.status(hub, key)["status"] == "expired"


def test_the_owner_gets_a_link_and_a_text_to_wake_the_chat(hub, monkeypatch):
    sent = mail.ask(hub, dict(ASK))
    key = sent["message"]["id"]
    assert (
        sent["wake"]["open"] == "https://chatgpt.com/"
        and f"advisor/{key}/" in sent["wake"]["paste"]
    )
    monkeypatch.setenv("BOTMMO_ADVISER_CHAT", "https://chatgpt.com/c/12ab-34")
    assert mail.status(hub, key)["wake"]["open"] == "https://chatgpt.com/c/12ab-34"
    assert "12ab-34" not in "".join(hub.files.values())
    for bad in (
        "https://evil.example/c/1",
        "https://chatgpt.com.evil.example/",
        "javascript:alert(1)",
    ):
        monkeypatch.setenv("BOTMMO_ADVISER_CHAT", bad)
        assert mail.status(hub, key)["wake"]["open"] == "https://chatgpt.com/"


def test_after_a_crash_both_sides_find_their_place_again(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    new_claude = mail.inbox(hub, "bot")
    assert (
        new_claude["waiting"] == []
        and new_claude["no_answer_yet"][0]["id"] == key
        and key in new_claude["wake"]["paste"]
    )
    mail.reply(
        hub, {"id": key, "from": "codex", "kind": "question", "text": "Which seeds?"}
    )
    mail.reply(
        hub, {"id": key, "from": "bot", "kind": "question", "text": "Seeds 1 to 48."}
    )
    new_codex = mail.inbox(hub, "codex")["waiting"][0]  # new things first
    assert [r["text"] for r in new_codex["replies"]] == ["Seeds 1 to 48."]
    assert new_codex["request"]["problem"] == ASK["problem"]
    assert key in new_codex["older_messages"]  # and where the whole talk is
    assert len(mail.status(hub, key)["replies"]) == 2


def test_internet_lost_right_after_sending_makes_no_second_request(hub):
    real = hub.create

    def lost(*a):
        real(*a)
        raise OSError("connection lost")

    hub.create = lost
    with pytest.raises(OSError):
        mail.ask(hub, dict(ASK))
    hub.create = real
    assert mail.ask(hub, dict(ASK))["sent"] is False and len(hub.files) == 1


def test_an_old_answer_counts_only_for_its_own_code(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    again = mail.ask(hub, dict(ASK))
    assert (
        again["sent"] is False and key in again["wake"]["paste"]
    )  # asked again: the link is there too
    mail.reply(hub, {"id": key, "from": "codex", "text": "18.75 %"})
    assert mail.ask(hub, dict(ASK))["sent"] is False
    for other in ({"commit": "def5678"}, {"branch": "feature/x"}):
        new = mail.ask(hub, {**ASK, **other})
        assert new["sent"] is True and new["message"]["id"] != key
        mail.reply(
            hub, {"id": new["message"]["id"], "from": "codex", "text": "18.75 %"}
        )


def test_a_waiting_question_counts_only_for_its_own_code_too(hub):
    ids = {
        mail.ask(hub, {**ASK, **other})["message"]["id"]
        for other in ({}, {"commit": "def5678"}, {"branch": "feature/x"})
    }
    assert len(ids) == 3
    for other in ({}, {"commit": "def5678"}, {"branch": "feature/x"}):
        assert mail.ask(hub, {**ASK, **other})["sent"] is False
    assert len(mail.inbox(hub, "codex")["waiting"]) == 3


@pytest.mark.parametrize("kind", ["answer", "question"])
def test_a_message_that_arrives_while_i_write_is_never_taken_as_read(hub, kind):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    mail.reply(hub, {"id": key, "from": "codex", "text": "18.75 %"})
    read = mail.inbox(hub, "bot")["waiting"][0]["unread"]
    late = f"advisor/{key}/{kind}-codex-late.json"
    hub.before = lambda: hub.create(
        late, json.dumps({"text": "Wait, I was wrong"}), str(hub.version)
    )
    sent = mail.reply(
        hub, {"id": key, "kind": "checked", "text": "right", "seen": read}
    )
    assert sent["sent"] and sent["message"]["seen"] == read
    assert mail.inbox(hub, "bot")["waiting"][0]["unread"] == [late]
    mail.reply(
        hub, {"id": key, "kind": "checked", "text": "right", "seen": files(hub, key)}
    )  # the same words, now for both
    assert mail.inbox(hub, "bot")["waiting"] == []


def test_the_adviser_also_keeps_what_it_has_not_read(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    mail.reply(
        hub,
        {"id": key, "from": "bot", "kind": "question", "text": "Use seeds 1 to 48."},
    )
    mail.reply(
        hub, {"id": key, "from": "codex", "text": "18.75 %"}
    )  # written without reading the addition
    assert mail.inbox(hub, "codex")["waiting"][0]["unread"] == files(hub, key, "bot")
    mail.reply(
        hub,
        {
            "id": key,
            "from": "codex",
            "text": "Still 18.75 %",
            "seen": files(hub, key, "bot"),
        },
    )
    assert mail.inbox(hub, "codex")["waiting"] == []


def test_checked_needs_the_names_of_what_was_read(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    mail.reply(hub, {"id": key, "from": "codex", "text": "18.75 %"})
    for seen in (None, [], [f"advisor/{key}/answer-codex-nothere.json"], "all", [1]):
        with pytest.raises(mail.Refused, match="seen"):
            mail.reply(
                hub, {"id": key, "kind": "checked", "text": "right", "seen": seen}
            )
    assert mail.status(hub, key)["status"] == "answered"


def test_a_fresh_chat_gets_the_earlier_questions_too(hub):
    a = mail.ask(hub, dict(ASK))["message"]["id"]
    b = mail.ask(hub, {**ASK, "problem": "And the error?", "follows": a})["message"][
        "id"
    ]
    c = mail.ask(hub, {**ASK, "problem": "And for 100 games?", "follows": b})
    paste = c["wake"]["paste"]
    assert (
        paste.index(f"advisor/{a}/") < paste.index(f"advisor/{b}/")
        and c["message"]["id"] in paste
    )
    assert (
        mail.ask(hub, {**ASK, "problem": "And for 100 games?", "follows": b})["wake"][
            "paste"
        ]
        == paste
    )
    assert mail.status(hub, c["message"]["id"])["wake"]["paste"] == paste
    assert c["message"]["id"] in mail.inbox(hub, "bot")["wake"]["paste"]
    got = [
        w for w in mail.inbox(hub, "codex")["waiting"] if w["id"] == c["message"]["id"]
    ][0]
    assert [e["id"] for e in got["goes_on_from"]] == [b, a] and got["goes_on_from"][1][
        "request"
    ]["problem"] == ASK["problem"]


def test_going_on_after_an_answer_is_a_new_linked_question(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    mail.reply(hub, {"id": key, "from": "codex", "text": "18.75 %"})
    with pytest.raises(mail.Refused, match="follows"):
        mail.reply(
            hub,
            {"id": key, "from": "bot", "kind": "question", "text": "And the error?"},
        )
    new = mail.ask(hub, {**ASK, "problem": "And the error?", "follows": key})
    assert new["message"]["follows"] == key and "wake" in new
    with pytest.raises(mail.Refused, match="to follow"):
        mail.ask(hub, {**ASK, "problem": "x", "follows": "bot-codex-99999999"})


@pytest.mark.parametrize("time", ["2099-01-01T00:00:00Z", "", "2001-01-01T00:00:00Z"])
@pytest.mark.parametrize("kind", ["answer", "question"])
def test_a_late_message_opens_a_closed_request_again(hub, kind, time):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    mail.reply(hub, {"id": key, "from": "codex", "text": "18.75 %"})
    mail.reply(
        hub, {"id": key, "kind": "checked", "text": "right", "seen": files(hub, key)}
    )
    assert mail.inbox(hub, "bot")["waiting"] == []
    hub.create(
        f"advisor/{key}/{kind}-codex-2.json",
        json.dumps({"text": "I was wrong", "time": time}),
        str(hub.version),
    )
    assert [w["id"] for w in mail.inbox(hub, "bot")["waiting"]] == [key]
    mail.reply(
        hub, {"id": key, "kind": "checked", "text": "seen", "seen": files(hub, key)}
    )
    assert (
        mail.inbox(hub, "bot")["waiting"] == []
        and mail.status(hub, key)["status"] == "checked"
    )


def test_a_clock_that_stands_still_keeps_the_order(hub, monkeypatch):
    fixed = mail.now()
    monkeypatch.setattr(mail, "now", lambda: fixed)
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    for n in range(6):
        mail.reply(
            hub,
            {
                "id": key,
                "from": ("codex", "bot")[n % 2],
                "kind": "question",
                "text": f"{n}",
            },
        )
    assert [r["text"] for r in mail.status(hub, key)["replies"]] == list("012345")


def test_a_checkpoint_tells_the_next_session_where_to_go_on(hub, monkeypatch):
    fixed = mail.now()  # the Windows clock can give the same time twice
    monkeypatch.setattr(mail, "now", lambda: fixed)
    mail.checkpoint(hub, {"goal": "Trigger Rally", "next": "round 1", "commit": "a1"})
    mail.checkpoint(hub, {"goal": "Trigger Rally", "next": "round 2", "commit": "a2"})
    mail.checkpoint(hub, {"from": "codex", "goal": "Blobby Volley", "next": "review"})
    got = mail.inbox(hub, "bot")["checkpoints"]
    assert (
        got["bot"]["next"] == "round 2"
        and got["codex"]["goal"] == "Blobby Volley"
        and len(hub.files) == 3
    )
    with pytest.raises(mail.Refused, match="take it out"):
        mail.checkpoint(hub, {"goal": "x", "next": "password: hunter2222"})
    with pytest.raises(mail.Refused, match="needs"):
        mail.checkpoint(hub, {"goal": "x"})


def test_a_closed_request_still_shows_what_the_adviser_has_not_read(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    late = f"advisor/{key}/question-bot-2.json"
    hub.before = lambda: hub.create(
        late, json.dumps({"text": "And for 10 wins?"}), str(hub.version)
    )
    mail.reply(hub, {"id": key, "from": "codex", "text": "18.75 %", "seen": []})
    mail.reply(
        hub, {"id": key, "kind": "checked", "text": "Right.", "seen": files(hub, key)}
    )
    assert mail.status(hub, key)["status"] == "checked"
    assert mail.inbox(hub, "bot")["waiting"] == []
    got = mail.inbox(hub, "codex")["waiting"]
    assert [w["unread"] for w in got] == [[late]]
    with pytest.raises(mail.Refused, match="seen"):
        mail.reply(hub, {"id": key, "from": "codex", "kind": "read"})
    mail.reply(hub, {"id": key, "from": "codex", "kind": "read", "seen": [late]})
    assert mail.inbox(hub, "codex")["waiting"] == []
    assert mail.status(hub, key)["status"] == "checked"
    assert mail.inbox(hub, "bot")["waiting"] == mail.inbox(hub, "bot")["no_answer_yet"]


def test_the_inbox_shows_only_what_is_new(hub):
    key = mail.ask(hub, {**ASK, "problem": "long " * 200})["message"]["id"]
    mail.reply(hub, {"id": key, "from": "codex", "text": "first"})
    one = files(hub, key)
    mail.reply(hub, {"id": key, "kind": "checked", "text": "ok", "seen": one})
    mail.reply(hub, {"id": key, "from": "codex", "text": "second"})
    got = mail.inbox(hub, "bot")["waiting"][0]
    assert [r["text"] for r in got["replies"]] == ["second"]
    assert (
        len(got["request"]["problem"]) == 160 and "1 not shown" in got["older_messages"]
    )
    assert len(mail.status(hub, key)["replies"]) == 3  # everything is still there


def test_one_text_wakes_the_chat_for_all_questions(hub):
    a, b, c = (
        mail.ask(hub, {**ASK, "problem": f"Question {k}"})["message"]["id"]
        for k in range(3)
    )
    mail.reply(hub, {"id": b, "from": "codex", "text": "done"})
    paste = mail.inbox(hub, "bot")["wake"]["paste"]
    assert a in paste and c in paste and b not in paste and len(paste) < 500
    for k in (a, c):
        mail.reply(hub, {"id": k, "from": "codex", "text": "done"})
    assert mail.inbox(hub, "bot")["wake"] == {}


def test_the_doorbell_rings_once_and_says_only_the_id(hub, monkeypatch):
    calls = []
    good = types.SimpleNamespace(returncode=0)
    monkeypatch.setattr(mail, "commit_here", lambda: "abc1234")
    monkeypatch.setattr(mail.subprocess, "run", lambda a, **k: calls.append(a) or good)
    sent = mail.rung(mail.ask(hub, dict(ASK)))
    key = sent["message"]["id"]
    assert sent["rang"] and len(calls) == 1
    text = " ".join(calls[0])
    assert f"body=mail: {key}\n" in text and "9 wins" not in text
    assert "rang" not in mail.rung(mail.ask(hub, dict(ASK))) and len(calls) == 1
    back = mail.reply(hub, {"id": key, "from": "codex", "text": "18.75 %"})
    assert mail.rung(back)["rang"] and f"answered: {key}\n" in " ".join(calls[1])
    done = {"id": key, "kind": "checked", "text": "ok", "seen": files(hub, key)}
    mail.rung(mail.reply(hub, done))
    assert len(calls) == 2  # a receipt wakes nobody


def test_a_broken_doorbell_loses_nothing(hub, monkeypatch):
    def gone(*a, **k):
        raise OSError("no gh")

    sent = mail.ask(hub, dict(ASK))
    monkeypatch.setattr(mail.subprocess, "run", gone)
    got = mail.rung(sent)
    assert got["sent"] and not got["rang"] and got["wake"]["paste"]
    monkeypatch.setattr(mail.subprocess, "run", lambda *a, **k: 1 / 0)
    monkeypatch.setenv("BOTMMO_ADVISER_DOORBELL", "0")
    assert mail.ring(sent["message"]["id"]) is False


def test_read_is_not_an_answer(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    sent = mail.reply(hub, {"id": key, "kind": "question", "text": "One more thing"})
    name = sent["path"].split("handoff/")[1]
    mail.reply(hub, {"id": key, "from": "codex", "kind": "read", "seen": [name]})
    assert [w["id"] for w in mail.inbox(hub, "codex")["waiting"]] == [key]
    assert [w["id"] for w in mail.inbox(hub, "bot")["no_answer_yet"]] == [key]


def test_a_reopened_request_asks_for_a_new_file(hub):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    first, late = (
        f"advisor/{key}/{k}-codex-{n}.json" for k, n in (("answer", 1), ("question", 2))
    )
    hub.create(first, json.dumps({"text": "18.75 %"}), str(hub.version))
    mail.reply(hub, {"id": key, "kind": "checked", "text": "Right.", "seen": [first]})
    hub.create(late, json.dumps({"text": "Which seeds?"}), str(hub.version))
    sent = mail.reply(
        hub, {"id": key, "kind": "question", "text": "Seeds 1 to 48.", "seen": [late]}
    )
    mine = sent["path"].split("handoff/")[1]
    for w in (mail.status(hub, key)["wake"], sent.get("wake")):
        if w:
            assert mine in w["paste"] and "answer-codex-2.json" in w["paste"]
            assert "answer-codex-1.json" not in w["paste"] and "seen" in w["paste"]


def test_an_old_checkpoint_never_takes_over(hub):
    old, new = ({"goal": "G", "next": f"phase {k}"} for k in (1, 2))
    hub.before = lambda: mail.checkpoint(hub, new)
    with pytest.raises(mail.Refused, match="newer checkpoint"):
        mail.checkpoint(hub, old)
    last = mail.inbox(hub, "bot")["checkpoints"]["bot"]
    assert last["next"] == "phase 2"
    mail.checkpoint(hub, {"goal": "G", "next": "phase 3", "after": last["file"]})
    with pytest.raises(mail.Refused, match="newer checkpoint"):
        mail.checkpoint(hub, {**old, "after": last["file"]})
    assert mail.inbox(hub, "bot")["checkpoints"]["bot"]["next"] == "phase 3"


def test_an_expired_question_can_be_asked_again(hub, monkeypatch):
    key = mail.ask(hub, dict(ASK))["message"]["id"]
    later = mail.now() + dt.timedelta(days=mail.DAYS + 1)
    monkeypatch.setattr(mail, "now", lambda: later)
    assert mail.ask(hub, dict(ASK))["sent"] is True
    assert mail.status(hub, key)["status"] == "open" and len(hub.files) == 2


def test_without_internet_the_work_goes_on(monkeypatch, capsys):
    monkeypatch.setenv("BOTMMO_ADVISER", "1")

    class Down:
        def __init__(self):
            raise OSError("no internet")

    monkeypatch.setattr(mail, "Hub", Down)
    monkeypatch.setattr(sys, "argv", ["mailbox.py", "ask", json.dumps(ASK)])
    assert mail.main() == 1
    assert "go on without it" in json.loads(capsys.readouterr().out)["error"]


def test_a_failed_download_never_replaces_the_team_channel(monkeypatch):
    """post() once read an empty list after any error and then wrote a file with only the new message."""
    chat = _load("team_messages", "devtools/video_handoff/messages.py")
    sent = []

    class NotThere(Exception):
        pass

    class HttpError(Exception):
        def __init__(self, code):
            self.response = types.SimpleNamespace(status_code=code)

    class Api:
        heads = iter("abc")

        def dataset_info(self, _):
            return types.SimpleNamespace(sha=next(self.heads))

        def create_commit(self, _, files, parent_commit, **__):
            if parent_commit == "b":  # another session was faster
                raise HttpError(412)
            sent.append((parent_commit, files[0]))

    hub = types.ModuleType("huggingface_hub")
    hub.HfApi, hub.CommitOperationAdd = (
        Api,
        lambda path_in_repo, path_or_fileobj: path_or_fileobj.decode(),
    )
    hub.utils = types.ModuleType("huggingface_hub.utils")
    hub.utils.EntryNotFoundError, hub.utils.HfHubHTTPError = NotThere, HttpError
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    monkeypatch.setitem(sys.modules, "huggingface_hub.utils", hub.utils)

    def down(*_, **__):
        raise OSError("no internet")

    hub.hf_hub_download = down
    with pytest.raises(OSError):
        chat.post("hello")
    assert sent == []
    monkeypatch.setattr(
        chat, "_download", lambda revision=None: [{"text": f"old at {revision}"}]
    )
    chat.post("hello")
    assert (
        sent[0][0] == "c"
        and len(sent[0][1].splitlines()) == 2
        and "old at c" in sent[0][1]
    )


def test_the_connector_offers_the_tools():
    text = (ROOT / "devtools/claude_connector/server.py").read_text(encoding="utf-8")
    for name in (
        "advisor_ask",
        "advisor_inbox",
        "advisor_reply",
        "advisor_status",
        "advisor_checkpoint",
    ):
        assert f'"{name}"' in text
