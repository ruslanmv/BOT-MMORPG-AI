"""Optional "Sign in with OllaBridge" for the Premium tab (no network: fakes only).

The sign-in is optional: without it everything offline works as before; with
it, an OllaBridge Cloud teacher needs no environment variables.
"""

from __future__ import annotations

import json
import os

import pytest

from bot_mmorpg.plugins.ai_training import account
from bot_mmorpg.plugins.ai_training.api import gateway_config_from_env
from bot_mmorpg.plugins.ai_training.gateway import GatewayError


@pytest.fixture(autouse=True)
def _pair_file(tmp_path, monkeypatch):
    monkeypatch.setenv("BOTMMO_PAIR_FILE", str(tmp_path / "pair.json"))
    monkeypatch.delenv("BOTMMO_OLLABRIDGE_CLOUD_KEY", raising=False)
    monkeypatch.delenv("BOTMMO_OLLABRIDGE_CLOUD_URL", raising=False)
    account.cancel_signin()
    yield
    account.cancel_signin()


class FakeOllaBridge:
    """/device/start, /device/poll and /v1/models, by their real response shapes."""

    def __init__(
        self,
        approve_after=2,
        token="dev-token",
        verification="https://app.ollabridge.com/link",
    ):
        self.polls, self.approve_after, self.token, self.verification = (
            0,
            approve_after,
            token,
            verification,
        )
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, dict(headers)))
        assert headers.get("User-Agent", "").startswith("bot-mmorpg-ai")
        if url.endswith("/device/start"):
            return 200, json.dumps(
                {
                    "user_code": "BOTM-2026",
                    "device_code": "SECRET-dc",
                    "verification_url": self.verification,
                    "expires_in": 600,
                }
            ).encode()
        if url.endswith("/device/poll"):
            assert json.loads(body) == {"device_code": "SECRET-dc"}
            self.polls += 1
            if self.approve_after < 0:
                return 200, b'{"status":"expired"}'
            if self.polls < self.approve_after:
                return 200, b'{"status":"pending"}'
            return 200, json.dumps(
                {
                    "status": "approved",
                    "device_id": "dev_bot",
                    "device_token": self.token,
                }
            ).encode()
        if url.endswith("/v1/models"):
            if headers.get("Authorization") != "Bearer dev-token":
                return 401, b"{}"
            data = [
                {"id": "homepilot-auto", "display_name": "HomePilot Auto"},
                {"id": "free-best", "display_name": "Free Best"},
                {"id": "free-fast", "display_name": "Free Fast", "x_status": "healthy"},
            ]
            return 200, json.dumps({"data": data}).encode()
        return 404, b"{}"


def test_offline_by_default_nothing_needs_the_account():
    st = account.status()
    assert st["optional"] is True and st["signed_in"] is False
    # The offline teachers never touch the account; only the Cloud route asks.
    with pytest.raises(GatewayError):
        account.models(transport=FakeOllaBridge())


def test_sign_in_flow_saves_the_key_privately_and_signs_the_cloud_teacher_in():
    fake = FakeOllaBridge(approve_after=2)
    r = account.start_signin(transport=fake)
    assert r["user_code"] == "BOTM-2026" and "SECRET-dc" not in json.dumps(r)
    assert r["verification_url"] == "https://app.ollabridge.com/link?code=BOTM-2026"
    assert account.poll_signin(transport=fake)["state"] == "pending"
    done = account.poll_signin(transport=fake)
    assert (
        done["state"] == "approved"
        and done["signed_in"]
        and done["device_id"] == "dev_bot"
    )
    assert "dev-token" not in json.dumps(done)
    if os.name != "nt":
        assert account.pair_file().stat().st_mode & 0o777 == 0o600
    # The same file the Claude Code connector reads.
    assert json.loads(account.pair_file().read_text())["device_token"] == "dev-token"
    cfg = gateway_config_from_env("cloud", "free-fast", None, True, 3)
    assert (
        cfg.api_key == "dev-token" and cfg.base_url == "https://app.ollabridge.com/v1"
    )
    m = account.models(transport=fake)
    assert m["recommended"] == "free-fast" and [x["id"] for x in m["models"]][:2] == [
        "free-fast",
        "free-best",
    ]
    assert {x["id"]: x["cost"] for x in m["models"]}["homepilot-auto"] == "may_cost"
    assert account.sign_out()["signed_in"] is False and not account.pair_file().exists()


def test_environment_variables_still_win_over_the_sign_in(monkeypatch):
    account._save("paired-token", "dev_x")
    monkeypatch.setenv("BOTMMO_OLLABRIDGE_CLOUD_KEY", "env-key")
    monkeypatch.setenv("BOTMMO_OLLABRIDGE_CLOUD_URL", "https://bridge.example/v1")
    cfg = gateway_config_from_env("cloud", "m", None, True, 3)
    assert (cfg.api_key, cfg.base_url) == ("env-key", "https://bridge.example/v1")
    local = gateway_config_from_env("local", "m", None, False, 3)
    assert (
        local.api_key != "paired-token"
    )  # the local route never uses the Cloud sign-in


def test_sign_in_expiry_missing_key_and_foreign_links():
    r = account.start_signin(
        transport=FakeOllaBridge(verification="https://evil.example/link")
    )
    assert r["verification_url"].startswith("https://app.ollabridge.com/link?code=")
    assert (
        account.poll_signin(transport=FakeOllaBridge(approve_after=-1))["state"]
        == "expired"
    )
    account.start_signin(transport=FakeOllaBridge())
    with pytest.raises(GatewayError) as e:
        account.poll_signin(transport=FakeOllaBridge(approve_after=1, token=None))
    assert e.value.code == "signin_failed" and account.paired_token() == ""


def test_premium_routes_for_the_optional_account(tmp_path):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.ai_training.api import make_router

    fake = FakeOllaBridge(approve_after=1)
    app = FastAPI()
    app.include_router(
        make_router(expected_token="tok", data_root=tmp_path, ollabridge_transport=fake)
    )
    c = TestClient(app)
    h = {"X-Auth-Token": "tok"}
    assert (
        c.get("/premium/ollabridge/account").status_code == 401
    )  # sidecar token still required
    assert c.get("/premium/ollabridge/account", headers=h).json()["signed_in"] is False
    assert c.get("/premium/ollabridge/models", headers=h).status_code == 401
    started = c.post("/premium/ollabridge/signin", headers=h).json()
    assert started["user_code"] == "BOTM-2026"
    done = c.get("/premium/ollabridge/signin", headers=h).json()
    assert done["state"] == "approved"
    assert (
        c.get("/premium/ollabridge/models", headers=h).json()["recommended"]
        == "free-fast"
    )
    seen = json.dumps(
        [started, done, c.get("/premium/ollabridge/account", headers=h).json()]
    )
    assert "SECRET-dc" not in seen and "dev-token" not in seen
    assert (
        c.delete("/premium/ollabridge/account", headers=h).json()["signed_in"] is False
    )


def test_pair_with_the_code_shown_on_the_ollabridge_website():
    """Owner 2026-12-26: app.ollabridge.com "Pair a device" shows a code (APGB-5775); pasting it in the app pairs the
    PC in one step (POST /device/pair-simple), as GamePilot does. Checked live once with a real code (HTTP 200)."""
    seen = []

    def send(method, url, headers, body, timeout):
        seen.append((url, json.loads(body), headers.get("User-Agent", "")))
        if json.loads(body)["code"] == "APGB5775":
            return 200, json.dumps(
                {"status": "ok", "device_token": "pair-token", "device_id": "dev-7"}
            ).encode()
        return 400, json.dumps(
            {"status": "error", "error": "invalid or expired code"}
        ).encode()

    st = account.pair_with_code(" apgb-5775 ", send)
    url, body, ua = seen[0]
    assert (
        url.endswith("/device/pair-simple")
        and body["code"] == "APGB5775"
        and body["label"] == "BOT-MMORPG-AI"
    )
    assert ua.startswith(
        "bot-mmorpg-ai"
    )  # Cloudflare refuses Python's default User-Agent
    assert st["signed_in"] and account.paired_token() == "pair-token"
    assert (
        oct(os.stat(account.pair_file()).st_mode & 0o777) == "0o600" or os.name == "nt"
    )
    with pytest.raises(GatewayError) as bad:
        account.pair_with_code("ABCD-1234", send)
    assert bad.value.code == "pairing_failed" and "expired" in str(bad.value)
    with pytest.raises(GatewayError) as short:
        account.pair_with_code("123", send)
    assert short.value.code == "bad_pairing_code"
