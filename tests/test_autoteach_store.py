"""Model Store: search, approve, inspect, download and try AutoTeach models (fake hub, no network)."""

from __future__ import annotations

import base64
import io
import json

import pytest

torch = pytest.importorskip("torch")

from bot_mmorpg.plugins.ai_training import export as ex  # noqa: E402
from bot_mmorpg.plugins.ai_training import runner as rn  # noqa: E402
from bot_mmorpg.plugins.ai_training import signing  # noqa: E402
from bot_mmorpg.plugins.ai_training import store  # noqa: E402
from tests.test_autoteach_runner import VISUAL, tiny  # noqa: E402

SHA = "a" * 40
GOOD = "me/autoteach-good"


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    """A real exported AutoTeach bundle (tiny visual run)."""
    root = tmp_path_factory.mktemp("train")
    mp = pytest.MonkeyPatch()
    mp.setattr(rn.ev, "gate", lambda *a, **k: {"accepted": True, "reasons": []})
    try:
        p = tiny(VISUAL, min_improvement=0.0)
        rec = rn.AutoTeachManager(root).start(p.to_dict(), p.plan_hash, run_async=False)
    finally:
        mp.undo()
    assert rec.state == "review_ready", rec.reason
    b = root / "premium" / "runs" / rec.job_id / "bundle"
    from PIL import Image

    Image.new("RGB", (40, 30), (10, 200, 10)).save(b / "example.jpg")
    return b


def weights_sha(bundle):
    return json.loads((bundle / "student_manifest.json").read_text())["weights_sha256"]


def hub_entry(
    repo,
    tags=("bot-mmorpg-ai",),
    files=store.REQUIRED + ("example.jpg",),
    private=False,
    **card,
):
    return {
        "id": repo,
        "tags": list(tags),
        "private": private,
        "sha": SHA,
        "downloads": card.pop("downloads", 0),
        "likes": 0,
        "lastModified": "2026-12-12T06:54:33.000Z",
        "siblings": [{"rfilename": f, "size": 123} for f in files],
        "cardData": {"license": "apache-2.0", **card},
    }


class FakeHub:
    def __init__(
        self, models, bundle_dir=None, tamper=False, approved=None, approved_doc=None
    ):
        self.models = {m["id"]: m for m in models}
        self.bundle_dir, self.tamper, self.urls = bundle_dir, tamper, []
        self.approved_doc = (
            approved_doc if approved_doc is not None else {"models": approved or []}
        )

    def __call__(self, url, max_bytes):
        self.urls.append(url)
        assert url.startswith("https://huggingface.co/")
        if url == store.APPROVED_URL:
            return json.dumps(self.approved_doc).encode()
        if url.startswith("https://huggingface.co/api/models?"):
            return json.dumps(list(self.models.values())).encode()
        if url.startswith("https://huggingface.co/api/models/"):
            repo = url.split("/api/models/", 1)[1]
            if repo not in self.models:
                raise store.StoreError("model not found")
            return json.dumps(self.models[repo]).encode()
        repo, rest = url.split("https://huggingface.co/", 1)[1].split("/resolve/")
        assert rest.startswith(SHA + "/"), "downloads must pin the exact revision"
        data = (self.bundle_dir / rest.split("/", 1)[1]).read_bytes()
        if self.tamper and rest.endswith("model.pth"):
            data += b"x"
        return data


def test_only_prefixed_tagged_public_complete_models_and_approved_first(bundle):
    approved = [{"repo_id": "me/autoteach-good", "weights_sha256": weights_sha(bundle)}]
    hub = FakeHub(
        [
            hub_entry(
                "me/autoteach-good",
                title="Flare screens",
                game_name="Flare",
                score="48/48",
                game_genre="RPG",
            ),
            hub_entry("me/autoteach-other", downloads=9),
            hub_entry("me/flare-model", downloads=99),  # no autoteach- prefix
            hub_entry("me/autoteach-untagged", tags=("pytorch",)),
            hub_entry("me/autoteach-secret", private=True),
            hub_entry("me/autoteach-broken", files=("README.md",)),
        ],
        approved=approved,
    )
    found = store.search("flare", fetch=hub)
    assert [m["repo_id"] for m in found] == ["me/autoteach-good", "me/autoteach-other"]
    good, other = found
    assert (
        good["approved"] is True and other["approved"] is False
    )  # approved first, then downloads
    assert (
        good["title"] == "Flare screens"
        and good["genre"] == "rpg"
        and good["example"] == "example.jpg"
    )
    assert "filter=bot-mmorpg-ai" in hub.urls[0] and "search=flare" in hub.urls[0]


def test_approval_needs_the_exact_listed_weights(tmp_path, bundle):
    right = FakeHub(
        [hub_entry(GOOD)],
        bundle,
        approved=[{"repo_id": GOOD, "weights_sha256": weights_sha(bundle)}],
    )
    assert store.download(GOOD, tmp_path / "a", fetch=right)["approved"] is True
    wrong = FakeHub(
        [hub_entry(GOOD)],
        bundle,
        approved=[{"repo_id": GOOD, "weights_sha256": "0" * 64}],
    )
    with pytest.raises(store.CommunityNotAccepted, match="not approved or signed"):
        store.download(
            GOOD, tmp_path / "b", fetch=wrong
        )  # community needs the player's OK
    assert not (tmp_path / "b" / "trained_models").exists()
    got = store.download(GOOD, tmp_path / "b", fetch=wrong, accept_community=True)
    assert got["approved"] is False
    unlisted = FakeHub([hub_entry(GOOD)], bundle)
    got = store.download(GOOD, tmp_path / "c", fetch=unlisted, accept_community=True)
    assert got["approved"] is False
    src_file = (
        tmp_path
        / "c"
        / "premium"
        / "store"
        / "me__autoteach-good"
        / "store_source.json"
    )
    src = json.loads(src_file.read_text())
    assert src["approved"] is False and src["community_notice_accepted"] is True


def test_signed_list_is_required_once_the_admin_has_a_key(bundle, monkeypatch):
    secret = bytes(range(32))
    pub = signing.public_key(secret)
    monkeypatch.setattr(signing, "TRUSTED_KEYS", {signing.key_id(pub): pub.hex()})
    models = [{"repo_id": GOOD, "weights_sha256": weights_sha(bundle)}]
    unsigned = FakeHub([hub_entry(GOOD)], bundle, approved_doc={"models": models})
    assert store.search("", fetch=unsigned)[0]["approved"] is False
    body = json.dumps(models, sort_keys=True, separators=(",", ":")).encode()
    signed_doc = {
        "models": models,
        "key_id": signing.key_id(pub),
        "signature": signing.sign(secret, body).hex(),
    }
    assert (
        store.search(
            "", fetch=FakeHub([hub_entry(GOOD)], bundle, approved_doc=signed_doc)
        )[0]["approved"]
        is True
    )
    forged = dict(
        signed_doc,
        models=models + [{"repo_id": "me/autoteach-evil", "weights_sha256": "1" * 64}],
    )
    assert store.approved_list(FakeHub([], bundle, approved_doc=forged)) == {}


def test_signing_matches_rfc8032_and_model_approvals_detect_changes(bundle):
    sk = bytes.fromhex(
        "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
    )
    assert (
        signing.public_key(sk).hex()
        == "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    )
    assert signing.sign(sk, b"").hex().startswith("e5564300c360ac729086e2cc806e828a")
    man = (bundle / "student_manifest.json").read_bytes()
    appr = signing.make_approval(sk, GOOD, man)
    trusted = {appr["key_id"]: signing.public_key(sk).hex()}
    ok = signing.check_approval(appr, GOOD, man, weights_sha(bundle), trusted)
    assert ok["approved"] is True
    assert not signing.check_approval(
        appr, GOOD, man + b" ", weights_sha(bundle), trusted
    )["approved"]
    assert not signing.check_approval(appr, GOOD, man, "f" * 64, trusted)["approved"]
    assert not signing.check_approval(
        appr, "me/autoteach-x", man, weights_sha(bundle), trusted
    )["approved"]
    assert not signing.check_approval(appr, GOOD, man, weights_sha(bundle), {})[
        "approved"
    ]  # untrusted key


def test_details_show_labels_scores_and_example_picture(bundle):
    hub = FakeHub(
        [hub_entry(GOOD, game_genre="driving")],
        bundle,
        approved=[{"repo_id": GOOD, "weights_sha256": weights_sha(bundle)}],
    )
    d = store.details(GOOD, fetch=hub)
    man = json.loads((bundle / "student_manifest.json").read_text())
    assert (
        d["classes"] == man["label_schema"]["classes"]
        and d["compatible"] is True
        and d["approved"] is True
    )
    assert d["genre"] == "driving" and d["example_type"] == "image/jpeg"
    # pictures, not held-out episodes, for a picture model
    assert d["test"]["samples"] == man["metrics"]["candidate"]["samples"]
    assert (
        base64.b64decode(d["example_b64"])[:2] == b"\xff\xd8"
    )  # a JPEG, fetched by the sidecar


def test_download_verifies_registers_testing_and_try_it(tmp_path, bundle):
    official = [{"repo_id": GOOD, "weights_sha256": weights_sha(bundle)}]
    hub = FakeHub([hub_entry(GOOD)], bundle_dir=bundle, approved=official)
    out = store.download(GOOD, tmp_path, fetch=hub)
    man = json.loads((bundle / "student_manifest.json").read_text())
    dest = tmp_path / "trained_models" / man["game_id"] / man["model_id"]
    assert (
        out["status"] == "testing"
        and out["modelhub_dir"] == str(dest)
        and out["revision"] == SHA
    )
    ex.load_bundle(dest)
    assert json.loads((dest / "profile.json").read_text())["status"] == "candidate"
    assert not (tmp_path / "active_model.json").exists()  # never activated
    assert [m["repo_id"] for m in store.installed(tmp_path)] == [GOOD]
    assert store.download(GOOD, tmp_path, fetch=hub)["already_installed"] is True
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 30, 30)).save(buf, format="PNG")
    r = store.try_image(GOOD, tmp_path, buf.getvalue())
    assert r["label"] in man["label_schema"]["classes"] and r["sure"] in (
        "very sure",
        "fairly sure",
        "not sure",
    )
    assert abs(sum(x["p"] for x in r["scores"]) - 1.0) < 1e-3
    with pytest.raises(store.StoreError, match="not a picture"):
        store.try_image(GOOD, tmp_path, b"not an image")
    with pytest.raises(store.StoreError, match="download this model first"):
        store.try_image("me/autoteach-missing", tmp_path, buf.getvalue())


def test_an_update_keeps_the_older_model_in_my_models(tmp_path, bundle):
    """docs/online-store-design.md: ⬆ Update brings the new files; the player's older copy stays."""
    hub = FakeHub([hub_entry(GOOD)], bundle)
    first = store.download(GOOD, tmp_path, fetch=hub, accept_community=True)
    from pathlib import Path

    (mine,) = store.installed(tmp_path)  # the list compares this with its own
    assert (
        mine["weights_sha256"]
        == json.loads((bundle / "student_manifest.json").read_text())["weights_sha256"]
    )
    old = Path(first["modelhub_dir"]) / "student_manifest.json"
    man = json.loads(old.read_text())
    old.write_text(json.dumps({**man, "weights_sha256": "0" * 64}))  # an older AI
    second = store.download(GOOD, tmp_path, fetch=hub, accept_community=True)
    assert second["modelhub_dir"] == f"{first['modelhub_dir']}-{SHA[:7]}"
    assert json.loads(old.read_text())["weights_sha256"] == "0" * 64
    assert not second["already_installed"]
    again = store.download(GOOD, tmp_path, fetch=hub, accept_community=True)
    assert (
        again["modelhub_dir"] == second["modelhub_dir"] and again["already_installed"]
    )


def test_download_refuses_tampered_untagged_unprefixed_and_bad_names(tmp_path, bundle):
    with pytest.raises(store.StoreError, match="safety check"):
        store.download(
            GOOD,
            tmp_path,
            fetch=FakeHub([hub_entry(GOOD)], bundle, tamper=True),
            accept_community=True,
        )
    assert not (tmp_path / "trained_models").exists()  # nothing kept
    hub = FakeHub([hub_entry("me/autoteach-plain", tags=("pytorch",))], bundle)
    with pytest.raises(store.StoreError, match="tagged"):
        store.download("me/autoteach-plain", tmp_path, fetch=hub)
    with pytest.raises(store.StoreError, match="start with 'autoteach-'"):
        store.download("me/some-model", tmp_path, fetch=hub)
    for name in ("../etc", "noslash", "a/b/c", "me/autoteach-x?y=1"):
        with pytest.raises(store.StoreError, match="owner/name"):
            store.download(name, tmp_path, fetch=hub)
    with pytest.raises(store.StoreError, match="only talks to huggingface.co"):
        store._fetch("https://example.com/x", 10)


def test_store_routes(tmp_path, bundle):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from PIL import Image

    from bot_mmorpg.plugins.ai_training.api import make_router

    hub = FakeHub([hub_entry(GOOD, title="Flare screens")], bundle_dir=bundle)
    app = FastAPI()
    app.include_router(
        make_router(expected_token="t", data_root=tmp_path, store_fetch=hub)
    )
    c = TestClient(app)
    h = {"X-Auth-Token": "t"}
    assert c.post("/premium/store/search", json={"query": ""}).status_code == 401
    assert (
        c.post("/premium/store/search", json={"query": ""}, headers=h).json()["models"][
            0
        ]["title"]
        == "Flare screens"
    )
    assert c.post("/premium/store/details", json={"repo_id": GOOD}, headers=h).json()[
        "classes"
    ]
    r = c.post("/premium/store/download", json={"repo_id": GOOD}, headers=h)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "community_ok_needed"
    body = {"repo_id": GOOD, "accept_community": True}
    r = c.post("/premium/store/download", json=body, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "testing"
    assert r.json()["approved"] is False
    assert (
        c.post(
            "/premium/store/download", json={"repo_id": "nope"}, headers=h
        ).status_code
        == 502
    )
    assert (
        c.get("/premium/store/installed", headers=h).json()["models"][0]["repo_id"]
        == GOOD
    )
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (0, 0, 255)).save(buf, format="PNG")
    b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    r = c.post(
        "/premium/store/try", json={"repo_id": GOOD, "image_b64": b64}, headers=h
    )
    assert r.status_code == 200 and r.json()["scores"]
    assert (
        c.post(
            "/premium/store/try", json={"repo_id": GOOD, "image_b64": "%%%"}, headers=h
        ).status_code
        == 422
    )


def test_missing_model_is_not_reported_as_an_internet_problem(monkeypatch):
    import urllib.error

    def gone(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(store.urllib.request, "urlopen", gone)
    with pytest.raises(store.StoreError, match="not found on Hugging Face"):
        store._fetch("https://huggingface.co/api/models/x/autoteach-y", 10)


def test_dev_test_worlds_are_hidden_from_players_unless_asked(bundle, tmp_path):
    """The admin marks retro test-world models "dev": players don't see them by default."""
    w = weights_sha(bundle)
    approved = [
        {"repo_id": "me/autoteach-retro", "weights_sha256": w, "audience": "dev"},
        {"repo_id": "me/autoteach-modern", "weights_sha256": w, "audience": "public"},
        {"repo_id": "me/autoteach-old-entry", "weights_sha256": w},  # before audiences
    ]
    hub = FakeHub(
        [
            hub_entry("me/autoteach-retro"),
            hub_entry("me/autoteach-modern"),
            hub_entry("me/autoteach-old-entry"),
            hub_entry("you/autoteach-shared"),
            hub_entry("you/autoteach-test", tags=("bot-mmorpg-ai", store.DEV_TAG)),
        ],
        approved=approved,
    )
    players = {c["repo_id"]: c["audience"] for c in store.search("", fetch=hub)}
    assert players == {
        "me/autoteach-modern": "public",
        "me/autoteach-old-entry": "public",
        "you/autoteach-shared": "community",
    }
    devs = {
        c["repo_id"]: c["audience"]
        for c in store.search("", fetch=hub, include_dev=True)
    }
    assert devs["me/autoteach-retro"] == "dev" and devs["you/autoteach-test"] == "dev"

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.ai_training.api import make_router

    app = FastAPI()
    app.include_router(
        make_router(expected_token="t", data_root=tmp_path, store_fetch=hub)
    )
    c = TestClient(app)
    h = {"X-Auth-Token": "t"}
    got = c.post("/premium/store/search", json={"query": ""}, headers=h).json()[
        "models"
    ]
    assert "me/autoteach-retro" not in {m["repo_id"] for m in got}
    got = c.post(
        "/premium/store/search", json={"query": "", "include_dev": True}, headers=h
    )
    assert "me/autoteach-retro" in {m["repo_id"] for m in got.json()["models"]}
