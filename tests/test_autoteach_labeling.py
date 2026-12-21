"""Collect frames from a real game, label a held-out test set by hand, train
with AI-teacher labels and score on the person's labels (fakes only)."""

from __future__ import annotations

import base64
import json
import struct
import zlib

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from bot_mmorpg.plugins.ai_training import dataset as ds
from bot_mmorpg.plugins.ai_training import export as ex
from bot_mmorpg.plugins.ai_training import labeling as lab
from bot_mmorpg.plugins.ai_training import runner as rn
from bot_mmorpg.plugins.ai_training.advisor import propose_plan
from bot_mmorpg.plugins.ai_training.gateway import (
    BudgetExceeded,
    PreflightResult,
    png_bytes,
)
from bot_mmorpg.plugins.platform_bridge.frame_source import Frame

CLASSES = ["driving", "on_foot"]
DRIVING = (200, 40, 40)  # red scene
ON_FOOT = (40, 40, 200)  # blue scene


class FakeGame:
    """A capture source alternating 'driving' (red) and 'on foot' (blue) scenes."""

    def __init__(self, frames=400, on_end=None):
        self.left, self.i, self.opened, self.on_end = frames, 0, False, on_end

    def __enter__(self):
        self.opened = True
        return self

    def __exit__(self, *exc):
        self.opened = False

    def read(self):
        if self.left <= 0:
            if self.on_end:
                self.on_end()  # the player pressed Stop
            return None
        self.left -= 1
        self.i += 1
        color = DRIVING if (self.i // 7) % 2 == 0 else ON_FOOT
        img = np.zeros((720, 1280, 3), np.uint8)
        img[:] = color
        img[::40] = 255  # some texture
        return Frame(img, float(self.i), self.i)


def decode_png(data):
    """Decoder for gateway.png_bytes output (RGB8, filter 0 rows)."""
    pos, idat, w, h = 8, b"", 0, 0
    while pos < len(data):
        (n,) = struct.unpack(">I", data[pos : pos + 4])
        tag, body = data[pos + 4 : pos + 8], data[pos + 8 : pos + 8 + n]
        if tag == b"IHDR":
            w, h = struct.unpack(">II", body[:8])
        elif tag == b"IDAT":
            idat += body
        pos += 12 + n
    raw = zlib.decompress(idat)
    rows = [raw[r * (3 * w + 1) + 1 : (r + 1) * (3 * w + 1)] for r in range(h)]
    return np.frombuffer(b"".join(rows), np.uint8).reshape(h, w, 3)


def truth(frame_rgb):
    return (
        "driving" if frame_rgb[..., 0].mean() > frame_rgb[..., 2].mean() else "on_foot"
    )


def collect(root, name="gta-run", frames=400):
    c = lab.Collector()
    c.start(
        root,
        name,
        CLASSES,
        "gta_v",
        "ps5",
        lambda: FakeGame(frames, on_end=c._stop.set),
        "Elgato (fake)",
        every_s=0.5,
        duration_s=10_000,
        sleep=lambda s: None,
    )
    # wait for the recorder to really finish: under CPU load 30 s was not always enough and
    # the test then read a segment that was still being written (hash mismatch flake)
    c._thread.join(300)
    assert not c._thread.is_alive(), "fake collection did not finish"
    return c.status()


def label_all_test_frames(root, name, limit=60, wrong_every=0):
    n = 0
    for ep, i in lab.queue(root, name, limit=limit):
        m = ds.load_manifest(root, name)
        entry = next(e for e in m["episodes"] if e["episode_id"] == ep)
        frames, _, _ = ds.load_episode(root, name, entry)
        label = truth(frames[i])
        n += 1
        if wrong_every and n % wrong_every == 0:
            label = "on_foot" if label == "driving" else "driving"
        lab.set_label(root, name, ep, i, label)
    return lab.progress(root, name)


def test_collect_reserves_test_segments_and_saves_without_labels(tmp_path):
    st = collect(tmp_path, frames=400)
    assert not st["running"] and st["error"] is None and st["frames"] == 400
    m = ds.load_manifest(tmp_path, "gta-run")
    roles = [e["meta"]["role"] for e in m["episodes"]]
    assert roles[4] == "test" and roles.count("test") == len(roles) // lab.TEST_EVERY
    assert all(e["provenance"] == "captured_frames" for e in m["episodes"])
    frames, _, mask = ds.load_episode(tmp_path, "gta-run", m["episodes"][0])
    assert (
        max(frames.shape[1:3]) <= lab.MAX_SIDE and not mask.any()
    )  # shrunk, unlabeled
    p = lab.progress(tmp_path, "gta-run")
    assert p["human_labeled"] == 0 and not p["ready_for_training"]


def test_labels_only_on_test_segments_with_undo_and_hash_kept(tmp_path):
    collect(tmp_path)
    q = lab.queue(tmp_path, "gta-run", limit=5)
    assert len(q) == 5 and len({ep for ep, _ in q}) >= 2  # spread across segments
    ep, i = q[0]
    p = lab.set_label(tmp_path, "gta-run", ep, i, "driving")
    assert p["human_labeled"] == 1 and p["per_class"]["driving"] == 1
    m = ds.load_manifest(tmp_path, "gta-run")
    entry = next(e for e in m["episodes"] if e["episode_id"] == ep)
    assert entry["provenance"] == "human_reviewed"
    ds.load_episode(tmp_path, "gta-run", entry)  # hash still verifies
    assert lab.set_label(tmp_path, "gta-run", ep, i, None)["human_labeled"] == 0  # undo
    train_ep = next(e for e in m["episodes"] if e["meta"]["role"] == "train")[
        "episode_id"
    ]
    with pytest.raises(ds.DatasetError, match="reserved test segments"):
        lab.set_label(tmp_path, "gta-run", train_ep, 0, "driving")
    with pytest.raises(ds.DatasetError, match="unknown label"):
        lab.set_label(tmp_path, "gta-run", ep, i, "flying")
    assert lab.frame_png(tmp_path, "gta-run", ep, i)[:4] == b"\x89PNG"


class FakeTeacher:
    def __init__(self, budget=120):
        self.budget, self.requests_used, self.audit = budget, 0, []

    def preflight(self):
        return PreflightResult(
            ok=True, route="local", model="llava", image_input="verified"
        )

    def image_message(self, prompt, image):
        uri = "data:image/png;base64," + base64.b64encode(png_bytes(image)).decode()
        return [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": uri}},
                ],
            }
        ]

    def chat(self, messages, max_tokens=200):
        if self.requests_used >= self.budget:
            raise BudgetExceeded()
        self.requests_used += 1
        self.audit.append({"served_model": "fake-vision"})
        content = messages[0]["content"]
        if isinstance(content, str):
            return "{}"
        img = decode_png(
            base64.b64decode(content[1]["image_url"]["url"].split(",", 1)[1])
        )
        is_red = truth(img) == "driving"
        return json.dumps({"label": "driving" if is_red else "on_foot"})


def real_plan(dataset_id, **over):
    sel = {
        "game_id": "gta_v",
        "platform_id": "ps5",
        "connector_id": "ps5_elgato_hdmi",
        "mode": "visual_only",
        "task_id": "scene_recognition",
        "effort": "quick",
        "teacher_route": "ollabridge_local",
        "teacher_model": "llava",
        "max_teacher_requests": 120,
        "label_source": "teacher",
        "dataset_id": dataset_id,
    }
    p = propose_plan(sel, hardware={"cuda": False})
    p.epochs = 3
    p.min_improvement = 0.0
    for k, v in over.items():
        setattr(p, k, v)
    return p.validate()


def run(tmp_path, plan, teacher):
    m = rn.AutoTeachManager(tmp_path, gateway_factory=lambda _p: teacher)
    with ex.deny_network():
        return m.start(plan.to_dict(), plan.plan_hash, run_async=False)


def test_real_recording_trains_on_ai_labels_and_is_scored_on_human_labels(tmp_path):
    root = tmp_path / "premium" / "datasets"
    collect(root, frames=600)
    p = label_all_test_frames(root, "gta-run", limit=60)
    assert p["ready_for_training"] and p["human_labeled"] >= lab.MIN_HUMAN_LABELS
    rec = run(tmp_path, real_plan("gta-run"), FakeTeacher())
    assert rec.state == "review_ready", (rec.reason, rec.artifacts.get("error_trace"))
    test = rec.metrics["test"]
    assert "your labels" in test["metric"]
    assert test["candidate"]["macro_f1"] > test["baseline_majority"]["macro_f1"]
    rep = rec.metrics["teacher_labels"]
    assert rep["labeled"] > 0 and rep["validation"]["labeled"] > 0
    assert rep["human_test_labels"] == p["human_labeled"]
    assert rec.artifacts["split_id"].startswith("labeling:")


def test_training_waits_for_enough_human_labels(tmp_path):
    root = tmp_path / "premium" / "datasets"
    collect(root, frames=600)
    label_all_test_frames(root, "gta-run", limit=10)
    rec = run(tmp_path, real_plan("gta-run"), FakeTeacher())
    assert rec.state == "blocked" and "label at least" in rec.reason


def test_labeling_routes(tmp_path):
    pytest.importorskip("httpx")
    import time as _t

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.ai_training.api import make_router

    root = tmp_path / "premium" / "datasets"
    collect(root, "run1", frames=300)  # fast fake collection; routes read it below
    app = FastAPI()
    app.include_router(
        make_router(
            expected_token="t",
            data_root=tmp_path,
            label_source_factory=lambda: (FakeGame(5), "Elgato (fake)"),
        )
    )
    c = TestClient(app)
    h = {"X-Auth-Token": "t"}
    assert (
        c.get("/premium/label/presets", headers=h).json()["presets"]["gta_vi"][0]
        == "on_foot"
    )
    items = c.get("/premium/label/run1/queue", headers=h).json()["items"]
    assert items
    it = items[0]
    png = c.get(
        f"/premium/label/run1/frame/{it['episode_id']}/{it['index']}", headers=h
    ).json()["png_b64"]
    assert base64.b64decode(png)[:4] == b"\x89PNG"
    body = {"episode_id": it["episode_id"], "index": it["index"], "label": "driving"}
    assert (
        c.post("/premium/label/run1/set", json=body, headers=h).json()["human_labeled"]
        == 1
    )
    bad = dict(body, label="x")
    assert c.post("/premium/label/run1/set", json=bad, headers=h).status_code == 422
    names = [
        d["dataset_id"]
        for d in c.get("/premium/label/datasets", headers=h).json()["datasets"]
    ]
    assert names == ["run1"]
    new = {
        "dataset_id": "run1",
        "game_id": "gta_v",
        "platform_id": "ps5",
        "classes": CLASSES,
    }
    assert (
        c.post("/premium/label/collect", json=new, headers=h).status_code == 422
    )  # exists
    new["dataset_id"], new["every_s"], new["duration_s"] = "run2", 0.5, 1
    assert c.post("/premium/label/collect", json=new, headers=h).status_code == 200
    for _ in range(100):
        if not c.get("/premium/label/collect", headers=h).json()["running"]:
            break
        _t.sleep(0.1)
    st = c.post("/premium/label/stop", headers=h).json()
    assert st["dataset_id"] == "run2" and not st["running"] and st["frames"] >= 1
    assert c.get("/premium/label/presets").status_code == 401  # sidecar token required


def test_collection_stops_with_a_clear_message_when_the_card_goes_silent(tmp_path):
    c = lab.Collector()
    c.start(
        tmp_path,
        "silent",
        CLASSES,
        "gta_v",
        "ps5",
        lambda: FakeGame(40),
        "Elgato (fake)",
        every_s=0.5,
        duration_s=10_000,
        sleep=lambda s: None,
    )
    c._thread.join(30)
    st = c.status()
    assert (
        not st["running"]
        and "stopped sending pictures" in st["error"]
        and st["frames"] == 40
    )
    assert (
        lab.progress(tmp_path, "silent")["train_frames"]
        + lab.progress(tmp_path, "silent")["test_frames"]
        == 40
    )
