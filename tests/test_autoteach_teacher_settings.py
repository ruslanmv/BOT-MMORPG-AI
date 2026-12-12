"""Settings -> AI Teacher: saved preferences, local model discovery, cloud $0 marking."""

from __future__ import annotations

import json

import pytest

from bot_mmorpg.plugins.ai_training import teacher


def test_prefs_default_save_reload_and_validation(tmp_path):
    assert teacher.load_prefs(tmp_path) == {
        "route": "none",
        "local_model": "",
        "cloud_model": "",
    }
    p = teacher.save_prefs(tmp_path, "ollabridge_local", "qwen2.5vl:7b", "free-fast")
    assert (
        teacher.load_prefs(tmp_path)
        == p
        == {
            "route": "ollabridge_local",
            "local_model": "qwen2.5vl:7b",
            "cloud_model": "free-fast",
        }
    )
    raw = json.loads((tmp_path / "premium" / "teacher.json").read_text())
    assert set(raw) == {
        "route",
        "local_model",
        "cloud_model",
    }  # nothing secret is stored
    with pytest.raises(ValueError, match="teacher must be"):
        teacher.save_prefs(tmp_path, "planner", "", "")
    with pytest.raises(ValueError, match="not allowed"):
        teacher.save_prefs(tmp_path, "none", "bad model; rm -rf /", "")
    (tmp_path / "premium" / "teacher.json").write_text(
        '{"route": "evil", "local_model": "<script>"}'
    )
    assert teacher.load_prefs(tmp_path) == {
        "route": "none",
        "local_model": "",
        "cloud_model": "",
    }


def _transport(status=200, body=None, exc=None):
    def send(method, url, headers, payload, timeout):
        if exc:
            raise exc
        assert url.startswith("http://localhost:11435/v1/") or url.startswith(
            "http://127.0.0.1"
        )
        return status, json.dumps(body if body is not None else {"data": []}).encode()

    return send


def test_local_discovery_lists_models_without_claiming_vision(monkeypatch):
    monkeypatch.delenv("BOTMMO_OLLABRIDGE_LOCAL_URL", raising=False)
    body = {
        "data": [
            {"id": "qwen2.5vl:7b", "display_name": "Qwen VL"},
            {"id": "llama3:8b"},
            {"id": "bad id!"},
        ]
    }
    out = teacher.local_models(transport=_transport(body=body))
    assert [m["id"] for m in out] == ["qwen2.5vl:7b", "llama3:8b"]
    assert all(m["vision"] == "not tested" for m in out)
    assert teacher.local_endpoint() == {
        "base_url": "http://localhost:11435/v1",
        "source": "default",
        "loopback": True,
    }


def test_local_discovery_errors_are_plain(monkeypatch):
    monkeypatch.delenv("BOTMMO_OLLABRIDGE_LOCAL_URL", raising=False)
    with pytest.raises(teacher.GatewayError) as e:
        teacher.local_models(
            transport=_transport(exc=ConnectionRefusedError("refused"))
        )
    assert "not answering" in teacher.describe_error(e.value)
    monkeypatch.setenv("BOTMMO_OLLABRIDGE_LOCAL_URL", "https://example.com/v1")
    with pytest.raises(teacher.GatewayError) as e:
        teacher.local_models(transport=_transport())
    assert "on this PC" in teacher.describe_error(e.value)  # local stays local


def test_cloud_routes_marked_for_zero_spending():
    models = [
        {"id": "free-fast", "cost": "free", "available": True},
        {"id": "homepilot-vision", "cost": "may_cost", "available": True},
        {"id": "grok-best", "cost": "unknown", "available": True},
        {"id": "free-best", "cost": "free", "available": False},
    ]
    out = {m["id"]: m for m in teacher.annotate_cloud(models)}
    assert out["free-fast"]["selectable"] is True
    assert (
        out["homepilot-vision"]["selectable"] is False
        and "paid" in out["homepilot-vision"]["reason"]
    )
    assert (
        out["grok-best"]["selectable"] is False
        and "not reported" in out["grok-best"]["reason"]
    )
    assert (
        out["free-best"]["selectable"] is False
        and "Not available" in out["free-best"]["reason"]
    )


def test_teacher_routes_and_preflight_errors(tmp_path, monkeypatch):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.ai_training.api import make_router

    monkeypatch.delenv("BOTMMO_OLLABRIDGE_LOCAL_URL", raising=False)

    def refused(method, url, headers, payload, timeout):
        raise ConnectionRefusedError("refused")

    app = FastAPI()
    app.include_router(
        make_router(
            expected_token="t", data_root=tmp_path, ollabridge_transport=refused
        )
    )
    c = TestClient(app)
    h = {"X-Auth-Token": "t"}
    assert c.get("/premium/teacher/settings").status_code == 401
    got = c.get("/premium/teacher/settings", headers=h).json()
    assert got["prefs"]["route"] == "none" and got["local"]["loopback"] is True
    r = c.post(
        "/premium/teacher/settings",
        json={"route": "ollabridge_cloud", "cloud_model": "free-fast"},
        headers=h,
    )
    assert r.status_code == 200 and r.json()["prefs"]["cloud_model"] == "free-fast"
    assert (
        c.post(
            "/premium/teacher/settings", json={"route": "nope"}, headers=h
        ).status_code
        == 422
    )
    r = c.post("/premium/teacher/local/models", headers=h)
    assert r.status_code == 502 and "not answering" in r.json()["detail"]["error"]


def test_preflight_unreachable_local_is_a_clear_502(tmp_path, monkeypatch):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.ai_training import api as api_mod
    from bot_mmorpg.plugins.ai_training.api import make_router

    monkeypatch.setenv(
        "BOTMMO_OLLABRIDGE_LOCAL_URL", "http://127.0.0.1:9/v1"
    )  # nothing listens there

    class Down(api_mod.OllaBridgeClient):
        def preflight(self):
            raise ConnectionRefusedError("refused")

    monkeypatch.setattr(api_mod, "OllaBridgeClient", Down)
    app = FastAPI()
    app.include_router(make_router(expected_token="t", data_root=tmp_path))
    r = TestClient(app).post(
        "/premium/gateway/preflight",
        json={"route": "local", "model": "m", "cloud_consent": False},
        headers={"X-Auth-Token": "t"},
    )
    assert r.status_code == 502 and "not answering" in r.json()["detail"]["error"]
