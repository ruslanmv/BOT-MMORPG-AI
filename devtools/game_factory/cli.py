"""Private, offline model factory for pool shots, driving and volleyball."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from bot_mmorpg.plugins.gameplay.factory_preview import PINS
from bot_mmorpg.plugins.gameplay.neural_ranker import NeuralRanker
from devtools.foobillard import pilot
from devtools.foobillard_multi import pilot as multi
from devtools.next_games.rights import rights_for
from devtools.play.neural_fit import fit

ROOT = Path(__file__).resolve().parents[2]
# Game IDs select reviewed code only. Never import modules named by a bundle.
GAMES = {pilot.ID: pilot, multi.ID: multi}
PLAY_BACKEND = tuple(
    f"src/bot_mmorpg/plugins/gameplay/{name}.py"
    for name in ("adapter", "api", "packages", "play", "factory_preview")
)
PLAY_SOURCES = {
    "blobby_volley": (
        "src/bot_mmorpg/plugins/gameplay/games/blobby_volley.py",
        "src/bot_mmorpg/plugins/gameplay/volley_driver.py",
        "src/bot_mmorpg/plugins/gameplay/volley_render.py",
        "devtools/blobby_volley/app_check.py",
        "tauri-ui/js/factorypreview.js",
    ),
    "dust_racing": (
        "src/bot_mmorpg/plugins/gameplay/games/dust_racing.py",
        "src/bot_mmorpg/plugins/gameplay/dust_driver.py",
        "devtools/dust_racing/app_check.py",
        "tauri-ui/js/factorypreview.js",
    ),
    multi.ID: (
        "src/bot_mmorpg/plugins/gameplay/games/foobillard.py",
        "src/bot_mmorpg/plugins/gameplay/games/foobillard_multi.py",
        "devtools/foobillard/app_check.py",
        "devtools/foobillard_multi/app_check.py",
    ),
    pilot.ID: (
        "src/bot_mmorpg/plugins/gameplay/games/foobillard.py",
        "devtools/foobillard/app_check.py",
    ),
}
PLAY_SOURCES["blobby_volley_v2"] = PLAY_SOURCES["blobby_volley"] + (
    "src/bot_mmorpg/plugins/gameplay/volley_second.py",
    "src/bot_mmorpg/plugins/gameplay/volley_attack.py",
)
PLAY_SOURCES["blobby_volley_v3"] = PLAY_SOURCES["blobby_volley"] + (
    "src/bot_mmorpg/plugins/gameplay/volley_second.py",
    "src/bot_mmorpg/plugins/gameplay/volley_third.py",
    "src/bot_mmorpg/plugins/gameplay/volley_return.py",
)
RALLY = "trigger_rally"
RALLY_REPORT = "82e30d759b225c2277fb52934c7546b78e3020ebe40a4251c1537d723f5b6db8"
STAGES = (
    "register",
    "validate",
    "teach",
    "train",
    "benchmark",
    "export",
    "verify-play",
    "prepare-video",
)
SHARED = (
    "devtools/game_factory/cli.py",
    "devtools/play/neural_fit.py",
    "src/bot_mmorpg/plugins/gameplay/neural_ranker.py",
)


def encode(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sha(path):
    return digest(path.read_bytes())


def save(path, value):
    """Never replace a completed artifact or silently accept changed inputs."""
    raw = encode(value)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != raw:
            raise ValueError(
                f"{path.name} changed. Keep this run and use a separate work directory"
            )
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


def require(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing {path.name}. Complete the preceding stage")
    return json.loads(path.read_bytes())


class Factory:
    def __init__(self, game, work, app):
        self.game = game
        self.work = Path(work) / game.ID
        self.app = Path(app)
        self.preview = self.app / "factory-previews" / game.ID
        self.pins = ROOT / "devtools" / game.ID / "freeze.json"
        self.result = self.pins.with_name("score.json")

    def identity(self):
        g = self.game
        plan = sha(ROOT / g.PLAN)
        if plan != g.PLAN_SHA256:
            raise ValueError("Unreviewed training plan")
        rights = rights_for({"title": g.TITLE})
        if rights["category"] == "restricted":
            raise ValueError("Restricted game")
        return dict(
            game=g.ID,
            title=g.TITLE,
            status="testing",
            rights=rights["category"],
            plan_sha256=plan,
            actions=list(g.ACTIONS),
            features=list(g.FEATURES),
        )

    def source(self):
        g = self.game
        return dict(
            sources={name: sha(ROOT / name) for name in (*SHARED, *g.SOURCES)},
            engine_sha256=sha(g.engine()),
            plan_sha256=g.PLAN_SHA256,
        )

    def validated(self):
        meta = require(self.work / "validation.json")
        if meta["source"] != self.source() or meta["verdict"] != "PASS":
            raise ValueError("The validated code or engine changed")
        return meta

    def teach(self):
        g = self.game
        source = self.validated()["source"]
        examples = g.lessons()
        if len(examples) != g.COUNTS["teach"]:
            raise ValueError("Incomplete teaching run")
        file = self.work / "lessons.json"
        save(file, examples)
        record = dict(
            source=source,
            lessons_sha256=sha(file),
            examples=len(examples),
            teacher_wins=sum(ex[2] for ex in examples),
        )
        save(self.work / "teaching.json", record)
        return {"examples": len(examples), "teacher_wins": record["teacher_wins"]}

    def train(self):
        g = self.game
        source = self.validated()["source"]
        teaching = require(self.work / "teaching.json")
        raw = (self.work / "lessons.json").read_bytes()
        if teaching["source"] != source or digest(raw) != teaching["lessons_sha256"]:
            raise ValueError("Training data changed")
        lessons = json.loads(raw)
        if len(lessons) != g.COUNTS["teach"]:
            raise ValueError("Wrong number of lessons")
        rows, labels, _ = zip(*lessons)
        trainer = getattr(g, "fit", fit)
        student = trainer(rows, labels, g.ACTIONS, g.FEATURES)
        save(self.work / "student.json", student)
        scores, _ = g.benchmark(student, "check")
        if not g.passed(scores, g.COUNTS["check"]):
            raise ValueError(f"Student failed the check split: {scores}")
        frozen = dict(
            **source,
            game=g.ID,
            weights_sha256=digest(encode(student)),
            lessons_sha256=digest(raw),
            check=scores,
        )
        save(self.work / "freeze.json", frozen)
        return frozen

    def benchmark(self):
        g = self.game
        # A reviewed score is immutable. Replay its checks, never its layouts.
        if self.result.exists() or g.ID in PINS:
            report = self.reviewed(for_export=False)[1]
            pin = require(self.pins)
            return dict(
                report,
                archived=True,
                reran_layouts=False,
                matching_engine=sha(g.engine()) == pin["engine_sha256"],
            )
        source = self.validated()["source"]
        frozen = require(self.pins)
        w = self.work
        if (
            frozen != require(w / "freeze.json")
            or any(frozen[k] != v for k, v in source.items())
            or frozen["game"] != g.ID
            or sha(w / "student.json") != frozen["weights_sha256"]
            or sha(w / "lessons.json") != frozen["lessons_sha256"]
            or not g.passed(frozen["check"], g.COUNTS["check"])
        ):
            raise ValueError("The candidate differs from the reviewed freeze")
        # A failed or interrupted comparison also consumes this evaluation.
        with (w / "final.started").open("x") as stream:
            stream.write(sha(self.pins))
        scores, trace = g.benchmark(require(w / "student.json"), "final")
        n = g.COUNTS["final"]
        if len(trace) != n:
            raise ValueError("Incomplete comparison")
        save(w / "trials.json", trace)
        report = dict(
            game=g.ID,
            schema="factory-score.v1",
            scores=scores,
            trials=n,
            weights_sha256=frozen["weights_sha256"],
            plan_sha256=g.PLAN_SHA256,
            freeze_sha256=sha(self.pins),
            trials_sha256=sha(w / "trials.json"),
            verdict="PASS" if g.passed(scores, n) else "FAIL",
        )
        save(w / "report.json", report)
        return report

    def reviewed(self, *, for_export=True):
        g = self.game
        student = require(self.work / "student.json")
        report = require(self.result)
        pin = require(self.pins)
        # Keep negative results available even though failed models are never pinned.
        verdict = "PASS" if g.passed(report["scores"], report["trials"]) else "FAIL"
        if verdict == "PASS" and PINS.get(g.ID) != (
            digest(encode(student)),
            digest(encode(report)),
        ):
            raise ValueError("No matching app pins for this score")
        if for_export and verdict != "PASS":
            raise ValueError("Only a passing score can be exported")
        # Match the game, teacher, native sources and model code. The CLI
        # itself can evolve after the frozen evaluation (e.g. delivery fixes).
        if (
            report["schema"] != "factory-score.v1"
            or report["game"] != g.ID
            or pin["game"] != g.ID
            or pin["plan_sha256"] != g.PLAN_SHA256
            or any(
                sha(ROOT / name) != pin["sources"][name]
                for name in (*g.SOURCES, *SHARED)
                if name != "devtools/game_factory/cli.py"
            )
            or report["plan_sha256"] != g.PLAN_SHA256
            or report["freeze_sha256"] != sha(self.pins)
            or pin["weights_sha256"] != digest(encode(student))
            or report["weights_sha256"] != pin["weights_sha256"]
            or report["trials"] != g.COUNTS["final"]
            or report["verdict"] != verdict
        ):
            raise ValueError("No matching archived score")
        NeuralRanker(student, actions=g.ACTIONS, features=g.FEATURES)
        return student, report

    def export(self):
        student, report = self.reviewed()
        dest = self.preview
        if dest.parent.is_symlink() or dest.is_symlink():
            raise ValueError("Refusing a linked preview folder")
        if dest.exists():
            self.check_export()
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
                stage = Path(tmp) / "bundle"
                save(stage / "student.json", student)
                save(stage / "report.json", report)
                stage.rename(dest)
        return {
            "preview": str(dest),
            "status": "testing",
            "weights_sha256": report["weights_sha256"],
        }

    def check_export(self):
        files = dict(zip(("student.json", "report.json"), self.reviewed()))
        if (
            self.preview.parent.is_symlink()
            or self.preview.is_symlink()
            or {p.name for p in self.preview.iterdir()} != set(files)
            or any(
                (self.preview / k).is_symlink()
                or (self.preview / k).read_bytes() != encode(v)
                for k, v in files.items()
            )
        ):
            raise ValueError("Preview does not match the reviewed pair of data files")
        return digest(encode(files["report.json"]))

    @staticmethod
    def _replace_latest(path, data):
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            fresh = Path(tmp) / path.name
            save(fresh, data)
            fresh.replace(path)

    def run(self, stage):
        identity = self.identity()
        record = self.work / "registration.json"
        if stage == "register":
            save(record, identity)
            return identity
        if require(record) != identity:
            raise ValueError("Registration changed")
        g = self.game
        if stage == "validate":
            source = self.source()
            result = g.validate()
            save(
                self.work / "validation.json",
                dict(source=source, verdict="PASS", result=result),
            )
            return result
        if stage in ("teach", "train", "benchmark", "export"):
            return getattr(self, stage)()
        # A failed retry must not leave the old Play pass eligible for a new brief.
        receipt = self.work / "latest-play.json"
        brief_path = self.work / "video-brief.json"
        if stage == "verify-play":
            self._replace_latest(receipt, {"state": "checking"})
            # Withdraw a stale handoff until the new delivery has been verified.
            if brief_path.exists():
                self._replace_latest(
                    brief_path, {"state": "withdrawn", "publish": False}
                )
        proof = self.check_export()
        engine = sha(g.engine())
        frozen_engine = require(self.pins)["engine_sha256"]
        binding = dict(
            report_sha256=proof,
            engine_sha256=engine,
            frozen_engine_sha256=frozen_engine,
            matching_engine=engine == frozen_engine,
            runtime={
                name: sha(ROOT / name) for name in (*PLAY_BACKEND, *PLAY_SOURCES[g.ID])
            },
            app_root=str(self.app.resolve()),
        )
        if stage == "verify-play":
            result = g.verify_play(self.app)
            if result.get("verdict") != "PASS":
                raise ValueError(f"Play failed: {result}")
            self._replace_latest(receipt, dict(**binding, result=result))
            return result
        if stage != "prepare-video":
            raise ValueError("Unknown stage")
        play = require(receipt)
        if (
            any(play.get(k) != v for k, v in binding.items())
            or play["result"]["verdict"] != "PASS"
        ):
            raise ValueError("No matching Play verification")
        brief = dict(
            game=g.TITLE,
            task=g.HEADLINE,
            report_sha256=proof,
            rights=identity["rights"],
            approval="required",
            publish=False,
            audience="private review",
            engine_sha256=engine,
            frozen_engine_sha256=frozen_engine,
            matching_engine=binding["matching_engine"],
            results=require(self.result)["scores"],
            trials=g.COUNTS["final"],
            play=play["result"],
            guidance=g.VIDEO,
        )
        self._replace_latest(brief_path, brief)
        return {"brief": str(brief_path), "publish": False}


def run_rally(stage, work, output=None):
    """Warm Up has continuous controls, a native simulator and no Play adapter."""
    from devtools.trigger_rally import smoke, student, teacher
    from devtools.trigger_rally.fetch import require_dev

    if stage in ("export", "verify-play"):
        raise ValueError("No Trigger Rally app player. Use drive for offline PSim")
    require_dev()
    work = work / RALLY if work is not None else student.WORK
    if work.is_symlink():
        raise ValueError("Refusing a linked rally folder")
    rights = rights_for({"title": "Trigger Rally"})["category"]
    if rights == "restricted":
        raise ValueError("Restricted game")
    meta = dict(
        game=RALLY,
        scope="Warm Up development only",
        runtime="PSim",
        rights=rights,
        publish=False,
    )
    if stage in ("register", "validate", "teach", "train"):
        record = work / "registration.json"
        if stage == "register":
            save(record, meta)
            return meta
        if require(record) != meta:
            raise ValueError("Registration changed")
        source = student._inputs()
        validation = work / "validation.json"
        if stage == "validate":
            if not smoke.smoke()["planned_route_pass"]:
                raise ValueError("Warm Up road check failed")
            check = teacher.compare()
            if not check["ok"]:
                raise ValueError("Warm Up teacher check failed")
            # Measured wall time varies. Bind only the verified build and code.
            save(validation, source)
            return dict(meta, verdict="PASS", **check)
        if require(validation) != source:
            raise ValueError("The validated rally code or engine changed")
        result = student.teach(work) if stage == "teach" else student.train(work)
        return dict(meta, **result)

    # A restored freeze is sufficient to drive. Never import code from a bundle.
    if stage == "drive":
        run = student.drive_student(work)
        return dict(
            meta, demo=run, verdict="PASS" if student.qualified(run) else "FAIL"
        )
    if stage not in ("benchmark", "trace", "prepare-video"):
        raise ValueError("Unknown rally stage")
    # These schedules are spent, including in an empty --work folder.
    path = work / "report.json"
    if path.is_symlink() or not path.is_file() or sha(path) != RALLY_REPORT:
        raise ValueError("Restore the original Warm Up report. No rescoring allowed")
    trace = student.trace(work)
    report = require(path)
    if stage == "benchmark":
        return dict(
            report,
            archived=True,
            reran_drives=False,
            publish=False,
            verdict="PASS" if report["passed"] else "FAIL",
        )
    if stage == "trace":
        return dict(meta, **trace)
    if not report["passed"]:
        raise ValueError("Only a passing development run can be filmed")
    if output is None or output.suffix.lower() != ".mp4":
        raise ValueError("Provide --output for a private .mp4")
    if (
        output.is_symlink()
        or output.exists()
        or work.resolve() in output.resolve().parents
    ):
        raise ValueError("Use a new MP4 outside the rally work folder")
    from devtools.game_factory.rally_clip import render

    return dict(meta, **trace, clip=render(work / "trace.json", output))


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Pool uses export and verify-play. Trigger Rally uses drive and trace "
        "instead. Its benchmark checks archived development results only.",
    )
    parser.add_argument("stage", choices=(*STAGES, "drive", "trace"))
    parser.add_argument(
        "game",
        choices=sorted(
            (
                *GAMES,
                RALLY,
                "dust_racing",
                "blobby_volley",
                "blobby_volley_v2",
                "blobby_volley_v3",
            )
        ),
    )
    parser.add_argument(
        "--output", type=Path, help="MP4 for prepare-video trigger_rally"
    )
    parser.add_argument(
        "--work",
        type=Path,
        default=os.environ.get("BOTMMO_FACTORY_HOME"),
    )
    parser.add_argument(
        "--app-root",
        type=Path,
        default=os.environ.get("BOTMMO_FACTORY_APP_ROOT", ROOT / ".dev-data"),
    )
    a = parser.parse_args()
    try:
        if a.output is not None and (a.game, a.stage) != (RALLY, "prepare-video"):
            parser.error("--output is only for prepare-video trigger_rally")
        if a.game == RALLY:
            result = run_rally(a.stage, a.work, a.output)
        else:
            if a.stage not in STAGES:
                parser.error(f"{a.stage} is only for trigger_rally")
            work = a.work or ROOT / ".dev-data" / "factory"
            if a.game == "blobby_volley_v3":
                from devtools.blobby_volley import third
                from devtools.blobby_volley.stages import VolleyFactory

                factory = VolleyFactory(third, work, a.app_root)
            elif a.game == "blobby_volley_v2":
                from devtools.blobby_volley import second
                from devtools.blobby_volley.stages import VolleyFactory

                factory = VolleyFactory(second, work, a.app_root)
            elif a.game == "blobby_volley":
                from devtools.blobby_volley import pilot as volley
                from devtools.blobby_volley.stages import VolleyFactory

                factory = VolleyFactory(volley, work, a.app_root)
            elif a.game == "dust_racing":
                from devtools.dust_racing import pilot as dust
                from devtools.dust_racing.stages import DustFactory

                factory = DustFactory(dust, work, a.app_root)
            else:
                factory = Factory(GAMES[a.game], work, a.app_root)
            result = factory.run(a.stage)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 1 if result.get("verdict") == "FAIL" else 0
    except (OSError, ValueError, TypeError, KeyError, ImportError, RuntimeError) as exc:
        parser.exit(1, f"factory {a.game} {a.stage}: {exc}\n")
