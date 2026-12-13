"""AutoTeach Smart Base (B1): optional, verified backbone start; additive only."""

from __future__ import annotations

import json

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from bot_mmorpg.plugins.ai_training import export as ex
from bot_mmorpg.plugins.ai_training import runner as rn
from bot_mmorpg.plugins.ai_training.advisor import propose_plan
from bot_mmorpg.plugins.ai_training.schemas import AutoTeachPlan, PlanValidationError
from bot_mmorpg.plugins.ai_training.smartbase import cache, resolver
from bot_mmorpg.plugins.ai_training.smartbase import tensors as tf
from bot_mmorpg.plugins.ai_training.smartbase.loader import load_verified_backbone
from bot_mmorpg.plugins.ai_training.smartbase.schemas import (
    AUTHOR,
    LICENSE,
    BaseRefError,
    validate_ref,
)
from bot_mmorpg.scripts.models_pytorch import get_model

# Hash of this exact plan computed by the code *before* Smart Base existed.
GOLDEN = "f057966aff878424bb5dbddfd8feed5efd3cc10dd820675ccd6a81f1bf671af4"
GOLDEN_KW = dict(
    game_id="autoteach_courier",
    platform_id="research_sim",
    connector_id="research_simulator",
    mode="visual_only",
    task_id="scene_recognition",
    teacher_route="none",
    effort="quick",
    plan_id="plan_golden000001",
    created_at=0.0,
)


def make_base(tmp_path, family="racing", arch="mobilenet_v3", version="v1", seed=0):
    torch.manual_seed(seed)
    m = get_model(arch, num_actions=3, pretrained=False)
    out = tmp_path / f"src-{family}-{version}-{seed}"
    ref = cache.write_base(
        m.backbone.features.state_dict(),
        out,
        family=family,
        architecture=arch,
        version=version,
        sources=[{"game": "metadrive", "license": "Apache-2.0"}],
        input_shape=[126, 224, 3],
        benchmark={"mean_gain": 0.05 if family == "racing" else 0.01},
    )
    return m, out, ref


def test_plans_without_a_base_keep_their_old_hash():
    p = AutoTeachPlan(**GOLDEN_KW)
    assert p.base_model is None and "base_model" not in p.canonical()
    assert p.plan_hash == GOLDEN
    # an old plan dict (no base_model key) round-trips to the same hash
    d = {k: v for k, v in p.to_dict().items() if k != "base_model"}
    assert AutoTeachPlan.from_dict(d).plan_hash == GOLDEN


def test_base_reference_is_strict(tmp_path):
    _, _, ref = make_base(tmp_path)
    assert validate_ref(ref, "mobilenet_v3") == []
    assert validate_ref(ref, "efficientnet_simple")  # wrong network
    assert validate_ref({**ref, "id": "autoteach-racing"})
    assert validate_ref({**ref, "weights_sha256": "abc"})
    assert validate_ref({**ref, "path": "/etc/passwd"})  # unknown key
    p = AutoTeachPlan(**GOLDEN_KW)
    with pytest.raises(PlanValidationError, match="base_model"):
        AutoTeachPlan.from_dict(dict(p.to_dict(), base_model={"id": "x"})).validate()
    with_base = AutoTeachPlan.from_dict(dict(p.to_dict(), base_model=ref)).validate()
    assert with_base.plan_hash != GOLDEN  # the chosen base is part of what is approved


def test_safetensors_file_round_trip_and_rejects_garbage(tmp_path):
    arrays = {
        "a": np.arange(6, dtype=np.float32).reshape(2, 3),
        "n": np.array(5, np.int64),
    }
    tf.save(arrays, tmp_path / "x.safetensors")
    back = tf.load(tmp_path / "x.safetensors", 1 << 20)
    assert np.array_equal(back["a"], arrays["a"]) and int(back["n"]) == 5
    assert back["n"].shape == ()  # scalar tensors keep their shape
    (tmp_path / "bad").write_bytes(b"\xff" * 16)
    with pytest.raises(tf.TensorFileError):
        tf.load(tmp_path / "bad", 1 << 20)
    with pytest.raises(tf.TensorFileError):
        tf.load(tmp_path / "x.safetensors", 10)  # size limit


def test_install_load_and_every_mismatch_is_refused(tmp_path):
    src_model, src, ref = make_base(tmp_path)
    man = json.loads((src / "base_manifest.json").read_text())
    assert man["license"] == LICENSE == "apache-2.0" and man["author"] == AUTHOR
    root = tmp_path / "premium"
    assert cache.install(src, root) == ref
    assert cache.install(src, root) == ref  # idempotent

    m = get_model("mobilenet_v3", num_actions=5, pretrained=False)
    info = load_verified_backbone(m, ref, root, "mobilenet_v3")
    assert info["id"] == "smartbase-racing-mobilenet" and info["sources"] == [
        "metadrive"
    ]
    for k, v in src_model.backbone.features.state_dict().items():
        assert torch.equal(m.backbone.features.state_dict()[k], v)

    fresh = get_model("mobilenet_v3", num_actions=5, pretrained=False)
    before = {k: v.clone() for k, v in fresh.backbone.features.state_dict().items()}
    with pytest.raises(BaseRefError):  # a different base pinned in the plan
        load_verified_backbone(
            fresh, {**ref, "weights_sha256": "0" * 64}, root, "mobilenet_v3"
        )
    with pytest.raises(BaseRefError):  # not installed
        load_verified_backbone(fresh, {**ref, "version": "v9"}, root, "mobilenet_v3")
    with pytest.raises(BaseRefError):  # wrong architecture
        load_verified_backbone(
            get_model("efficientnet_simple", num_actions=5, pretrained=False),
            ref,
            root,
            "efficientnet_simple",
        )
    w = cache.cache_root(root) / ref["id"] / "v1" / "backbone.safetensors"
    data = bytearray(w.read_bytes())
    data[-1] ^= 0xFF
    w.write_bytes(bytes(data))  # tampered on disk
    with pytest.raises(BaseRefError, match="hash"):
        load_verified_backbone(fresh, ref, root, "mobilenet_v3")
    for k, v in fresh.backbone.features.state_dict().items():  # untouched on refusal
        assert torch.equal(before[k], v)


def test_a_version_is_never_overwritten(tmp_path):
    _, src, _ = make_base(tmp_path, seed=0)
    _, other, _ = make_base(tmp_path, seed=1)  # same id and version, other weights
    root = tmp_path / "premium"
    cache.install(src, root)
    with pytest.raises(BaseRefError, match="new version"):
        cache.install(other, root)


def test_resolver_prefers_the_family_then_universal_then_zero(tmp_path):
    root = tmp_path / "premium"
    assert resolver.suggest(root, "mobilenet_v3", game="stk")["base_model"] is None
    _, uni, _ = make_base(tmp_path, family="universal")
    cache.install(uni, root)
    s = resolver.suggest(root, "mobilenet_v3", game="stk")
    assert s["family"] == "universal" and "no racing base" in s["reason"]
    _, rac, _ = make_base(tmp_path, family="racing")
    cache.install(rac, root)
    assert resolver.suggest(root, "mobilenet_v3", game="stk")["family"] == "racing"
    assert (
        resolver.suggest(root, "efficientnet_simple", game="stk")["base_model"] is None
    )


def test_training_from_a_base_records_it_and_zero_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(
        rn.ev, "gate", lambda c, b, m, previous=None: {"accepted": True, "reasons": []}
    )
    sel = {
        "game_id": "autoteach_courier",
        "platform_id": "research_sim",
        "connector_id": "research_simulator",
        "mode": "visual_only",
        "task_id": "scene_recognition",
        "teacher_route": "none",
        "effort": "quick",
    }
    base_model, src, _ = make_base(tmp_path, family="universal")
    root = tmp_path / "data"
    mgr = rn.AutoTeachManager(root)
    ref = cache.install(src, mgr.root)

    def plan(**over):
        p = propose_plan(sel, hardware={"cuda": False})
        p.epochs, p.max_storage_mb, p.eval_episodes, p.min_improvement = 1, 48, 5, 0.0
        p.max_improvement_rounds = 0
        for k, v in over.items():
            setattr(p, k, v)
        return p.validate()

    with ex.deny_network():
        p = plan(base_model=ref)
        rec = mgr.start(p.to_dict(), p.plan_hash, run_async=False)
    assert rec.state == "review_ready", rec.reason
    assert rec.artifacts["base_model"]["id"] == "smartbase-universal-mobilenet"
    man = json.loads(
        open(rec.artifacts["bundle_dir"] + "/student_manifest.json").read()
    )
    assert man["base_model"]["weights_sha256"] == ref["weights_sha256"]

    with ex.deny_network():  # from zero: no base anywhere in the record or bundle
        p0 = plan()
        rec0 = rn.AutoTeachManager(tmp_path / "data0").start(
            p0.to_dict(), p0.plan_hash, run_async=False
        )
    assert "base_model" not in rec0.artifacts
    man0 = json.loads(
        open(rec0.artifacts["bundle_dir"] + "/student_manifest.json").read()
    )
    assert "base_model" not in man0

    with ex.deny_network():  # a pinned base that is missing stops the run safely
        p2 = plan(base_model={**ref, "version": "v7"})
        rec2 = rn.AutoTeachManager(tmp_path / "data2").start(
            p2.to_dict(), p2.plan_hash, run_async=False
        )
    assert rec2.state == "failed" and "not in the local cache" in (rec2.reason or "")


def test_approved_bases_download_is_pinned_verified_and_isolated(tmp_path):
    from bot_mmorpg.plugins.ai_training import store
    from bot_mmorpg.plugins.ai_training.smartbase import registry

    _, src, ref = make_base(tmp_path)
    rev = "a" * 40
    files = {
        n: (src / n).read_bytes()
        for n in ("base_manifest.json", "backbone.safetensors")
    }
    listing = {
        "bases": [
            {
                "repo_id": "ruslanmv/smartbase-racing-mobilenet",
                "revision": rev,
                "weights_sha256": ref["weights_sha256"],
                "manifest_sha256": ref["manifest_sha256"],
            },
            {"repo_id": "someone/autoteach-sneaky", "revision": rev},  # dropped
        ]
    }

    def fetch(url, limit):
        assert url.startswith(store.HF_BASE + "/")
        if url == registry.LIST_URL:
            return json.dumps(listing).encode()
        for name, data in files.items():
            if url.endswith(f"/resolve/{rev}/{name}"):
                return data
        raise store.StoreError("not found")

    assert list(registry.approved_bases(fetch)) == [
        "ruslanmv/smartbase-racing-mobilenet"
    ]
    assert registry.BASE_TAG != store.TAG and registry.LIST_URL != store.APPROVED_URL
    root = tmp_path / "premium"
    got = registry.install_approved("ruslanmv/smartbase-racing-mobilenet", root, fetch)
    assert got["revision"] == rev and got["weights_sha256"] == ref["weights_sha256"]
    with pytest.raises(BaseRefError, match="not an approved"):
        registry.install_approved("someone/autoteach-sneaky", tmp_path / "p2", fetch)
    files["backbone.safetensors"] = files["backbone.safetensors"][:-1] + b"\x00"
    with pytest.raises(BaseRefError, match="weights"):
        registry.install_approved(
            "ruslanmv/smartbase-racing-mobilenet", tmp_path / "p3", fetch
        )
    assert not store.compatible_name(
        "ruslanmv/smartbase-racing-mobilenet"
    )  # store ignores it
