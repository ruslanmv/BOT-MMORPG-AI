"""HTTP routes for Play mode (G07): /play/policies, /play/status, /play/start, /play/stop.

Same ``x-auth-token`` header as the other sidecar routes; controlling a game (start/stop) always
needs a token, even in development. Mounted by the sidecar under ``/premium`` (owner go-ahead
2026-12-21, docs/play-runtime-design.md), so the Rust shell's ``premium_api`` allowlist applies:
``/premium/play/{packages,policies,status,start,stop,install}``.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from .play import PlayError, PlayManager


class InstallBody(BaseModel):
    game_id: str


class StartBody(BaseModel):
    policy_id: str
    seed: int = 0
    online: bool = False


def make_play_router(
    *,
    expected_token: Optional[str],
    manager: PlayManager,
    packages: Optional[Callable[[], List[Dict[str, Any]]]] = None,
    install: Optional[Callable[[str], Dict[str, Any]]] = None,
) -> APIRouter:
    router = APIRouter(prefix="/play", tags=["play"])

    def read(provided: Optional[str]) -> None:
        if expected_token and provided != expected_token:
            raise HTTPException(status_code=401, detail="invalid x-auth-token")

    def control(provided: Optional[str]) -> None:
        if not expected_token or provided != expected_token:
            raise HTTPException(
                status_code=401,
                detail="a valid x-auth-token is required to control a game",
            )

    @router.get("/policies")
    async def policies(x_auth_token: Optional[str] = Header(default=None)):
        read(x_auth_token)
        return {"policies": manager.policies()}

    @router.get("/packages")
    async def installed_packages(x_auth_token: Optional[str] = Header(default=None)):
        """Downloaded runnable packages: playable here or not, and why (e.g. install the game first)."""
        read(x_auth_token)
        return {"packages": packages() if packages else []}

    @router.post("/install")
    async def install_game(
        body: InstallBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        """Install a free game from the fixed list (Install button); progress shows in /packages."""
        control(x_auth_token)
        if install is None:
            raise HTTPException(
                status_code=404, detail="installing games is not available here"
            )
        try:
            return install(body.game_id)
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @router.get("/status")
    async def status(x_auth_token: Optional[str] = Header(default=None)):
        read(x_auth_token)
        return manager.status()

    @router.post("/start")
    async def start(
        body: StartBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        control(x_auth_token)
        try:
            return manager.start(body.policy_id, body.seed, online=body.online)
        except PlayError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @router.post("/stop")
    async def stop(x_auth_token: Optional[str] = Header(default=None)):
        control(x_auth_token)
        return manager.stop()

    return router
