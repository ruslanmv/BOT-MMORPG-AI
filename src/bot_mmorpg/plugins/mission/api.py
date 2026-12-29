"""/premium/mission/*: start, stop and look at the mission reader. It watches only."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool


class MissionStartBody(BaseModel):
    window: str = ""  # part of the game window's name; not needed with a capture card
    minutes: float = 60
    online: bool = (
        False  # the player said yes to an AI that is not on this PC (this session only)
    )


def make_mission_router(*, expected_token: Optional[str], watch: Any) -> APIRouter:
    router = APIRouter(prefix="/mission", tags=["mission"])

    def control(provided: Optional[str]) -> None:
        if not expected_token or provided != expected_token:
            raise HTTPException(status_code=401, detail="a valid x-auth-token is required")  # fmt: skip

    @router.get("/status")
    async def status(x_auth_token: Optional[str] = Header(default=None)):
        control(x_auth_token)  # what is on the player's screen is private
        return watch.status()

    @router.post("/start")
    async def start(
        body: MissionStartBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        control(x_auth_token)
        try:
            return await run_in_threadpool(watch.start, body.window, body.minutes, body.online)  # fmt: skip
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e)) from e
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        except RuntimeError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @router.post("/stop")
    async def stop(x_auth_token: Optional[str] = Header(default=None)):
        control(x_auth_token)
        return await run_in_threadpool(watch.stop)

    return router
