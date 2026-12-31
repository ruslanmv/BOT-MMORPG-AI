"""Authenticated My models smoke test on two practice starts. No final trials."""

from __future__ import annotations

import secrets
import time
from pathlib import Path

POLICY = "factory-dust_racing"


def verify_play(data_root: Path) -> dict:
    """Require a moving live map, a full practice lap and a clean Stop on restart."""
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
    result = {"verdict": "FAIL", "policy_id": POLICY}

    def request(name, body=None):
        response = client.request(
            "GET" if body is None else "POST",
            "/premium/play/" + name,
            headers={"x-auth-token": token},
            json=body,
        )
        response.raise_for_status()
        return response.json()

    def play(seed, cancel=False):
        first = None
        deadline = time.monotonic() + (30 if cancel else 150)
        status = request("start", dict(policy_id=POLICY, seed=seed))
        while status["state"] in ("starting", "running"):
            if time.monotonic() >= deadline:
                raise TimeoutError("Practice run timed out")
            live = status.get("live") or {}
            if (
                live.get("tick", 0) > 0
                and live.get("progress_label")
                and live.get("image", "").startswith("data:image/png;base64,")
            ):
                if cancel:
                    return request("stop", {})
                if first is None:
                    first = live
                elif live["tick"] > first["tick"] and live["image"] != first["image"]:
                    result["live_motion"] = True
            time.sleep(0.08)
            status = request("status")
        return status

    try:
        with TestClient(app) as client:
            if (
                client.post(
                    "/premium/play/start", json={"policy_id": POLICY}
                ).status_code
                != 401
            ):
                raise ValueError("The app did not reject an unauthenticated start")
            rows = request("packages")["packages"]
            if not any(
                row["policy_id"] == POLICY
                and row["playable"]
                and row.get("origin") == "factory"
                and not row.get("repo_id")
                for row in rows
            ):
                raise ValueError(
                    "Check the Dust Racing 2D engine, student and report pins"
                )
            status = play(17)
            game = status.get("game") or {}
            result["practice"] = {
                key: game.get(key)
                for key in (
                    "track",
                    "seconds",
                    "success",
                    "outcome",
                    "progress",
                    "checkpoints",
                )
            }
            if (
                status.get("reason") != "done"
                or status["state"] != "finished"
                or status.get("policy_id") != POLICY
                or status.get("seed") != 17
                or not result.get("live_motion")
                or not game.get("done")
                or not game.get("success")
                or not game.get("outcome")
                or not game.get("seconds")
                or not game.get("checkpoints")
                or game["progress"] != game["checkpoints"]
                or not game.get("image", "").startswith("data:image/png;base64,")
            ):
                raise ValueError(status.get("error") or "No verified practice lap")
            stopped = play(18, cancel=True)
            result["stop"] = stopped["state"]
            if (
                stopped["state"] != "stopped"
                or stopped.get("reason") != "cancelled"
                or stopped.get("seed") != 18
                or stopped.get("policy_id") != POLICY
                or stopped.get("error")
            ):
                raise ValueError("Stop did not cancel the second practice run")
            result["verdict"] = "PASS"
    except Exception as exc:  # noqa: BLE001 -- never mark incomplete delivery as successful
        result["error"] = str(exc)[:240]
    finally:
        manager.stop()
    return result
