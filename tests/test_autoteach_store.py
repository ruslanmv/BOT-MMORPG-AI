"""Model Store: search and download AutoTeach models from Hugging Face (fake hub, no network)."""

from __future__ import annotations

import json

import pytest

torch = pytest.importorskip("torch")

from bot_mmorpg.plugins.ai_training import export as ex  # noqa: E402
from bot_mmorpg.plugins.ai_training import runner as rn  # noqa: E402
from bot_mmorpg.plugins.ai_training import store  # noqa: E402
from tests.test_autoteach_runner import VISUAL, accept_gate, tiny  # noqa: E402,F401

SHA = "a" * 40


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
    return root / "premium" / "runs" / rec.job_id / "bundle"


def hub_entry(
    repo, tags=("bot-mmorpg-ai",), files=store.REQUIRED, private=False, **card
):
    return {
        "id": repo,
        "tags": list(tags),
        "private": private,
        "sha": SHA,
        "downloads": card.pop("downloads", 0),
        "likes": 0,
        "lastModified": "2026-12-12T06:54:33.000Z",
        "siblings": [{"rfilename": f} for f in files],
        "cardData": {"license": "apache-2.0", **card},
    }


class FakeHub:
    def __init__(self, models, bundle_dir=None, tamper=False):
        self.models = {m["id"]: m for m in models}
        self.bundle_dir, self.tamper, self.urls = bundle_dir, tamper, []

    def __call__(self, url, max_bytes):
        self.urls.append(url)
        assert url.startswith("https://huggingface.co/")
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


def test_search_lists_only_public_tagged_complete_models():
    hub = FakeHub(
        [
            hub_entry(
                "me/good",
                title="Flare screens",
                game_name="Flare",
                score="48/48",
                downloads=5,
            ),
            hub_entry("me/other", downloads=9),
            hub_entry("me/untagged", tags=("pytorch",)),
            hub_entry("me/secret", private=True),
            hub_entry("me/broken", files=("README.md",)),
        ]
    )
    found = store.search("flare", fetch=hub)
    assert [m["repo_id"] for m in found] == [
        "me/other",
        "me/good",
    ]  # most downloaded first
    good = found[1]
    assert (
        good["title"] == "Flare screens"
        and good["game"] == "Flare"
        and good["score"] == "48/48"
    )
    assert (
        good["page"] == "https://huggingface.co/me/good"
        and good["license"] == "apache-2.0"
    )
    assert "filter=bot-mmorpg-ai" in hub.urls[0] and "search=flare" in hub.urls[0]


def test_download_verifies_and_registers_as_testing(tmp_path, bundle):
    hub = FakeHub([hub_entry("me/good")], bundle_dir=bundle)
    out = store.download("me/good", tmp_path, fetch=hub)
    man = json.loads((bundle / "student_manifest.json").read_text())
    dest = tmp_path / "trained_models" / man["game_id"] / man["model_id"]
    assert out["status"] == "testing" and out["modelhub_dir"] == str(dest)
    assert out["revision"] == SHA and not out["already_installed"]
    ex.load_bundle(dest)  # still loads safely from ModelHub
    assert json.loads((dest / "profile.json").read_text())["status"] == "candidate"
    assert not (tmp_path / "active_model.json").exists()  # never activated
    assert [m["repo_id"] for m in store.installed(tmp_path)] == ["me/good"]
    again = store.download("me/good", tmp_path, fetch=hub)
    assert again["already_installed"] is True


def test_download_refuses_tampered_untagged_and_bad_names(tmp_path, bundle):
    bad = FakeHub([hub_entry("me/good")], bundle_dir=bundle, tamper=True)
    with pytest.raises(store.StoreError, match="safety check"):
        store.download("me/good", tmp_path, fetch=bad)
    assert not (tmp_path / "trained_models").exists()  # nothing kept
    hub = FakeHub([hub_entry("me/plain", tags=("pytorch",))], bundle_dir=bundle)
    with pytest.raises(store.StoreError, match="tagged"):
        store.download("me/plain", tmp_path, fetch=hub)
    for name in ("../etc", "noslash", "a/b/c", "me/good?x=1"):
        with pytest.raises(store.StoreError, match="owner/name"):
            store.download(name, tmp_path, fetch=hub)
    with pytest.raises(store.StoreError, match="only talks to huggingface.co"):
        store._fetch("https://example.com/x", 10)


def test_store_routes(tmp_path, bundle):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.ai_training.api import make_router

    hub = FakeHub([hub_entry("me/good", title="Flare screens")], bundle_dir=bundle)
    app = FastAPI()
    app.include_router(
        make_router(expected_token="t", data_root=tmp_path, store_fetch=hub)
    )
    c = TestClient(app)
    h = {"X-Auth-Token": "t"}
    assert c.post("/premium/store/search", json={"query": ""}).status_code == 401
    models = c.post("/premium/store/search", json={"query": ""}, headers=h).json()[
        "models"
    ]
    assert models[0]["title"] == "Flare screens"
    r = c.post("/premium/store/download", json={"repo_id": "me/good"}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "testing"
    r = c.post("/premium/store/download", json={"repo_id": "nope"}, headers=h)
    assert r.status_code == 502 and "owner/name" in r.json()["detail"]
    assert (
        c.get("/premium/store/installed", headers=h).json()["models"][0]["repo_id"]
        == "me/good"
    )
