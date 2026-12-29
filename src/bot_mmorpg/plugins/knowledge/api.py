"""/premium/knowledge/*: search and save game wikis through WebClone. Optional: without WebClone ``status`` says installed: false."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .bridge import KnowledgeError


class GameBody(BaseModel):
    game: str = Field(max_length=200)


class BuildBody(GameBody):
    max_pages: Optional[int] = Field(default=None, ge=1, le=200000)


class SearchBody(BaseModel):
    name: str = Field(max_length=200)
    text: str = Field(max_length=500)


class NameBody(BaseModel):
    name: str = Field(max_length=200)


def make_knowledge_router(*, expected_token: Optional[str], knowledge: Any) -> APIRouter:  # fmt: skip
    router = APIRouter(prefix="/knowledge", tags=["knowledge"])

    async def call(token: Optional[str], work: Any, *args: Any) -> Any:
        if not expected_token or token != expected_token:
            raise HTTPException(status_code=401, detail="a valid x-auth-token is required")  # fmt: skip
        try:
            return await run_in_threadpool(work, *args)
        except KnowledgeError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e
        except OSError as e:
            raise HTTPException(status_code=503, detail="WebClone could not be started.") from e  # fmt: skip

    @router.get("/status")
    async def status(x_auth_token: Optional[str] = Header(default=None)):
        return await call(x_auth_token, knowledge.status)

    @router.post("/find")
    async def find(body: GameBody, x_auth_token: Optional[str] = Header(default=None)):
        return {"games": await call(x_auth_token, knowledge.find, body.game)}

    @router.post("/build")
    async def build(body: BuildBody, x_auth_token: Optional[str] = Header(default=None)):  # fmt: skip
        return await call(x_auth_token, knowledge.build, body.game, body.max_pages)

    @router.post("/stop")
    async def stop(x_auth_token: Optional[str] = Header(default=None)):
        return await call(x_auth_token, knowledge.stop)

    @router.post("/search")
    async def search(body: SearchBody, x_auth_token: Optional[str] = Header(default=None)):  # fmt: skip
        return {"hits": await call(x_auth_token, knowledge.search, body.name, body.text)}  # fmt: skip

    @router.post("/ideas")
    async def ideas(body: NameBody, x_auth_token: Optional[str] = Header(default=None)):
        return {"topics": await call(x_auth_token, knowledge.ideas, body.name)}

    return router
