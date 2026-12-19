"""Premium AutoTeach sidecar routes (/premium/*) and sidecar mounting."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import FastAPI
from fastapi.testclient import TestClient

from bot_mmorpg.plugins.ai_training.api import make_router

TOKEN = "t0k"
H = {"x-auth-token": TOKEN}
SEL = {
    "game_id": "autoteach_courier",
    "platform_id": "research_sim",
    "connector_id": "research_simulator",
    "mode": "visual_only",
    "task_id": "scene_recognition",
    "teacher_route": "none",
    "effort": "quick",
}


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    app.include_router(make_router(expected_token=TOKEN, data_root=tmp_path))
    return TestClient(app)


def test_auth_required(client):
    assert client.get("/premium/catalog").status_code == 401
    assert (
        client.get("/premium/catalog", headers={"x-auth-token": "bad"}).status_code
        == 401
    )


def test_catalog_and_status(client):
    cat = client.get("/premium/catalog", headers=H).json()
    assert {"quick", "balanced", "advanced"} <= set(cat["efforts"])
    assert any(c["connector_id"] == "ps5_elgato_hdmi" for c in cat["connectors"])
    assert {t["id"] for t in cat["teachers"]} == {
        "none",
        "planner",
        "ollabridge_local",
        "ollabridge_cloud",
    }
    st = client.get("/premium/status", headers=H).json()
    assert st["available"] and "no billing" in st["label"]


def test_plan_then_start_requires_matching_hash(client):
    r = client.post("/premium/plan", json={"selection": SEL}, headers=H)
    assert r.status_code == 200, r.text
    body = r.json()
    plan, h = body["plan"], body["plan_hash"]
    assert body["session"]["allowed"]
    bad = client.post(
        "/premium/jobs", json={"plan": plan, "approved_hash": "f" * 64}, headers=H
    )
    assert bad.status_code == 409
    plan_edit = dict(plan, epochs=plan["epochs"] + 1)
    assert (
        client.post(
            "/premium/jobs", json={"plan": plan_edit, "approved_hash": h}, headers=H
        ).status_code
        == 409
    )
    junk = dict(plan, argv=["python", "-c", "print(1)"])
    assert (
        client.post(
            "/premium/jobs", json={"plan": junk, "approved_hash": h}, headers=H
        ).status_code
        == 422
    )


def test_blocked_selection_explains_why(client):
    sel = dict(
        SEL,
        game_id="gta_v",
        platform_id="ps5",
        connector_id="ps5_elgato_hdmi",
        mode="human_demonstration",
        task_id="imitate_recorded_play",
        dataset_id="rec1",
    )
    r = client.post("/premium/plan", json={"selection": sel}, headers=H)
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert any("telemetry" in e for e in detail["errors"])
    assert detail["session"]["available_modes"] == ["visual_only"]


def test_unknown_job_and_lineage(client):
    assert client.get("/premium/jobs/job_nope", headers=H).status_code == 404
    assert client.delete("/premium/jobs/job_nope", headers=H).status_code == 404
    assert client.get("/premium/jobs", headers=H).json()["jobs"] == []
    r = client.post(
        "/premium/lineage/autoteach_courier/scene_recognition/rollback", headers=H
    )
    assert r.status_code == 409
    assert client.get("/premium/lineage/..%2F..%2Fetc/x", headers=H).status_code in (
        404,
        422,
    )


def test_gateway_preflight_refuses_remote_url_for_local(client):
    r = client.post(
        "/premium/gateway/preflight",
        json={"route": "local", "model": "llava", "base_url": "https://example.com/v1"},
        headers=H,
    )
    assert r.status_code == 422 and r.json()["detail"]["code"] == "egress_denied"
    r = client.post(
        "/premium/gateway/preflight",
        json={"route": "cloud", "model": "m", "base_url": "https://example.com/v1"},
        headers=H,
    )
    assert r.json()["detail"]["code"] == "consent_required"


def test_sidecar_mounts_premium_routes(monkeypatch, tmp_path):
    from modelhub import tauri

    monkeypatch.setattr(tauri, "DATA_ROOT", tmp_path)
    c = TestClient(tauri.create_app("tok"))
    assert not (tmp_path / "premium").exists()  # lazy: nothing created at startup
    r = c.get("/premium/status", headers={"x-auth-token": "tok"})
    assert r.status_code == 200 and r.json()["available"] is True
    assert c.get("/premium/status").status_code == 401
    assert c.get("/premium/jobs", headers={"x-auth-token": "tok"}).json()["jobs"] == []
    assert (tmp_path / "premium").is_dir()
    # existing routers still mounted
    assert c.get("/jobs", headers={"x-auth-token": "tok"}).status_code == 200


def test_genre_recipes_are_suggestions_and_never_change_the_plan(client):
    """Tips per type of game come with the catalog and the plan, but a genre in the
    selection never changes the plan or its hash."""
    from bot_mmorpg.plugins.ai_training.recipes import GENRE_RECIPES, recipe_for

    cat = client.get("/premium/catalog", headers=H).json()
    genres = {r["genre"] for r in cat["recipes"]}
    assert genres == set(GENRE_RECIPES)
    for r in cat["recipes"]:
        assert r["start_from"] == "zero" and r["teach"] and r["avoid"]
        assert r["effort"] in cat["efforts"] and r["general_tips"]

    plain = client.post("/premium/plan", json={"selection": SEL}, headers=H).json()
    racing = client.post(
        "/premium/plan", json={"selection": dict(SEL, genre="racing")}, headers=H
    ).json()

    def same(plan):  # every plan gets a fresh id and time; compare the rest
        return {
            k: v
            for k, v in plan.items()
            if k not in ("plan_id", "created_at", "plan_hash")
        }

    assert same(racing["plan"]) == same(plain["plan"])
    assert "genre" not in racing["plan"]
    assert racing["recipe"]["genre"] == "driving"
    assert plain["recipe"]["genre"] == "other"
    assert recipe_for("MMORPG")["genre"] == "rpg"
    assert recipe_for(None)["genre"] == "other"
