"""Exercise the same authenticated Play routes, package scan and runner as ModelHub."""

from __future__ import annotations

import secrets
import time
from pathlib import Path


def verify_play(data_root: Path, policy_id: str = "factory-foobillard") -> dict:
    """Test delivery, playback and Stop. Shot outcomes are separate from transport success."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay.api import make_play_router
    from bot_mmorpg.plugins.gameplay.packages import register_installed
    from bot_mmorpg.plugins.gameplay.play import PlayManager

    token = secrets.token_urlsafe(24)
    manager = PlayManager(data_root)
    app = FastAPI()
    app.include_router(
        make_play_router(
            expected_token=token,
            manager=manager,
            packages=lambda: register_installed(manager, data_root),
        ),
        prefix="/premium",
    )
    shots = []

    def request(name, body=None):
        response = client.request(
            "GET" if body is None else "POST",
            "/premium/play/" + name,
            headers={"x-auth-token": token},
            json=body,
        )
        response.raise_for_status()
        return response.json()

    try:
        with TestClient(app) as client:
            packages = request("packages")["packages"]
            if not any(
                row["policy_id"] == policy_id
                and row["playable"]
                and row.get("origin") == "factory"
                for row in packages
            ):
                raise ValueError(
                    "Check the FooBillard++ engine, student and report pins"
                )
            for seed in (17, 18, 19):
                result = request("start", dict(policy_id=policy_id, seed=seed))
                deadline = time.monotonic() + 30
                while result["state"] in ("starting", "running"):
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Play did not finish in 30 seconds")
                    time.sleep(0.08)
                    result = request("status")
                game = result.get("game") or {}
                if (
                    result["state"] != "finished"
                    or result.get("reason") != "done"
                    or result["policy_id"] != policy_id
                    or result["seed"] != seed
                    or not game.get("done")
                    or not isinstance(game.get("success"), bool)
                    or not game.get("outcome")
                    or not game.get("image", "").startswith("data:image/png;base64,")
                ):
                    raise ValueError(
                        result.get("error") or "No completed shot and picture"
                    )
                shots.append(
                    dict(
                        seed=seed,
                        success=game["success"],
                        outcome=game["outcome"],
                        steps=result["steps"],
                    )
                )
            request("start", dict(policy_id=policy_id, seed=20))
            stop = request("stop", {})
            if stop["state"] != "stopped" or stop.get("reason") != "cancelled":
                raise ValueError("The Stop check did not cancel the shot")
            return {"verdict": "PASS", "shots": shots, "stop": stop["state"]}
    except Exception as exc:  # noqa: BLE001 -- never mark an incomplete delivery as successful
        return {"verdict": "FAIL", "shots": shots, "error": str(exc)[:240]}
    finally:
        manager.stop()
