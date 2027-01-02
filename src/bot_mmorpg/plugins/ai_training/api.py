"""FastAPI router for the Premium tab: ``/premium/*`` on the existing sidecar.

Same ``x-auth-token`` scheme as ``/jobs`` and ``/diagnostics``. Unlike the
generic ``/jobs`` route, nothing here accepts argv, paths or commands: the
only way to run work is ``POST /premium/jobs`` with a plan whose hash the
user approved.
"""

from __future__ import annotations

import functools
import os
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from ..platform_bridge.platform_profiles import public_catalog
from ..platform_bridge.session_policy import decide_session
from . import PLUGIN_VERSION, account
from . import teacher as teacher_mod
from . import dataset as ds_mod
from .advisor import hardware_report, propose_plan
from .recipes import all_recipes, recipe_for
from .gateway import LOCAL_DEFAULT_BASE, GatewayConfig, GatewayError, OllaBridgeClient
from .runner import ApprovalError, AutoTeachManager, BusyError
from .schemas import (
    ARCHITECTURES,
    EFFORT_PRESETS,
    JOB_STATES,
    TASKS,
    TEACHER_ROUTES,
    PlanValidationError,
)

TEACHERS = {
    "none": "No AI (deterministic plan, real labels only)",
    "planner": "Simulator planner (reads documented simulator state)",
    "ollabridge_local": "OllaBridge Local (loopback, local Ollama models only)",
    "ollabridge_cloud": "OllaBridge Cloud (explicit consent; frames leave this PC)",
}


class PairBody(BaseModel):
    code: str


class PlanBody(BaseModel):
    selection: dict[str, Any]


class StartBody(BaseModel):
    plan: dict[str, Any]
    approved_hash: str


class CollectBody(BaseModel):
    dataset_id: str
    game_id: str
    platform_id: str
    classes: list[str]
    every_s: float = 2.0
    duration_s: float = 300.0


class LabelBody(BaseModel):
    episode_id: str
    index: int
    label: Optional[str] = None  # None clears the label (undo)


class TeacherPrefsBody(BaseModel):
    route: str = "none"
    local_model: str = ""
    cloud_model: str = ""


class StoreSearchBody(BaseModel):
    query: str = ""
    include_dev: bool = False  # developer test-world models (hidden from players)


class StoreListBody(BaseModel):
    refresh: bool = False


class StoreCoverBody(BaseModel):
    sha: str


class StoreDownloadBody(BaseModel):
    repo_id: str
    accept_community: bool = False


class StoreTryBody(BaseModel):
    repo_id: str
    image_b64: str


class CaptureSelectBody(BaseModel):
    kind: str = "uvc"  # "uvc" (a capture card) or "screen"
    device_index: Optional[int] = None
    name: str = ""


class RecordDriveBody(BaseModel):
    drive: Optional[str] = None  # an id from the list; None: this PC, as always


class CaptureTestBody(BaseModel):
    device_index: int


class GatewayBody(BaseModel):
    route: str
    model: str
    base_url: Optional[str] = None
    cloud_consent: bool = False


def _auth(provided: Optional[str], expected: Optional[str]) -> None:
    if expected and provided != expected:
        raise HTTPException(status_code=401, detail="invalid x-auth-token")


def gateway_config_from_env(
    route: str, model: str, base_url: Optional[str], consent: bool, max_requests: int
) -> GatewayConfig:
    if route == "local":
        base = base_url or os.environ.get(
            "BOTMMO_OLLABRIDGE_LOCAL_URL", LOCAL_DEFAULT_BASE
        )
        key = os.environ.get("BOTMMO_OLLABRIDGE_LOCAL_KEY", "")
    else:
        # Environment first, then this PC's optional "Sign in with OllaBridge".
        base = base_url or account.cloud_base_url()
        key = account.cloud_key()
    return GatewayConfig(
        route=route,
        base_url=base,
        model=model,
        api_key=key,
        cloud_consent=consent,
        max_requests=max_requests,
    )


def plan_gateway_factory(plan):
    route = "local" if plan.teacher_route == "ollabridge_local" else "cloud"
    cfg = gateway_config_from_env(
        route, plan.teacher_model, None, plan.cloud_consent, plan.max_teacher_requests
    )
    return OllaBridgeClient(cfg)


def make_router(
    *,
    expected_token: Optional[str],
    data_root: Path | Callable[[], Path],
    manager: Optional[AutoTeachManager] = None,
    ollabridge_transport=None,
    capture_source_factory=None,
    label_source_factory=None,
    store_fetch=None,
) -> APIRouter:
    """``data_root`` may be a callable so the sidecar resolves it at first use
    (no directories are created at import/app-construction time)."""
    router = APIRouter(prefix="/premium", tags=["premium"])
    holder: dict[str, AutoTeachManager] = {}
    if manager is not None:
        holder["m"] = manager

    def get_mgr() -> AutoTeachManager:
        if "m" not in holder:
            root = data_root() if callable(data_root) else data_root
            holder["m"] = AutoTeachManager(
                Path(root), gateway_factory=plan_gateway_factory
            )
        return holder["m"]

    @router.get("/status")
    async def status(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return {
            "ok": True,
            "available": True,
            "version": PLUGIN_VERSION,
            "hardware": hardware_report(),
            "label": "Premium (feature label; no billing)",
        }

    @router.get("/catalog")
    async def catalog(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return {
            "ok": True,
            **public_catalog(),
            "efforts": EFFORT_PRESETS,
            "tasks": TASKS,
            "teachers": [{"id": t, "label": TEACHERS[t]} for t in TEACHER_ROUTES],
            "architectures": list(ARCHITECTURES),
            "job_states": list(JOB_STATES),
            "recipes": all_recipes(),
        }

    @router.post("/plan")
    async def plan(body: PlanBody, x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        sel = body.selection or {}
        try:
            p = propose_plan(sel)
        except PlanValidationError as e:
            decision = decide_session(
                str(sel.get("game_id", "")),
                str(sel.get("platform_id", "")),
                str(sel.get("connector_id", "")),
                str(sel.get("mode", "")),
            )
            raise HTTPException(
                status_code=422,
                detail={"errors": e.errors, "session": decision.to_dict()},
            ) from e
        decision = decide_session(p.game_id, p.platform_id, p.connector_id, p.mode)
        return {
            "ok": True,
            "plan": p.to_dict(),
            "plan_hash": p.plan_hash,
            "session": decision.to_dict(),
            # Suggestions only: not part of the plan or its hash.
            "recipe": recipe_for(sel.get("genre")),
        }

    @router.post("/gateway/preflight")
    async def gateway_preflight(
        body: GatewayBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        try:
            cfg = gateway_config_from_env(
                body.route, body.model, body.base_url, body.cloud_consent, 3
            )
            client = OllaBridgeClient(cfg)
        except GatewayError as e:
            raise HTTPException(
                status_code=422, detail={"code": e.code, "error": str(e)}
            ) from e
        import asyncio

        try:
            res = await asyncio.to_thread(client.preflight)
        except OSError as e:  # nothing listening, DNS failure, timeout
            where = "OllaBridge Local" if body.route == "local" else "OllaBridge Cloud"
            raise HTTPException(
                status_code=502,
                detail={
                    "code": "gateway_unavailable",
                    "error": f"{where} is not answering. Is it running? ({type(e).__name__})",
                },
            ) from e
        return {"ok": res.ok, "preflight": res.to_dict(), "audit": client.audit}

    # ---- capture card chosen in Settings (names only until "Test") ----
    def _data_root() -> Path:
        return Path(data_root() if callable(data_root) else data_root)

    @router.get("/capture/devices")
    async def capture_devices_list(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        import asyncio

        from ..platform_bridge import capture_devices as cd

        devices = await asyncio.to_thread(cd.list_video_devices)
        return {"devices": devices, "selected": cd.load_selection(_data_root())}

    @router.get("/capture/selected")
    async def capture_selected(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        from ..platform_bridge import capture_devices as cd

        return cd.load_selection(_data_root())

    @router.post("/capture/select")
    async def capture_select(
        body: CaptureSelectBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        from ..platform_bridge import capture_devices as cd

        try:
            return cd.save_selection(
                _data_root(), body.kind, body.device_index, body.name
            )
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e

    @router.post("/capture/test")
    async def capture_test(
        body: CaptureTestBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        if not 0 <= body.device_index <= 64:
            raise HTTPException(status_code=422, detail="device_index out of range")
        import asyncio

        from ..platform_bridge import capture_devices as cd

        return await asyncio.to_thread(
            cd.test_device, body.device_index, 45, capture_source_factory
        )

    @router.post("/capture/screenshot")
    async def capture_screenshot(
        body: CaptureTestBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        """📸 One picture from the card, kept on this PC (docs/capture-card-troubleshooting.md)."""
        _auth(x_auth_token, expected_token)
        if not 0 <= body.device_index <= 64:
            raise HTTPException(status_code=422, detail="device_index out of range")
        import asyncio

        from ..platform_bridge import capture_devices as cd
        from ..platform_bridge.frame_source import CaptureError

        folder = _data_root() / "premium" / "screenshots"
        try:
            return await asyncio.to_thread(
                cd.screenshot, body.device_index, folder, capture_source_factory
            )
        except (CaptureError, OSError) as e:
            raise HTTPException(status_code=409, detail=f"{e}. {cd.TIPS['busy']}") from e  # fmt: skip

    # ---- where recordings go: this PC, or a drive picked in Settings ----
    @router.get("/recordings/drive")
    async def recordings_drive(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        import asyncio

        from ..platform_bridge import record_drive as rd

        found = await asyncio.to_thread(rd.drives)
        return {**await asyncio.to_thread(rd.status, _data_root()), "drives": found}

    @router.post("/recordings/drive")
    async def recordings_drive_select(
        body: RecordDriveBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        import asyncio

        from ..platform_bridge import record_drive as rd

        try:
            return await asyncio.to_thread(rd.select, _data_root(), body.drive)
        except (ValueError, OSError) as e:
            raise HTTPException(status_code=422, detail=str(e)) from e

    # ---- labeling: collect frames, label a held-out test set by hand ----
    from . import labeling as lab

    collector = lab.Collector()

    def _datasets_root(dataset_id: str = "") -> Path:
        """The recordings folder that holds ``dataset_id`` (normal folder or the chosen Recordings drive)."""
        from . import storage

        if not dataset_id:
            return storage.write_root(_data_root())
        return storage.root_of(_data_root(), dataset_id)

    def _all_labeling_datasets() -> list:
        from . import storage

        out, seen = [], set()
        for root in storage.read_roots(_data_root()):
            for d in lab.list_labeling_datasets(root):
                if d.get("dataset_id") not in seen:
                    seen.add(d.get("dataset_id"))
                    out.append(d)
        return out

    def _default_label_source():
        from ..platform_bridge import capture_devices as cd
        from ..platform_bridge.frame_source import (
            UVCCaptureSource,
            WindowCaptureSource,
            primary_screen_region,
        )

        sel = cd.load_selection(_data_root())
        if sel.get("kind") == "uvc":
            return UVCCaptureSource(
                cd.find_card(sel)["index"], owner="labeling collect"
            ), sel.get("name") or "capture card"
        return WindowCaptureSource(primary_screen_region()), "screen"

    def _label_call(fn, *args):
        try:
            return fn(*args)
        except (ds_mod.DatasetError, ValueError, KeyError) as e:
            raise HTTPException(status_code=422, detail=str(e)) from e

    @router.get("/label/presets")
    async def label_presets(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return {
            "presets": lab.CLASS_PRESETS,
            "target": lab.LABEL_TARGET,
            "min_needed": lab.MIN_HUMAN_LABELS,
        }

    @router.get("/label/datasets")
    async def label_datasets(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return {"datasets": _all_labeling_datasets()}

    @router.post("/label/collect")
    async def label_collect(
        body: CollectBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        make = label_source_factory or _default_label_source
        src, name = make()
        return _label_call(
            collector.start,
            _datasets_root(body.dataset_id),
            body.dataset_id,
            body.classes,
            body.game_id,
            body.platform_id,
            lambda: src,
            name,
            body.every_s,
            body.duration_s,
        )

    @router.get("/label/collect")
    async def label_collect_status(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return collector.status()

    @router.post("/label/stop")
    async def label_stop(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        import asyncio

        return await asyncio.to_thread(collector.stop)

    @router.get("/label/{dataset_id}/progress")
    async def label_progress(
        dataset_id: str, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        return _label_call(lab.progress, _datasets_root(dataset_id), dataset_id)

    @router.get("/label/{dataset_id}/queue")
    async def label_queue(
        dataset_id: str, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        items = _label_call(lab.queue, _datasets_root(dataset_id), dataset_id)
        return {"items": [{"episode_id": e, "index": i} for e, i in items]}

    @router.get("/label/{dataset_id}/frame/{episode_id}/{index}")
    async def label_frame(
        dataset_id: str,
        episode_id: str,
        index: int,
        x_auth_token: Optional[str] = Header(default=None),
    ):
        _auth(x_auth_token, expected_token)
        import base64

        png = _label_call(
            lab.frame_png, _datasets_root(dataset_id), dataset_id, episode_id, index
        )
        return {"png_b64": base64.b64encode(png).decode()}

    @router.post("/label/{dataset_id}/set")
    async def label_set(
        dataset_id: str,
        body: LabelBody,
        x_auth_token: Optional[str] = Header(default=None),
    ):
        _auth(x_auth_token, expected_token)
        return _label_call(
            lab.set_label,
            _datasets_root(dataset_id),
            dataset_id,
            body.episode_id,
            body.index,
            body.label,
        )

    # ---- optional OllaBridge account (adds Cloud teacher features only) ----
    def _account_call(fn, *args):
        try:
            return fn(*args)
        except GatewayError as e:
            status = (
                401
                if e.code == "not_signed_in"
                else 400
                if e.code in ("bad_pairing_code", "pairing_failed")
                else 502
            )
            raise HTTPException(
                status_code=status, detail={"code": e.code, "error": str(e)}
            ) from e

    @router.get("/ollabridge/account")
    async def ollabridge_account(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return account.status()

    @router.post("/ollabridge/signin")
    async def ollabridge_signin(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        import asyncio

        return await asyncio.to_thread(
            _account_call, account.start_signin, ollabridge_transport
        )

    @router.post("/ollabridge/pair")
    async def ollabridge_pair(
        body: PairBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        """Pair this PC with the code shown on app.ollabridge.com ("Pair a device")."""
        _auth(x_auth_token, expected_token)
        import asyncio

        return await asyncio.to_thread(
            _account_call, account.pair_with_code, body.code, ollabridge_transport
        )

    @router.get("/ollabridge/signin")
    async def ollabridge_signin_poll(
        x_auth_token: Optional[str] = Header(default=None),
    ):
        _auth(x_auth_token, expected_token)
        import asyncio

        return await asyncio.to_thread(
            _account_call, account.poll_signin, ollabridge_transport
        )

    @router.delete("/ollabridge/account")
    async def ollabridge_sign_out(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return account.sign_out()

    @router.get("/ollabridge/models")
    async def ollabridge_models(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        import asyncio

        res = await asyncio.to_thread(
            _account_call, account.models, ollabridge_transport
        )
        # Which hosted routes can be used under AutoTeach's $0 spending policy.
        res["models"] = teacher_mod.annotate_cloud(res.get("models") or [])
        return res

    @router.post("/jobs")
    async def start(
        body: StartBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        try:
            rec = get_mgr().start(body.plan, body.approved_hash)
        except PlanValidationError as e:
            raise HTTPException(status_code=422, detail={"errors": e.errors}) from e
        except (ApprovalError, BusyError) as e:
            raise HTTPException(status_code=409, detail=str(e)) from e
        return {"ok": True, "job": rec.to_dict()}

    @router.get("/jobs")
    async def list_jobs(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return {"ok": True, "jobs": [r.to_dict() for r in get_mgr().list()]}

    @router.get("/jobs/{job_id}")
    async def get_job(job_id: str, x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        rec = get_mgr().get(job_id)
        if rec is None:
            raise HTTPException(status_code=404, detail="job not found")
        return {"ok": True, "job": rec.to_dict()}

    @router.delete("/jobs/{job_id}")
    async def cancel_job(
        job_id: str, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        rec = get_mgr().cancel(job_id)
        if rec is None:
            raise HTTPException(status_code=404, detail="job not found")
        return {"ok": True, "job": rec.to_dict(), "cancel_requested": True}

    @router.get("/lineage/{game_id}/{task_id}")
    async def lineage(
        game_id: str, task_id: str, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        try:
            return {"ok": True, "lineage": get_mgr().lineage(game_id, task_id).load()}
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e

    @router.post("/lineage/{game_id}/{task_id}/rollback")
    async def rollback(
        game_id: str, task_id: str, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        try:
            return {
                "ok": True,
                "lineage": get_mgr().lineage(game_id, task_id).rollback(),
            }
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    router.get_manager = get_mgr  # type: ignore[attr-defined]  # for tests

    # ---- AI Teacher settings (non-secret preferences + local model discovery) -----
    @router.get("/teacher/settings")
    async def teacher_settings(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return {
            "prefs": teacher_mod.load_prefs(_data_root()),
            "local": teacher_mod.local_endpoint(),
            "routes": list(teacher_mod.ROUTES),
        }

    @router.post("/teacher/settings")
    async def teacher_settings_save(
        body: TeacherPrefsBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        try:
            prefs = teacher_mod.save_prefs(
                _data_root(), body.route, body.local_model, body.cloud_model
            )
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        return {"prefs": prefs}

    @router.post("/teacher/local/models")
    def teacher_local_models(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        try:
            models = teacher_mod.local_models(transport=ollabridge_transport)
        except GatewayError as e:
            raise HTTPException(
                status_code=502,
                detail={"code": e.code, "error": teacher_mod.describe_error(e)},
            ) from e
        return {"models": models, "endpoint": teacher_mod.local_endpoint()}

    # ---- Model Store (Hugging Face, models tagged bot-mmorpg-ai) -----------------
    from . import store as store_mod

    def _store_call(fn, *args):
        try:
            if store_fetch is not None:
                return fn(*args, fetch=store_fetch)
            return fn(*args)
        except store_mod.StoreError as e:
            raise HTTPException(status_code=502, detail=str(e)) from e

    @router.post("/store/search")
    def store_search(
        body: StoreSearchBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        if store_fetch is not None:
            kw = {"fetch": store_fetch, "include_dev": body.include_dev}
        else:
            kw = {"include_dev": body.include_dev}
        try:
            return {"models": store_mod.search(body.query, **kw)}
        except store_mod.StoreError as e:
            raise HTTPException(status_code=502, detail=str(e)) from e

    @router.post("/store/list")
    def store_list(
        body: StoreListBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        """The online game list: covers, texts and updates without a new app version."""
        _auth(x_auth_token, expected_token)
        from . import store_index

        return _store_call(
            functools.partial(store_index.load, refresh=body.refresh), _data_root()
        )

    @router.post("/store/cover")
    def store_cover(
        body: StoreCoverBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        from . import store_index

        return _store_call(store_index.cover, body.sha, _data_root())

    @router.post("/store/download")
    def store_download(
        body: StoreDownloadBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        kw = {"accept_community": body.accept_community}
        if store_fetch is not None:
            kw["fetch"] = store_fetch
        try:
            got = store_mod.download(
                body.repo_id, _data_root(), get_mgr().register_root, **kw
            )
            if not got.get("already_installed"):
                count = functools.partial(store_mod.count_download, body.repo_id)
                if store_fetch is not None:
                    count = functools.partial(count, store_fetch)
                threading.Thread(target=count, daemon=True).start()
            return got
        except store_mod.CommunityNotAccepted as e:
            raise HTTPException(
                status_code=409, detail={"code": "community_ok_needed", "error": str(e)}
            ) from e
        except store_mod.StoreError as e:
            raise HTTPException(status_code=502, detail=str(e)) from e

    @router.post("/store/details")
    def store_details(
        body: StoreDownloadBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        return _store_call(store_mod.details, body.repo_id)

    @router.post("/store/try")
    def store_try(
        body: StoreTryBody, x_auth_token: Optional[str] = Header(default=None)
    ):
        _auth(x_auth_token, expected_token)
        import base64
        import binascii

        try:
            raw = base64.b64decode(body.image_b64.split(",", 1)[-1], validate=True)
        except (binascii.Error, ValueError) as e:
            raise HTTPException(
                status_code=422, detail="that picture could not be read"
            ) from e
        try:
            return store_mod.try_image(body.repo_id, _data_root(), raw)
        except store_mod.StoreError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e

    @router.get("/store/installed")
    async def store_installed(x_auth_token: Optional[str] = Header(default=None)):
        _auth(x_auth_token, expected_token)
        return {"models": store_mod.installed(_data_root())}

    return router
