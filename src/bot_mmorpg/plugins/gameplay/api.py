"""HTTP routes for Play mode (G07): /play/policies, /play/status, /play/start, /play/stop.

Same ``x-auth-token`` header as the other sidecar routes; controlling a game (start/stop) always
needs a token, even in development. Mounted by the sidecar under ``/premium`` (owner go-ahead
2026-12-21, docs/play-runtime-design.md), so the Rust shell's ``premium_api`` allowlist applies:
``/premium/play/{packages,policies,status,start,stop}``. There is no install route: the app never installs games.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .play import PlayError, PlayManager


class TeachRecordBody(BaseModel):
    effort: str = "balanced"
    teacher: str = "game"  # "game": the simulator's teacher (CarRacing); "me": the player plays any PC game
    game: str = ""
    seconds: float = 120
    layout: str = "wasd"  # "wasd" (W A S D + Space) or "mmorpg" (all keys + mouse)


class TeachTestBody(BaseModel):
    job_id: str


class MmoPlanBody(BaseModel):
    dataset_id: str
    game: str = "my game"
    effort: str = "balanced"
    all_recordings: bool = True  # learn from every recording of the same game


class MmoTrainBody(BaseModel):
    plan: Dict[str, Any]
    approved_hash: str


class TeachRunBody(BaseModel):
    job_id: str
    window: str
    minutes: float = 10
    accept_responsibility: bool = False
    practice: bool = False  # show what the AI would press, press nothing
    unstuck: bool = False  # when it is stuck, try another way with keys it learned
    potion: bool = False  # drink a potion when health is low (needs "bar" first)


class BarBody(BaseModel):
    """Show the app the health bar: take a picture, then keep the box the player drew."""

    window: str = ""
    ask: bool = False  # only tell what is known
    box: Optional[List[float]] = (
        None  # left, top, right, bottom as shares; none = take the picture
    )
    key: str = ""
    at: float = 0.5


class TeachDeleteBody(BaseModel):
    kind: str  # "recording" or "ai"
    id: str


class StartBody(BaseModel):
    policy_id: str
    seed: int = 0
    online: bool = False


def make_play_router(
    *,
    expected_token: Optional[str],
    manager: PlayManager,
    packages: Optional[Callable[[], List[Dict[str, Any]]]] = None,
    teach: Any = None,
    mine: Optional[Callable[[], List[Dict[str, Any]]]] = None,
    run: Any = None,
    mmo: Any = None,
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

    # Teach it to play (docs/teach-to-play.md): Teach -> (existing /premium/plan + /premium/jobs) -> Play test.
    def need_teach():
        if teach is None:
            raise HTTPException(
                status_code=404, detail="Teach it to play is not available"
            )
        return teach

    @router.get("/teach/status")
    async def teach_status(x_auth_token: Optional[str] = Header(default=None)):
        read(x_auth_token)
        t = need_teach()
        return {
            **t.status(),
            "busy": t.busy(),
            "mine": mine() if mine else [],
            "run": run.status() if run else None,
            "mmo": mmo.status() if mmo else None,
        }

    @router.post("/teach/record")
    async def teach_record(
        body: TeachRecordBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        control(x_auth_token)
        try:
            if body.teacher == "me":
                return need_teach().start_record_me(
                    body.game or "my game", body.seconds, body.effort, body.layout
                )
            return need_teach().start_record(body.effort)
        except (RuntimeError, PermissionError) as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @router.post("/teach/test")
    async def teach_test(
        body: TeachTestBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        control(x_auth_token)
        try:
            return need_teach().start_test(body.job_id)
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
        except RuntimeError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @router.post("/teach/mmo_plan")
    async def teach_mmo_plan(
        body: MmoPlanBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        """The MMORPG training plan for an "I'm the teacher" MMORPG recording; training starts only with its hash."""
        control(x_auth_token)
        if mmo is None:
            raise HTTPException(
                status_code=404, detail="MMORPG training is not available"
            )
        from .teach_library import same_game
        from .teach_mmo import make_plan

        try:
            more = (
                same_game(mmo.data_root, body.dataset_id) if body.all_recordings else []
            )
            p = make_plan(mmo.data_root, body.dataset_id, body.game, body.effort, more)
        except (ValueError, OSError) as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        return {"plan": p, "plan_hash": p["plan_hash"]}

    @router.post("/teach/mmo_train")
    async def teach_mmo_train(
        body: MmoTrainBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        control(x_auth_token)
        if mmo is None:
            raise HTTPException(
                status_code=404, detail="MMORPG training is not available"
            )
        try:
            return mmo.start(body.plan, body.approved_hash)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        except RuntimeError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @router.post("/teach/cancel")
    async def teach_cancel(x_auth_token: Optional[str] = Header(default=None)):
        """Stop the training that is running now; nothing of it is kept."""
        control(x_auth_token)
        if mmo is None:
            raise HTTPException(
                status_code=404, detail="MMORPG training is not available"
            )
        return await run_in_threadpool(mmo.cancel)

    # what the player already has: their recordings and their own AIs (also after the app was closed)
    def my_folder():
        root = getattr(teach, "data_root", None) or getattr(mmo, "data_root", None)
        if root is None:
            raise HTTPException(
                status_code=404, detail="Teach it to play is not available"
            )
        return root

    @router.get("/teach/library")
    async def teach_library(x_auth_token: Optional[str] = Header(default=None)):
        read(x_auth_token)
        from .teach_library import library

        return await run_in_threadpool(library, my_folder())

    @router.post("/teach/delete")
    async def teach_delete(
        body: TeachDeleteBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        """Delete one of the player's own recordings or AIs (the screen asks first)."""
        control(x_auth_token)
        from .teach_library import delete

        if any(t is not None and t.busy() for t in (teach, mmo, run)):
            raise HTTPException(
                status_code=409, detail="wait until recording, training or playing ends"
            )
        try:
            return await run_in_threadpool(delete, my_folder(), body.kind, body.id)
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
        except (ValueError, OSError) as e:
            raise HTTPException(status_code=422, detail=str(e)) from e

    @router.post("/teach/run")
    async def teach_run(
        body: TeachRunBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        """Your own "I'm the teacher" AI plays in your game window; ``practice`` presses nothing (docs/teach-to-play.md)."""
        control(x_auth_token)
        if run is None:
            raise HTTPException(
                status_code=404, detail="playing in your game is not available"
            )
        try:
            return run.start(
                body.job_id,
                body.window,
                body.minutes,
                body.accept_responsibility,
                body.practice,
                body.unstuck,
                body.potion,
            )
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e)) from e
        except (ValueError, RuntimeError) as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @router.post("/teach/bar")
    async def teach_bar(
        body: BarBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        """Where is the health bar? Looks only; the picture stays in this PC's memory."""
        control(x_auth_token)
        show = getattr(run, "show", None)
        if show is None:
            raise HTTPException(
                status_code=404, detail="playing in your game is not available"
            )
        try:
            if body.ask:
                return show.about(body.window)
            if body.box is None:
                return show.start(body.window)
            return await run_in_threadpool(show.keep, body.box, body.key, body.at)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e

    @router.post("/teach/stop")
    async def teach_stop(x_auth_token: Optional[str] = Header(default=None)):
        control(x_auth_token)
        if run is not None and run.busy():
            run.stop()  # ■ Stop: your AI lets go of every key
        return need_teach().stop()

    return router
