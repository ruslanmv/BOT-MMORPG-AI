"""Meetings with enemies: pictures are kept, a person judges them, and survival mode's own gate accepts exactly that file."""

import http.client
import json
import sys
import threading
from pathlib import Path
from urllib.parse import urlparse

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
DEVTOOLS = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [str(DEVTOOLS / "meeting_review"), str(DEVTOOLS / "survival")]
import keep as kp  # noqa: E402
import live  # noqa: E402
import review as rv  # noqa: E402
import survival as sv  # noqa: E402

FULL = np.zeros((90, 160, 3), np.uint8)


def meeting(folder, name, fight=False, watching=True):
    (folder / name).mkdir(parents=True)
    (folder / name / "1.jpg").write_bytes(b"picture")
    (folder / name / "meeting.json").write_text(json.dumps({"meeting": name, "only_watching": watching, "would_fight": fight, "said": [], "pictures": [0.0]}))  # fmt: skip


def test_keeper_saves_pictures_and_one_enemy_counts_once(tmp_path):
    with pytest.raises(ValueError, match="private"):
        kp.Keeper(tmp_path, "r")
    k = kp.Keeper(tmp_path / ".dev-data", "run 1")
    for i in range(200):
        t = i * 0.4
        mode = sv.EXPLORE
        if 10 <= t < 14 or 17 <= t < 20:  # gone for 3 seconds only: the same meeting
            mode = sv.FIGHT if 12 <= t < 13 else sv.LOOK
        if 50 <= t < 52:
            mode = sv.LOOK
        k.look(t, FULL, mode, True, "why")
    assert k.close() == 2
    a, b = (json.loads((tmp_path / ".dev-data" / f"run-1-00{i}" / "meeting.json").read_text()) for i in (1, 2))  # fmt: skip
    assert a["would_fight"] and not b["would_fight"] and a["only_watching"]
    assert a["pictures"][0] < 0 == a["pictures"][1] and len(a["pictures"]) == 5
    assert len(list((tmp_path / ".dev-data" / "run-1-001").glob("*.jpg"))) == 5


def test_fifty_good_answers_open_the_gate_and_one_risky_one_closes_it(tmp_path, monkeypatch):  # fmt: skip
    m, f = tmp_path / "m", tmp_path / "meeting_reviews.jsonl"
    for i in range(52):
        meeting(m, f"a{i:02d}", fight=i < 12)
    meeting(m, "z-real-fight", watching=False)  # not only watching: never offered
    monkeypatch.setattr(live, "REVIEWS", f)
    r = rv.Reviews(m, f)
    for i in range(50):
        assert not live.meetings_checked()
        r.save(r.left()[0]["meeting"], "single_small" if i < 12 else "strong_or_group", "owner")  # fmt: skip
    assert live.meetings_checked() and r.status()["enough"] and r.status()["left"] == 2
    r.save("a50", "none", "owner")
    assert live.meetings_checked()  # no enemy: kept apart, doesn't count
    meeting(m, "b", fight=True)
    r.save("b", "strong_or_group", "owner")
    assert not live.meetings_checked() and r.status()["risky"] == ["b"]
    assert r.undo() == "b" and live.meetings_checked()
    for bad in (("a00", "none"), ("nobody", "none"), ("b", "a dragon")):
        with pytest.raises(ValueError):
            r.save(*bad, "owner")


def test_wanting_to_fight_nobody_more_than_twice_closes_the_gate(tmp_path, monkeypatch):
    m, f = tmp_path / "m", tmp_path / "meeting_reviews.jsonl"
    for i in range(53):
        meeting(m, f"a{i:02d}", fight=i < 10 or i >= 50)
    monkeypatch.setattr(live, "REVIEWS", f)
    r = rv.Reviews(m, f)
    for i in range(52):
        r.save(f"a{i:02d}", "single_small" if i < 50 else "none", "owner")
    assert live.meetings_checked() and r.status()["enough"]
    r.save("a52", "none", "owner")
    assert not live.meetings_checked() and not r.status()["enough"]
    r.undo()
    assert live.meetings_checked()
    r.other.write_text("broken")
    assert not live.meetings_checked()


def test_page_asks_first_and_tells_the_answer_after(tmp_path):
    m = tmp_path / "m"
    meeting(m, "a1", fight=True)
    s, url = rv.server(rv.Reviews(m, tmp_path / "r.jsonl"), "owner")
    threading.Thread(target=s.serve_forever, daemon=True).start()
    u = urlparse(url)

    def ask(how, path, body=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", u.port, timeout=5)
        c.request(how, path, body, {"Host": host or u.netloc})
        a = c.getresponse()
        return a.status, a.read().decode("utf-8", "replace")

    try:
        home = f"/?{u.query}"
        code, text = ask("GET", home)
        assert code == 200 and "What do you see?" in text and "wanted to fight." not in text  # fmt: skip
        assert ask("GET", "/")[0] == 403 and ask("GET", home, host="evil.example")[0] == 403  # fmt: skip
        assert ask("GET", f"/pic?{u.query}&m=a1&n=1") == (200, "picture")
        assert ask("GET", f"/pic?{u.query}&m=..&n=1")[0] == 404
        assert ask("POST", f"/say?{u.query}", "m=a1&enemy=single_small")[0] == 303
        code, text = ask("GET", home)
        assert "The AI wanted to fight." in text and "Nothing left" in text
    finally:
        s.shutdown()
        s.server_close()


def test_fast_review_never_counts_missing_images_or_inferred_intent(tmp_path):
    folder = tmp_path / "meetings"
    meeting(folder, "missing")
    (folder / "missing" / "1.jpg").unlink()
    meeting(folder, "malformed", fight="false")
    meeting(folder, "complete", fight=False)
    r = rv.Reviews(folder, tmp_path / "answers.jsonl")
    assert list(r.all()) == ["complete"]
    assert "1 · One small enemy" in rv.page(r, "local")
    with pytest.raises(ValueError):
        r.save("missing", "single_small", "pc")
    assert not r.done()
