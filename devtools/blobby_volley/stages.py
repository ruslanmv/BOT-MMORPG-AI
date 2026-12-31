"""Private volleyball stages. Only the original frozen run may spend the test."""

from functools import partial
import numpy as np
from bot_mmorpg.plugins.gameplay.volley_driver import MAX_TICKS, load_model, predict
from devtools.game_factory.cli import Factory, PINS, ROOT, require, save, sha
from .learn import fit
from .matches import DEVELOPMENT, FINAL, EXHIBITION, LESSONS, match, simple, teacher

BOOK = ROOT / "devtools/blobby_volley/review.json"
DRIVERS = ("teacher", "simple", "student", "untrained")


def wins(rows, starts):
    if len(rows) != len(starts):
        raise ValueError("Incomplete match set")
    for row, start in zip(rows, starts):
        target = start.get("points", 3)
        limit = MAX_TICKS if target == 3 else 75 * 900
        a, b = row["score"], row["rival"]
        over = max(a, b) >= target and abs(a - b) >= 2
        if (
            row.get("points", 3) != target
            or any(row[k] != v for k, v in start.items())
            or any(type(n) is not int or n < 0 for n in (a, b, row["ticks"]))
            or not 1 <= row["ticks"] <= limit
            or row["timeout"] is not (not over)
            or row["won"] is not (over and a > b)
            or (not over and row["ticks"] != limit)
            or (over and max(a, b) != max(target, min(a, b) + 2))
        ):
            raise ValueError("Invalid fixture, score, or timeout")
    return sum(row["won"] for row in rows)


def passed(scores):
    if set(scores) != set(DRIVERS):
        raise ValueError("Missing or unexpected comparison")
    counts = {key: wins(rows, FINAL) for key, rows in scores.items()}
    return (
        counts["student"] >= 24
        and counts["student"] - counts["untrained"] >= 12
        and {r["opponent"] for r in scores["student"] if r["won"]}
        == {r["opponent"] for r in FINAL}
    )


class VolleyFactory(Factory):
    def __init__(self, game, work, app):
        super().__init__(game, work, app)
        self.pins = self.work / "freeze.json"
        self.result = self.work / "report.json"
        self.lessons = self.work / "lessons.npz"

    def source(self):
        return dict(
            sources={name: sha(ROOT / name) for name in self.game.SOURCES},
            engine_sha256=sha(self.game.engine()),
            plan_sha256=self.game.PLAN_SHA256,
        )

    def teach(self):
        source = self.validated()["source"]
        examples = []
        trials = [match(c, teacher, examples) for c in LESSONS]
        with self.lessons.open("xb") as f:
            np.savez_compressed(f, rows=np.asarray(examples, dtype=np.float32))
        meta = dict(
            source=source,
            trials=trials,
            examples=len(examples),
            lessons_sha256=sha(self.lessons),
        )
        save(self.work / "teaching.json", meta)
        return meta

    def train(self):
        source = self.validated()["source"]
        meta = require(self.work / "teaching.json")
        if (
            meta["source"] != source
            or sha(self.lessons) != meta["lessons_sha256"]
            or not wins(meta["trials"], LESSONS)
        ):
            raise ValueError("Unverified practice lessons")
        with np.load(self.lessons, allow_pickle=False) as f:
            rows = f["rows"]
        if len(rows) != meta["examples"] or len(rows) != sum(
            t["ticks"] for t in meta["trials"]
        ):
            raise ValueError("Lesson count changed")
        initial, student = fit(rows)
        save(self.work / "untrained.json", initial)
        save(self.work / "student.json", student)
        checks = [match(c, partial(predict, load_model(student))) for c in DEVELOPMENT]
        pin = dict(
            **source,
            game=self.game.ID,
            teaching_sha256=sha(self.work / "teaching.json"),
            weights_sha256=sha(self.work / "student.json"),
            untrained_sha256=sha(self.work / "untrained.json"),
            check=checks,
        )
        save(self.pins, pin)
        return dict(
            wins=wins(checks, DEVELOPMENT),
            verdict="PASS" if wins(checks, DEVELOPMENT) >= 8 else "FAIL",
            freeze_sha256=sha(self.pins),
            weights_sha256=pin["weights_sha256"],
        )

    def frozen(self):
        pin = require(self.pins)
        if (
            any(pin[k] != v for k, v in self.validated()["source"].items())
            or pin["game"] != self.game.ID
            or pin["weights_sha256"] != sha(self.work / "student.json")
            or pin["untrained_sha256"] != sha(self.work / "untrained.json")
            or pin["teaching_sha256"] != sha(self.work / "teaching.json")
            or require(self.work / "teaching.json")["lessons_sha256"]
            != sha(self.lessons)
            or wins(pin["check"], DEVELOPMENT) < 8
        ):
            raise ValueError("Training evidence changed or development failed")
        return pin

    def evaluate_once(self):
        """For the original experiment only. Never called by the CLI or Play."""
        pin = self.frozen()
        if (
            self.game.ID in PINS
            or self.result.exists()
            or require(BOOK) != {"freeze_sha256": sha(self.pins)}
        ):
            raise ValueError("No unused reviewed freeze")
        drivers = dict(teacher=teacher, simple=simple)
        for key in ("student", "untrained"):
            drivers[key] = partial(
                predict, load_model(require(self.work / f"{key}.json"))
            )
        with (self.work / "started").open("x") as guard:
            guard.write(sha(self.pins))
        scores = {key: [] for key in drivers}
        for i, c in enumerate(FINAL):
            for name, policy in drivers.items():
                row = match(c, policy)
                scores[name].append(row)
                save(self.work / f"trial-{i}-{name}.json", row)
        exhibition = match(EXHIBITION, drivers["student"])
        self.frozen()
        wins([exhibition], [EXHIBITION])
        report = dict(
            schema="factory-score.v1",
            game=self.game.ID,
            verdict="PASS" if passed(scores) else "FAIL",
            weights_sha256=pin["weights_sha256"],
            freeze_sha256=sha(self.pins),
            trials=len(FINAL),
            scores=scores,
            exhibition=exhibition,
        )
        save(self.result, report)
        return report

    def benchmark(self):
        book = require(BOOK)
        if (
            sha(self.result) != book.get("report_sha256")
            or sha(self.pins) != book["freeze_sha256"]
        ):
            raise ValueError("No matching archived score")
        report = require(self.result)
        pin = require(self.pins)
        if (
            report["freeze_sha256"] != sha(self.pins)
            or report["weights_sha256"] != pin["weights_sha256"]
            or pin["plan_sha256"] != self.game.PLAN_SHA256
            or wins(pin["check"], DEVELOPMENT) < 8
            or report["game"] != self.game.ID
            or report["trials"] != len(FINAL)
            or report["verdict"] != ("PASS" if passed(report["scores"]) else "FAIL")
        ):
            raise ValueError("Inconsistent match evidence")
        wins([report["exhibition"]], [EXHIBITION])
        return report

    def reviewed(self):
        report = self.benchmark()
        model = self.work / "student.json"
        if (
            report["verdict"] != "PASS"
            or PINS.get(self.game.ID) != (sha(model), sha(self.result))
            or self.source()["sources"] != require(self.pins)["sources"]
        ):
            raise ValueError("Unreviewed student or driver")
        student = require(model)
        load_model(student)
        return student, report
