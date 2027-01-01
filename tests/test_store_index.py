"""The online game list (docs/online-store-design.md): new games without a new app version, safely."""

import base64
import hashlib
import json
import sys
from pathlib import Path

import pytest

from bot_mmorpg.plugins.ai_training import signing, store, store_index
from bot_mmorpg.plugins.gameplay import packages

REPO = Path(__file__).resolve().parents[1]
PIC = b"\xff\xd8\xff" + b"picture" * 20
SHA = hashlib.sha256(PIC).hexdigest()


def game(name="kart", **more):
    return {
        "id": name, "title": name.title(), "repo": f"ruslanmv/autoteach-{name}", "revision": "a" * 40,
        "state": "live", "place": "app", "kind": "runnable", "cover": SHA, "needs": ["play.v1"], **more,
    }  # fmt: skip


class Net:
    """A tiny Hugging Face: a list, covers, and a cable that can be pulled."""

    def __init__(self, *games, number=1):
        self.put(number, *games)
        self.asked, self.down = [], False

    def put(self, number, *games):
        self.list = json.dumps(
            {"schema": store_index.SCHEMA, "number": number, "updated": "2027-01-01T00:00:00Z", "games": list(games)}
        ).encode()  # fmt: skip

    def __call__(self, url, limit):
        self.asked.append(
            url.removeprefix(store_index.BASE)
            if hasattr(url, "removeprefix")
            else url.replace(store_index.BASE, "")
        )
        if self.down:
            raise store.StoreError("could not reach Hugging Face")
        return self.list if url.endswith("/store.json") else PIC


def names(r):
    return [g["id"] for g in r["games"]]


def have(root, name="kart", revision="a" * 40, **more):
    d = root / "premium" / "store" / f"ruslanmv__autoteach-{name}"
    d.mkdir(parents=True)
    src = {
        "repo_id": f"ruslanmv/autoteach-{name}",
        "revision": revision,
        "approved": True,
        "kind": "runnable",
        **more,
    }
    (d / "store_source.json").write_text(json.dumps(src))
    return d


def test_a_new_game_appears_without_a_new_app_and_the_list_is_asked_for_at_most_once_an_hour(
    tmp_path,
):
    net = Net(game())
    assert names(store_index.load(tmp_path, net, now=1000)) == ["kart"]
    net.put(2, game(), game("plane"))
    assert names(store_index.load(tmp_path, net, now=1000 + 1800)) == ["kart"]
    assert len(net.asked) == 1
    assert names(store_index.load(tmp_path, net, now=1000 + 3700)) == ["kart", "plane"]
    net.put(3, game("plane"))
    assert names(store_index.load(tmp_path, net, refresh=True, now=5000)) == [
        "plane"
    ]  # the ↻ button


def test_offline_shows_the_last_good_list_and_says_so(tmp_path):
    net = Net(game())
    store_index.load(tmp_path, net, now=1000)
    net.down = True
    r = store_index.load(tmp_path, net, refresh=True, now=1001)
    assert names(r) == ["kart"] and r["offline"] and "reach" in r["problem"]
    with pytest.raises(store.StoreError):
        store_index.load(tmp_path / "other-pc", net)


@pytest.mark.parametrize("raw", [b"{", b"[]", b'{"schema":"x","number":9,"games":[]}', b'{"schema":"bot-mmorpg-store.v1","number":true,"games":[]}'])  # fmt: skip
def test_a_broken_or_older_list_never_replaces_the_good_one(tmp_path, raw):
    net = Net(game(), number=5)
    store_index.load(tmp_path, net, now=1000)
    net.list = raw
    assert names(store_index.load(tmp_path, net, refresh=True)) == ["kart"]
    net.put(4, game("old"))
    assert names(store_index.load(tmp_path, net, refresh=True)) == ["kart"]


def test_with_the_admins_key_only_a_signed_list_counts(tmp_path, monkeypatch):
    secret = bytes(range(32))
    public = signing.public_key(secret)
    monkeypatch.setattr(signing, "TRUSTED_KEYS", {signing.key_id(public): public.hex()})
    net = Net(game())
    with pytest.raises(store.StoreError, match="signed"):
        store_index.load(tmp_path, net)
    data = json.loads(net.list)
    data["key_id"] = signing.key_id(public)
    data["signature"] = signing.sign(secret, store_index.body(data)).hex()
    net.list = json.dumps(data).encode()
    assert names(store_index.load(tmp_path, net)) == ["kart"]
    data["games"].append(game("sneaky"))  # changed after signing
    net.list = json.dumps(data).encode()
    assert names(store_index.load(tmp_path, net, refresh=True)) == ["kart"]


def test_internet_only_games_strange_entries_and_bad_links_stay_out(tmp_path):
    net = Net(
        game("web-only", place="web"), game("odd", state="??"), game("norev", revision="main"), {"repo": 5}, "x",
        game("other", repo="someone/not-ours"), game(site="javascript:alert(1)", cover="../../x"),
    )  # fmt: skip
    (g,) = store_index.load(tmp_path, net)["games"]
    assert g["id"] == "kart" and g["site"] == "" and g["cover"] == ""


def test_update_retired_and_ai_for_a_newer_app(tmp_path):
    have(tmp_path, revision="b" * 40)
    have(tmp_path, "plane")
    net = Net(
        game(), game("plane", state="retired"), game("gone", state="retired"), game("future", needs=["teleport.v9"])
    )  # fmt: skip
    g = {x["id"]: x for x in store_index.load(tmp_path, net)["games"]}
    assert g["kart"]["installed"] and g["kart"]["update"]
    assert (
        g["plane"]["installed"] and not g["plane"]["update"]
    )  # whoever has it keeps it
    assert "gone" not in g
    assert g["future"]["needs_update"] and not g["kart"]["needs_update"]


def test_a_new_card_is_no_update_for_a_watching_ai_but_new_weights_are(tmp_path):
    have(tmp_path, revision="b" * 40, kind="watch", weights_sha256="c" * 64)
    for number, sha, update in ((1, "c" * 64, False), (2, "d" * 64, True)):
        net = Net(game(kind="watch", sha256=sha), number=number)
        (g,) = store_index.load(tmp_path, net, refresh=True)["games"]
        assert g["installed"] and g["update"] is update


def test_a_blocked_ai_cannot_be_played_any_more(tmp_path):
    d = have(tmp_path)
    man = {
        "schema": "play-package.v1",
        "kind": "runnable",
        "game_id": "carracing",
        "evidence": {"verdict": "PASS"},
    }
    (d / "play_manifest.json").write_text(json.dumps(man))
    assert "took this AI back" not in packages.scan(tmp_path)[0]["reason"]
    store_index.load(tmp_path, Net(game(state="blocked", why="it drives backwards")))
    (row,) = packages.scan(tmp_path)
    assert not row["playable"] and "it drives backwards" in row["reason"]

    class Manager:
        store_versions, gone = set(), []

        def policies(self):
            return []

        def register(self, p):
            raise AssertionError("a blocked AI must not be playable")

        def unregister(self, pid):
            self.gone.append(pid)

    packages.register_installed(Manager(), tmp_path)
    assert Manager.gone == [row["policy_id"]]


def test_covers_are_checked_kept_and_never_leave_their_folder(tmp_path):
    net = Net(game())
    r = store_index.cover(SHA, tmp_path, net)
    assert base64.b64decode(r["image_b64"]) == PIC
    net.down = True
    assert store_index.cover(SHA, tmp_path, net) == r  # from this PC
    (tmp_path / "premium/store-index/covers" / f"{SHA}.jpg").write_bytes(b"changed")
    with pytest.raises(store.StoreError):
        store_index.cover(SHA, tmp_path, net)
    net.down = False
    for wrong in ("b" * 64, "../secret", "", SHA + "/x"):
        with pytest.raises(store.StoreError):
            store_index.cover(wrong, tmp_path, net)


def test_the_publisher_takes_only_approved_ais_and_makes_a_list_the_app_accepts(
    tmp_path,
):
    pytest.importorskip("PIL")
    sys.path.insert(0, str(REPO))
    from PIL import Image

    from devtools.model_store import store_list

    Image.new("RGB", (640, 480), "red").save(tmp_path / "kart.jpg")
    repo = "ruslanmv/autoteach-kart"
    found = [
        dict(repo_id=r, title="T", game="Kart", genre="racing", summary="s", score="1/1", license="mit", kind="runnable",
             package="model", audience="public") for r in (repo, "player/autoteach-mine")
    ]  # fmt: skip
    catalog = [
        {
            "id": "kart-play",
            "repo": repo,
            "title": "Kart",
            "cover": "kart.jpg",
            "featured": 1,
            "links": {},
        }
    ]
    approved = {
        repo: {
            "weights_sha256": "c" * 64,
            "revision": "a" * 40,
            "approved_at": "2027-01-01",
        }
    }
    data, covers, notes = store_list.build(catalog, approved, found, 7, docs=tmp_path)
    assert [g["id"] for g in data["games"]] == ["kart-play"] and len(covers) == 1
    assert any("no tutorial" in n for n in notes)
    checked = store_index.check(json.dumps(data).encode(), 7)
    assert store_index._row(checked["games"][0])["cover"] in covers
    assert all(len(p) < store_index.MAX_COVER for p in covers.values())
    assert (
        store_list.changes(None, data)["new"] == [repo]
        and store_list.changes(data, data)["changed"] == []
    )
