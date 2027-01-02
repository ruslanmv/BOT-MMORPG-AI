"""Authenticated private Play check. Practice starts only, no final matches."""

from __future__ import annotations

import secrets
import time
from pathlib import Path

POLICY = "factory-blobby_volley"
POLICY_V2 = "factory-blobby_volley_v2"
POLICY_V3 = "factory-blobby_volley_v3"
PRACTICE = {17: "axji-0-2", 18: "reduced"}
PLAY = "/premium/play/"


def verify_play(data_root: Path) -> dict:
    return _verify_play(data_root, POLICY)


def verify_play_v2(data_root: Path) -> dict:
    return _verify_play(data_root, POLICY_V2)


def verify_play_v3(data_root: Path) -> dict:
    return _verify_play(data_root, POLICY_V3)


def _verify_play(data_root: Path, policy_id: str) -> dict:
    """See the game move, finish one match (win or loss), then stop a fresh one."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.packages import register_installed
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    manager = PlayManager(data_root)
    token = secrets.token_urlsafe(24)
    app = FastAPI()
    app.include_router(
        make_play_router(
            expected_token=token,
            manager=manager,
            packages=lambda: register_installed(manager, data_root),
        ),
        prefix="/premium",
    )
    result = {"verdict": "FAIL", "policy_id": policy_id}

    def request(name, body=None):
        response = client.request(
            "GET" if body is None else "POST",
            PLAY + name,
            headers={"x-auth-token": token},
            json=body,
        )
        response.raise_for_status()
        return response.json()

    def play(seed, cancel=False):
        first = None
        deadline = time.monotonic() + (30 if cancel else 195)
        status = request("start", dict(policy_id=policy_id, seed=seed))
        while status["state"] in ("starting", "running"):
            if time.monotonic() >= deadline:
                raise TimeoutError("Practice match timed out")
            live = status.get("live") or {}
            if (
                live.get("tick", 0) > 0
                and live.get("progress_label")
                and live.get("image", "").startswith("data:image/jpeg;base64,")
            ):
                if (
                    policy_id in (POLICY_V2, POLICY_V3)
                    and live.get("opponent") != PRACTICE[seed]
                ):
                    raise ValueError("Unexpected practice opponent")
                if cancel:
                    status = request("stop", {})
                    break
                if first is None:
                    first = live
                elif live["tick"] > first["tick"] and live["image"] != first["image"]:
                    result["live_motion"] = True
            time.sleep(0.09)
            status = request("status")
        if (
            status.get("policy_id") != policy_id
            or status.get("seed") != seed
            or status.get("error")
        ):
            raise ValueError(status.get("error") or "Wrong practice match")
        return status

    try:
        with TestClient(app) as client:
            for name in ("start", "stop"):
                if (
                    client.post(PLAY + name, json={"policy_id": policy_id}).status_code
                    != 401
                ):
                    raise ValueError(f"Unexpected unauthenticated {name}")
            if not any(
                row["policy_id"] == policy_id
                and row["playable"]
                and row.get("origin") == "factory"
                and not row.get("repo_id")
                for row in request("packages")["packages"]
            ):
                raise ValueError(
                    "Check the Blobby Volley 2 engine, student and report pins"
                )
            status = play(17)
            game = status.get("game") or {}
            result["practice"] = {
                name: game.get(name)
                for name in (
                    "side",
                    "opponent",
                    "score",
                    "rival",
                    "seconds",
                    "success",
                    "outcome",
                    "timeout",
                )
            }
            if (
                status.get("reason") != "done"
                or status["state"] != "finished"
                or not result.get("live_motion")
                or not game.get("done")
                or (
                    policy_id in (POLICY_V2, POLICY_V3)
                    and game.get("opponent") != PRACTICE[17]
                )
                or game.get("timeout") is not False
                or not game.get("outcome")
                or not game.get("image", "").startswith("data:image/jpeg;base64,")
                or max(game["score"], game["rival"]) < 3
                or abs(game["score"] - game["rival"]) < 2
                or game["success"] != (game["score"] > game["rival"])
            ):
                raise ValueError("No complete practice match")
            stopped = play(18, cancel=True)
            result["stop"] = stopped["state"]
            if stopped["state"] != "stopped" or stopped.get("reason") != "cancelled":
                raise ValueError("Stop did not cancel the fresh match")
            result["verdict"] = "PASS"
    except Exception as exc:  # noqa: BLE001 -- never mark incomplete delivery as successful
        result["error"] = str(exc)[:240]
    finally:
        manager.stop()
    return result
