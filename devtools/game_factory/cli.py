"""One private, offline pipeline for discrete action-ranking pilots."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from bot_mmorpg.plugins.gameplay.adapter import AdapterError
from bot_mmorpg.plugins.gameplay.neural_ranker import NeuralRanker
from devtools.foobillard import pilot
from devtools.next_games.rights import rights_for
from devtools.play.neural_fit import fit

ROOT = Path(__file__).resolve().parents[2]
# Game IDs select reviewed code only. Never import modules named by a bundle.
GAMES = {pilot.ID: pilot}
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
        student = fit(rows, labels, g.ACTIONS, g.FEATURES)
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
        if self.result.exists():
            return self.reviewed()[1]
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

    def reviewed(self):
        g = self.game
        student = require(self.work / "student.json")
        report = require(self.result)
        pin = require(self.pins)
        if (
            report["game"] != g.ID
            or pin["game"] != g.ID
            or report["plan_sha256"] != g.PLAN_SHA256
            or report["freeze_sha256"] != sha(self.pins)
            or pin["weights_sha256"] != digest(encode(student))
            or report["weights_sha256"] != pin["weights_sha256"]
            or report["trials"] != g.COUNTS["final"]
            or report["verdict"] != "PASS"
            or not g.passed(report["scores"], report["trials"])
        ):
            raise ValueError("No matching passing student")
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
        proof = self.check_export()
        if stage == "verify-play":
            result = g.verify_play(self.app)
            if result.get("verdict") != "PASS":
                raise ValueError(f"Play failed: {result}")
            save(self.work / "play.json", dict(report_sha256=proof, result=result))
            return result
        if stage != "prepare-video":
            raise ValueError("Unknown stage")
        play = require(self.work / "play.json")
        if play["report_sha256"] != proof or play["result"]["verdict"] != "PASS":
            raise ValueError("No matching Play verification")
        brief = dict(
            game=g.TITLE,
            task=g.HEADLINE,
            report_sha256=proof,
            rights=identity["rights"],
            approval="required",
            publish=False,
            audience="private review",
            results=require(self.result)["scores"],
            trials=g.COUNTS["final"],
            play=play["result"],
            guidance=g.VIDEO,
        )
        save(self.work / "video-brief.json", brief)
        return {"brief": str(self.work / "video-brief.json"), "publish": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("game", choices=sorted(GAMES))
    parser.add_argument(
        "--work",
        type=Path,
        default=os.environ.get("BOTMMO_FACTORY_HOME", ROOT / ".dev-data" / "factory"),
    )
    parser.add_argument(
        "--app-root",
        type=Path,
        default=os.environ.get(
            "BOTMMO_FACTORY_APP_ROOT", ROOT / ".dev-data" / "factory-preview"
        ),
    )
    a = parser.parse_args()
    try:
        result = Factory(GAMES[a.game], a.work, a.app_root).run(a.stage)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 1 if result.get("verdict") == "FAIL" else 0
    except (OSError, ValueError, TypeError, KeyError, ImportError, AdapterError) as exc:
        parser.exit(1, f"factory {a.game} {a.stage}: {exc}\n")
